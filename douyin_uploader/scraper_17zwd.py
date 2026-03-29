import json
import os
import re
import time
import asyncio
from datetime import date
from pathlib import Path
from typing import List, Optional, Callable, Dict, Any
from urllib.parse import urljoin, urlparse
from playwright.sync_api import sync_playwright
from playwright.async_api import async_playwright
try:
    import pytesseract
    from PIL import Image
except Exception:
    pytesseract = None
    Image = None
from database import ConfigDAO, ScrapeLogDAO
DEFAULT_OUTPUT_FOLDER = "17zwd_output"
DEFAULT_HEADLESS = True
SCRAPER_CONFIG_FILE = "scraper_config.json"
SCRAPER_CONFIG_PATH = Path(__file__).parent / SCRAPER_CONFIG_FILE
IMAGE_EXTS = (".jpg", ".jpeg", ".png")
FABRIC_SPLIT_RE = re.compile(r"[\s/、，,；;｜|]+")
FABRIC_PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
FABRIC_LABEL_RE = re.compile(r"^(?:材质成分|面料成分|成分)[:：\s]*")
KNOWN_FABRIC_NAMES = sorted(
    {
        "再生纤维素纤维",
        "聚酯纤维",
        "聚酯",
        "涤纶",
        "粘胶纤维",
        "粘纤",
        "莱赛尔纤维",
        "莫代尔",
        "锦纶",
        "氨纶",
        "腈纶",
        "维纶",
        "丙纶",
        "氯纶",
        "铜氨纤维",
        "羊毛",
        "羊绒",
        "兔毛",
        "桑蚕丝",
        "真丝",
        "亚麻",
        "棉",
        "麻",
        "PU",
    },
    key=len,
    reverse=True,
)
def _format_percent_value(value: float) -> str:
    if abs(value - round(value)) < 1e-6:
        return str(int(round(value)))
    return f"{value:.2f}".rstrip("0").rstrip(".")
def _normalize_fabric_text(raw_text: str) -> str:
    text = str(raw_text or "").strip()
    text = FABRIC_LABEL_RE.sub("", text)
    text = re.sub(r"[（(][^）)]*[）)]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()
def _split_fabric_tokens(text: str) -> List[str]:
    tokens = [token.strip() for token in FABRIC_SPLIT_RE.split(str(text or "").strip()) if token.strip()]
    return [token for token in tokens if not re.fullmatch(r"\d+(?:\.\d+)?%?", token)]
def _extract_fabric_name_and_prefix(text: str) -> tuple[str, List[str]]:
    normalized = str(text or "").strip()
    if not normalized:
        return "", []
    tokens = _split_fabric_tokens(normalized)
    if len(tokens) >= 2:
        return tokens[-1], tokens[:-1]
    compact = re.sub(r"\s+", "", normalized)
    for fabric_name in KNOWN_FABRIC_NAMES:
        if compact.endswith(fabric_name):
            prefix = compact[: -len(fabric_name)].strip()
            prefix_tokens = _split_fabric_tokens(prefix) if prefix else []
            return fabric_name, prefix_tokens
    if tokens:
        return tokens[-1], tokens[:-1]
    return normalized, []
def parse_fabric_components(raw_text: str) -> tuple[List[Dict[str, str]], Optional[Dict[str, Any]]]:
    text = _normalize_fabric_text(raw_text)
    if not text:
        return [], None
    matches = list(FABRIC_PERCENT_RE.finditer(text))
    entries: List[Dict[str, str]] = []
    if matches:
        cursor = 0
        for match in matches:
            left_chunk = text[cursor:match.start()].strip()
            percent = match.group(1)
            name, prefix_tokens = _extract_fabric_name_and_prefix(left_chunk)
            for token in prefix_tokens:
                entries.append({"name": token, "percent": ""})
            if name:
                entries.append({"name": name, "percent": percent})
            cursor = match.end()
        tail_chunk = text[cursor:].strip()
        for token in _split_fabric_tokens(tail_chunk):
            entries.append({"name": token, "percent": ""})
    else:
        entries = [{"name": token, "percent": ""} for token in _split_fabric_tokens(text)]
    cleaned_entries: List[Dict[str, str]] = []
    for entry in entries:
        name = str(entry.get("name", "")).strip()
        percent = str(entry.get("percent", "")).strip()
        if not name:
            continue
        cleaned_entries.append({"name": name, "percent": percent})
    if not cleaned_entries:
        return [], None
    explicit_total = 0.0
    percent_tolerance = 0.01
    missing_indexes: List[int] = []
    for index, entry in enumerate(cleaned_entries):
        percent = entry.get("percent", "")
        if percent:
            try:
                explicit_total += float(percent)
            except Exception:
                missing_indexes.append(index)
        else:
            missing_indexes.append(index)
    warning: Optional[Dict[str, Any]] = None
    normalized_total = round(explicit_total, 4)
    if normalized_total > 100 + percent_tolerance:
        warning = {
            "code": "fabric_percent_overflow",
            "message": "材质成分中的百分比总和超过 100%，请人工检查。",
            "raw_text": text,
            "parsed": cleaned_entries,
        }
    elif len(missing_indexes) == 1:
        if normalized_total >= 100 - percent_tolerance:
            warning = {
                "code": "fabric_percent_full_with_missing",
                "message": "材质成分已出现 100% 占比，未对其他无占比材质自动补 0，请人工检查。",
                "raw_text": text,
                "parsed": cleaned_entries,
            }
            return cleaned_entries, warning
        remaining = round(100 - normalized_total, 2)
        if remaining < 0:
            warning = {
                "code": "fabric_percent_negative",
                "message": "材质成分剩余占比小于 0，未自动推断，请人工检查。",
                "raw_text": text,
                "parsed": cleaned_entries,
            }
        else:
            cleaned_entries[missing_indexes[0]]["percent"] = _format_percent_value(remaining)
    elif len(missing_indexes) > 1:
        warning = {
            "code": "fabric_percent_ambiguous",
            "message": "材质成分存在多个未标注百分比的材质，未自动推断，请人工检查。",
            "raw_text": text,
            "parsed": cleaned_entries,
        }
    return cleaned_entries, warning


def has_valid_fabric_entries(fabric_value: Any) -> bool:
    if not isinstance(fabric_value, list) or not fabric_value:
        return False
    for item in fabric_value:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            percent = str(item.get("percent") or "").strip()
            if name or percent:
                return True
        elif str(item).strip():
            return True
    return False


def _default_scraper_config() -> dict:
    return {
        "cookie": "",
        "output_folder": DEFAULT_OUTPUT_FOLDER,
        "headless": DEFAULT_HEADLESS,
        "file_state": {},
        "last_input_file": "",
        "last_offset": 0,
    }


def _normalize_scraper_config(config: dict | None) -> dict:
    normalized = _default_scraper_config()
    if isinstance(config, dict):
        normalized.update(config)
    if not isinstance(normalized.get("file_state"), dict):
        normalized["file_state"] = {}
    if normalized.get("last_input_file") is None:
        normalized["last_input_file"] = ""
    if normalized.get("last_offset") is None:
        normalized["last_offset"] = 0
    return normalized


def _migrate_scraper_config_file_to_db() -> dict | None:
    if not SCRAPER_CONFIG_PATH.exists():
        return None
    try:
        with open(SCRAPER_CONFIG_PATH, "r", encoding="utf-8") as f:
            legacy_config = json.load(f)
    except Exception:
        return None

    normalized = _normalize_scraper_config(legacy_config)
    ConfigDAO.set("scraper", normalized)
    return normalized


def load_scraper_config() -> dict:
    stored = ConfigDAO.get("scraper")
    if isinstance(stored, dict):
        return _normalize_scraper_config(stored)

    migrated = _migrate_scraper_config_file_to_db()
    if migrated is not None:
        return migrated

    return _default_scraper_config()


def save_scraper_config(config: dict) -> None:
    ConfigDAO.set("scraper", _normalize_scraper_config(config))
def load_tasks_from_file(file_path: str, last_offset: int) -> List[Dict]:
    tasks = []
    if not file_path or not os.path.exists(file_path):
        return tasks
    is_json_format = file_path.endswith('.jsonl') or file_path.endswith('.txt')
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for line_index, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                link = None
                offset = None
                if is_json_format:
                    try:
                        obj = json.loads(line)
                    except Exception:
                        continue
                    link = obj.get("link") or obj.get("url") or ""
                    if not link:
                        continue
                    try:
                        offset = int(obj.get("offset")) if obj.get("offset") is not None else None
                    except Exception:
                        offset = None
                else:
                    if line.startswith('http://') or line.startswith('https://'):
                        link = line
                    else:
                        continue
                if offset is None:
                    offset = line_index
                
                if offset <= last_offset:
                    continue
                    
                tasks.append({"link": link, "offset": offset})
    except Exception as e:
        return []
    
    return tasks
    
def _set_playwright_browsers_path():
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        return
    import sys
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    default_path = os.path.join(local_appdata, "ms-playwright")
    if default_path and os.path.isdir(default_path):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = default_path
        return
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    sibling_path = os.path.join(exe_dir, "playwright-browsars")
    if os.path.isdir(sibling_path):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = sibling_path
def parse_cookies(cookie_str: str):
    cookies = []
    for part in cookie_str.split(";"):
        part = part.strip()
        if "=" in part:
            name, value = part.split("=", 1)
            cookies.append({
                "name": name,
                "value": value,
                "domain": ".17zwd.com",
                "path": "/",
            })
    return cookies
def get_high_res_url(img_url: str):
    if not img_url:
        return None
    img_url = img_url.split("?")[0]
    if img_url.endswith(".webp"):
        m = re.match(r"^(.*\.(?:jpe?g|png))_[^/]+\.webp$", img_url, re.IGNORECASE)
        if m:
            img_url = m.group(1)
    img_url = img_url.replace("_small.", ".")
    img_url = img_url.replace("_thumb.", ".")
    img_url = img_url.replace("_min.", ".")
    img_url = img_url.replace("_s.", ".")
    img_url = img_url.replace("_100x100.", ".")
    img_url = img_url.replace("_200x200.", ".")
    img_url = img_url.replace("_300x300.", ".")
    if img_url.startswith("//"):
        img_url = "https:" + img_url
    elif not img_url.startswith("http"):
        img_url = urljoin("https://xt.17zwd.com/", img_url)
    return img_url
def _looks_like_image_url(value: str) -> bool:
    if not value or not isinstance(value, str):
        return False
    v = value.lower().strip()
    if "data:image" in v:
        return False
    if any(ext in v for ext in IMAGE_EXTS):
        return True
    return False
def download_file(page, file_url: str, save_path: str, min_size: int = 50 * 1024) -> bool:
    try:
        response = page.request.get(file_url, timeout=20000)
        if response.ok and len(response.body()) > min_size:
            with open(save_path, "wb") as f:
                f.write(response.body())
            return True
    except Exception as e:
        pass
    return False
def _extract_item_links_from_list_page(page) -> List[Dict[str, str]]:
    try:
        items = page.evaluate(
            r"""
            () => {
                const itemPathRe = /^\/item\/\d+/;
                const dateTextRe = /(\d{4}[-\/.]\d{1,2}[-\/.]\d{1,2}|\d{1,2}[-\/.]\d{1,2}(?:上架|上新|发布)?|\d{1,2}月\d{1,2}日(?:上架|上新|发布)?)/;
                const selectors = [
                    "div[class*='goodsListWrapper']",
                    "div[class*='goodsListWithI10Wrapper']",
                    "div[class*='goodsListSmall']",
                    "div[class*='goodsList']"
                ];

                const normalizeLink = (href) => {
                    try {
                        const url = new URL(href, location.href);
                        if (!itemPathRe.test(url.pathname)) return null;
                        url.hash = "";
                        return url.toString();
                    } catch (e) {
                        return null;
                    }
                };

                const isVisible = (el) => {
                    if (!el || !(el instanceof Element)) return false;
                    const style = window.getComputedStyle(el);
                    if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") return false;
                    const rect = el.getBoundingClientRect();
                    return rect.width > 0 && rect.height > 0;
                };

                let root = null;
                for (const selector of selectors) {
                    const candidate = document.querySelector(selector);
                    if (candidate && candidate.querySelector("a[href*='/item/']")) {
                        root = candidate;
                        break;
                    }
                }

                if (!root) {
                    const candidates = Array.from(document.querySelectorAll("div"))
                        .map((el) => ({
                            el,
                            count: el.querySelectorAll("a[href*='/item/']").length
                        }))
                        .filter((entry) => entry.count > 0)
                        .sort((a, b) => b.count - a.count);
                    root = candidates.length ? candidates[0].el : document.body;
                }

                const extractDateText = (container) => {
                    if (!container) return "";

                    const preferredSelectors = [
                        "span[class*='addTime']",
                        "div[class*='goodsInfoRow3'] span",
                        "div[class*='goodsInfoBox'] span",
                        "span"
                    ];

                    for (const selector of preferredSelectors) {
                        for (const node of container.querySelectorAll(selector)) {
                            const text = (node.textContent || "").trim();
                            if (text && dateTextRe.test(text)) {
                                return text;
                            }
                        }
                    }

                    const allText = (container.textContent || "").replace(/\s+/g, " ").trim();
                    const match = allText.match(dateTextRe);
                    return match ? match[0].trim() : "";
                };

                const resolveGoodsItem = (anchor) => {
                    let current = anchor;
                    while (current && current !== root && current !== document.body) {
                        if (current.matches && current.matches("div[class*='goodsItem-'], div[class*='goodsItem']")) {
                            const className = typeof current.className === "string" ? current.className : "";
                            if (!className.includes("goodsItemOperating")) {
                                return current;
                            }
                        }
                        current = current.parentElement;
                    }
                    return anchor.closest("div");
                };

                const results = [];
                const seen = new Set();
                const anchors = Array.from(root.querySelectorAll("a[href*='/item/']")).filter((anchor) => isVisible(anchor));

                for (const anchor of anchors) {
                    const normalized = normalizeLink(anchor.href);
                    if (!normalized || seen.has(normalized)) continue;

                    const goodsItem = resolveGoodsItem(anchor);
                    if (!goodsItem || !isVisible(goodsItem)) continue;
                    const className = typeof goodsItem.className === "string" ? goodsItem.className : "";
                    if (className.includes("goodsItemOperating")) continue;

                    let addTimeText = extractDateText(goodsItem);
                    if (!addTimeText && goodsItem.parentElement) {
                        addTimeText = extractDateText(goodsItem.parentElement);
                    }

                    seen.add(normalized);
                    results.push({
                        link: normalized,
                        add_time: addTimeText
                    });
                }

                return results;
            }
            """
        )
    except Exception as exc:
        raise RuntimeError(f"17zwd 列表页商品提取失败: {exc}") from exc

    results: List[Dict[str, str]] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        link = str(item.get("link", "")).strip()
        add_time = str(item.get("add_time", "")).strip()
        if not link:
            continue
        results.append({
            "link": link,
            "add_time": add_time,
        })
    return results


# 每一页先滚动到稳定状态，尽量把懒加载商品补全后再提取。
def _scroll_list_page_until_stable(page, logger: Optional[Callable[[str], None]] = None, max_rounds: int = 12) -> None:
    def log(message: str) -> None:
        if logger:
            logger(message)

    stable_rounds = 0
    previous_count = -1
    previous_height = -1

    for round_index in range(1, max_rounds + 1):
        metrics = page.evaluate(
            r"""
            () => {
                const visibleAnchors = Array.from(document.querySelectorAll("a[href*='/item/']")).filter((anchor) => {
                    const style = window.getComputedStyle(anchor);
                    const rect = anchor.getBoundingClientRect();
                    return style.display !== "none" && style.visibility !== "hidden" && rect.width > 0 && rect.height > 0;
                });
                const scrollHeight = Math.max(
                    document.body ? document.body.scrollHeight : 0,
                    document.documentElement ? document.documentElement.scrollHeight : 0,
                );
                return { itemCount: visibleAnchors.length, scrollHeight };
            }
            """
        )

        item_count = int(metrics.get("itemCount", 0))
        scroll_height = int(metrics.get("scrollHeight", 0))
        log(f"[17zwd] 列表页滚动加载第 {round_index} 轮: 当前可见商品 {item_count} 个, 页面高度 {scroll_height}")

        if item_count == previous_count and scroll_height == previous_height:
            stable_rounds += 1
        else:
            stable_rounds = 0

        if stable_rounds >= 2:
            break

        previous_count = item_count
        previous_height = scroll_height

        page.evaluate(
            """
            () => {
                const step = Math.max(window.innerHeight || 800, 800);
                window.scrollBy(0, step);
            }
            """
        )
        page.wait_for_timeout(800)
        try:
            page.wait_for_load_state("networkidle", timeout=3000)
        except Exception:
            pass

    page.evaluate(
        """
        () => {
            window.scrollTo(0, 0);
        }
        """
    )


def extract_list_page_links_to_file(
    list_url: str,
    output_file: str,
    cookie_str: str = "",
    headless: bool = True,
    target_date: str = "",
    logger: Optional[Callable[[str], None]] = None,
    max_pages: int = 200,
) -> Dict[str, Any]:
    def log(message: str) -> None:
        if logger:
            logger(message)

    def parse_shop_date(value: str, default_year: int) -> Optional[date]:
        text = (value or "").strip()
        if not text:
            return None

        full_match = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
        if full_match:
            try:
                return date(int(full_match.group(1)), int(full_match.group(2)), int(full_match.group(3)))
            except ValueError:
                return None

        short_match = re.search(r"(\d{1,2})-(\d{1,2})", text)
        if short_match:
            try:
                return date(default_year, int(short_match.group(1)), int(short_match.group(2)))
            except ValueError:
                return None

        cn_match = re.search(r"(\d{1,2})?(\d{1,2})?", text)
        if cn_match:
            try:
                return date(default_year, int(cn_match.group(1)), int(cn_match.group(2)))
            except ValueError:
                return None

        return None

    def is_on_or_after_target(add_time_text: str, target: Optional[date], default_year: int) -> bool:
        if target is None:
            return True
        current_date = parse_shop_date(add_time_text, default_year)
        if current_date is None:
            return False
        return current_date >= target

    _set_playwright_browsers_path()
    cookies = parse_cookies(cookie_str) if cookie_str else []
    output_path = Path(output_file).expanduser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    current_year = date.today().year
    parsed_target_date = parse_shop_date(target_date, current_year)

    collected_links: List[str] = []
    seen_links = set()
    pages_visited = 0
    previous_page_link_set: Optional[set[str]] = None
    repeated_page_count = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
        )
        if cookies:
            context.add_cookies(cookies)

        page = context.new_page()
        log(f"[17zwd] 打开列表页: {list_url}")
        if parsed_target_date:
            log(f"[17zwd] 仅导出 {parsed_target_date.isoformat()} 及之后的商品")
        elif (target_date or "").strip():
            log(f"[17zwd] 警告: 无法解析目标日期 '{target_date}'，将按不过滤处理")

        page.goto(list_url, timeout=60000, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass

        for page_index in range(1, max_pages + 1):
            pages_visited = page_index
            log(f"[17zwd] 开始提取第 {page_index} 页商品: {page.url}")

            _scroll_list_page_until_stable(page, logger=logger)
            page_items = _extract_item_links_from_list_page(page)
            page_links = [item["link"] for item in page_items if item.get("link")]
            page_link_set = set(page_links)
            parsed_page_dates = [parse_shop_date(item.get("add_time", ""), current_year) for item in page_items]
            matched_items = [
                item for item in page_items
                if is_on_or_after_target(item.get("add_time", ""), parsed_target_date, current_year)
            ]

            new_count = 0
            for item in matched_items:
                link = item["link"]
                if link in seen_links:
                    continue
                seen_links.add(link)
                collected_links.append(link)
                new_count += 1

            raw_date_samples = [item.get("add_time", "") for item in page_items[:8]]
            parsed_date_samples = [
                parsed_page_dates[idx].isoformat() if parsed_page_dates[idx] else "None"
                for idx in range(min(8, len(parsed_page_dates)))
            ]
            log(
                f"[17zwd] 第 {page_index} 页: 页面商品 {len(page_items)} 个, "
                f"符合目标日期及之后 {len(matched_items)} 个, 新增导出 {new_count} 个"
            )
            log(f"[17zwd] 第 {page_index} 页上架时间样本: {raw_date_samples}")
            log(f"[17zwd] 第 {page_index} 页解析后日期样本: {parsed_date_samples}")

            if parsed_target_date:
                valid_dates = [d for d in parsed_page_dates if d is not None]
                if valid_dates and max(valid_dates) < parsed_target_date:
                    log(
                        f"[17zwd] 第 {page_index} 页最新日期 {max(valid_dates).isoformat()} "
                        f"早于目标日期 {parsed_target_date.isoformat()}，停止继续翻页"
                    )
                    break

            if not page_items:
                break

            if previous_page_link_set is not None and page_link_set and page_link_set == previous_page_link_set:
                repeated_page_count += 1
                log(f"[17zwd] 第 {page_index} 页链接与上一页完全重复，重复次数 {repeated_page_count}")
            else:
                repeated_page_count = 0
            previous_page_link_set = page_link_set

            if repeated_page_count >= 2:
                log(f"[17zwd] 连续 2 页链接重复，停止继续翻页")
                break

            next_button = page.locator("li.ant-pagination-next:not(.ant-pagination-disabled) button").last
            if next_button.count() == 0:
                break

            previous_first_link = page_links[0] if page_links else ""
            previous_active_page = ""
            active_locator = page.locator("li.ant-pagination-item-active a").last
            if active_locator.count() > 0:
                try:
                    previous_active_page = active_locator.inner_text(timeout=1000).strip()
                except Exception:
                    previous_active_page = ""

            try:
                next_button.click(timeout=5000)
            except Exception:
                break

            try:
                page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass

            try:
                page.wait_for_function(
                    r"""
                    ([prevFirstLink, prevActivePage]) => {
                        const active = document.querySelector("li.ant-pagination-item-active a");
                        const activeText = active ? (active.textContent || "").trim() : "";
                        const firstAnchor = Array.from(document.querySelectorAll("a[href*='/item/']")).find(Boolean);
                        const firstHref = firstAnchor ? firstAnchor.href : "";
                        return (prevActivePage && activeText && activeText !== prevActivePage)
                            || (prevFirstLink && firstHref && firstHref !== prevFirstLink);
                    }
                    """,
                    [previous_first_link, previous_active_page],
                    timeout=15000,
                )
            except Exception:
                pass

        browser.close()

    lines = [
        json.dumps({"link": link, "offset": index}, ensure_ascii=False, separators=(",", ":"))
        for index, link in enumerate(collected_links)
    ]
    output_path.write_text("\n".join(lines), encoding="utf-8")
    log(f"[17zwd] 已写入 {len(collected_links)} 条链接到: {output_path}")

    return {
        "success": True,
        "count": len(collected_links),
        "pages": pages_visited,
        "file_path": str(output_path),
        "links": collected_links,
        "target_date": parsed_target_date.isoformat() if parsed_target_date else "",
    }


def _normalize_image_url(value: str, base_url: str) -> str:
    if not value:
        return ""
    v = value.strip()
    if v.startswith("//"):
        v = "https:" + v
    elif v.startswith("/"):
        v = urljoin(base_url, v)
    elif not v.startswith("http"):
        v = urljoin(base_url, v)
    return get_high_res_url(v) or ""
def _ocr_extract_text(image_path: str) -> str:
    if not pytesseract or not Image:
        return ""
    try:
        img = Image.open(image_path)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        w, h = img.size
        img2x = img.resize((max(1, w * 2), max(1, h * 2)))
        gray2x = img2x.convert("L")
        bin2x = gray2x.point(lambda x: 0 if x < 160 else 255, "1")
        candidates = []
        candidates.append(pytesseract.image_to_string(img2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(gray2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(bin2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(bin2x, lang="chi_sim+eng", config="--psm 11"))
        best = ""
        best_score = 0
        for t in candidates:
            if not t:
                continue
            cn = re.findall(r"[一-龥]+", t)
            score = len("".join(cn))
            if score > best_score:
                best_score = score
                best = t
        return best or ""
    except Exception:
        return ""
def _ocr_extract_plain(image_path: str) -> str:
    text = _ocr_extract_text(image_path)
    if not text:
        return ""
    cleaned = re.findall(r"[一-龥A-Za-z0-9.%]+", text)
    return " ".join(cleaned)
def _normalize_url(value: str, base_url: str) -> str:
    if not value:
        return ""
    v = value.strip()
    if v.startswith("//"):
        v = "https:" + v
    elif v.startswith("/"):
        v = urljoin(base_url, v)
    elif not v.startswith("http"):
        v = urljoin(base_url, v)
    return v
def _guess_image_ext(url: str) -> str:
    if not url:
        return ".jpg"
    low = url.lower().split("?")[0]
    for ext in [".jpg", ".jpeg", ".png", ".webp"]:
        if ext in low:
            return ext if ext != ".jpeg" else ".jpg"
    return ".jpg"
def _download_color_option_images(page, folder_path: str, color_options: list, base_url: str) -> list:
    out = []
    idx = 1
    for item in color_options or []:
        name = ""
        img = ""
        path = ""
        if isinstance(item, str):
            name = item.strip()
        elif isinstance(item, dict):
            name = (item.get("name") or item.get("color") or item.get("value") or "").strip()
            img = item.get("image") or item.get("img") or item.get("url") or ""
            path = item.get("path") or item.get("image_path") or ""
        if not name:
            continue
        if img and not path:
            norm = _normalize_image_url(img, base_url) or get_high_res_url(img)
            if "_88-88" in norm:
                norm = norm.replace("_88-88", "")
            ext = _guess_image_ext(norm)
            filename = f"color_{idx}{ext}"
            save_path = os.path.join(folder_path, filename)
            ok = False
            try:
                response = page.request.get(norm, timeout=20000, headers={"referer": base_url})
                ct = (response.headers or {}).get("content-type", "")
                body = response.body()
                size = len(body) if body else 0
                if (not response.ok) or ("text/html" in ct) or size == 0:
                    print(f"[Scraper] 颜色图下载响应异常: name={name}, url={norm}, status={response.status}, content_type={ct}, size={size}")
                else:
                    with open(save_path, "wb") as f:
                        f.write(body)
                    ok = True
                    print(f"[Scraper] 颜色图已下载: name={name}, path={save_path}, size={size}")
            except Exception as e:
                print(f"[Scraper] 颜色图下载失败: name={name}, url={norm}, error={e}")
                ok = False
            if ok:
                path = os.path.abspath(save_path)
        out.append({"name": name, "image": img or "", "path": path})
        idx += 1
    return out
def _is_bad_image_url(img_url: str) -> bool:
    if not img_url:
        return True
    u = img_url.lower()
    if "resource.17.shop" in u:
        return True
    if "preview_100_100" in u:
        return True
    if "_88-88" in u:
        return True
    if "icon-open-video" in u:
        return True
    return False
def _is_video_thumb(img) -> bool:
    try:
        return bool(
            img.evaluate(
                """el => {
                    const cls = (el.getAttribute('class') || '').toLowerCase();
                    if (cls.includes('video')) return true;
                    if (el.closest('[class*="video" i]')) return true;
                    const src = el.getAttribute('src') || el.getAttribute('data-src') || '';
                    if (src.includes('icon-open-video')) return true;
                    return false;
                }"""
            )
        )
    except Exception:
        return False
def _is_in_excluded_module(img) -> bool:
    try:
        return bool(
            img.evaluate(
                """el => {
                    const bad = el.closest(
                        '[class*="related" i], [class*="recommend" i], [class*="like" i], [class*="shopOtherGoods" i]'
                    );
                    return !!bad;
                }"""
            )
        )
    except Exception:
        return False
def _extract_product_info_via_api(page, url: str) -> dict:
    try:
        m = re.search(r"/item/(\d+)", url)
        if not m:
            return {}
        item_id = m.group(1)
        api_url = f"https://xt.17zwd.com/api/item/{item_id}"
        resp = page.request.get(api_url, timeout=20000)
        if not resp or not resp.ok:
            return {}
        data = resp.json()
        if not isinstance(data, dict):
            return {}
        def pick(d, keys):
            cur = d
            for k in keys:
                if isinstance(cur, dict) and k in cur:
                    cur = cur[k]
                else:
                    return ""
            return cur if isinstance(cur, (str, int, float)) else ""
        info = {
            "title": pick(data, ["data", "title"]) or pick(data, ["data", "name"]) or pick(data, ["title"]),
            "shop_name": pick(data, ["data", "shopName"]) or pick(data, ["data", "shop", "name"]) or pick(data, ["shopName"]),
            "sku": pick(data, ["data", "sku"]) or pick(data, ["data", "goodsNo"]) or pick(data, ["data", "itemNo"]),
            "price": pick(data, ["data", "price"]) or pick(data, ["data", "priceText"]) or pick(data, ["price"]),
        }
        sizes = []
        candidates = [
            ["data", "sizes"],
            ["data", "sizeList"],
            ["data", "skuList"],
            ["data", "sku", "sizeList"],
        ]
        for path in candidates:
            cur = data
            ok = True
            for k in path:
                if isinstance(cur, dict) and k in cur:
                    cur = cur[k]
                else:
                    ok = False
                    break
            if ok and isinstance(cur, list):
                for it in cur:
                    if isinstance(it, str):
                        sizes.append(it)
                    elif isinstance(it, dict):
                        val = it.get("size") or it.get("name") or it.get("value")
                        if val:
                            sizes.append(str(val))
                if sizes:
                    break
        sizes = [s for i, s in enumerate(sizes) if s and s not in sizes[:i]]
        if sizes:
            info["sizes"] = sizes
        def _add_color(out, name, img=""):
            if not name:
                return
            name = str(name).strip()
            if not name:
                return
            for it in out:
                if it.get("name") == name:
                    if img and not it.get("image"):
                        it["image"] = img
                    return
            out.append({"name": name, "image": img or ""})
        def _collect_colors(obj, out):
            if isinstance(obj, list):
                for it in obj:
                    _collect_colors(it, out)
                return
            if not isinstance(obj, dict):
                return
            keys = list(obj.keys())
            color_key = None
            for k in keys:
                lk = str(k).lower()
                if "color" in lk or "colour" in lk or "颜色" in str(k):
                    color_key = k
                    break
            img_key = None
            for k in keys:
                lk = str(k).lower()
                if any(x in lk for x in ["img", "image", "pic", "photo", "thumb", "cover"]):
                    img_key = k
                    break
            if color_key:
                val = obj.get(color_key)
                img_val = obj.get(img_key) if img_key else ""
                if isinstance(val, str):
                    _add_color(out, val, img_val)
            for k in keys:
                _collect_colors(obj.get(k), out)
        color_options = []
        for path in [
            ["data", "colorList"],
            ["data", "colors"],
            ["data", "colourList"],
            ["data", "skuList"],
            ["data", "sku", "colorList"],
            ["data", "sku", "colors"],
        ]:
            cur = data
            ok = True
            for k in path:
                if isinstance(cur, dict) and k in cur:
                    cur = cur[k]
                else:
                    ok = False
                    break
            if ok:
                _collect_colors(cur, color_options)
        if color_options:
            info["color_options"] = color_options
        return info
    except Exception:
        return {}
def _save_raw_html(page, folder_path: str) -> str:
    try:
        html = page.content()
        raw_path = os.path.join(folder_path, "raw.html")
        with open(raw_path, "w", encoding="utf-8") as f:
            f.write(html)
        return raw_path
    except Exception:
        return ""
def _save_dom_snapshot(page, folder_path: str) -> str:
    try:
        data = page.evaluate(
            """() => {
                const clean = (t) => (t || '').replace(/\\s+/g, ' ').trim();
                function extract_attributes() {
                    const out = [];
                    const blocks = Array.from(document.querySelectorAll('div'));
                    for (const div of blocks) {
                        const i = div.querySelector('i[title]');
                        const span = div.querySelector('span[title]');
                        if (i && span) {
                            const key = clean(i.getAttribute('title') || i.textContent);
                            const val = clean(span.getAttribute('title') || span.textContent);
                        if (key && val) {
                            if (key !== '优选商家') {
                                out.push({ key, value: val });
                            }
                        }
                        }
                    }
                    const uniq = [];
                    const seen = new Set();
                    for (const kv of out) {
                        const k = kv.key + '::' + kv.value;
                        if (!seen.has(k)) {
                            seen.add(k);
                            uniq.push(kv);
                        }
                    }
                    return uniq;
                }
                function extract_attribute_map(attrs) {
                    const map = {};
                    for (const kv of attrs) {
                        if (!map[kv.key]) map[kv.key] = kv.value;
                    }
                    return map;
                }
                function extract_size_price() {
                    const results = [];
                    const seen = new Set();
                    const panel = document.querySelector('.index-itemSizesPanel-sIPsieXnt6a4zDB4Lfdqc');
                    if (panel) {
                        const lines = Array.from(panel.querySelectorAll('.index-detailSizeSelectorLine-2fnqeXlLpRs8wfUW_w1zXr'));
                        for (const line of lines) {
                            const sizeEl = line.querySelector('.index-detailSizeSelectorLabel-3xyoK7RgGy_cCv58mhTp-q');
                            const priceEl = line.querySelector('.index-detailSizeSelectorPrice-2QNG3LYEdamhYdmqerGXVy');
                            const size = sizeEl ? clean(sizeEl.textContent) : '';
                            let price = '';
                            if (priceEl) {
                                const m = clean(priceEl.textContent).match(/([0-9]+(?:\\.[0-9]+)?)/);
                                if (m) price = m[1];
                            }
                            if (size && price) {
                                const key = size + '|' + price;
                                if (!seen.has(key)) {
                                    seen.add(key);
                                    results.push({ size, price });
                                }
                            }
                        }
                        if (results.length) return results;
                    }
                    const nodes = Array.from(document.querySelectorAll('*'))
                        .filter(el => el.children.length === 0);
                    for (const el of nodes) {
                        const txt = clean(el.textContent);
                        if (!txt) continue;
                        if (txt.includes('尺码') || txt.includes('码数')) {
                            const parent = el.parentElement || el;
                            const items = Array.from(parent.querySelectorAll('button, li, span, div'))
                                .map(n => clean(n.textContent))
                                .filter(Boolean);
                            for (const t of items) {
                                const m = t.match(/(\\d{1,2}(?:-\\d{1,2})?)\\s*[¥￥]\\s*([0-9]+(?:\\.[0-9]+)?)/);
                                if (m) {
                                    const key = m[1] + '|' + m[2];
                                    if (!seen.has(key)) {
                                        seen.add(key);
                                        results.push({ size: m[1], price: m[2] });
                                    }
                                }
                            }
                        }
                    }
                    return results;
                }
                function extract_fabric_from_tip() {
                    const candidates = [];
                    const tipNodes = Array.from(document.querySelectorAll('[title],[data-title],[data-tooltip],[data-tip]'));
                    for (const el of tipNodes) {
                        const t = clean(el.getAttribute('title') || el.getAttribute('data-title') || el.getAttribute('data-tooltip') || el.getAttribute('data-tip'));
                        if (t && (t.includes('成分') || t.includes('面料'))) {
                            candidates.push(t);
                        }
                    }
                    return candidates.length ? candidates[0] : '';
                }
                function extract_wholesale_price() {
                    const panel = document.querySelector('.index-pricePanel-2zGij3Mhuflf6tSOwpyKAq');
                    if (panel) {
                        const label = clean(panel.querySelector('i') ? panel.querySelector('i').textContent : '');
                        if (label.includes('批发')) {
                            const b = panel.querySelector('b');
                            if (b && clean(b.textContent)) return clean(b.textContent);
                            const span = panel.querySelector('span');
                            if (span) {
                                const m = clean(span.textContent).match(/([0-9]+(?:\\.[0-9]+)?)/);
                                if (m) return m[1];
                            }
                        }
                    }
                    return '';
                }
                const attributes = extract_attributes();
                const attribute_map = extract_attribute_map(attributes);
                let sku = attribute_map['货号'] || attribute_map['款号'] || '';
                if (!sku) {
                    const meta2 = document.querySelector('meta[name="description"]');
                    if (meta2) {
                        const desc2 = clean(meta2.getAttribute('content') || '');
                        const m2 = desc2.match(/货号[:：]?\\s*([^，,\\s]+)/);
                        if (m2) sku = clean(m2[1]);
                    }
                }
                let shop_name = '';
                const meta = document.querySelector('meta[name="description"]');
                if (meta) {
                    const desc = clean(meta.getAttribute('content') || '');
                    const m = desc.match(/由(.+?)提供货源/);
                    if (m) shop_name = clean(m[1]);
                }
                const fabric_text = attribute_map['材质成分'] || attribute_map['面料成分'] || extract_fabric_from_tip();
                const fabric_parts = [];
                if (fabric_text) {
                    const parts = fabric_text.split(/(?<=\\d(?:\\.\\d+)?)%\\s*/).map(t => t.trim()).filter(Boolean);
                    for (const p0 of parts) {
                        const p = p0.endsWith('%') ? p0 : (p0 + '%');
                        const m = p.match(/(.+?)(\\d+(?:\\.\\d+)?)%$/);
                        if (m) fabric_parts.push({ name: m[1].trim(), percent: m[2] });
                        else fabric_parts.push({ name: p0, percent: '' });
                    }
                }
                function split_colors(text) {
                    if (!text) return [];
                    return text.split(/[\\s/、,，;；|]+/).map(t => t.trim()).filter(Boolean);
                }
                function extract_color_options(attribute_map) {
                    const out = [];
                    const seen = new Set();
                    function push(name, img) {
                        if (!name) return;
                        const key = name + '::' + (img || '');
                        if (seen.has(key)) return;
                        seen.add(key);
                        out.push({ name, image: img || '' });
                    }
                    const attr_color = attribute_map['颜色'] || attribute_map['颜色分类'] || '';
                    if (attr_color) {
                        const parts = split_colors(attr_color);
                        for (const p of parts) push(p, '');
                    }
                    const color_nodes = Array.from(document.querySelectorAll('[class*="color" i], [data-color], [data-colour]'));
                    for (const node of color_nodes) {
                        const text = clean(node.getAttribute('title') || node.textContent || '');
                        if (text && text.length <= 12 && /[一-龥A-Za-z]/.test(text)) {
                            let img = '';
                            const imgEl = node.querySelector('img');
                            if (imgEl) {
                                img = imgEl.getAttribute('data-src') || imgEl.getAttribute('src') || '';
                            }
                            push(text, img);
                        }
                    }
                    return out;
                }
                const color_options = extract_color_options(attribute_map);
                return {
                    title: clean(document.title || ''),
                    url: location.href,
                    attributes,
                    size_options: extract_size_price(),
                    color_options: color_options,
                    fabric_raw_text: fabric_text,
                    fabric: fabric_parts,
                    wholesale_price: extract_wholesale_price(),
                    sku,
                    shop_name: shop_name,
                };
            }"""
        )
        dump_path = os.path.join(folder_path, "dom_dump.json")
        with open(dump_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return dump_path
    except Exception:
        return ""
def download_image(page, img_url: str, save_path: str) -> bool:
    try:
        response = page.request.get(img_url, timeout=10000)
        if response.ok and len(response.body()) > 10 * 1024:
            with open(save_path, "wb") as f:
                f.write(response.body())
            return True
    except Exception:
        pass
    return False
def safe_filename(name: str) -> str:
    name = re.sub(r"[\\/:*?\"<>|]", "_", name)
    name = re.sub(r"\s+", "_", name).strip("_")
    return name[:60] if name else "item"
def extract_name_from_url(url: str) -> str:
    try:
        path = urlparse(url).path.strip("/")
        return path.replace("/", "_") or "item"
    except Exception:
        return "item"
def extract_numeric_item_id_from_url(url: str) -> str:
    try:
        match = re.search(r"/item/(\\d+)", url or "")
        return match.group(1) if match else ""
    except Exception:
        return ""
def _extract_color_options_from_panel(page, folder_path: str, base_url: str, logger=None) -> list:
    try:
        log = logger or print
        def _get_big_image_info() -> dict:
            try:
                return page.evaluate("""() => {
                    const img = document.querySelector('.index-introSwiper-3pFXE3pVo_UWpFFsRVFhjm .index-bigImg-ccsFhyMSBdXKopVAzNhoe img');
                    if (!img) return {src: '', complete: false, naturalWidth: 0};
                    return {
                        src: (img.getAttribute('data-src') || img.getAttribute('src') || '').trim(),
                        complete: !!img.complete,
                        naturalWidth: img.naturalWidth || 0
                    };
                }""")
            except Exception:
                return {"src": "", "complete": False, "naturalWidth": 0}
        def _wait_big_image_ready(prev_url: str) -> str:
            for _ in range(15):
                time.sleep(0.2)
                info = _get_big_image_info()
                src = (info.get("src") or "").strip()
                if (
                    src
                    and not _is_bad_image_url(src)
                    and info.get("naturalWidth", 0) >= 400
                    and info.get("complete")
                ):
                    if not prev_url or src != prev_url or info.get("complete"):
                        return src
            info = _get_big_image_info()
            src = (info.get("src") or "").strip()
            if src and not _is_bad_image_url(src):
                return src
            return ""
        panel = page.locator(".index-itemColorsPanel-3YF2r2mPFNpNH7F-DzqOtV")
        if panel.count() == 0:
            return []
        covers = panel.locator(".index-itemSkuCover-3_dtZQeb8_TY8EJ9g3CVWv")
        count = covers.count()
        if count == 0:
            return []
        out = []
        for i in range(count):
            cover = covers.nth(i)
            img = cover.locator("img").first
            src = img.get_attribute("data-src") or img.get_attribute("src") or ""
            prev_big = _get_big_image_info().get("src", "")
            try:
                cover.click()
                time.sleep(0.2)
                cover.hover()
                time.sleep(0.2)
            except Exception:
                pass
            name = ""
            try:
                tips = page.locator(".ant-tooltip-inner")
                texts = tips.all_text_contents()
                for t in [x for x in texts][::-1]:
                    t = (t or "").strip()
                    if t:
                        name = t
                        break
            except Exception:
                pass
            if not name:
                name = (img.get_attribute("alt") or img.get_attribute("title") or "").strip()
            if name:
                img_url = _wait_big_image_ready(prev_big) or src
                if not img_url:
                    # 如果第一次没等到大图，就再点击一次当前颜色并重新等待
                    try:
                        cover.click()
                        time.sleep(0.2)
                        cover.hover()
                        time.sleep(0.3)
                    except Exception:
                        pass
                    img_url = _wait_big_image_ready(prev_big) or src
                img_path = ""
                stored_image_url = src
                if img_url:
                    norm = _normalize_url(img_url, base_url)
                    if norm and not _is_bad_image_url(norm):
                        stored_image_url = norm
                        ext = _guess_image_ext(norm)
                        filename = f"color_{len(out) + 1}{ext}"
                        save_path = os.path.join(folder_path, filename)
                        try:
                            response = page.request.get(norm, timeout=20000, headers={"referer": base_url})
                            ct = (response.headers or {}).get("content-type", "")
                            body = response.body()
                            size = len(body) if body else 0
                            if response.ok and ("text/html" not in ct) and size > 5 * 1024:
                                with open(save_path, "wb") as f:
                                    f.write(body)
                                img_path = os.path.abspath(save_path)
                                log(f"颜色图已下载: name={name}, url={norm}, path={img_path}, size={size}")
                            else:
                                log(f"颜色图下载响应异常: name={name}, url={norm}, status={response.status}, content_type={ct}, size={size}")
                        except Exception as e:
                            log(f"颜色图下载失败: name={name}, url={norm}, error={e}")
                    else:
                        log(f"跳过疑似缩略图颜色图: name={name}, url={norm or img_url}")
                out.append({"name": name, "image": stored_image_url, "path": img_path})
        seen = set()
        uniq = []
        for it in out:
            n = it.get("name")
            if n and n not in seen:
                seen.add(n)
                uniq.append(it)
        return uniq
    except Exception:
        return []
class Scraper17zwd:
    def __init__(self, output_folder: str = DEFAULT_OUTPUT_FOLDER, headless: bool = DEFAULT_HEADLESS,
                 logger: Optional[Callable] = None, should_stop: Optional[Callable[[], bool]] = None,
                 warning_logger: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.output_folder = output_folder
        self.headless = headless
        self.logger = logger or print
        self.should_stop = should_stop
        self.warning_logger = warning_logger
        self.shop_profile_id = ""
    def _emit_warning(self, code: str, message: str, detail: Optional[Dict[str, Any]] = None) -> None:
        payload = {
            "code": code,
            "message": message,
            "detail": detail or {},
        }
        if self.warning_logger:
            try:
                self.warning_logger(payload)
            except Exception:
                pass
        self.logger(f"[告警] {message}")
    def scrape_color_options_only(self, page, url: str, folder_path: str) -> list:
        """Only scrape color options and color images without touching other logic."""
        log = self.logger or print
        try:
            log(f"开始采集颜色图: {url}")
            page.goto(url, timeout=60000, wait_until="domcontentloaded")
            try:
                page.wait_for_load_state("networkidle", timeout=30000)
            except Exception as e:
                log(f"等待页面网络空闲超时，继续采集: {e}")
            color_options = _extract_color_options_from_panel(page, folder_path, page.url, log)
            if color_options:
                color_options = _download_color_option_images(page, folder_path, color_options, page.url)
            return color_options or []
        except Exception as e:
            log(f"采集颜色图失败: {e}")
            return []
    def _add_target_audience(self, attributes: List[Dict]) -> List[Dict]:
        """Insert target audience attribute after brand attribute."""
        # find brand attribute position
        brand_index = -1
        for i, attr in enumerate(attributes):
            if attr.get("key") == "品牌":
                brand_index = i
                break
        
        # insert target audience after brand, default to 通用
        target_audience = {"key": "适用人群", "value": "通用"}
        if brand_index >= 0:
            # insert right after brand field
            attributes.insert(brand_index + 1, target_audience)
        else:
            # 如果页面里没有品牌属性，就把适用人群插到最前面
            attributes.insert(0, target_audience)
        
        return attributes
    def _normalize_attr_key(self, key: str) -> str:
        return str(key or "").strip()
    def _merge_profile_attributes(self, scraped_attrs: List[Dict], extra_attrs: List[Dict], remove_keys: List[str], key_mappings: List[Dict]) -> List[Dict]:
        remove_key_set = {
            self._normalize_attr_key(key)
            for key in (remove_keys or [])
            if self._normalize_attr_key(key)
        }
        mapping_dict = self._build_attr_key_mapping_dict(key_mappings)
        merged = []
        existing_keys = set()
        renamed_keys = set()
        mapped_target_keys_present = set()
        for attr in scraped_attrs or []:
            key = self._normalize_attr_key(attr.get("key"))
            if not key or key in remove_key_set:
                continue
            merged.append(attr)
            existing_keys.add(key)
            mapped_key = mapping_dict.get(key)
            if mapped_key:
                mapped_target_keys_present.add(mapped_key)
        for attr in extra_attrs or []:
            key = self._normalize_attr_key(attr.get("key"))
            value = str(attr.get("value", "")).strip()
            if not key or not value:
                continue
            if key in remove_key_set:
                continue
            if key in mapped_target_keys_present:
                continue
            if key in existing_keys:
                prefixed_key = f"17网{key}"
                if prefixed_key not in renamed_keys:
                    for item in merged:
                        item_key = self._normalize_attr_key(item.get("key"))
                        if item_key == key:
                            item["key"] = prefixed_key
                    renamed_keys.add(prefixed_key)
                    existing_keys.discard(key)
                    existing_keys.add(prefixed_key)
            merged.append({"key": key, "value": value})
            existing_keys.add(key)
        return merged
    def _build_attr_key_mapping_dict(self, mappings: List[Dict]) -> Dict[str, str]:
        mapping_dict = {}
        for item in mappings or []:
            source_key = self._normalize_attr_key(item.get("source_key"))
            target_key = self._normalize_attr_key(item.get("target_key"))
            if source_key and target_key:
                mapping_dict[source_key] = target_key
        return mapping_dict
    def _apply_attr_key_mappings(self, attributes: List[Dict], mappings: List[Dict]) -> List[Dict]:
        mapping_dict = self._build_attr_key_mapping_dict(mappings)
        if not mapping_dict:
            return attributes or []
        mapped = []
        for attr in attributes or []:
            key = self._normalize_attr_key(attr.get("key"))
            if not key:
                continue
            new_key = mapping_dict.get(key, key)
            mapped.append({
                "key": new_key,
                "value": attr.get("value", "")
            })
        return mapped
    def scrape_product(self, page, url: str, index: int) -> dict:
        self.logger(f"\n[{index + 1}] 正在处理: {url}")
        folder_name = f"{index + 1}_{safe_filename(extract_name_from_url(url))}"
        folder_path = os.path.join(self.output_folder, folder_name)
        os.makedirs(folder_path, exist_ok=True)
        result = {
            "success": False,
            "url": url,
            "folder": folder_path,
            "error": None
        }
        def _check_stop():
            if self.should_stop and self.should_stop():
                raise RuntimeError("stopped")
        try:
            self.logger(f"正在打开页面: {url}")
            _check_stop()
            page.goto(url, timeout=60000, wait_until="domcontentloaded")
            self.logger("页面已加载，等待网络空闲...")
            try:
                page.wait_for_load_state("networkidle", timeout=30000)
            except Exception as e:
                self.logger(f"等待网络空闲超时，继续: {e}")
            self.logger("开始提取图片...")
            _check_stop()
            all_images = set()
            raw_html_path = _save_raw_html(page, folder_path)
            dom_dump_path = _save_dom_snapshot(page, folder_path)
            dom_data = {}
            if dom_dump_path and os.path.exists(dom_dump_path):
                try:
                    with open(dom_dump_path, "r", encoding="utf-8") as f:
                        dom_data = json.load(f)
                    os.remove(dom_dump_path)
                except Exception:
                    dom_data = {}
            try:
                panel_colors = _extract_color_options_from_panel(page, folder_path, page.url, self.logger)
                if panel_colors:
                    dom_data["color_options"] = panel_colors
            except Exception:
                pass
            color_image_urls = set()
            for item in dom_data.get("color_options", []) or []:
                raw_color_url = item.get("image") or ""
                normalized_color_url = _normalize_image_url(raw_color_url, page.url)
                if normalized_color_url:
                    color_image_urls.add(normalized_color_url)
            main_container = ".index-introSwiper-3pFXE3pVo_UWpFFsRVFhjm"
            main_imgs = page.query_selector_all(f"{main_container} img")
            main_images = []
            main_images_set = set()
            def add_main(url: str, w: int = 0, h: int = 0) -> None:
                if not url:
                    return
                normalized_url = _normalize_image_url(url, page.url)
                if not normalized_url:
                    return
                if w and h and (w < 400 or h < 400):
                    return
                if normalized_url in color_image_urls:
                    return
                if normalized_url not in main_images_set:
                    main_images_set.add(normalized_url)
                    main_images.append(normalized_url)
            def get_main_container_snapshot() -> list:
                try:
                    data = page.evaluate(
                        """(sel) => {
                            const c = document.querySelector(sel);
                            if (!c) return [];
                            const imgs = Array.from(c.querySelectorAll('img'));
                            const items = [];
                            for (const i of imgs) {
                                const r = i.getBoundingClientRect();
                                const w = Math.round(r.width || i.naturalWidth || 0);
                                const h = Math.round(r.height || i.naturalHeight || 0);
                                const src = i.getAttribute('data-src') || i.getAttribute('data-original') || i.getAttribute('src');
                                if (!src) continue;
                                items.push({ src, w, h, area: w * h });
                            }
                            items.sort((a, b) => b.area - a.area);
                            return items;
                        }""",
                        main_container,
                    )
                    return data or []
                except Exception:
                    return []
            def snapshot_signature(items: list) -> tuple:
                signature = []
                for it in items:
                    src = get_high_res_url(it.get("src"))
                    if not src or _is_bad_image_url(src):
                        continue
                    signature.append((src, int(it.get("w", 0) or 0), int(it.get("h", 0) or 0)))
                return tuple(signature)
            def collect_main_from_snapshot(items: list) -> None:
                for it in items:
                    high_res_url = get_high_res_url(it.get("src"))
                    if high_res_url and not _is_bad_image_url(high_res_url):
                        add_main(high_res_url, int(it.get("w", 0) or 0), int(it.get("h", 0) or 0))
            def trigger_main_thumb(img) -> None:
                try:
                    img.scroll_into_view_if_needed()
                except Exception:
                    pass
                try:
                    img.hover()
                except Exception:
                    pass
                try:
                    time.sleep(0.15)
                    img.click(force=True)
                except Exception:
                    pass
                try:
                    handle = img.element_handle()
                    if handle:
                        page.evaluate(
                            """(el) => {
                                if (!el) return;
                                for (const type of ['mouseenter', 'mouseover', 'mousemove', 'click']) {
                                    el.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, view: window }));
                                }
                            }""",
                            handle,
                        )
                except Exception:
                    pass
            def wait_for_main_snapshot_change(before_signature: tuple, timeout_ms: int = 1800) -> list:
                deadline = time.time() + (timeout_ms / 1000)
                latest = []
                while time.time() < deadline:
                    time.sleep(0.2)
                    latest = get_main_container_snapshot()
                    if snapshot_signature(latest) != before_signature:
                        return latest
                return latest
            _check_stop()
            for img in main_imgs:
                if _is_video_thumb(img):
                    continue
                src = img.get_attribute("data-src") or img.get_attribute("data-original") or img.get_attribute("src")
                high_res_url = get_high_res_url(src)
                if high_res_url:
                    if _is_bad_image_url(high_res_url):
                        continue
                    if _is_in_excluded_module(img):
                        continue
                    try:
                        width = img.get_attribute("width")
                        height = img.get_attribute("height")
                        w = int(width) if width else 0
                        h = int(height) if height else 0
                    except Exception:
                        w, h = 0, 0
                    add_main(high_res_url, w, h)
            _check_stop()
            for img in main_imgs:
                try:
                    if _is_video_thumb(img):
                        continue
                    before_snapshot = get_main_container_snapshot()
                    before_signature = snapshot_signature(before_snapshot)
                    trigger_main_thumb(img)
                    data = wait_for_main_snapshot_change(before_signature)
                    if snapshot_signature(data) == before_signature:
                        trigger_main_thumb(img)
                        data = wait_for_main_snapshot_change(before_signature)
                    if data:
                        collect_main_from_snapshot(data)
                except Exception:
                    continue
            for url_ in main_images:
                all_images.add(("main", url_))
            video_urls = []
            try:
                video_urls = page.evaluate(
                    """(sel) => {
                        const c = document.querySelector(sel);
                        if (!c) return [];
                        const out = [];
                        const sources = Array.from(c.querySelectorAll('video source'));
                        for (const s of sources) {
                            const src = s.getAttribute('src');
                            if (src) out.push(src);
                        }
                        const vids = Array.from(c.querySelectorAll('video'));
                        for (const v of vids) {
                            const src = v.getAttribute('src');
                            if (src) out.push(src);
                        }
                        return Array.from(new Set(out));
                    }""",
                    main_container,
                )
            except Exception:
                video_urls = []
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(2)
            _check_stop()
            detail_imgs = page.query_selector_all(".index-goodsDetailInfoWrapper-2hY1TkV6GOZudNtGJ7lnaJ .index-root-G550RvMLYtbUYLzUbpKE5 img")
            _check_stop()
            for img in detail_imgs:
                src = img.get_attribute("data-src") or img.get_attribute("data-original") or img.get_attribute("src")
                high_res_url = get_high_res_url(src)
                if high_res_url and high_res_url not in [url for _, url in all_images]:
                    if _is_bad_image_url(high_res_url):
                        continue
                    if _is_in_excluded_module(img):
                        continue
                    try:
                        width = img.get_attribute("width")
                        height = img.get_attribute("height")
                        if (width and int(width) < 400) or (height and int(height) < 400):
                            continue
                    except Exception:
                        pass
                    all_images.add(("detail", high_res_url))
            try:
                page.evaluate(
                    """() => {
                        const el = document.querySelector('.index-goodsDetailInfoWrapper-2hY1TkV6GOZudNtGJ7lnaJ');
                        if (el) el.scrollIntoView({behavior: 'instant', block: 'start'});
                    }"""
                )
                time.sleep(2)
                page.wait_for_load_state("networkidle", timeout=10000)
                time.sleep(1)
            except Exception:
                pass
            detail_imgs = page.query_selector_all(".index-goodsDetailInfoWrapper-2hY1TkV6GOZudNtGJ7lnaJ .index-root-G550RvMLYtbUYLzUbpKE5 img")
            for img in detail_imgs:
                src = img.get_attribute("data-src") or img.get_attribute("data-original") or img.get_attribute("src")
                high_res_url = get_high_res_url(src)
                if not high_res_url:
                    continue
                if _is_bad_image_url(high_res_url):
                    continue
                if high_res_url in [u for _, u in all_images]:
                    continue
                try:
                    width = img.get_attribute("width")
                    height = img.get_attribute("height")
                    if (width and int(width) < 400) or (height and int(height) < 400):
                        continue
                except Exception:
                    pass
                all_images.add(("detail", high_res_url))
            if not all_images:
                self.logger("no images found in target area, fallback to full-page scan")
                all_imgs = page.query_selector_all("img")
                for img in all_imgs:
                    src = img.get_attribute("data-src") or img.get_attribute("data-original") or img.get_attribute("src")
                    high_res_url = get_high_res_url(src)
                    if high_res_url:
                        if _is_in_excluded_module(img):
                            continue
                        try:
                            width = img.get_attribute("width")
                            height = img.get_attribute("height")
                            if (width and int(width) < 400) or (height and int(height) < 400):
                                continue
                        except Exception:
                            pass
                        if "logo" not in high_res_url.lower() and "icon" not in high_res_url.lower():
                            all_images.add(("unknown", high_res_url))
            if not all_images:
                self.logger("no downloadable images after filtering")
            self.logger(f"candidate images found: {len(all_images)}")
            main_count = 0
            detail_count = 0
            video_count = 0
            saved_map = []
            video_files = []
            ordered_images = []
            seen_urls = set()
            for url_ in main_images:
                if _is_bad_image_url(url_):
                    continue
                if url_ in seen_urls:
                    continue
                seen_urls.add(url_)
                ordered_images.append(("main", url_))
            detail_ordered_urls = []
            for img in detail_imgs:
                src = img.get_attribute("data-src") or img.get_attribute("data-original") or img.get_attribute("src")
                high_res_url = get_high_res_url(src)
                if not high_res_url or _is_bad_image_url(high_res_url):
                    continue
                if high_res_url in seen_urls:
                    continue
                seen_urls.add(high_res_url)
                detail_ordered_urls.append(high_res_url)
                ordered_images.append(("detail", high_res_url))
            if not ordered_images:
                ordered_images = list(all_images)
            _check_stop()
            for img_type, img_url in ordered_images:
                ext = img_url.split(".")[-1].lower()
                if ext not in ["jpg", "jpeg", "png", "webp"]:
                    ext = "jpg"
                if ext == "webp":
                    continue
                if img_type == "main":
                    main_count += 1
                    save_path = os.path.join(folder_path, f"main_{main_count}.{ext}")
                    if download_image(page, img_url, save_path):
                        saved_map.append({"file": os.path.basename(save_path), "url": img_url})
                        self.logger(f"已下载主图: {os.path.basename(save_path)}")
                else:
                    detail_count += 1
                    save_path = os.path.join(folder_path, f"detail_{detail_count}.{ext}")
                    if download_image(page, img_url, save_path):
                        saved_map.append({"file": os.path.basename(save_path), "url": img_url})
                        self.logger(f"已下载详情图: {os.path.basename(save_path)}")
                time.sleep(0.5)
            _check_stop()
            for vurl in video_urls:
                norm = _normalize_url(vurl, url)
                if not norm:
                    continue
                video_count += 1
                save_path = os.path.join(folder_path, f"video_{video_count}.mp4")
                if download_file(page, norm, save_path, min_size=1024):
                    video_files.append({"file": os.path.basename(save_path), "url": norm})
                    self.logger(f"已下载视频: {os.path.basename(save_path)}")
            product_info = _extract_product_info_via_api(page, url)
            sizes_from_dom = []
            try:
                for opt in dom_data.get("size_options", []):
                    if isinstance(opt, dict) and opt.get("size"):
                        sizes_from_dom.append(str(opt.get("size")))
            except Exception:
                sizes_from_dom = []
            color_options = dom_data.get("color_options", []) or product_info.get("color_options", [])
            if color_options:
                color_options = _download_color_option_images(page, folder_path, color_options, page.url)
            try:
                from shop_manager import shop_manager
                shop_name = product_info.get("shop_name", "") or dom_data.get("shop_name", "")
                profile = shop_manager.match_profile_by_id(self.shop_profile_id) or shop_manager.match_profile(shop_name)
                extra_attrs = profile.get("attributes", []) if isinstance(profile, dict) else []
                remove_attr_keys = profile.get("remove_attribute_keys", []) if isinstance(profile, dict) else []
                attr_key_mappings = profile.get("attribute_key_mappings", []) if isinstance(profile, dict) else []
            except Exception:
                extra_attrs = []
                remove_attr_keys = []
                attr_key_mappings = []
            fabric_raw_text = dom_data.get("fabric_raw_text", "") or ""
            fabric_parts, fabric_warning = parse_fabric_components(fabric_raw_text)
            if not fabric_parts:
                fabric_parts = dom_data.get("fabric", []) or []
            if fabric_warning:
                current_sku = product_info.get("sku", "") or dom_data.get("sku", "")
                current_title = product_info.get("title", "") or dom_data.get("title", "")
                self._emit_warning(
                    fabric_warning.get("code", "fabric_parse_warning"),
                    fabric_warning.get("message", "材质成分解析告警"),
                    {
                        "item_id": extract_numeric_item_id_from_url(url),
                        "sku": current_sku,
                        "url": url,
                        "title": current_title,
                        "folder_path": folder_path,
                        "raw_text": fabric_warning.get("raw_text", fabric_raw_text),
                        "parsed": fabric_warning.get("parsed", fabric_parts),
                    },
                )
            if not has_valid_fabric_entries(fabric_parts):
                current_item_id = extract_numeric_item_id_from_url(url)
                current_sku = product_info.get("sku", "") or dom_data.get("sku", "")
                current_title = product_info.get("title", "") or dom_data.get("title", "")

                other_fabric_percent = 0.0
                for fp in fabric_parts:
                    name = str(fp.get("name", "")).strip()
                    if name in ("其他材质", "其他", "other"):
                        try:
                            other_fabric_percent = float(fp.get("percent", "0").replace("%", ""))
                        except Exception:
                            other_fabric_percent = 0.0
                        break

                if other_fabric_percent > 15.0:
                    warning_message = f"其他材质占比 {other_fabric_percent}% 超过 15%，已跳过当前商品"
                    self._emit_warning(
                        "fabric_other_over_15",
                        warning_message,
                        {
                            "item_id": current_item_id,
                            "sku": current_sku,
                            "url": url,
                            "title": current_title,
                            "folder_path": folder_path,
                            "raw_text": fabric_raw_text,
                            "parsed": fabric_parts,
                            "other_percent": other_fabric_percent,
                        },
                    )
                    try:
                        ScrapeLogDAO.log(
                            item_id=current_item_id or extract_name_from_url(url),
                            url=url,
                            status='failed',
                            folder_path=folder_path,
                            error=warning_message
                        )
                    except Exception as log_error:
                        self.logger(f"保存采集失败日志失败: {log_error}")
                    result["error"] = warning_message
                    return result

                warning_message = "面料信息缺失，已跳过当前商品"
                self._emit_warning(
                    "fabric_missing",
                    warning_message,
                    {
                        "item_id": current_item_id,
                        "sku": current_sku,
                        "url": url,
                        "title": current_title,
                        "folder_path": folder_path,
                        "raw_text": fabric_raw_text,
                        "parsed": fabric_parts,
                    },
                )
                try:
                    ScrapeLogDAO.log(
                        item_id=current_item_id or extract_name_from_url(url),
                        url=url,
                        status='failed',
                        folder_path=folder_path,
                        error=warning_message
                    )
                except Exception as log_error:
                    self.logger(f"保存采集失败日志失败: {log_error}")
                result["error"] = warning_message
                return result
            self.logger("start OCR extraction for main images")
            ocr_text_map = {}
            if not pytesseract or not Image:
                self.logger("OCR dependencies unavailable, skip OCR extraction")
            else:
                for f in saved_map:
                    abs_path = os.path.abspath(os.path.join(folder_path, f["file"]))
                    plain_text = _ocr_extract_plain(abs_path)
                    self.logger(f"OCR result: {f['file']} -> {plain_text[:30]}")
                    if plain_text:
                        ocr_text_map[f["file"]] = plain_text
                self.logger(f"OCR recognized text from {len(ocr_text_map)} images")
            info = {
                "title": product_info.get("title", "") or dom_data.get("title", ""),
                "shop_name": product_info.get("shop_name", "") or dom_data.get("shop_name", ""),
                "shop_profile_id": self.shop_profile_id or "",
                "sku": product_info.get("sku", "") or dom_data.get("sku", ""),
                "sizes": product_info.get("sizes", []) or sizes_from_dom,
                "price": product_info.get("price", "") or dom_data.get("wholesale_price", ""),
                "url": url,
                "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "main_count": main_count,
                "detail_count": detail_count,
                "video_count": video_count,
                "images": {
                    "main": [
                        {
                            "url": f["url"],
                            "path": os.path.abspath(os.path.join(folder_path, f["file"])),
                            "text_cn": ocr_text_map.get(f["file"], ""),
                        }
                        for f in saved_map
                        if f["file"].startswith("main_")
                    ],
                    "detail": [
                        {
                            "url": f["url"],
                            "path": os.path.abspath(os.path.join(folder_path, f["file"])),
                            "text_cn": ocr_text_map.get(f["file"], ""),
                        }
                        for f in saved_map
                        if f["file"].startswith("detail_")
                    ],
                },
                "videos": [
                    {"url": vf["url"], "path": os.path.abspath(os.path.join(folder_path, vf["file"]))}
                    for vf in video_files
                ],
                "dom": {
                    "attributes": self._add_target_audience(
                        self._apply_attr_key_mappings(
                            self._merge_profile_attributes(
                                dom_data.get("attributes", []) or [],
                                extra_attrs or [],
                                remove_attr_keys or [],
                                attr_key_mappings or [],
                            ),
                            attr_key_mappings or [],
                        )
                    ),
                    "size_options": dom_data.get("size_options", []),
                    "color_options": color_options,
                    "fabric_raw_text": fabric_raw_text,
                    "fabric": fabric_parts,
                    "wholesale_price": dom_data.get("wholesale_price", ""),
                    "sku": dom_data.get("sku", ""),
                    "shop_name": dom_data.get("shop_name", ""),
                    "shop_profile_id": self.shop_profile_id or "",
                },
                "raw_html": raw_html_path,
            }
            with open(os.path.join(folder_path, "info.json"), "w", encoding="utf-8") as f:
                json.dump(info, f, ensure_ascii=False, indent=2)
            self.logger(f"completed: main={main_count}, detail={detail_count}")
            self.logger(f"saved product data to: {folder_path}")
            result["success"] = True
            result["info"] = info
            
            # 记录采集成功日志，避免影响主流程
            try:
                item_id = extract_name_from_url(url)
                ScrapeLogDAO.log(
                    item_id=item_id,
                    url=url,
                    status='success',
                    folder_path=folder_path
                )
            except Exception as e:
                self.logger(f"保存采集成功日志失败: {e}")
        except Exception as e:
            self.logger(f"采集失败: {str(e)}")
            result["error"] = str(e)
            
            # 记录采集失败日志，避免影响主流程
            try:
                item_id = extract_name_from_url(url) if 'url' in dir() else 'unknown'
                ScrapeLogDAO.log(
                    item_id=item_id,
                    url=url if 'url' in dir() else '',
                    status='failed',
                    folder_path=folder_path if 'folder_path' in dir() else '',
                    error=str(e)
                )
            except Exception as log_err:
                self.logger(f"保存采集失败日志失败: {log_err}")
        return result
def run_scraper(links: List[str], cookie: str = "", output_folder: str = DEFAULT_OUTPUT_FOLDER,
                headless: bool = DEFAULT_HEADLESS, logger: Optional[Callable] = None) -> list:
    _set_playwright_browsers_path()
    os.makedirs(output_folder, exist_ok=True)
    cookies = parse_cookies(cookie) if cookie else []
    results = []
    scraper = Scraper17zwd(output_folder=output_folder, headless=headless, logger=logger)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
        )
        if cookies:
            context.add_cookies(cookies)
        page = context.new_page()
        for i, url in enumerate(links):
            result = scraper.scrape_product(page, url, i)
            results.append(result)
            time.sleep(2)
        browser.close()
    return results


async def run_scraper_async(links: List[str], cookie: str = "", output_folder: str = DEFAULT_OUTPUT_FOLDER,
                headless: bool = DEFAULT_HEADLESS, logger: Optional[Callable] = None) -> list:
    _set_playwright_browsers_path()
    os.makedirs(output_folder, exist_ok=True)
    cookies = parse_cookies(cookie) if cookie else []
    results = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
        )
        if cookies:
            await context.add_cookies(cookies)
        page = await context.new_page()
        scraper = Scraper17zwd(output_folder=output_folder, headless=headless, logger=logger)
        for i, url in enumerate(links):
            result = scraper.scrape_product(page, url, i)
            results.append(result)
            await asyncio.sleep(2)
        await browser.close()
    return results
