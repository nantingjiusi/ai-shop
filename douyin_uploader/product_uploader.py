import json
import asyncio
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse
from browser_client import DouyinBrowser
from config_manager import config_manager
from title_generator import DoubanTitleGenerator, get_ocr_texts_from_json, DoubanAPIError
from logger import upload_logger
class ProductUploader:
    def __init__(
        self,
        debug_mode=False,
        auto_publish=False,
        price_strategy: Optional[Dict[str, Any]] = None,
        price_strategy_id: Optional[int] = None,
        price_strategy_name: str = "",
    ):
        self.upload_url = "https://fxg.jinritemai.com/ffa/g/create"
        self.login_url = "https://fxg.jinritemai.com/login/common?extra=%7B%22target_url%22%3A%22https%3A%2F%2Ffxg.jinritemai.com%2Fffa%2Fg%2Fcreate%22%7D"
        self.retry_times = max(0, int(config_manager.get('upload.retry_times', 3) or 0))
        self.retry_delay = config_manager.get('upload.retry_delay', 2000)
        self.delay_between = config_manager.get('upload.delay_between_items', 3000)
        self.title_generator = DoubanTitleGenerator()
        self.debug_mode = debug_mode
        self.auto_publish = auto_publish
        self.runtime_logger = None
        normalized_strategy = config_manager.normalize_price_strategy(price_strategy)
        self.price_strategy = normalized_strategy
        self.price_strategy_id = price_strategy_id if price_strategy_id is not None else normalized_strategy.get("id")
        self.price_strategy_name = price_strategy_name or normalized_strategy.get("name", "")

    def _emit_runtime_log(self, *parts):
        message = " ".join("" if part is None else str(part) for part in parts)
        print(message)
        if callable(self.runtime_logger):
            try:
                self.runtime_logger(message)
            except Exception:
                pass

    def _get_runtime_price_strategy(self) -> Dict[str, Any]:
        strategy = self.price_strategy or config_manager.get_price_strategy()
        return config_manager.normalize_price_strategy(strategy)

    async def wait_for_user(self, step_name: str):
        upload_logger.log_operation(f"等待用户操作: {step_name}", level='info')
        if not self.debug_mode:
            return
        self._emit_runtime_log(f"\n{'='*50}")
        self._emit_runtime_log(f"调试模式: 等待手动操作 - {step_name}")
        self._emit_runtime_log("请手动完成操作，然后按回车继续...")
        self._emit_runtime_log(f"{'='*50}\n")
        input()
    async def upload_single_product(self, json_path: str, browser: DouyinBrowser) -> Dict:
        product_name = Path(json_path).parent.name

        self._emit_runtime_log(f"\n{'='*50}")
        self._emit_runtime_log(f"开始上传商品: {json_path}")
        self._emit_runtime_log(f"调试模式: {'开启' if self.debug_mode else '关闭'}")
        self._emit_runtime_log(f"{'='*50}")

        upload_logger.log_upload_start(product_name, json_path)

        product_data = self._load_json(json_path)
        if not product_data:
            error_msg = '无法读取JSON文件'
            upload_logger.log_upload_error(product_name, error_msg, json_path)
            upload_logger.save_upload_result(product_name, False, error=error_msg, json_path=json_path)
            return {'success': False, 'error': error_msg}

        source_price = float(product_data.get('price', 0) or 0)
        runtime_strategy = self._get_runtime_price_strategy()
        final_price = config_manager.calculate_price(source_price, runtime_strategy)

        max_attempts = self.retry_times + 1
        for attempt in range(max_attempts):
            try:
                upload_result = await self._upload_product(browser, product_data)

                douyin_title = ""
                if isinstance(upload_result, dict):
                    douyin_title = upload_result.get("douyin_title", "") or product_data.get("douyin_title", "")
                if isinstance(upload_result, dict) and upload_result.get("pending"):
                    title = product_data.get("title", "")
                    self._ensure_publish_result_fields(
                        json_path=json_path,
                        title=title,
                        douyin_title=douyin_title,
                        source_price=source_price,
                        douyin_price=final_price,
                        price_strategy=runtime_strategy,
                    )
                    upload_logger.log_operation("手动发布等待", {"product": title, "price": final_price}, level="info")
                    return {"success": True, "pending": True, "product": title, "price": final_price, "douyin_title": douyin_title}

                title = product_data.get("title", "")
                douyin_title = douyin_title or product_data.get("douyin_title", "")
                display_title = douyin_title or title

                upload_logger.log_upload_success(product_name, display_title, final_price)
                upload_logger.save_upload_result(
                    product_name, True,
                    title=display_title,
                    price=final_price,
                    json_path=json_path
                )
                douyin_url = ""
                douyin_item_id = ""
                if isinstance(upload_result, dict):
                    douyin_url = upload_result.get("douyin_url", "") or ""
                    douyin_item_id = upload_result.get("douyin_item_id", "") or ""
                self._ensure_publish_result_fields(
                    json_path=json_path,
                    title=title,
                    douyin_title=douyin_title,
                    douyin_url=douyin_url,
                    douyin_item_id=douyin_item_id,
                    source_price=source_price,
                    douyin_price=final_price,
                    price_strategy=runtime_strategy,
                )
                return {
                    "success": True,
                    "product": display_title,
                    "douyin_title": douyin_title,
                    "douyin_url": douyin_url,
                    "douyin_item_id": douyin_item_id,
                }
            except DoubanAPIError as e:
                error_msg = str(e)
                self._emit_runtime_log(f"豆包 API 报错，停止自动上传: {error_msg}")
                screenshot_path = await self._save_screenshot(browser, product_name, error_msg)
                upload_logger.log_upload_error(product_name, error_msg, json_path)
                upload_logger.save_upload_result(
                    product_name, False,
                    error=error_msg,
                    json_path=json_path
                )
                return {
                    'success': False,
                    'error': error_msg,
                    'screenshot': screenshot_path,
                    'stop_worker': True,
                    'error_type': 'douban_api',
                }
            except Exception as e:
                error_msg = f"上传尝试 {attempt + 1} 失败: {e}"
                self._emit_runtime_log(error_msg)

                if attempt < max_attempts - 1:
                    await asyncio.sleep(self.retry_delay / 1000)
                else:
                    screenshot_path = await self._save_screenshot(browser, product_name, str(e))
                    upload_logger.log_upload_error(product_name, str(e), json_path)
                    upload_logger.save_upload_result(
                        product_name, False,
                        error=str(e),
                        json_path=json_path
                    )
                    return {'success': False, 'error': str(e), 'screenshot': screenshot_path}

        return {'success': False, 'error': '达到最大重试次数'}
    async def _save_screenshot(self, browser: DouyinBrowser, product_name: str, error: str) -> str:
        try:
            from datetime import datetime
            screenshot_dir = Path(__file__).parent / "logs" / "screenshots"
            screenshot_dir.mkdir(parents=True, exist_ok=True)
            
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            safe_name = "".join(c for c in product_name if c.isalnum() or c in ('_', '-'))[:50]
            screenshot_path = screenshot_dir / f"{safe_name}_{timestamp}.png"
            
            await browser.page.screenshot(path=str(screenshot_path))
            self._emit_runtime_log(f"截图已保存: {screenshot_path}")
            upload_logger.log_operation("失败截图", {"path": str(screenshot_path), "error": error}, level='error')
            return str(screenshot_path)
        except Exception as e:
            self._emit_runtime_log(f"保存截图失败: {e}")
            return ""

    def _ensure_douyin_link_field(self, json_path: str) -> None:
        try:
            data = self._load_json(json_path) or {}
            if "douyin_url" not in data:
                data["douyin_url"] = ""
            if "douyin_item_id" not in data:
                data["douyin_item_id"] = ""
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _ensure_publish_result_fields(
        self,
        json_path: str,
        title: str = "",
        douyin_title: str = "",
        douyin_url: str = "",
        douyin_item_id: str = "",
        source_price: Optional[float] = None,
        douyin_price: Optional[float] = None,
        price_strategy: Optional[Dict[str, Any]] = None,
    ) -> None:
        try:
            data = self._load_json(json_path) or {}
            if title:
                data["title"] = title
            if douyin_title:
                data["douyin_title"] = douyin_title
            if source_price is not None:
                data["price"] = source_price
            if "douyin_url" not in data or douyin_url:
                data["douyin_url"] = douyin_url or data.get("douyin_url", "")
            if "douyin_item_id" not in data or douyin_item_id:
                data["douyin_item_id"] = douyin_item_id or data.get("douyin_item_id", "")
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            try:
                from database import ProductDAO, dump_price_strategy_snapshot
                normalized_strategy = self._get_runtime_price_strategy() if price_strategy is None else config_manager.normalize_price_strategy(price_strategy)
                ProductDAO.upsert({
                    "shop_name": data.get("shop_name", ""),
                    "sku": data.get("sku", ""),
                    "title": data.get("title", ""),
                    "douyin_title": data.get("douyin_title", ""),
                    "url": data.get("url", ""),
                    "douyin_url": data.get("douyin_url", ""),
                    "douyin_item_id": data.get("douyin_item_id", ""),
                    "source_price": source_price if source_price is not None else data.get("price"),
                    "douyin_price": douyin_price,
                    "price_strategy_id": self.price_strategy_id,
                    "price_strategy_name": self.price_strategy_name or normalized_strategy.get("name", ""),
                    "price_strategy_snapshot": dump_price_strategy_snapshot(normalized_strategy),
                    "folder_path": str(Path(json_path).parent),
                    "json_path": json_path,
                    "shop_profile_id": data.get("shop_profile_id", ""),
                })
            except Exception:
                pass
        except Exception:
            pass
    def _ensure_title_field(self, json_path: str, title: str) -> None:
        try:
            data = self._load_json(json_path) or {}
            if title and data.get("title") != title:
                data["title"] = title
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            try:
                from database import ProductDAO
                ProductDAO.upsert({
                    "shop_name": data.get("shop_name", ""),
                    "sku": data.get("sku", ""),
                    "title": data.get("title", ""),
                    "url": data.get("url", ""),
                    "douyin_url": data.get("douyin_url", ""),
                    "douyin_item_id": data.get("douyin_item_id", ""),
                    "folder_path": str(Path(json_path).parent),
                    "json_path": json_path,
                    "shop_profile_id": data.get("shop_profile_id", ""),
                })
            except Exception:
                pass
        except Exception:
            pass

    def _ensure_douyin_title_field(self, json_path: str, title: str) -> None:
        try:
            data = self._load_json(json_path) or {}
            if title and data.get("douyin_title") != title:
                data["douyin_title"] = title
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            try:
                from database import ProductDAO
                ProductDAO.upsert({
                    "shop_name": data.get("shop_name", ""),
                    "sku": data.get("sku", ""),
                    "title": data.get("title", ""),
                    "douyin_title": data.get("douyin_title", ""),
                    "url": data.get("url", ""),
                    "douyin_url": data.get("douyin_url", ""),
                    "douyin_item_id": data.get("douyin_item_id", ""),
                    "folder_path": str(Path(json_path).parent),
                    "json_path": json_path,
                    "shop_profile_id": data.get("shop_profile_id", ""),
                })
            except Exception:
                pass
        except Exception:
            pass
    FABRIC_ALIASES = {
        "莱赛尔": "莱赛尔纤维",
        "莱赛尔纤维": "莱赛尔纤维",
        "莱赛尔纤维(莱赛尔)": "莱赛尔纤维",
        "粘胶纤维": "粘胶纤维",
        "粘纤": "粘胶纤维",
        "聚酯纤维": "聚酯纤维",
        "聚酯": "聚酯纤维",
        "氨纶": "氨纶",
        "聚氨酯弹性纤维": "氨纶",
        "棉": "棉",
        "纯棉": "棉",
        "莫代尔": "莫代尔",
        "Modal": "莫代尔",
        "竹纤维": "竹纤维",
        "麻": "麻",
        "亚麻": "麻",
    }

    # 默认裤型兜底映射
    DEFAULT_PANTS_TYPE_FALLBACK = {
        "弯刀裤": "阔腿裤",
    }

    def _get_fallback_pants_type(self, original_type: str) -> str:
        """获取裤型兜底选项，支持配置覆盖"""
        # 从配置读取兜底映射
        fallback_map = config_manager.get('upload.pants_type_fallback', self.DEFAULT_PANTS_TYPE_FALLBACK)
        
        # 如果原类型在映射中，返回映射值
        if original_type in fallback_map:
            return fallback_map[original_type]
        
        # 从配置读取默认兜底裤型
        default_fallback = config_manager.get('upload.default_pants_type_fallback', '直筒裤')
        return default_fallback

    def _normalize_fabric_name(self, name: str) -> str:
        if not name:
            return ""
        name = name.split('(')[0].strip()
        for alias, standard in self.FABRIC_ALIASES.items():
            if alias == name:
                return standard
        return name

    def _fabric_compare_text(self, name: str) -> str:
        if not name:
            return ""
        text = str(name).strip().replace(" ", "")
        text = text.replace("（", "(").replace("）", ")")
        text = text.split("(")[0].strip()
        return text

    def _canonical_fabric_name(self, name: str) -> str:
        text = self._fabric_compare_text(name)
        if not text:
            return ""
        return self.FABRIC_ALIASES.get(text, text)

    def _pick_best_fabric_option(self, target_name: str, option_texts: List[str]) -> Optional[str]:
        cleaned_options = []
        for option_text in option_texts:
            text = option_text.strip() if option_text else ""
            if text:
                cleaned_options.append(text)
        if not cleaned_options:
            return None

        target_text = self._fabric_compare_text(target_name)
        target_canonical = self._canonical_fabric_name(target_name)

        for option_text in cleaned_options:
            if self._fabric_compare_text(option_text) == target_text:
                return option_text

        for option_text in cleaned_options:
            if self._canonical_fabric_name(option_text) == target_canonical:
                return option_text

        best_option = None
        best_score = -1.0
        for option_text in cleaned_options:
            option_compare = self._fabric_compare_text(option_text)
            ratio = SequenceMatcher(None, target_text, option_compare).ratio()
            if target_text in option_compare or option_compare in target_text:
                ratio += 0.15
            ratio -= min(abs(len(option_compare) - len(target_text)) * 0.02, 0.2)
            if ratio > best_score:
                best_score = ratio
                best_option = option_text

        if best_score >= 0.45:
            return best_option
        return None

    async def _upload_wash_label_image(self, browser: DouyinBrowser, product: Dict):
        wash_label_image = product.get('wash_label_image', '')
        if not wash_label_image:
            dom = product.get('dom', {})
            wash_label_image = dom.get('wash_label_image', '')

        if not wash_label_image:
            self._emit_runtime_log("没有水洗标图片路径")
            return

        if not Path(wash_label_image).exists():
            self._emit_runtime_log(f"水洗标图片文件不存在: {wash_label_image}")
            return

        self._emit_runtime_log(f"将上传水洗标图片: {Path(wash_label_image).name}")

        try:
            wash_label_block = browser.page.locator('[attr-field-id="水洗标/吊牌图"]')
            if await wash_label_block.count() == 0:
                self._emit_runtime_log("未找到水洗标上传区域")
                return

            file_input = wash_label_block.locator("input[type='file']").first
            if await file_input.count() > 0:
                await file_input.set_input_files(str(wash_label_image))
                self._emit_runtime_log("水洗标图片已上传")
                await asyncio.sleep(2)
            else:
                self._emit_runtime_log("未找到水洗标文件上传输入框")
        except Exception as e:
            self._emit_runtime_log(f"水洗标图片上传失败: {e}")

    async def _fill_fabric_composition(self, browser, fabric_list: list):
        if not fabric_list or len(fabric_list) == 0:
            self._emit_runtime_log("没有面料数据")
            return

        await asyncio.sleep(0.5)

        try:
            fabric_section = browser.page.locator('[id="goodsEditScrollContainer-基础信息"]')
            fabric_tab = fabric_section.get_by_text("面料材质", exact=True)
            if await fabric_tab.count() > 0:
                await fabric_tab.click()
                self._emit_runtime_log("已点击面料材质标签")
                await asyncio.sleep(1.5)

            # 优先用 attr-field-id 锁定“面料材质”块
            fabric_block = browser.page.locator('[attr-field-id="面料材质"]')
            if await fabric_block.count() == 0:
                fabric_block = fabric_section.locator(
                    "xpath=.//*[contains(text(),'面料材质')]/ancestor::*[contains(@class,'styles_item') or contains(@class,'categoryPropertiesItem') or contains(@class,'measureContainer') or contains(@class,'measureTemplate')][1]"
                )
            if await fabric_block.count() == 0:
                fabric_block = fabric_section
        except Exception as e:
            self._emit_runtime_log(f"点击面料材质标签失败: {e}")
            fabric_block = browser.page.locator('[id="goodsEditScrollContainer-基础信息"]')

        for i, fabric_item in enumerate(fabric_list):
            if isinstance(fabric_item, dict):
                fabric_name = fabric_item.get('name', '')
                fabric_percent = fabric_item.get('percent')
            else:
                fabric_name = str(fabric_item)
                fabric_percent = None

            if not fabric_name:
                self._emit_runtime_log(f"警告: 第{i+1}个面料名称为空")
                continue
            normalized_name = self._normalize_fabric_name(fabric_name)
            self._emit_runtime_log(f"\n>>> 属性: 面料 -> {normalized_name} ({fabric_percent}%)")

            try:
                # 行容器：每行包含一个 rc_select_ 和一个百分比输入
                fabric_rows = fabric_block.locator(
                    "xpath=.//div[contains(@class,'styles_itemWrapper') and .//input[@type='search' and starts-with(@id,'rc_select_')]]"
                )
                select_inputs = fabric_rows.locator("input[type=\"search\"][id^=\"rc_select_\"]")

                expected_count = i + 1
                max_add = 3
                for attempt in range(max_add + 1):
                    area_count = await select_inputs.count()
                    if area_count >= expected_count:
                        break
                    self._emit_runtime_log(f"  当前面料选择框不足，尝试添加: ({area_count}/{expected_count})")
                    try:
                        add_btn = fabric_block.locator("button:has-text('添加材质')")
                        if await add_btn.count() == 0:
                            add_btn = browser.page.locator("button:has-text('添加材质')")
                        if await add_btn.count() == 0:
                            self._emit_runtime_log("  未找到添加材质按钮，停止补齐")
                            break
                        await add_btn.first.click()
                        self._emit_runtime_log("  已点击添加材质按钮")
                        await asyncio.sleep(1.5)
                    except Exception as e:
                        self._emit_runtime_log(f"  点击添加材质失败: {e}")
                        break

                area_count = await select_inputs.count()
                self._emit_runtime_log(f"  找到 {area_count} 个面料选择框")
                if area_count < expected_count:
                    self._emit_runtime_log(f"  面料选择框数量不足（需要{expected_count}，当前{area_count}），跳过该项")
                    continue

                fabric_selector = select_inputs.nth(i)
                sel_id = await fabric_selector.get_attribute('id')
                self._emit_runtime_log(f"  使用选择框ID: {sel_id}")

                await fabric_selector.click()
                await asyncio.sleep(0.5)

                await fabric_selector.fill(normalized_name)
                await asyncio.sleep(1)

                dropdown = browser.page.locator('.ecom-g-select-dropdown')
                dropdown_visible = False
                for _ in range(5):
                    if await dropdown.count() > 0:
                        dropdown_visible = True
                        break
                    await asyncio.sleep(0.3)

                if dropdown_visible:
                    options = await dropdown.locator('.ecom-g-select-item').all()
                    self._emit_runtime_log(f"  找到 {len(options)} 个下拉选项")

                    no_data_texts = ["暂无数据", "没有找到", "no data"]
                    has_valid_options = False
                    for option in options:
                        try:
                            is_visible = await option.is_visible()
                            if is_visible:
                                has_valid_options = True
                                break
                        except Exception:
                            continue

                    if not has_valid_options:
                        self._emit_runtime_log("  下拉框中无可见选项（显示暂无数据），尝试添加新材质...")
                        selected = False
                        try:
                            await browser.page.keyboard.press("Escape")
                            await asyncio.sleep(0.3)
                            add_btn = fabric_block.locator("button:has-text('添加材质')").first
                            if await add_btn.count() > 0:
                                await add_btn.click()
                                self._emit_runtime_log("  已点击'添加材质'按钮")
                                await asyncio.sleep(0.5)

                            select_inputs = fabric_rows.locator("input[type=\"search\"][id^=\"rc_select_\"]")
                            area_count = await select_inputs.count()
                            if area_count > i:
                                fabric_selector = select_inputs.nth(i)
                                await fabric_selector.click()
                                self._emit_runtime_log(f"  已点击选择框 {i+1}")
                                await asyncio.sleep(0.5)

                            dropdown = browser.page.locator('.ecom-g-select-dropdown')
                            for _ in range(5):
                                if await dropdown.count() > 0:
                                    break
                                await asyncio.sleep(0.3)

                            if await dropdown.count() > 0:
                                new_value_btns = dropdown.get_by_text("新建属性值")
                                if await new_value_btns.count() > 0:
                                    visible_new_value_btn = None
                                    for btn_idx in range(await new_value_btns.count() - 1, -1, -1):
                                        candidate = new_value_btns.nth(btn_idx)
                                        try:
                                            if await candidate.is_visible():
                                                visible_new_value_btn = candidate
                                                break
                                        except Exception:
                                            continue
                                    if visible_new_value_btn is None:
                                        raise Exception("未找到可见的新建属性值按钮")
                                    await visible_new_value_btn.scroll_into_view_if_needed()
                                    await visible_new_value_btn.click(timeout=2000)
                                    self._emit_runtime_log("  已点击'新建属性值'")
                                    await asyncio.sleep(0.5)

                                    new_value_input = browser.page.get_by_role("textbox", name="请输入属性值").first
                                    if await new_value_input.count() > 0:
                                        await new_value_input.click()
                                        await asyncio.sleep(0.3)
                                        await new_value_input.fill(normalized_name)
                                        self._emit_runtime_log(f"  已输入新材质: {normalized_name}")
                                        await asyncio.sleep(0.3)
                                        confirm_btn = dropdown.locator(".styles_popupFooter___YHY9 .styles_addSKUNameEdit__Tt6Q6 > span > .icon").first
                                        if await confirm_btn.count() > 0:
                                            await confirm_btn.click()
                                            self._emit_runtime_log("  已点击确认按钮")
                                            await asyncio.sleep(0.5)
                                            selected = True
                                        else:
                                            await browser.page.keyboard.press("Enter")
                                            await asyncio.sleep(0.3)
                                            selected = True
                                    else:
                                        self._emit_runtime_log("  未找到属性值输入框")
                                else:
                                    self._emit_runtime_log("  在下拉框中未找到'新建属性值'按钮")
                            else:
                                self._emit_runtime_log("  下拉框未出现")
                        except Exception as add_err:
                            self._emit_runtime_log(f"  添加新材质失败: {add_err}")
                    else:
                        selected = False
                        option_pairs = []
                        for option in options:
                            option_text = await option.text_content()
                            option_text = option_text.strip() if option_text else ""
                            try:
                                if await option.is_visible():
                                    self._emit_runtime_log(f"    选项(可见): {option_text}")
                                    option_pairs.append((option_text, option))
                            except Exception:
                                continue

                        best_option_text = self._pick_best_fabric_option(normalized_name, [text for text, _ in option_pairs])
                        if best_option_text:
                            for option_text, option in option_pairs:
                                if option_text == best_option_text:
                                    await option.click()
                                    selected = True
                                    await asyncio.sleep(0.3)
                                    if self._fabric_compare_text(best_option_text) == self._fabric_compare_text(normalized_name):
                                        self._emit_runtime_log(f"<<< 已选择: 面料 -> {best_option_text}（完整匹配）")
                                    else:
                                        self._emit_runtime_log(f"<<< 已选择: 面料 -> {best_option_text}（最近匹配）")
                                    break

                        if not selected:
                            self._emit_runtime_log("  未找到匹配项，尝试添加新材质...")
                            try:
                                await browser.page.keyboard.press("Escape")
                                await asyncio.sleep(0.3)

                                add_btn = fabric_block.locator("button:has-text('添加材质')").first
                                if await add_btn.count() > 0:
                                    await add_btn.click()
                                    self._emit_runtime_log("  已点击'添加材质'按钮")
                                    await asyncio.sleep(0.5)

                                select_inputs = fabric_rows.locator("input[type=\"search\"][id^=\"rc_select_\"]")
                                area_count = await select_inputs.count()
                                if area_count > i:
                                    fabric_selector = select_inputs.nth(i)
                                    await fabric_selector.click()
                                    self._emit_runtime_log(f"  已点击选择框 {i+1}")
                                    await asyncio.sleep(0.5)

                                dropdown = browser.page.locator('.ecom-g-select-dropdown')
                                for _ in range(5):
                                    if await dropdown.count() > 0:
                                        break
                                    await asyncio.sleep(0.3)

                                if await dropdown.count() > 0:
                                    new_value_btns = dropdown.get_by_text("新建属性值")
                                    if await new_value_btns.count() > 0:
                                        visible_new_value_btn = None
                                        for btn_idx in range(await new_value_btns.count() - 1, -1, -1):
                                            candidate = new_value_btns.nth(btn_idx)
                                            try:
                                                if await candidate.is_visible():
                                                    visible_new_value_btn = candidate
                                                    break
                                            except Exception:
                                                continue
                                        if visible_new_value_btn is None:
                                            raise Exception("未找到可见的新建属性值按钮")
                                        await visible_new_value_btn.scroll_into_view_if_needed()
                                        await visible_new_value_btn.click(timeout=2000)
                                        self._emit_runtime_log("  已点击'新建属性值'（第一次）")
                                        await asyncio.sleep(0.3)
                                        try:
                                            new_value_btns = dropdown.get_by_text("新建属性值")
                                            visible_new_value_btn = None
                                            for btn_idx in range(await new_value_btns.count() - 1, -1, -1):
                                                candidate = new_value_btns.nth(btn_idx)
                                                try:
                                                    if await candidate.is_visible():
                                                        visible_new_value_btn = candidate
                                                        break
                                                except Exception:
                                                    continue
                                            if visible_new_value_btn is None:
                                                raise Exception("未找到可见的新建属性值按钮")
                                            await visible_new_value_btn.scroll_into_view_if_needed()
                                            await visible_new_value_btn.click(timeout=2000)
                                            self._emit_runtime_log("  已点击'新建属性值'（第二次）")
                                            await asyncio.sleep(0.5)
                                        except Exception as click_err:
                                            self._emit_runtime_log(f"  第二次点击新建属性值失败，继续输入: {click_err}")
                                        await asyncio.sleep(0.5)

                                        new_value_input = browser.page.get_by_role("textbox", name="请输入属性值").first
                                        if await new_value_input.count() > 0:
                                            await new_value_input.click()
                                            await asyncio.sleep(0.3)
                                            await new_value_input.fill(normalized_name)
                                            self._emit_runtime_log(f"  已输入新材质: {normalized_name}")
                                            await asyncio.sleep(0.3)
                                            confirm_btn = dropdown.locator(".styles_popupFooter___YHY9 .styles_addSKUNameEdit__Tt6Q6 > span > .icon").first
                                            if await confirm_btn.count() > 0:
                                                await confirm_btn.click()
                                                self._emit_runtime_log("  已点击确认按钮（小勾）")
                                                await asyncio.sleep(0.5)
                                                selected = True
                                            else:
                                                await browser.page.keyboard.press("Enter")
                                                await asyncio.sleep(0.3)
                                                selected = True
                                        else:
                                            self._emit_runtime_log("  未找到属性值输入框")
                                    else:
                                        self._emit_runtime_log("  在下拉框中未找到'新建属性值'按钮")
                                else:
                                    self._emit_runtime_log("  下拉框未出现")
                            except Exception as add_err:
                                self._emit_runtime_log(f"  添加新材质失败: {add_err}")
                else:
                    self._emit_runtime_log("  下拉框未出现，按Enter确认")
                    await browser.page.keyboard.press("Enter")
                    await asyncio.sleep(0.3)

                if fabric_percent is not None:
                    try:
                        # 同一行的百分比输入
                        percent_input = fabric_rows.nth(i).locator("input.ecom-g-input[type=\"text\"]").first
                        if await percent_input.count() > 0:
                            await percent_input.fill(str(fabric_percent))
                            self._emit_runtime_log(f"<<< 已填写: 面料含量 -> {fabric_percent}%")
                            await browser.page.keyboard.press("Tab")
                        else:
                            percent_index = 2 + i
                            percent_input = browser.page.get_by_role("textbox", name="请输入").nth(percent_index)
                            if await percent_input.count() > 0:
                                await percent_input.fill(str(fabric_percent))
                                self._emit_runtime_log(f"<<< 已填写: 面料含量 -> {fabric_percent}% (索引: {percent_index})")
                    except Exception as e:
                        self._emit_runtime_log(f"填写面料含量失败: {e}")

                await asyncio.sleep(0.5)

            except Exception as e:
                self._emit_runtime_log(f"处理第{i+1}个面料失败: {e}")

    def _load_json(self, json_path: str) -> Optional[Dict]:
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            self._emit_runtime_log(f"JSON读取错误: {e}")
            return None

    async def _upload_product(self, browser: DouyinBrowser, product: Dict):
        # 用于缓存生成的标题，避免重复生成
        cached_title = product.get("douyin_title") or None
        
        self._emit_runtime_log(f"\n[1] 检查页面状态...")
        
        # 首先检查浏览器页面是否仍然有效
        try:
            current_url = browser.page.url
        except Exception as e:
            self._emit_runtime_log(f"[1] 页面已失效，需要重新导航: {e}")
            current_url = None
        
        # 如果当前不在上传页面，或者页面已关闭/崩溃，才重新导航
        if not current_url or 'fxg.jinritemai.com' not in current_url or 'create' not in current_url:
            self._emit_runtime_log(f"[1] 当前页面: {current_url}")
            self._emit_runtime_log(f"[1] 导航到上传页面...")
            try:
                await browser.goto(self.upload_url)
                await browser.wait_for_load_state()
                await asyncio.sleep(5)  # 等待页面完全加载
            except Exception as nav_err:
                self._emit_runtime_log(f"[1] 导航失败，页面可能已关闭: {nav_err}")
                raise  # 重新抛出异常，让上层处理
        else:
            self._emit_runtime_log(f"[1] 已在创建商品页面，无需重新导航")
            # 确保页面已完全加载
            try:
                await browser.wait_for_load_state()
                await asyncio.sleep(2)
            except Exception as wait_err:
                self._emit_runtime_log(f"[1] 等待页面加载失败: {wait_err}")
                raise  # 重新抛出异常
        
        await self.wait_for_user("页面加载完成")
        
        # 第一个页面步骤：上传主图和填写标题，支持重试
        max_retries = 3
        for attempt in range(max_retries):
            try:
                self._emit_runtime_log(f"\n[2] 上传主图... (尝试 {attempt + 1}/{max_retries})")
                await self._upload_main_images(browser, product)
                
                self._emit_runtime_log(f"\n[3] 填写标题... (尝试 {attempt + 1}/{max_retries})")
                # 如果已经有缓存的标题，直接填写，不再重新生成
                cached_title = await self._fill_title_with_cache(browser, product, cached_title)
                product["douyin_title"] = cached_title or ""
                
                # 如果成功，跳出重试循环
                break
                
            except Exception as e:
                self._emit_runtime_log(f"第一个页面步骤失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    self._emit_runtime_log(f"等待 2 秒后重试...")
                    await asyncio.sleep(2)
                    # 刷新页面重新开始
                    try:
                        await browser.goto(self.upload_url)
                        await browser.wait_for_load_state()
                        await asyncio.sleep(3)
                        self._emit_runtime_log("页面已刷新，重新尝试...")
                    except Exception as refresh_err:
                        self._emit_runtime_log(f"刷新页面失败: {refresh_err}")
                        raise
                else:
                    self._emit_runtime_log(f"第一个页面步骤在 {max_retries} 次尝试后仍然失败")
                    raise
        
        self._emit_runtime_log(f"\n[4] 点击下一步（系统自动选择分类）...")
        await self._select_category(browser, product)
        await self.wait_for_user("分类选择完成")
        
        self._emit_runtime_log(f"\n[5] 填写属性...")
        await self._fill_attributes(browser, product)
        
        self._emit_runtime_log(f"\n[6] 上传详情图...")
        
        await self.wait_for_user("开始上传详情图")
        
        await self._upload_detail_images(browser, product)
        

        if self.auto_publish:
            wait_ms = config_manager.get('upload.detail_upload_wait_ms', 10000)
            if wait_ms and wait_ms > 0:
                self._emit_runtime_log(f"详情图上传后等待: {wait_ms} ms")
                await asyncio.sleep(wait_ms / 1000)
        self._emit_runtime_log(f"\n[7] 设置 SKU...")
        await self._fill_skus(browser, product)
        
        await self.wait_for_user("SKU 设置完成")
        
        if not self.auto_publish:
            self._emit_runtime_log("\n手动发布模式：已完成所有填写步骤，等待手动发布...")
            return {"pending": True, "douyin_title": product.get("douyin_title", "")}

        if self.auto_publish:
            wait_ms = config_manager.get('upload.auto_publish_wait_ms', 10000)
            if wait_ms and wait_ms > 0:
                self._emit_runtime_log(f"自动发布前等待 {wait_ms} ms")
                await asyncio.sleep(wait_ms / 1000)

        self._emit_runtime_log(f"\n[8] 发布商品...")
        await self.wait_for_user("准备发布商品")
        submit_result = await self._submit_product(browser)

        # 发布成功，删除标题缓存
        json_path = product.get('json_path', '')
        if json_path:
            from database import TitleCacheDAO
            TitleCacheDAO.delete_title(json_path)
            self._emit_runtime_log(f"发布成功，已删除标题缓存: {json_path}")

        return {
            "success": True,
            "douyin_title": product.get("douyin_title", ""),
            "douyin_url": (submit_result or {}).get("douyin_url", ""),
            "douyin_item_id": (submit_result or {}).get("douyin_item_id", ""),
        }
        
    async def _upload_main_images(self, browser: DouyinBrowser, product: Dict):
        images_config = config_manager.get('images', {})
        max_main = images_config.get('max_main', 10)
        
        main_images = product.get('images', {}).get('main', [])[:max_main]
        if not main_images:
            self._emit_runtime_log("警告: 没有主图")
            return
        
        image_paths = []
        for img in main_images:
            img_path = img.get('path', '')
            if img_path and Path(img_path).exists():
                image_paths.append(img_path)
        
        if not image_paths:
            self._emit_runtime_log("警告: 主图文件不存在")
            return
        
        self._emit_runtime_log(f"将上传 {len(image_paths)} 张主图")
        for i, p in enumerate(image_paths, 1):
            self._emit_runtime_log(f"  {i}. {Path(p).name}")
        
        await self.wait_for_user("开始上传主图")
        
        try:
            file_inputs = await browser.page.query_selector_all('input[type="file"]')
            self._emit_runtime_log(f"找到 {len(file_inputs)} 个文件上传输入框")
            
            if file_inputs:
                await file_inputs[0].set_input_files(image_paths)
                self._emit_runtime_log("主图已添加到上传队列，等待上传完成...")
                await asyncio.sleep(5)
            else:
                raise Exception("未找到文件上传输入框")
        except Exception as e:
            self._emit_runtime_log(f"主图上传错误: {e}")
            raise  # 重新抛出异常，让上层重试
        
        await self.wait_for_user("主图上传完成")

    async def _fill_title_with_cache(self, browser: DouyinBrowser, product: Dict, cached_title: str = None) -> str:
        """填写标题，支持缓存，返回实际使用的标题"""
        json_path = product.get('json_path', '')
        ocr_texts = get_ocr_texts_from_json(product)
        self._emit_runtime_log(f"从JSON中提取了 {len(ocr_texts)} 条标题来源文本")

        title = None
        title_source = ""

        # 优先从数据库缓存读取
        if not title and json_path:
            from database import TitleCacheDAO
            db_cached = TitleCacheDAO.get_title(json_path)
            if db_cached:
                title = db_cached
                title_source = "数据库缓存"
                self._emit_runtime_log(f"使用数据库缓存的标题: {title}")

        # 其次使用内存缓存（当前任务内）
        if not title and cached_title:
            title = cached_title
            title_source = "内存缓存"
            self._emit_runtime_log(f"使用内存缓存的标题: {title}")

        # 如果都没有，向豆包请求新标题
        if not title:
            try:
                douban_config = self.title_generator.get_runtime_config_summary()
                self._emit_runtime_log(
                    f"当前豆包配置: model={douban_config.get('model') or '-'}, "
                    f"api_key={douban_config.get('api_key') or '-'}, "
                    f"client={douban_config.get('has_client') or 'no'}"
                )

                use_wash_check = config_manager.get("douban.use_wash_check", False)
                if use_wash_check:
                    self._emit_runtime_log("使用清洗检查模式生成标题")
                    title = self.title_generator.generate_title_with_wash_check(ocr_texts, product)
                else:
                    title = self.title_generator.generate_title(ocr_texts, product)
                title_source = "豆包API"
                self._emit_runtime_log(f"通过豆包API生成标题: {title}")

                # 成功后缓存到数据库
                if json_path and title:
                    from database import TitleCacheDAO
                    TitleCacheDAO.set_title(json_path, title)
                    self._emit_runtime_log(f"标题已缓存到数据库: {title[:30]}...")

            except DoubanAPIError as e:
                raise Exception(f"标题生成失败: {e}")

        title = title[:60]

        self._emit_runtime_log(f"[{title_source}] 最终标题: {title}")
        try:
            candidates = [
                browser.page.get_by_role("textbox", name="请输入1-60个字符（1-30个汉字）").first,
                browser.page.get_by_role("textbox", name="请输入1-60个字符（1-30个汉字）").first,
                browser.page.get_by_placeholder("请输入1-60个字符（1-30个汉字）").first,
                browser.page.get_by_placeholder("请输入1-60个字符（1-30个汉字）").first,
                browser.page.locator('textarea[placeholder*="请输入"]').first,
                browser.page.locator('input[placeholder*="请输入"]').first,
                browser.page.locator('textarea[maxlength="60"]').first,
                browser.page.locator('input[maxlength="60"]').first,
            ]

            title_input = None
            for c in candidates:
                if await c.count() > 0:
                    title_input = c
                    break

            if not title_input:
                raise Exception("未找到标题输入框")

            await title_input.fill(title)
            actual_title = await title_input.input_value()
            self._emit_runtime_log(f"<<< 已填写: 标题 -> {actual_title}")
            await asyncio.sleep(0.5)

            await browser.page.keyboard.press("Tab")
            self._emit_runtime_log("标题输入框已失去焦点，等待系统响应...")
            await asyncio.sleep(3)

            self._emit_runtime_log("标题处理完成，准备点击下一步")
        except Exception as e:
            self._emit_runtime_log(f"标题填写错误: {e}")
            raise  # 重新抛出异常，让上层重试
        
        await self.wait_for_user("标题填写完成")
        return title  # 返回使用的标题，用于缓存
    async def _select_category(self, browser: DouyinBrowser, product: Dict):
        try:
            self._emit_runtime_log("点击下一步按钮...")
            next_btn = browser.page.get_by_role("button", name="下一步")
            await next_btn.click()
            await asyncio.sleep(3)
            self._emit_runtime_log("当前URL:", browser.page.url)
            self._emit_runtime_log("已触发系统自动选择分类，等待页面响应")
        except Exception as e:
            self._emit_runtime_log(f"类目选择错误: {e}")
            raise

    async def _fill_attributes(self, browser: DouyinBrowser, product: Dict):
        dom = product.get('dom', {})
        attributes = dom.get('attributes', [])

        # 获取属性选择延迟配置（毫秒转秒）
        attr_delay_ms = config_manager.get('upload.attribute_delay_ms', 1000)
        attr_delay = attr_delay_ms / 1000

        failed_attrs = []
        self._emit_runtime_log(f"商品属性: {attributes}")
        self._emit_runtime_log(f"属性选择延迟: {attr_delay_ms}ms")

        async def _select_attr_value(label: str, value: str):
            last_err = None
            for attempt in range(3):
                try:
                    self._emit_runtime_log(f"[DEBUG] 选择属性: {label} -> {value}")
                    label_loc = browser.page.get_by_text(label)
                    if await label_loc.count() > 0:
                        await label_loc.first.click()
                        await asyncio.sleep(0.3)
                    # 优先按 attr-field-id 的选择框填写（更稳定）
                    try:
                        attr_block = browser.page.locator(f'[attr-field-id="{label}"]')
                        if await attr_block.count() > 0:
                            # 如果已存在选中值，则跳过填写
                            existing_item = attr_block.locator(".ecom-g-select-selection-item").first
                            if await existing_item.count() > 0:
                                existing_text = await existing_item.text_content()
                                if existing_text and existing_text.strip():
                                    self._emit_runtime_log(f"[DEBUG] 属性已存在值，跳过: {label} -> {existing_text.strip()}")
                                    return True
                            selector = attr_block.locator(".ecom-g-select-selector").first
                            if await selector.count() > 0:
                                await selector.click(force=True)
                                await asyncio.sleep(0.2)
                            select_input = attr_block.locator('input[role="combobox"]').first
                            if await select_input.count() > 0:
                                await select_input.fill(value)
                                await asyncio.sleep(0.2)
                            dropdown = browser.page.locator(".ecom-g-select-dropdown")
                            option = dropdown.get_by_text(value, exact=True)
                            if await option.count() == 0:
                                option = dropdown.get_by_text(value)
                            if await option.count() > 0:
                                await option.first.click()
                                await asyncio.sleep(attr_delay)
                                return True
                    except Exception:
                        pass
                    if await label_loc.count() == 0:
                        self._emit_runtime_log(f"[DEBUG] 未找到属性标签: {label}")
                    locators = [
                        browser.page.get_by_text(value, exact=True),
                        browser.page.get_by_title(value),
                        browser.page.get_by_text(value)
                    ]
                    for loc in locators:
                        if await loc.count() > 0:
                            self._emit_runtime_log(f"[DEBUG] 命中选项: {label} -> {value}")
                            await loc.first.click()
                            await asyncio.sleep(attr_delay)
                            return True
                except Exception as e:
                    last_err = e
                await asyncio.sleep(attr_delay)
            raise Exception(f"选择{label}失败: {value}, error={last_err}")

        # 确保品牌属性存在，默认使用"无品牌"，并排在第一位
        has_brand = any(attr.get('key') == '品牌' for attr in attributes)
        if not has_brand:
            attributes.insert(0, {'key': '品牌', 'value': '无品牌'})
            self._emit_runtime_log("添加默认品牌属性到第一位: 无品牌")
        else:
            brand_attr = next((attr for attr in attributes if attr.get('key') == '品牌'), None)
            if brand_attr:
                attributes.remove(brand_attr)
                attributes.insert(0, brand_attr)
                self._emit_runtime_log("将品牌属性移到第一位")

        try:
            for attempt in range(2):
                try:
                    for attr in attributes:
                        key = attr.get('key', '')
                        value = attr.get('value', '')
                        if key.startswith('17网'):
                            self._emit_runtime_log(f"跳过来源属性: {key} -> {value}")
                            continue
                        self._emit_runtime_log(f"\n>>> 属性: {key} -> {value}")

                        if '品牌' in key and value:
                            try:
                                await asyncio.sleep(attr_delay)
                                await asyncio.wait_for(_select_attr_value('品牌', value), timeout=10)
                                self._emit_runtime_log(f"<<< 已选择: {value}")
                            except Exception as e:
                                self._emit_runtime_log(f"⚠️ 选择品牌 '{value}' 失败: {e}")
                                try:
                                    self._emit_runtime_log("尝试选择无品牌...")
                                    await asyncio.wait_for(_select_attr_value('品牌', '无品牌'), timeout=10)
                                    self._emit_runtime_log("<<< 已选择: 无品牌")
                                except Exception as fallback_e:
                                    self._emit_runtime_log(f"⚠️ 选择无品牌也失败: {fallback_e}")
                                    if self.debug_mode:
                                        self._emit_runtime_log("请手动选择后按回车继续...")
                                        input()
                                    else:
                                        failed_attrs.append({"key": key, "value": value, "error": str(e)})
                                        continue
                            await asyncio.sleep(attr_delay)

                        if '厚度' in key and value:
                            try:
                                await asyncio.sleep(attr_delay)
                                await asyncio.wait_for(_select_attr_value('厚度', value), timeout=10)
                                self._emit_runtime_log(f"<<< 已选择: {value}")
                            except Exception as e:
                                self._emit_runtime_log(f"⚠️ 选择厚度 '{value}' 失败: {e}")
                                if self.debug_mode:
                                    self._emit_runtime_log("请手动选择后按回车继续...")
                                    input()
                                else:
                                    failed_attrs.append({"key": key, "value": value, "error": str(e)})
                                    continue
                            await asyncio.sleep(attr_delay)

                        if '裤型' in key and value:
                            try:
                                await asyncio.sleep(attr_delay)
                                label = browser.page.get_by_text("裤型", exact=True).first
                                select_input = label.locator("xpath=following::input[@role=\"combobox\"][1]")
                                candidates = []
                                mapped = self.DEFAULT_PANTS_TYPE_FALLBACK.get(value, value)
                                candidates += [mapped, value, self._get_fallback_pants_type(value)]
                                seen = set()
                                candidates = [c for c in candidates if c and not (c in seen or seen.add(c))]
                                selected = False
                                for cand in candidates:
                                    if await select_input.count() > 0:
                                        await select_input.fill(cand)
                                        await asyncio.sleep(0.3)
                                    dropdown = browser.page.locator(".ecom-g-select-dropdown")
                                    option = dropdown.get_by_text(cand, exact=True)
                                    if await option.count() == 0:
                                        option = dropdown.get_by_text(cand)
                                    if await option.count() > 0:
                                        await option.first.click()
                                        selected = True
                                        value = cand
                                        break
                                if not selected:
                                    raise Exception("未找到裤型选项")
                                self._emit_runtime_log(f"<<< 已选择: {value}")
                            except Exception as e:
                                self._emit_runtime_log(f"⚠️ 选择裤型 '{value}' 失败: {e}")
                                if self.debug_mode:
                                    self._emit_runtime_log("请手动选择后按回车继续...")
                                    input()
                                else:
                                    failed_attrs.append({"key": key, "value": value, "error": str(e)})
                                    continue
                            await asyncio.sleep(attr_delay)
                        if '裤长' in key and value:
                            try:
                                await asyncio.sleep(attr_delay)
                                await asyncio.wait_for(_select_attr_value('裤长', value), timeout=10)
                                self._emit_runtime_log(f"<<< 已选择: {value}")
                            except Exception as e:
                                self._emit_runtime_log(f"⚠️ 选择裤长 '{value}' 失败: {e}")
                                if self.debug_mode:
                                    self._emit_runtime_log("请手动选择后按回车继续...")
                                    input()
                                else:
                                    failed_attrs.append({"key": key, "value": value, "error": str(e)})
                                    continue
                            await asyncio.sleep(attr_delay)

                        if '腰型' in key and value:
                            try:
                                await asyncio.sleep(attr_delay)
                                label = browser.page.get_by_text("腰型", exact=True).first
                                select_input = label.locator("xpath=following::input[@role=\"combobox\"][1]")
                                selector = select_input.locator("xpath=ancestor::*[contains(@class,\"ecom-g-select-selector\")][1]")
                                if await selector.count() > 0:
                                    await selector.click(force=True)
                                    await asyncio.sleep(0.3)
                                if await select_input.count() > 0:
                                    await select_input.fill(value)
                                    await asyncio.sleep(0.3)
                                dropdown = browser.page.locator(".ecom-g-select-dropdown")
                                option = dropdown.get_by_text(value, exact=True)
                                if await option.count() == 0:
                                    option = dropdown.get_by_text(value)
                                if await option.count() > 0:
                                    await option.first.click()
                                else:
                                    raise Exception("未找到腰型选项")
                                self._emit_runtime_log(f"<<< 已选择: {value}")
                            except Exception as e:
                                self._emit_runtime_log(f"⚠️ 选择腰型 '{value}' 失败: {e}")
                                if self.debug_mode:
                                    self._emit_runtime_log("请手动选择后按回车继续...")
                                    input()
                                else:
                                    failed_attrs.append({"key": key, "value": value, "error": str(e)})
                                    continue
                        if '适用人群' in key and value:
                            try:
                                await asyncio.sleep(attr_delay)
                                await asyncio.wait_for(_select_attr_value('适用人群', value), timeout=10)
                                self._emit_runtime_log(f"<<< 已选择: {value}")
                            except Exception as e:
                                self._emit_runtime_log(f"⚠️ 选择适用人群 '{value}' 失败: {e}")
                                if self.debug_mode:
                                    self._emit_runtime_log("请手动选择后按回车继续...")
                                    input()
                                else:
                                    failed_attrs.append({"key": key, "value": value, "error": str(e)})
                                    continue
                            await asyncio.sleep(attr_delay)
                        if value:
                            await asyncio.sleep(attr_delay)
                    break
                except Exception as e:
                    if attempt == 0:
                        self._emit_runtime_log("属性填写失败，尝试重填一次...")
                        await asyncio.sleep(attr_delay)
                        continue
                    raise

            if failed_attrs:
                self._emit_runtime_log(f"⚠️ 属性选择失败列表: {failed_attrs}")
                fast_fail_threshold = int(config_manager.get('upload.fast_fail_attr_threshold', 3))
                if len(failed_attrs) >= fast_fail_threshold:
                    error_msg = f"属性选择失败过多（{len(failed_attrs)}个），快速失败"
                    self._emit_runtime_log(f"❌ {error_msg}")
                    raise Exception(error_msg)
            sku = dom.get('sku', '')
            if sku:
                try:
                    sku_block = browser.page.locator('[attr-field-id="货号"]')
                    if await sku_block.count() > 0:
                        sku_input = sku_block.locator("input.ecom-g-input[type='text']").first
                        if await sku_input.count() > 0:
                            await sku_input.fill(sku)
                            self._emit_runtime_log(f"<<< 已填写: 货号 -> {sku}")
                        else:
                            sku_input = sku_block.locator("input[type='text']").first
                            if await sku_input.count() > 0:
                                await sku_input.fill(sku)
                                self._emit_runtime_log(f"<<< 已填写: 货号 -> {sku}")
                            else:
                                self._emit_runtime_log("未找到货号输入框")
                    else:
                        await browser.page.get_by_role("textbox", name="请输入").nth(1).fill(sku)
                        self._emit_runtime_log(f"<<< 已填写: 货号 -> {sku}")
                    await asyncio.sleep(0.3)
                except Exception as e:
                    self._emit_runtime_log(f"填写货号失败: {e}")

            await self._upload_wash_label_image(browser, product)

            fabric = product.get('fabric', [])
            if not fabric:
                fabric = dom.get('fabric', [])

            if fabric:
                self._emit_runtime_log(f"面料成分: {fabric}")
                try:
                    if isinstance(fabric, list) and len(fabric) > 0:
                        await self._fill_fabric_composition(browser, fabric)
                    else:
                        self._emit_runtime_log(f"⚠️ 警告: 面料数据格式异常: {fabric}")
                        raise ValueError("面料数据格式异常，不是有效的列表")
                except Exception as e:
                    self._emit_runtime_log(f"⚠️ 填写面料失败: {e}")
                    if self.debug_mode:
                        self._emit_runtime_log("请手动选择面料后按回车继续...")
                        input()
                    else:
                        raise

            # 智能裁剪
            try:
                crop_btn = browser.page.get_by_text("1:1主图智能裁剪")
                if await crop_btn.count() == 0:
                    crop_btn = browser.page.get_by_text("智能裁剪")
                if await crop_btn.count() > 0:
                    await crop_btn.first.click()
                    self._emit_runtime_log("已点击智能裁剪按钮")
                    await asyncio.sleep(2)
            except Exception as e:
                self._emit_runtime_log(f"智能裁剪失败: {e}")

            # 上传主图视频
            try:
                video_path = ""
                if isinstance(product.get('videos', None), list) and len(product.get('videos', [])) > 0:
                    video_path = product.get('videos', [])[0].get('path', '')
                if not video_path:
                    video_info = product.get('video', {})
                    video_path = video_info.get('path', '')

                if video_path and Path(video_path).exists():
                    video_container = browser.page.locator('[id="goodsEditScrollContainer-基础信息"]')
                    video_label = video_container.locator("text=上传主图视频").first
                    if await video_label.count() == 0:
                        video_label = browser.page.get_by_text("上传主图视频").first
                    if await video_label.count() > 0:
                        try:
                            await video_label.set_input_files(video_path)
                        except Exception:
                            file_input = video_label.locator("xpath=following::input[@type=\"file\"][1]")
                            if await file_input.count() > 0:
                                await file_input.set_input_files(video_path)
                            else:
                                raise
                        self._emit_runtime_log(f"已上传主图视频: {Path(video_path).name}")
                        await asyncio.sleep(2)
                    else:
                        self._emit_runtime_log("未找到上传主图视频入口")
                else:
                    self._emit_runtime_log("没有主图视频或视频文件不存在")
            except Exception as e:
                self._emit_runtime_log(f"上传主图视频失败: {e}")
        except Exception as e:
            self._emit_runtime_log(f"属性填写错误: {e}")
            if "快速失败" in str(e):
                raise

        await self.wait_for_user("属性填写完成")

    async def _select_category(self, browser: DouyinBrowser, product: Dict):
        try:
            self._emit_runtime_log("点击下一步按钮...")
            next_btn = browser.page.get_by_role("button", name="下一步")
            await next_btn.click()
            await asyncio.sleep(3)
            self._emit_runtime_log("当前URL:", browser.page.url)
            self._emit_runtime_log("已触发系统自动选择分类，等待页面响应")
        except Exception as e:
            self._emit_runtime_log(f"类目选择错误: {e}")
            raise

    async def _upload_detail_images(self, browser: DouyinBrowser, product: Dict):
        images_config = config_manager.get('images', {})
        max_detail = images_config.get('max_detail', 20)
        
        detail_images = product.get('images', {}).get('detail', [])[:max_detail]
        if not detail_images:
            self._emit_runtime_log("警告: 没有详情图")
            return
        
        image_paths = []
        for img in detail_images:
            img_path = img.get('path', '')
            if img_path and Path(img_path).exists():
                image_paths.append(img_path)
            else:
                self._emit_runtime_log(f"详情图文件不存在: {img_path}")
        
        if not image_paths:
            self._emit_runtime_log("警告: 详情图文件不存在")
            return
        
        self._emit_runtime_log(f"将上传 {len(image_paths)} 张详情图:")
        for i, p in enumerate(image_paths[:5], 1):
            self._emit_runtime_log(f"  {i}. {Path(p).name}")
        if len(image_paths) > 5:
            self._emit_runtime_log(f"  ... 还有 {len(image_paths) - 5} 张")
        
        await asyncio.sleep(1)
        
        try:
            detail_container = browser.page.locator('[id="goodsEditScrollContainer-图文信息"]')

            # 先清空已有详情图
            try:
                delete_btns = detail_container.locator(".styles_iconDelete__y_88a")
                total_deleted = 0
                for _ in range(60):
                    if await delete_btns.count() == 0:
                        break
                    await delete_btns.first.click()
                    total_deleted += 1
                    await asyncio.sleep(0.2)
                    confirm = browser.page.locator("button:has-text('确定'), button:has-text('确认')").first
                    if await confirm.count() > 0:
                        await confirm.click()
                        await asyncio.sleep(0.2)
                if total_deleted > 0:
                    self._emit_runtime_log(f"已清空详情图: {total_deleted} 张")
            except Exception as e:
                self._emit_runtime_log(f"清空详情图失败: {e}")
            
            label = detail_container.locator("label:has-text('上传图片')").first
            if await label.count() == 0:
                label = browser.page.locator("label:has-text('上传图片')").first
            
            if await label.count() > 0:
                # 详情图入口是 label，支持多文件
                await label.set_input_files(image_paths)
                self._emit_runtime_log(f"已上传 {len(image_paths)} 张详情图")
                await asyncio.sleep(3)
            else:
                # 兜底：如 input 不支持 multiple，则逐个上传
                file_input = detail_container.locator("input[type=\"file\"]").first
                if await file_input.count() == 0:
                    file_input = browser.page.locator("input[type=\"file\"]").first
                if await file_input.count() == 0:
                    self._emit_runtime_log("未找到详情图上传入口")
                else:
                    for p in image_paths:
                        await file_input.set_input_files(p)
                        await asyncio.sleep(0.3)
                    self._emit_runtime_log(f"已逐张上传 {len(image_paths)} 张详情图")
                    await asyncio.sleep(3)
            
            self._emit_runtime_log("详情图上传完成")
        except Exception as e:
            self._emit_runtime_log(f"详情图上传错误: {e}")
        
        await self.wait_for_user("详情图上传完成")

    def _detect_size_type(self, sizes: List[str]) -> str:
        if not sizes:
            return "欧码"
        
        first_size = sizes[0].strip()
        
        if first_size.isdigit():
            num = int(first_size)
            if num >= 150:
                return "中国码"
            elif num >= 20 and num <= 50:
                return "欧码"
            elif num >= 0 and num <= 20:
                return "美码"
        
        size_lower = first_size.lower()
        
        # 通用尺码（中国/国际通用）
        if size_lower in ['xs', 's', 'm', 'l', 'xl', 'xxl', 'xxxl', 'xxxxl', '5xs', '4xs', '3xs', '2xs']:
            return "中国码"
        elif size_lower in ['均码', 'f', 'free']:
            return "均码"
        elif 'a' in size_lower or 'b' in size_lower:
            return "中国码"
        elif 'y' in size_lower:
            return "日码"
        
        return "欧码"

    async def _fill_skus(self, browser: DouyinBrowser, product: Dict):
        dom = product.get('dom', {})
        attributes = dom.get('attributes', [])
        original_price = float(product.get('price', 0))
        price_strategy = self._get_runtime_price_strategy()
        final_price = config_manager.calculate_price(original_price, price_strategy)

        try:
            base_price = float(original_price)
            percentage = float(price_strategy.get("percentage", 0))
            fixed = float(price_strategy.get("fixed_fee", 0))
            min_profit = float(price_strategy.get("min_profit", 0))
            calc_price = base_price * (1 + percentage / 100.0) + fixed
            min_price = base_price + min_profit
            rule = "比例"
            if min_profit > 0 and calc_price - base_price < min_profit:
                rule = "最小价"
            self._emit_runtime_log(f"价格计算: 原价={base_price}, 百分比={percentage}%, 固定加价={fixed}, 最小利润={min_profit}")
            self._emit_runtime_log(f"价格计算: 比例后价格={calc_price:.2f}, 最小价={min_price:.2f}, 实际售价={final_price}")
            self._emit_runtime_log(f"价格计算: 采用规则={rule}")
        except Exception as e:
            self._emit_runtime_log(f"价格计算日志失败: {e}")
        
        self._emit_runtime_log(f"原价: ¥{original_price}, 售价: ¥{final_price}")
        
        colors = []
        color_items = []
        sizes = product.get('sizes', [])

        color_options = dom.get('color_options', []) or product.get('color_options', [])
        if color_options and isinstance(color_options, list):
            for item in color_options:
                name = ""
                image = ""
                if isinstance(item, str):
                    name = item.strip()
                elif isinstance(item, dict):
                    name = (item.get('name') or item.get('color') or item.get('value') or '').strip()
                    image = item.get('path') or item.get('image_path') or item.get('image') or item.get('img') or item.get('url') or ''
                if name:
                    color_items.append({"name": name, "image": image})

        if not color_items:
            color_attr = next((c for c in attributes if '颜色' in c.get('key', '')), None)
            if color_attr:
                for v in color_attr.get('value', '').split():
                    if v:
                        color_items.append({"name": v.strip(), "image": ""})

        if not color_items:
            color_items = [{"name": "默认", "image": ""}]

        seen_color = set()
        for it in color_items:
            name = it.get("name")
            if name and name not in seen_color:
                colors.append(name)
                seen_color.add(name)

        self._emit_runtime_log(f"颜色: {colors}")
        self._emit_runtime_log(f"尺码: {sizes}")
        
        size_type = self._detect_size_type(sizes)
        self._emit_runtime_log(f"检测到尺码类型: {size_type}")
        try:
            color_container = browser.page.locator('[id="skuValue-颜色分类"]')
            create_picker = color_container.locator(".style_skuValueInput__fpVup.style_forCreate__c19CW .ecom-g-cascader-picker")
            picker = color_container.locator(".ecom-g-cascader-multiple-wrapper")
            dropdown = browser.page.locator(".ecom-g-cascader-dropdown")
            search_input = browser.page.locator(".ecom-g-input.ecom-g-cascader-input").first
            selected_count = 0

            async def _upload_color_image(row, color_name: str, image_path: str):
                if not image_path:
                    return
                if str(image_path).startswith("http"):
                    self._emit_runtime_log(f"颜色图为URL，未下载: {color_name} -> {image_path}")
                    return
                if not Path(image_path).exists():
                    self._emit_runtime_log(f"颜色图文件不存在: {color_name} -> {image_path}")
                    return
                upload_input = row.locator(".material-upload-button input[type=\"file\"]").first
                if await upload_input.count() == 0:
                    upload_input = row.locator(".style_imgUpload__XG5rw input[type=\"file\"]").first
                if await upload_input.count() > 0:
                    await upload_input.set_input_files(str(image_path))
                    self._emit_runtime_log(f"<<< 已上传颜色图: {color_name}")
                    return
                preview_img = row.locator(".material-preview-button img, .index-module_imgWrapper__xOFF7 img").first
                if await preview_img.count() > 0:
                    self._emit_runtime_log(f"颜色图已存在，跳过 {color_name}")

            rows = color_container.locator(".style_skuValueInput__fpVup:not(.style_forCreate__c19CW)")
            for i, item in enumerate(color_items):
                color = item.get("name", "").strip()
                image_path = item.get("path") or item.get("image", "")
                if not color:
                    continue
                self._emit_runtime_log(f"填写颜色: {color}")
                try:
                    opened = False
                    if await create_picker.count() > 0:
                        try:
                            await create_picker.first.click(timeout=2000)
                        except Exception:
                            await create_picker.first.click(force=True)
                        opened = True
                    elif await picker.count() > 0:
                        try:
                            await picker.click(timeout=2000)
                        except Exception:
                            await picker.click(force=True)
                        opened = True
                    else:
                        trigger = browser.page.get_by_text("请选择/输入颜色分类")
                        if await trigger.count() > 0:
                            try:
                                await trigger.first.click(timeout=2000)
                            except Exception:
                                await trigger.first.click(force=True)
                            opened = True
                    if not opened:
                        input_click = color_container.locator(".style_forCreate__c19CW input")
                        if await input_click.count() > 0:
                            await input_click.first.click(force=True)

                    await asyncio.sleep(0.5)

                    input_loc = dropdown.locator("input.ecom-g-cascader-input").first
                    if await input_loc.count() == 0:
                        input_loc = color_container.locator(".style_forCreate__c19CW input.ecom-g-cascader-input").first
                    if await input_loc.count() > 0:
                        await input_loc.fill("")
                        await input_loc.fill(color)
                        await asyncio.sleep(0.3)
                    menuitem = dropdown.get_by_role("menuitem", name=color, exact=True)
                    if await menuitem.count() == 0:
                        menuitem = dropdown.get_by_text(color, exact=True)
                    if await menuitem.count() > 0:
                        checkbox = menuitem.first.locator("input[type=\"checkbox\"], .ecom-g-checkbox-input")
                        if await checkbox.count() > 0:
                            await checkbox.first.check()
                        else:
                            await menuitem.first.click()
                        selected_count += 1
                    else:
                        create_btn = dropdown.get_by_text("创建类型")
                        if await create_btn.count() == 0:
                            create_btn = browser.page.get_by_text("创建类型")
                        if await create_btn.count() > 0:
                            await create_btn.first.click()
                            await asyncio.sleep(0.3)
                            name_input = browser.page.get_by_role("textbox", name="请输入规格值")
                            if await name_input.count() > 0:
                                await name_input.first.fill(color)
                                add_icon = browser.page.locator(".styles_addSKUNameEdit__u7cgM > span > .icon").first
                                if await add_icon.count() > 0:
                                    await add_icon.click()
                                selected_count += 1
                        else:
                            self._emit_runtime_log(f"未找到创建类型入口: {color}")
                    confirm_btn = browser.page.locator("button:has-text('确定')").first
                    if await confirm_btn.count() > 0:
                        await confirm_btn.click()
                        await asyncio.sleep(0.5)
                    # wait for row count to reach expected index
                    try:
                        await rows.nth(i).wait_for(timeout=3000)
                    except Exception:
                        pass
                    if await rows.count() > i:
                        row = rows.nth(i)
                    elif await rows.count() > 0:
                        row = rows.nth((await rows.count()) - 1)
                    else:
                        row = None
                    if row is not None:
                        await _upload_color_image(row, color, image_path)
                except Exception as e:
                    self._emit_runtime_log(f"选择颜色失败: {color} -> {e}")

            self._emit_runtime_log(f"已确认颜色: {selected_count}")

            try:
                size_wrapper = browser.page.locator('[id="skuValue-尺码大小"] .ecom-g-cascader-multiple-wrapper')
                if await size_wrapper.count() > 0:
                    await size_wrapper.click()
                    self._emit_runtime_log("打开尺码选择器")
                    await asyncio.sleep(1)
                    
                    try:
                        size_type_btn = browser.page.get_by_role("menuitem", name=size_type)
                        if await size_type_btn.count() > 0:
                            await size_type_btn.click()
                            self._emit_runtime_log(f"<<< 已选择: 尺码类型 -> {size_type}")
                            await asyncio.sleep(0.5)
                    except Exception as e:
                        self._emit_runtime_log(f"选择尺码类型失败: {e}")
                    
                    for size in sizes[:15]:
                        try:
                            menuitem = browser.page.get_by_role("menuitem", name=size, exact=True)
                            if await menuitem.count() > 0:
                                await menuitem.click()
                                self._emit_runtime_log(f"选择尺码: {size}")
                        except:
                            try:
                                menuitem2 = browser.page.get_by_role("menuitem", name=size)
                                if await menuitem2.count() > 0:
                                    await menuitem2.first.click()
                                    self._emit_runtime_log(f"选择尺码: {size}")
                            except:
                                self._emit_runtime_log(f"未找到尺码: {size}")
                    
                    confirm_btn = browser.page.get_by_role("button", name="确定")
                    if await confirm_btn.count() > 0:
                        await confirm_btn.first.click()
                        self._emit_runtime_log("确认尺码")
                        await asyncio.sleep(0.5)
            except Exception as e:
                self._emit_runtime_log(f"设置尺码失败: {e}")
            
            default_stock = config_manager.get('upload.default_stock', 200)
            
            try:
                price_input = browser.page.get_by_placeholder("价格", exact=True)
                await price_input.fill(str(final_price))
                self._emit_runtime_log(f"<<< 已填写: 价格 -> {final_price}")
                await asyncio.sleep(0.3)
            except Exception as e:
                self._emit_runtime_log(f"填写价格失败: {e}")
            
            try:
                stock_input = browser.page.get_by_role("spinbutton", name="现货库存")
                await stock_input.fill(str(default_stock))
                self._emit_runtime_log(f"<<< 已填写: 库存 -> {default_stock}")
                await asyncio.sleep(0.3)
            except Exception as e:
                self._emit_runtime_log(f"填写库存失败: {e}")

            try:
                highlight_overlay = browser.page.locator(".goods-publish-highlight-group")
                count = await highlight_overlay.count()
                if count > 0:
                    self._emit_runtime_log(f"检测到 {count} 个引导高亮层，正在选择性移除...")
                    highlight_info = await browser.page.evaluate("""
                        () => {
                            const layers = document.querySelectorAll('.goods-publish-highlight-group');
                            return Array.from(layers).map((el, idx) => {
                                const text = el.innerText || el.textContent || '';
                                const buttons = el.querySelectorAll('button');
                                const buttonTexts = Array.from(buttons).map(b => b.innerText || b.textContent || '').filter(t => t);
                                return {
                                    index: idx + 1,
                                    text: text.trim().substring(0, 100),
                                    buttons: buttonTexts.slice(0, 3)
                                };
                            });
                        }
                    """)
                    for info in highlight_info:
                        self._emit_runtime_log(f"  引导层{info['index']}: 文本={info['text'][:50]}... 按钮={info['buttons']}")
                    await browser.page.evaluate("""
                        () => {
                            const layers = document.querySelectorAll('.goods-publish-highlight-group');
                            const keywords = ['颜色分类', '尺码大小', '添加规格图'];
                            layers.forEach(layer => {
                                const text = (layer.innerText || layer.textContent || '').toLowerCase();
                                const shouldRemove = keywords.some(k => text.includes(k.toLowerCase()));
                                if (shouldRemove) {
                                    layer.remove();
                                }
                            });
                        }
                    """)
                    remaining = await browser.page.locator(".goods-publish-highlight-group").count()
                    removed = count - remaining
                    if removed > 0:
                        self._emit_runtime_log(f"已移除 {removed} 个引导高亮层（颜色分类/尺码大小相关）")
                    await asyncio.sleep(0.3)

                batch_btn = browser.page.get_by_role("button", name="批量设置")
                if await batch_btn.count() > 0:
                    await batch_btn.first.click(force=True)
                    self._emit_runtime_log("<<< 已点击: 批量设置")
                    await asyncio.sleep(0.3)
                else:
                    self._emit_runtime_log("未找到批量设置按钮")
            except Exception as e:
                self._emit_runtime_log(f"点击批量设置失败: {e}")
            try:
                stock_type = browser.page.get_by_role("radio", name="付款减库存")
                if await stock_type.count() > 0:
                    await stock_type.check()
                    self._emit_runtime_log("<<< 已选择: 库存类型 -> 付款减库存")
                    await asyncio.sleep(0.3)
            except Exception as e:
                self._emit_runtime_log(f"设置库存类型失败: {e}")
            try:
                publish_radio = browser.page.get_by_role("radio", name="下架")
                if await publish_radio.count() > 0:
                    await publish_radio.check()
                    self._emit_runtime_log("<<< 已选择: 上下架 -> 下架")
                    await asyncio.sleep(0.3)
            except Exception as e:
                self._emit_runtime_log(f"设置上下架失败: {e}")
                
        except Exception as e:
            self._emit_runtime_log(f"SKU设置错误: {e}")
        
        await self.wait_for_user("SKU设置完成")
    async def _handle_publish_reminder_modal(self, browser: DouyinBrowser):
        """处理发布提醒弹窗（如尺码表不一致等）"""
        try:
            self._emit_runtime_log("检查是否有发布提醒弹窗...")
            modal = browser.page.locator('.ecom-g-modal-content')
            max_wait = 5
            for i in range(max_wait):
                if await modal.filter(has_text="发布提醒").count() > 0:
                    modal_elem = modal.filter(has_text="发布提醒").first
                    if await modal_elem.is_visible():
                        self._emit_runtime_log("检测到发布提醒弹窗")
                        continue_btn = modal_elem.get_by_text("不修改，继续发布")
                        if await continue_btn.count() > 0:
                            await continue_btn.click()
                            self._emit_runtime_log("已点击：不修改，继续发布")
                            await asyncio.sleep(1)
                            return
                        else:
                            close_btn = modal_elem.locator(".ecom-g-modal-close").first
                            if await close_btn.count() > 0:
                                await close_btn.click()
                                self._emit_runtime_log("已关闭发布提醒弹窗")
                                await asyncio.sleep(0.5)
                                return
                await asyncio.sleep(1)
            self._emit_runtime_log("未检测到发布提醒弹窗")
        except Exception as e:
            self._emit_runtime_log(f"处理发布提醒弹窗失败: {e}")

    async def _submit_product(self, browser: DouyinBrowser):
        try:
            submit_btn = browser.page.get_by_role("button", name="发布商品")
            if await submit_btn.count() <= 0:
                raise Exception("未找到发布商品按钮")

            await submit_btn.click()
            self._emit_runtime_log("已点击发布商品按钮")

            await asyncio.sleep(1)
            await self._handle_publish_reminder_modal(browser)

            success_title = "商品提交成功，继续发布商品视频，分享到抖音"
            success_buttons = [
                "继续发布",
                "返回商品列表",
                "编辑商品",
                "复制链接",
            ]
            error_indicators = [
                "发布失败",
                "提交失败",
                "请完善商品信息",
                "必填项",
                "错误",
                "异常",
            ]

            self._emit_runtime_log("等待发布结果...")
            title_locator = browser.page.locator(".style_title__Py4cX").filter(has_text="商品提交成功").first

            try:
                await title_locator.wait_for(timeout=30000)
            except Exception:
                pass

            page_content = await browser.page.content()
            current_url = browser.page.url
            title_text = ""
            try:
                title_text = (await title_locator.inner_text(timeout=1000)).strip()
            except Exception:
                title_text = ""

            button_found = False
            for button_text in success_buttons:
                button = browser.page.get_by_role("button", name=button_text).first
                try:
                    if await button.count() > 0 and await button.is_visible():
                        button_found = True
                        break
                except Exception:
                    continue

            exact_success = title_text == success_title
            partial_success = "商品提交成功" in title_text
            content_success = success_title in page_content or "商品提交成功" in page_content
            url_success = "success" in current_url.lower()

            if exact_success or (partial_success and button_found) or (content_success and button_found) or (url_success and partial_success):
                self._emit_runtime_log(f"<<< 商品发布成功: {title_text or success_title}")
                publish_info = await self._extract_publish_link_info(browser)
                if publish_info.get("douyin_url"):
                    self._emit_runtime_log(f"<<< 获取到抖音链接: {publish_info.get('douyin_url')}")
                if publish_info.get("douyin_item_id"):
                    self._emit_runtime_log(f"<<< 获取到抖音商品ID: {publish_info.get('douyin_item_id')}")
                return publish_info

            for indicator in error_indicators:
                if indicator in page_content:
                    raise Exception(f"发布失败: {indicator}")

            screenshot_path = await self._save_screenshot(browser, "submit_check", "发布结果验证")
            raise Exception(f"无法确认发布是否成功，请检查截图: {screenshot_path}")
        except Exception as e:
            self._emit_runtime_log(f"发布错误: {e}")
            raise

    def _extract_item_id_from_url(self, url: str) -> str:
        if not url:
            return ""
        try:
            parsed = urlparse(url)
            query = parse_qs(parsed.query)
            return (query.get("id") or [""])[0].strip()
        except Exception:
            return ""

    async def _extract_publish_link_info(self, browser: DouyinBrowser) -> Dict[str, str]:
        result = {"douyin_url": "", "douyin_item_id": ""}
        try:
            copy_link_button = browser.page.get_by_role("button", name="复制链接").first
            await copy_link_button.click(timeout=3000)
            modal_title = browser.page.locator(".ecom-g-modal-title").filter(has_text="复制链接").first
            await modal_title.wait_for(timeout=5000)

            link_locator = browser.page.locator(
                ".ecom-g-modal-content .ecom-g-modal-body span"
            ).filter(has_text="http").first
            link_text = (await link_locator.inner_text(timeout=3000)).strip().replace("&amp;", "&")
            result["douyin_url"] = link_text
            result["douyin_item_id"] = self._extract_item_id_from_url(link_text)

            close_button = browser.page.locator(".ecom-g-modal-content .ecom-g-modal-close").first
            if await close_button.count() > 0:
                await close_button.click(timeout=1000)
        except Exception as e:
            self._emit_runtime_log(f"获取复制链接失败: {e}")
        return result


if __name__ == '__main__':
    import sys
    debug = '--debug' in sys.argv
    uploader = ProductUploader(debug_mode=debug)
    print(f"调试模式: {'开启' if debug else '关闭'}")
    print("请通过API调用上传功能")
