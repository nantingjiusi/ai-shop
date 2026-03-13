# -*- coding: utf-8 -*-
#!/usr/bin/env python3
"""
17zwd 商品图片爬取工具 (带Windows友好UI界面)
"""
import json
import os
import queue
import re
import threading
import time
import sys
from dataclasses import dataclass
from typing import List
from urllib.parse import urljoin, urlparse

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

from playwright.sync_api import sync_playwright

try:
    import pytesseract
    from PIL import Image
except Exception:
    pytesseract = None
    Image = None

CONFIG_FILE = "config.json"
DEFAULT_OUTPUT_FOLDER = "17zwd_output"
DEFAULT_HEADLESS = True

LOG = print


def set_logger(fn):
    global LOG
    LOG = fn


IMAGE_EXTS = (".jpg", ".jpeg", ".png")


def _set_playwright_browsers_path():
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        return

    local_appdata = os.environ.get("LOCALAPPDATA", "")
    default_path = os.path.join(local_appdata, "ms-playwright")
    if default_path and os.path.isdir(default_path):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = default_path
        return

    # If packaged, look for a sibling folder "playwright-browsers"
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    sibling_path = os.path.join(exe_dir, "playwright-browsers")
    if os.path.isdir(sibling_path):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = sibling_path


@dataclass
class Config:
    cookie: str
    output_folder: str
    headless: bool
    links: List[str]
    input_file: str
    file_state: dict
    ocr_size_chart: bool


def load_config() -> Config:
    if not os.path.exists(CONFIG_FILE):
        return Config(
            cookie="",
            output_folder=DEFAULT_OUTPUT_FOLDER,
            headless=DEFAULT_HEADLESS,
            links=[],
            input_file="",
            file_state={},
            ocr_size_chart=False,
        )
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return Config(
            cookie=data.get("cookie", ""),
            output_folder=data.get("output_folder", DEFAULT_OUTPUT_FOLDER),
            headless=bool(data.get("headless", DEFAULT_HEADLESS)),
            links=data.get("links", []),
            input_file=data.get("input_file", ""),
            file_state=data.get("file_state", {}),
            ocr_size_chart=bool(data.get("ocr_size_chart", False)),
        )
    except Exception:
        return Config(
            cookie="",
            output_folder=DEFAULT_OUTPUT_FOLDER,
            headless=DEFAULT_HEADLESS,
            links=[],
            input_file="",
            file_state={},
            ocr_size_chart=False,
        )


def save_config(config: Config) -> None:
    data = {
        "cookie": config.cookie,
        "output_folder": config.output_folder,
        "headless": config.headless,
        "links": config.links,
        "input_file": config.input_file,
        "file_state": config.file_state,
        "ocr_size_chart": config.ocr_size_chart,
    }
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def create_folder(path: str) -> None:
    os.makedirs(path, exist_ok=True)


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


def load_tasks_from_file(file_path: str, last_offset: int):
    tasks = []
    if not file_path or not os.path.exists(file_path):
        return tasks
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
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
                if offset is None:
                    offset = len(tasks)
                if offset <= last_offset:
                    continue
                tasks.append({"link": link, "offset": offset})
    except Exception:
        return []
    return tasks


def get_high_res_url(img_url: str):
    if not img_url:
        return None
    img_url = img_url.split("?")[0]
    # If url is a webp thumbnail like "...jpeg_480x480.webp", convert to original jpeg/png.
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
        LOG(f"下载失败: {str(e)[:80]}")
    return False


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
            ok = download_file(page, norm, save_path, min_size=1024)
            if ok:
                path = os.path.abspath(save_path)
        out.append({"name": name, "image": img or "", "path": path})
        idx += 1
    return out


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
        # Try multiple configs to improve recall
        candidates.append(pytesseract.image_to_string(img2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(gray2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(bin2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(bin2x, lang="chi_sim+eng", config="--psm 11"))

        best = ""
        best_score = 0
        for t in candidates:
            if not t:
                continue
            cn = re.findall(r"[\u4e00-\u9fff]+", t)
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
    # Keep Chinese, English letters, digits and % / . characters
    cleaned = re.findall(r"[\u4e00-\u9fffA-Za-z0-9.%]+", text)
    return " ".join(cleaned)


def _collect_image_urls_from_json(data, out_set: set, base_url: str, log_prefix: str = "") -> None:
    if data is None:
        return
    if isinstance(data, dict):
        for v in data.values():
            _collect_image_urls_from_json(v, out_set, base_url, log_prefix=log_prefix)
        return
    if isinstance(data, list):
        for v in data:
            _collect_image_urls_from_json(v, out_set, base_url, log_prefix=log_prefix)
        return
    if isinstance(data, str):
        if _looks_like_image_url(data):
            norm = _normalize_image_url(data, base_url)
            if norm:
                out_set.add(norm)


def download_image(page, img_url: str, save_path: str) -> bool:
    try:
        response = page.request.get(img_url, timeout=10000)
        if response.ok and len(response.body()) > 10 * 1024:
            with open(save_path, "wb") as f:
                f.write(response.body())
            return True
    except Exception as e:
        LOG(f"图片下载失败: {str(e)[:80]}")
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


def _contains_keywords(text: str, keywords: List[str]) -> bool:
    if not text:
        return False
    text = text.lower()
    return any(k in text for k in keywords)


def _image_is_promo_or_other(img, img_url: str) -> bool:
    bad_keywords = ["logo", "icon", "banner", "ad", "ads", "promo", "promotion", "activity", "recommend", "related", "guess", "like", "hot", "other", "store", "kefu", "kf", "service", "qrcode", "qr", "footer", "header", "nav", "promo_cn", "ad_cn", "recommend_cn", "related_cn", "hot_cn", "store_cn", "service_cn", "qrcode_cn", "public_cn"]

    try:
        host = urlparse(img_url).netloc.lower()
    except Exception:
        host = ""

    # Obvious non-product domains
    bad_hosts = [
        "aims.17zwd.com",
        "resource.17.shop",
        "v.trustutn.org",
        "xinyong.yunaq.com",
        "ss.knet.cn",
    ]
    if host in bad_hosts:
        return True

    # Obvious non-product paths or thumbnails
    if "_88-88" in (img_url or "").lower():
        return True
    if "/public/img/" in (img_url or "").lower():
        return True

    if _contains_keywords(img_url or "", bad_keywords):
        return True

    try:
        meta = img.evaluate(
            """el => {
                const out = [];
                let cur = el;
                for (let i = 0; i < 4 && cur; i++) {
                    out.push({
                        id: cur.id || "",
                        cls: cur.className || "",
                        role: cur.getAttribute ? (cur.getAttribute("data-role") || "") : "",
                        alt: cur.getAttribute ? (cur.getAttribute("alt") || "") : "",
                        title: cur.getAttribute ? (cur.getAttribute("title") || "") : ""
                    });
                    cur = cur.parentElement;
                }
                return out;
            }"""
        )
        for item in meta:
            if _contains_keywords(item.get("id", ""), bad_keywords):
                return True
            if _contains_keywords(item.get("cls", ""), bad_keywords):
                return True
            if _contains_keywords(item.get("role", ""), bad_keywords):
                return True
            if _contains_keywords(item.get("alt", ""), bad_keywords):
                return True
            if _contains_keywords(item.get("title", ""), bad_keywords):
                return True
    except Exception:
        pass

    return False


def _is_likely_product_image_url(img_url: str) -> bool:
    if not img_url:
        return False
    try:
        host = urlparse(img_url).netloc.lower()
    except Exception:
        host = ""
    if host in ["img01-gms.17zwd.com", "img02-gms.17zwd.com", "img03-gms.17zwd.com"]:
        if "/imgextra/" in img_url:
            return True
    return False


def _is_in_recommend_module(img) -> bool:
    try:
        return bool(
            img.evaluate(
                """el => {
                    const selector = '.index-showcaseGoodsWrapper-3q5H0f-TZaLggc2zV7bevk';
                    const inClassBlock = !!el.closest(selector);
                    if (inClassBlock) return true;
                    // fallback: find a nearby header/title containing ""
                    let cur = el;
                    for (let i = 0; i < 6 && cur; i++) {
                        if (cur.textContent && cur.textContent.includes('')) {
                            return true;
                        }
                        cur = cur.parentElement;
                    }
                    return false;
                }"""
            )
        )
    except Exception:
        return False


def _is_in_recommend_container(img) -> bool:
    try:
        return bool(
            img.evaluate(
                """el => {
                    return !!el.closest('.goods-recommend, .related-goods');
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


# Legacy filters are disabled to match the strict module-based logic.
def _image_is_promo_or_other(img, img_url: str) -> bool:
    return False


def _is_in_recommend_module(img) -> bool:
    return False


def _is_in_recommend_container(img) -> bool:
    return False


def _is_bad_image_url(img_url: str) -> bool:
    if not img_url:
        return True
    u = img_url.lower()
    # allow .webp in URL (we'll skip it at download time)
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


def _extract_product_info_via_api(page, url: str) -> dict:
    try:
        m = re.search(r"/item/(\\d+)", url)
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


def _save_dom_snapshot_legacy(page, folder_path: str) -> str:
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
                            if (key && val) out.push({ key, value: val });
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
                        if (txt.includes('\\u5c3a\\u7801') || txt.includes('\\u7801\\u6570')) {
                            const parent = el.parentElement || el;
                            const items = Array.from(parent.querySelectorAll('button, li, span, div'))
                                .map(n => clean(n.textContent))
                                .filter(Boolean);
                            for (const t of items) {
                                const m = t.match(/(\\d{1,2}(?:-\\d{1,2})?)\\s*[\\u00a5\\uFFE5]\\s*([0-9]+(?:\\.[0-9]+)?)/);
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
                        if (t && (t.includes('\\u6210\\u5206') || t.includes('\\u9762\\u6599'))) {
                            candidates.push(t);
                        }
                    }
                    return candidates.length ? candidates[0] : '';
                }
                function extract_wholesale_price() {
                    const panel = document.querySelector('.index-pricePanel-2zGij3Mhuflf6tSOwpyKAq');
                    if (panel) {
                        const label = clean(panel.querySelector('i') ? panel.querySelector('i').textContent : '');
                        if (label.includes('\\u6279\\u53d1')) {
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
                let sku = attribute_map['\\u8d27\\u53f7'] || attribute_map['\\u6b3e\\u53f7'] || '';
                if (!sku) {
                    const meta2 = document.querySelector('meta[name=\"description\"]');
                    if (meta2) {
                        const desc2 = clean(meta2.getAttribute('content') || '');
                        const m2 = desc2.match(/\\u8d27\\u53f7[:\\uff1a]?\\s*([^\\uff0c,。\\s]+)/);
                        if (m2) sku = clean(m2[1]);
                    }
                }
                let shop_name = '';
                const meta = document.querySelector('meta[name=\"description\"]');
                if (meta) {
                    const desc = clean(meta.getAttribute('content') || '');
                    const m = desc.match(/\\u7531(.+?)\\u63d0\\u4f9b\\u8d27\\u6e90/);
                    if (m) shop_name = clean(m[1]);
                }
                const fabric_text = attribute_map['\\u6750\\u8d28\\u6210\\u5206'] || attribute_map['\\u9762\\u6599\\u6210\\u5206'] || extract_fabric_from_tip();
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
                    return text.split(/[\s/、,，;；|]+/).map(t => t.trim()).filter(Boolean);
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
                    const attr_color = attribute_map['\u989c\u8272'] || attribute_map['\u989c\u8272\u5206\u7c7b'] || '';
                    if (attr_color) {
                        const parts = split_colors(attr_color);
                        for (const p of parts) push(p, '');
                    }
                    const color_nodes = Array.from(document.querySelectorAll('[class*="color" i], [data-color], [data-colour]'));
                    for (const node of color_nodes) {
                        const text = clean(node.getAttribute('title') || node.textContent || '');
                        if (text && text.length <= 12 && /[\u4e00-\u9fa5A-Za-z]/.test(text)) {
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


def _extract_color_options_from_panel(page) -> list:
    try:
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
            try:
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
                out.append({"name": name, "image": src})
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

def scrape_product(page, url: str, index: int, output_folder: str, ocr_size_chart: bool = False) -> bool:
    LOG("\n" + "=" * 60)
    LOG(f"[{index + 1}] 正在处理: {url}")

    folder_name = f"{index + 1}_{safe_filename(extract_name_from_url(url))}"
    folder_path = os.path.join(output_folder, folder_name)
    create_folder(folder_path)

    try:
        page.goto(url, timeout=60000, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=30000)
        except Exception:
            pass
        time.sleep(3)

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
            panel_colors = _extract_color_options_from_panel(page)
            if panel_colors:
                dom_data["color_options"] = panel_colors
        except Exception:
            pass

        # ?img +  hover 
        main_container = ".index-introSwiper-3pFXE3pVo_UWpFFsRVFhjm"
        main_imgs = page.query_selector_all(f"{main_container} img")
        main_images = []
        main_images_set = set()

        def add_main(url: str, w: int = 0, h: int = 0) -> None:
            if not url:
                return
            if w and h and (w < 400 or h < 400):
                return
            if url not in main_images_set:
                main_images_set.add(url)
                main_images.append(url)

        for img in main_imgs:
            if _is_video_thumb(img):
                continue
            src = img.get_attribute("data-src") or img.get_attribute("data-original") or img.get_attribute("src")
            high_res_url = get_high_res_url(src)
            if high_res_url and not _image_is_promo_or_other(img, high_res_url):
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

        # Trigger main image switch via hover (as per original approach)
        for img in main_imgs:
            try:
                if _is_video_thumb(img):
                    continue
                img.hover()
                time.sleep(0.4)
                data = page.evaluate(
                    """(sel) => {
                        const c = document.querySelector(sel);
                        if (!c) return [];
                        const imgs = Array.from(c.querySelectorAll('img'));
                        const items = [];
                        for (const i of imgs) {
                            const r = i.getBoundingClientRect();
                            const w = r.width || i.naturalWidth || 0;
                            const h = r.height || i.naturalHeight || 0;
                            const src = i.getAttribute('data-src') || i.getAttribute('data-original') || i.getAttribute('src');
                            if (!src) continue;
                            items.push({ src, w, h, area: w * h });
                        }
                        items.sort((a, b) => b.area - a.area);
                        return items;
                    }""",
                    main_container,
                )
                if data:
                    for it in data:
                        high_res_url = get_high_res_url(it.get("src"))
                        if high_res_url and not _is_bad_image_url(high_res_url):
                            add_main(high_res_url, int(it.get("w", 0) or 0), int(it.get("h", 0) or 0))
            except Exception:
                continue

        for url_ in main_images:
            all_images.add(("main", url_))

        #  video/source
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

        detail_imgs = page.query_selector_all(".index-goodsDetailInfoWrapper-2hY1TkV6GOZudNtGJ7lnaJ .index-root-G550RvMLYtbUYLzUbpKE5 img")
        for img in detail_imgs:
            src = img.get_attribute("data-src") or img.get_attribute("data-original") or img.get_attribute("src")
            high_res_url = get_high_res_url(src)
            if high_res_url and high_res_url not in [url for _, url in all_images]:
                if _image_is_promo_or_other(img, high_res_url):
                    continue
                if _is_bad_image_url(high_res_url):
                    continue
                if _is_in_excluded_module(img):
                    continue
                # 
                try:
                    width = img.get_attribute("width")
                    height = img.get_attribute("height")
                    if (width and int(width) < 400) or (height and int(height) < 400):
                        continue
                except Exception:
                    pass
                all_images.add(("detail", high_res_url))

        # Scroll to detail area to trigger lazy load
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
            LOG("未在目标区域找到图片，回退到所有图片。")
            all_imgs = page.query_selector_all("img")
            for img in all_imgs:
                src = img.get_attribute("data-src") or img.get_attribute("data-original") or img.get_attribute("src")
                high_res_url = get_high_res_url(src)
                if high_res_url:
                    if _image_is_promo_or_other(img, high_res_url):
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
                    if "logo" not in high_res_url.lower() and "icon" not in high_res_url.lower():
                        all_images.add(("unknown", high_res_url))

        if not all_images:
            LOG("过滤后没有剩余图片。")

        LOG(f"共找到 {len(all_images)} 张图片。")

        main_count = 0
        detail_count = 0
        video_count = 0
        saved_map = []
        video_files = []

        # Keep main/detail order as collected (filter bad urls and de-dup)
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
                    LOG(f"⬇ {os.path.basename(save_path)} <= {img_url}")
            else:
                detail_count += 1
                save_path = os.path.join(folder_path, f"detail_{detail_count}.{ext}")
                if download_image(page, img_url, save_path):
                    saved_map.append({"file": os.path.basename(save_path), "url": img_url})
                    LOG(f"⬇ {os.path.basename(save_path)} <= {img_url}")

            time.sleep(0.5)

        # Download videos
        for vurl in video_urls:
            norm = _normalize_url(vurl, url)
            if not norm:
                continue
            video_count += 1
            save_path = os.path.join(folder_path, f"video_{video_count}.mp4")
            if download_file(page, norm, save_path):
                video_files.append({"file": os.path.basename(save_path), "url": norm})
                LOG(f"⬇ {os.path.basename(save_path)} <= {norm}")

        # OCR: extract text for each image and identify size chart
        ocr_text_map = {}
        size_chart_images = []
        if ocr_size_chart:
            LOG("开始OCR文字识别...")
            if not pytesseract or not Image:
                LOG("OCR库未安装，跳过")
            else:
                for f in saved_map:
                    abs_path = os.path.abspath(os.path.join(folder_path, f["file"]))
                    plain_text = _ocr_extract_plain(abs_path)
                    LOG(f"OCR识别: {f['file']} -> {plain_text[:30]}")
                    if plain_text:
                        ocr_text_map[f["file"]] = plain_text
                        if any(k in plain_text for k in ["尺码", "尺寸", "cm", "胸围", "腰围", "臀围", "衣长", "size", "length"]):
                            size_chart_images.append({
                                "file": f["file"],
                                "url": f["url"],
                                "path": abs_path,
                            })
            LOG(f"OCR完成。识别了 {len(ocr_text_map)} 张图片，发现 {len(size_chart_images)} 张尺码表")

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

        info = {
            "title": product_info.get("title", "") or dom_data.get("title", ""),
            "shop_name": product_info.get("shop_name", "") or dom_data.get("shop_name", ""),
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
                "attributes": dom_data.get("attributes", []),
                "size_options": dom_data.get("size_options", []),
                "color_options": color_options,
                "fabric": dom_data.get("fabric", []),
                "wholesale_price": dom_data.get("wholesale_price", ""),
                "sku": dom_data.get("sku", ""),
                "shop_name": dom_data.get("shop_name", ""),
            },
            "raw_html": raw_html_path,
        }
        with open(os.path.join(folder_path, "info.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)

        LOG(f"完成。主图 {main_count} 张，详情图 {detail_count} 张")
        LOG(f"保存位置: {folder_path}")
        return True
    except Exception as e:
        LOG(f"爬取失败: {str(e)}")
        return False


def run_scraper(links: List[str], cookie: str, output_folder: str, headless: bool) -> None:
    set_logger(print)
    _set_playwright_browsers_path()
    create_folder(output_folder)
    cookies = parse_cookies(cookie) if cookie else []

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

        success = 0
        for i, url in enumerate(links):
            if scrape_product(page, url, i, output_folder, ocr_size_chart=False):
                success += 1
            time.sleep(2)

        browser.close()
        LOG("\n" + "=" * 60)
        LOG(f"✅ 成功: {success}/{len(links)}")
        LOG(f"📁 保存位置: {os.path.abspath(output_folder)}")


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("17zwd 商品爬取工具")
        self.root.geometry("880x720")
        self.queue = queue.Queue()

        cfg = load_config()

        self.var_cookie = tk.StringVar(value=cfg.cookie)
        self.var_output = tk.StringVar(value=cfg.output_folder)
        self.var_headless = tk.BooleanVar(value=cfg.headless)
        self.var_input_file = tk.StringVar(value=cfg.input_file)
        self.var_file_offset = tk.StringVar(value=str(cfg.file_state.get(cfg.input_file, 0)) if cfg.input_file else "0")
        self.var_ocr = tk.BooleanVar(value=cfg.ocr_size_chart)

        self._build_ui(cfg.links)
        self._start_log_pump()

    def _build_ui(self, links: List[str]) -> None:
        pad = {"padx": 8, "pady": 6}

        frm_top = tk.Frame(self.root)
        frm_top.pack(fill="x", **pad)

        tk.Label(frm_top, text="商品链接（每行一个）:").pack(anchor="w")
        self.txt_links = scrolledtext.ScrolledText(frm_top, height=8, wrap="word")
        self.txt_links.pack(fill="x")
        if links:
            self.txt_links.insert("1.0", "\n".join(links))

        frm_cookie = tk.Frame(self.root)
        frm_cookie.pack(fill="x", **pad)
        tk.Label(frm_cookie, text="Cookie:").pack(anchor="w")
        self.txt_cookie = scrolledtext.ScrolledText(frm_cookie, height=4, wrap="word")
        self.txt_cookie.pack(fill="x")
        if self.var_cookie.get():
            self.txt_cookie.insert("1.0", self.var_cookie.get())

        frm_file = tk.Frame(self.root)
        frm_file.pack(fill="x", **pad)
        tk.Label(frm_file, text="任务文件 (JSONL):").pack(anchor="w")
        rowf = tk.Frame(frm_file)
        rowf.pack(fill="x")
        tk.Entry(rowf, textvariable=self.var_input_file).pack(side="left", fill="x", expand=True)
        tk.Button(rowf, text="选择文件", command=self._browse_file).pack(side="left", padx=6)
        tk.Button(rowf, text="清除文件", command=self._clear_file).pack(side="left")
        tk.Label(frm_file, textvariable=self.var_file_offset).pack(anchor="w")

        frm_output = tk.Frame(self.root)
        frm_output.pack(fill="x", **pad)
        tk.Label(frm_output, text="输出文件夹:").pack(anchor="w")
        row = tk.Frame(frm_output)
        row.pack(fill="x")
        tk.Entry(row, textvariable=self.var_output).pack(side="left", fill="x", expand=True)
        tk.Button(row, text="浏览", command=self._browse_output).pack(side="left", padx=6)

        frm_opts = tk.Frame(self.root)
        frm_opts.pack(fill="x", **pad)
        tk.Checkbutton(frm_opts, text="无头模式（不显示浏览器）", variable=self.var_headless).pack(anchor="w")
        tk.Checkbutton(frm_opts, text="启用OCR文字识别", variable=self.var_ocr).pack(anchor="w")

        frm_btn = tk.Frame(self.root)
        frm_btn.pack(fill="x", **pad)
        tk.Button(frm_btn, text="保存配置", command=self._on_save).pack(side="left")
        tk.Button(frm_btn, text="开始爬取", command=self._on_run).pack(side="left", padx=8)
        tk.Button(frm_btn, text="清空链接", command=self._on_clear_links).pack(side="left", padx=8)
        tk.Button(frm_btn, text="停止", command=self._on_stop).pack(side="left")

        frm_log = tk.Frame(self.root)
        frm_log.pack(fill="both", expand=True, **pad)
        tk.Label(frm_log, text="日志:").pack(anchor="w")
        self.txt_log = scrolledtext.ScrolledText(frm_log, height=16, wrap="word", state="disabled")
        self.txt_log.pack(fill="both", expand=True)

        self._worker = None
        self._stop_flag = False

    def _browse_output(self) -> None:
        path = filedialog.askdirectory()
        if path:
            self.var_output.set(path)

    def _browse_file(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("JSONL", "*.jsonl *.txt *.json"), ("All files", "*.*")])
        if path:
            self.var_input_file.set(path)
            cfg = load_config()
            last_offset = cfg.file_state.get(path, 0) if isinstance(cfg.file_state, dict) else 0
            self.var_file_offset.set(str(last_offset))

    def _clear_file(self) -> None:
        self.var_input_file.set("")
        self.var_file_offset.set("0")

    def _on_save(self) -> None:
        cfg = self._collect_config()
        save_config(cfg)
        messagebox.showinfo("保存成功", "配置已保存到 config.json")

    def _on_run(self) -> None:
        if self._worker and self._worker.is_alive():
            messagebox.showwarning("正在运行", "任务正在运行中，请稍候...")
            return
        cfg = self._collect_config()
        if not cfg.links and not cfg.input_file:
            messagebox.showwarning("缺少输入", "请输入商品链接或选择任务文件。")
            return
        save_config(cfg)

        self._stop_flag = False
        self._worker = threading.Thread(
            target=self._run_worker,
            args=(cfg,),
            daemon=True,
        )
        self._worker.start()

    def _on_stop(self) -> None:
        if self._worker and self._worker.is_alive():
            self._stop_flag = True
            self._log("已请求停止。将在当前页面完成后停止。")
        else:
            self._log("没有正在运行的任务。")

    def _on_clear_links(self) -> None:
        self.txt_links.delete("1.0", "end")

    def _collect_config(self) -> Config:
        links = [line.strip() for line in self.txt_links.get("1.0", "end").splitlines() if line.strip()]
        cookie = self.txt_cookie.get("1.0", "end").strip()
        output_folder = self.var_output.get().strip() or DEFAULT_OUTPUT_FOLDER
        headless = bool(self.var_headless.get())
        input_file = self.var_input_file.get().strip()
        cfg = load_config()
        file_state = cfg.file_state if isinstance(cfg.file_state, dict) else {}
        ocr_size_chart = bool(self.var_ocr.get())
        return Config(
            cookie=cookie,
            output_folder=output_folder,
            headless=headless,
            links=links,
            input_file=input_file,
            file_state=file_state,
            ocr_size_chart=ocr_size_chart,
        )

    def _run_worker(self, cfg: Config) -> None:
        try:
            set_logger(self._log)
            _set_playwright_browsers_path()
            def patched_scrape_product(page, url, index, output_folder):
                if self._stop_flag:
                    return False
                return scrape_product(page, url, index, output_folder, ocr_size_chart=cfg.ocr_size_chart)

            create_folder(cfg.output_folder)
            cookies = parse_cookies(cfg.cookie) if cfg.cookie else []
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=cfg.headless,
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

                success = 0
                if cfg.links:
                    tasks = [{"link": u, "offset": i} for i, u in enumerate(cfg.links)]
                    for i, task in enumerate(tasks):
                        if self._stop_flag:
                            break
                        url = task["link"]
                        if patched_scrape_product(page, url, i, cfg.output_folder):
                            success += 1
                        time.sleep(2)
                elif cfg.input_file:
                    last_offset = cfg.file_state.get(cfg.input_file, 0) if isinstance(cfg.file_state, dict) else 0
                    self.var_file_offset.set(str(last_offset))
                    self._log(f"当前偏移量: {last_offset}")
                    while not self._stop_flag:
                        tasks = load_tasks_from_file(cfg.input_file, last_offset)
                        if not tasks:
                            time.sleep(2)
                            continue
                        for i, task in enumerate(tasks):
                            if self._stop_flag:
                                break
                            url = task["link"]
                            if patched_scrape_product(page, url, i, cfg.output_folder):
                                success += 1
                                last_offset = task["offset"]
                                cfg.file_state[cfg.input_file] = last_offset
                                save_config(cfg)
                                self.var_file_offset.set(str(last_offset))
                            time.sleep(2)
                else:
                    self._log("未选择链接或任务文件。")

                browser.close()
                self._log("\n" + "=" * 60)
                self._log(f"全部任务完成。成功: {success}/{len(cfg.links)}")
                self._log(f"文件保存位置: {os.path.abspath(cfg.output_folder)}")
        except Exception as e:
            self._log(f"错误: {str(e)}")

    def _log(self, message: str) -> None:
        self.queue.put(message)

    def _start_log_pump(self) -> None:
        def pump():
            try:
                while True:
                    msg = self.queue.get_nowait()
                    self.txt_log.configure(state="normal")
                    self.txt_log.insert("end", msg + "\n")
                    self.txt_log.see("end")
                    self.txt_log.configure(state="disabled")
            except queue.Empty:
                pass
            self.root.after(200, pump)
        pump()


if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()





















