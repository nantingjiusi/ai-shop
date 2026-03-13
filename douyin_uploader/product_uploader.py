import json
import asyncio
from pathlib import Path
from typing import Dict, List, Optional
from browser_client import DouyinBrowser
from config_manager import config_manager
from title_generator import DoubanTitleGenerator, get_ocr_texts_from_json, DoubanAPIError
from logger import upload_logger

class ProductUploader:
    def __init__(self, debug_mode=False, auto_publish=False):
        self.upload_url = "https://fxg.jinritemai.com/ffa/g/create"
        self.login_url = "https://fxg.jinritemai.com/login/common?extra=%7B%22target_url%22%3A%22https%3A%2F%2Ffxg.jinritemai.com%2Fffa%2Fg%2Fcreate%22%7D"
        self.retry_times = config_manager.get('upload.retry_times', 3)
        self.retry_delay = config_manager.get('upload.retry_delay', 2000)
        self.delay_between = config_manager.get('upload.delay_between_items', 3000)
        self.title_generator = DoubanTitleGenerator()
        self.debug_mode = debug_mode
        self.auto_publish = auto_publish

    async def wait_for_user(self, step_name: str):
        upload_logger.log_operation(f"等待用户操作: {step_name}", level='info')
        if not self.debug_mode:
            return
        print(f"\n{'='*50}")
        print(f"调试模式: 等待手动操作 - {step_name}")
        print("请手动完成操作，然后按回车继续...")
        print(f"{'='*50}\n")
        input()

    async def upload_single_product(self, json_path: str, browser: DouyinBrowser) -> Dict:
        product_name = Path(json_path).parent.name
        
        print(f"\n{'='*50}")
        print(f"开始上传商品: {json_path}")
        print(f"调试模式: {'开启' if self.debug_mode else '关闭'}")
        print(f"{'='*50}")
        
        upload_logger.log_upload_start(product_name, json_path)
        
        product_data = self._load_json(json_path)
        if not product_data:
            error_msg = '无法读取JSON文件'
            upload_logger.log_upload_error(product_name, error_msg, json_path)
            upload_logger.save_upload_result(product_name, False, error=error_msg, json_path=json_path)
            return {'success': False, 'error': error_msg}
        
        for attempt in range(self.retry_times):
            try:
                await self._upload_product(browser, product_data)
                
                title = product_data.get('title', '')
                final_price = config_manager.calculate_price(product_data.get('price', 0))
                
                upload_logger.log_upload_success(product_name, title, final_price)
                upload_logger.save_upload_result(
                    product_name, True, 
                    title=title, 
                    price=final_price, 
                    json_path=json_path
                )
                return {'success': True, 'product': title}
            except Exception as e:
                error_msg = f"上传尝试 {attempt + 1} 失败: {e}"
                print(error_msg)
                
                if attempt < self.retry_times - 1:
                    await asyncio.sleep(self.retry_delay / 1000)
                else:
                    screenshot_path = self._save_screenshot(browser, product_name, str(e))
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
            print(f"截图已保存: {screenshot_path}")
            upload_logger.log_operation("失败截图", {"path": str(screenshot_path), "error": error}, level='error')
            return str(screenshot_path)
        except Exception as e:
            print(f"保存截图失败: {e}")
            return ""

    FABRIC_ALIASES = {
        '莱赛尔': '莱赛尔纤维',
        '莱赛尔纤维': '莱赛尔纤维',
        '粘胶纤维': '粘胶纤维',
        '粘纤': '粘胶纤维',
        '聚酯纤维': '聚酯纤维',
        '聚酯': '聚酯纤维',
        '氨纶': '氨纶',
        '聚氨酯弹性纤维': '氨纶',
        '棉': '棉',
        '纯棉': '棉',
        '涤纶': '聚酯纤维',
        '莫代尔': '莫代尔',
        'Modal': '莫代尔',
        '竹纤维': '竹纤维',
        '麻': '麻',
        '亚麻': '麻',
    }

    def _normalize_fabric_name(self, name: str) -> str:
        if not name:
            return ""
        name = name.split('(')[0].strip()
        for alias, standard in self.FABRIC_ALIASES.items():
            if alias in name:
                return standard
        return name

    async def _fill_fabric_composition(self, browser, fabric_list: list):
        if not fabric_list or len(fabric_list) == 0:
            print("没有面料数据")
            return
        
        await asyncio.sleep(0.5)
        
        fabric_count = len(fabric_list)
        
        try:
            fabric_section = browser.page.locator('[id="goodsEditScrollContainer-基础信息"]')
            
            fabric_tab = fabric_section.get_by_text("面料材质", exact=True)
            if await fabric_tab.count() > 0:
                await fabric_tab.click()
                print("已点击面料材质标签")
                await asyncio.sleep(1.5)
        except Exception as e:
            print(f"点击面料材质标签失败: {e}")
        
        for i, fabric_item in enumerate(fabric_list):
            if isinstance(fabric_item, dict):
                fabric_name = fabric_item.get('name', '')
                fabric_percent = fabric_item.get('percent')
            else:
                fabric_name = str(fabric_item)
                fabric_percent = None

            if not fabric_name:
                print(f"⚠️ 第{i+1}个面料名称为空")
                continue

            normalized_name = self._normalize_fabric_name(fabric_name)
            
            print(f"\n>>> 属性: 面料 -> {normalized_name} ({fabric_percent}%)")

            try:
                fabric_section = browser.page.locator('[id="goodsEditScrollContainer-基础信息"]')
                
                fabric_area = fabric_section.locator('[class*="measureContainer"], [class*="measureTemplate"]').filter(has_text="添加材质")
                
                if await fabric_area.count() == 0:
                    fabric_area = fabric_section.locator('[class*="measureContainer"], [class*="measureTemplate"]').filter(has_text="水洗标")
                
                if await fabric_area.count() == 0:
                    fabric_area = fabric_section.locator('[class*="measureContainer"], [class*="measureTemplate"]').filter(has_text="%")
                
                expected_count = i + 1
                for wait_attempt in range(10):
                    area_count = await fabric_area.count()
                    if area_count >= expected_count:
                        break
                    print(f"  等待面料区域出现... ({area_count}/{expected_count})")
                    await asyncio.sleep(0.5)
                
                area_count = await fabric_area.count()
                print(f"  找到 {area_count} 个面料区域")
                
                if area_count == 0:
                    print("  未找到面料区域")
                    continue
                
                current_area = fabric_area.nth(i) if i < area_count else fabric_area.last
                
                fabric_selector = current_area.locator('[id^="rc_select_"][type="search"]').first
                
                if await fabric_selector.count() == 0:
                    print("  未找到面料选择框")
                    continue
                
                sel_id = await fabric_selector.get_attribute('id')
                print(f"  使用选择框ID: {sel_id}")
                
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
                    print(f"  找到 {len(options)} 个下拉选项")
                    
                    selected = False
                    for option in options:
                        option_text = await option.text_content()
                        option_text = option_text.strip() if option_text else ""
                        print(f"    选项: {option_text}")
                        if normalized_name in option_text:
                            await option.click()
                            selected = True
                            await asyncio.sleep(0.3)
                            print(f"<<< 已选择: 面料 -> {normalized_name}")
                            break
                    
                    if not selected:
                        for option in options:
                            option_text = await option.text_content()
                            option_text = option_text.strip() if option_text else ""
                            for alias, standard in self.FABRIC_ALIASES.items():
                                if alias in option_text and standard == normalized_name:
                                    await option.click()
                                    selected = True
                                    await asyncio.sleep(0.3)
                                    print(f"<<< 已选择: 面料 -> {option_text}")
                                    break
                            if selected:
                                break
                    
                    if not selected and options:
                        print(f"  未找到精确匹配，选择第一个选项")
                        await options[0].click()
                        await asyncio.sleep(0.3)
                else:
                    print("  下拉框未出现，按Enter确认")
                    await browser.page.keyboard.press("Enter")
                    await asyncio.sleep(0.3)

                if fabric_percent is not None:
                    try:
                        percent_input = current_area.locator('input[type="text"]').first
                        if await percent_input.count() == 0:
                            percent_input = current_area.locator('input:not([type="search"])').first
                        
                        if await percent_input.count() > 0:
                            await percent_input.fill(str(fabric_percent))
                            print(f"<<< 已填写: 面料含量 -> {fabric_percent}%")
                        else:
                            percent_index = 2 + i
                            percent_input = browser.page.get_by_role("textbox", name="请输入").nth(percent_index)
                            if await percent_input.count() > 0:
                                await percent_input.fill(str(fabric_percent))
                                print(f"<<< 已填写: 面料含量 -> {fabric_percent}% (索引: {percent_index})")
                    except Exception as e:
                        print(f"填写面料含量失败: {e}")

                await asyncio.sleep(0.5)

                if i < fabric_count - 1:
                    try:
                        add_btn = browser.page.get_by_role("button", name="添加材质")
                        if await add_btn.count() > 0:
                            await add_btn.click()
                            print("已点击添加材质按钮")
                            await asyncio.sleep(2)
                        else:
                            print("未找到添加材质按钮")
                    except Exception as e:
                        print(f"添加材质失败: {e}")
                        
            except Exception as e:
                print(f"处理第{i+1}个面料失败: {e}")

    def _load_json(self, json_path: str) -> Optional[Dict]:
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"JSON读取错误: {e}")
            return None

    async def _upload_product(self, browser: DouyinBrowser, product: Dict):
        print(f"\n[1] 打开上传页面...")
        await browser.goto(self.upload_url)
        await browser.wait_for_load_state()
        await asyncio.sleep(3)
        await self.wait_for_user("页面加载完成")
        
        print(f"\n[2] 上传主图...")
        await self._upload_main_images(browser, product)
        
        print(f"\n[3] 填写标题...")
        await self._fill_title(browser, product)
        
        print(f"\n[4] 点击下一步（系统自动选择分类）...")
        await self._select_category(browser, product)
        
        print(f"\n[5] 填写属性...")
        await self._fill_attributes(browser, product)
        
        print(f"\n[6] 上传详情图...")
        
        await self.wait_for_user("开始上传详情图")
        
        await self._upload_detail_images(browser, product)
        
        print(f"\n[7] 设置 SKU...")
        await self._fill_skus(browser, product)
        
        await self.wait_for_user("SKU 设置完成")
        
        if not self.auto_publish:
            print("\n手动发布模式：已完成所有填写步骤，等待手动发布...")
            return
        
        print(f"\n[8] 发布商品...")
        await self._submit_product(browser)

    async def _upload_main_images(self, browser: DouyinBrowser, product: Dict):
        images_config = config_manager.get('images', {})
        max_main = images_config.get('max_main', 10)
        
        main_images = product.get('images', {}).get('main', [])[:max_main]
        if not main_images:
            print("警告: 没有主图")
            return
        
        image_paths = []
        for img in main_images:
            img_path = img.get('path', '')
            if img_path and Path(img_path).exists():
                image_paths.append(img_path)
        
        if not image_paths:
            print("警告: 主图文件不存在")
            return
        
        print(f"将上传 {len(image_paths)} 张主图:")
        for i, p in enumerate(image_paths, 1):
            print(f"  {i}. {Path(p).name}")
        
        await self.wait_for_user("开始上传主图")
        
        try:
            file_inputs = await browser.page.query_selector_all('input[type="file"]')
            print(f"找到 {len(file_inputs)} 个文件上传输入框")
            
            if file_inputs:
                await file_inputs[0].set_input_files(image_paths)
                print(f"主图已添加到上传队列，等待上传完成...")
                await asyncio.sleep(5)
            else:
                print("未找到文件上传输入框")
        except Exception as e:
            print(f"主图上传错误: {e}")
        
        await self.wait_for_user("主图上传完成")

    async def _fill_title(self, browser: DouyinBrowser, product: Dict):
        ocr_texts = get_ocr_texts_from_json(product)
        print(f"从JSON中提取了 {len(ocr_texts)} 条OCR文本")
        
        try:
            title = self.title_generator.generate_title(ocr_texts, product)
        except DoubanAPIError as e:
            raise Exception(f"标题生成失败: {e}")
        
        title = title[:60]
        
        print(f"生成的标题: {title}")
        
        try:
            title_input = browser.page.get_by_role("textbox", name="请输入2-60个字符（1-30个汉字）")
            await title_input.first.fill(title)
            actual_title = await title_input.first.input_value()
            print(f"<<< 已填写: 标题 -> {actual_title}")
            await asyncio.sleep(0.5)
            
            await browser.page.keyboard.press("Tab")
            print("标题输入框已失去焦点，等待系统响应...")
            await asyncio.sleep(3)
            
            print("标题处理完成，准备点击下一步")
                
        except Exception as e:
            print(f"标题填写错误: {e}")
        
        await self.wait_for_user("标题填写完成")

    async def _select_category(self, browser: DouyinBrowser, product: Dict):
        try:
            print("点击下一步按钮...")
            next_btn = browser.page.get_by_role("button", name="下一步")
            await next_btn.click()
            await asyncio.sleep(2)
            
            print("当前URL:", browser.page.url)
            
            current_url = browser.page.url
            if 'step' in current_url or 'category' in current_url or '/g/' in current_url:
                print("\n<<< 步骤: 已跳转到分类选择页面")
                
                try:
                    print("查找并点击无品牌选项...")
                    no_brand = browser.page.get_by_text("无品牌")
                    if await no_brand.count() > 0:
                        await no_brand.first.click()
                        print("<<< 已选择: 品牌 -> 无品牌")
                        await asyncio.sleep(1)
                except Exception as e:
                    print(f"选择无品牌失败: {e}")
                
                try:
                    print("再次点击下一步...")
                    next_btn2 = browser.page.get_by_role("button", name="下一步")
                    if await next_btn2.count() > 0:
                        await next_btn2.first.click()
                        await asyncio.sleep(2)
                        print("<<< 步骤: 已提交分类选择")
                except Exception as e:
                    print(f"提交分类失败: {e}")
            else:
                print(f"页面未跳转，可能已在分类页面，URL: {current_url}")
                
        except Exception as e:
            print(f"类目选择错误: {e}")
            raise

    async def _fill_attributes(self, browser: DouyinBrowser, product: Dict):
        dom = product.get('dom', {})
        attributes = dom.get('attributes', [])
        
        print(f"商品属性: {attributes}")
        
        try:
            for attr in attributes:
                key = attr.get('key', '')
                value = attr.get('value', '')
                print(f"\n>>> 属性: {key} -> {value}")
                
                if '厚度' in key and value:
                    try:
                        await browser.page.get_by_title(value).click()
                        print(f"<<< 已选择: {value}")
                        await asyncio.sleep(0.3)
                    except Exception as e:
                        print(f"⚠️ 选择厚度 '{value}' 失败: {e}")
                        if self.debug_mode:
                            print("请手动选择厚度后按回车继续...")
                            input()
                        else:
                            raise
                
                if '裤型' in key and value:
                    try:
                        await browser.page.get_by_text(value).click()
                        print(f"<<< 已选择: {value}")
                        await asyncio.sleep(0.3)
                    except Exception as e:
                        print(f"⚠️ 选择裤型 '{value}' 失败: {e}")
                        if self.debug_mode:
                            print("请手动选择裤型后按回车继续...")
                            input()
                        else:
                            raise
                
                if '裤长' in key and value:
                    try:
                        await browser.page.get_by_text(value).click()
                        print(f"<<< 已选择: {value}")
                        await asyncio.sleep(0.3)
                    except Exception as e:
                        print(f"⚠️ 选择裤长 '{value}' 失败: {e}")
                        if self.debug_mode:
                            print("请手动选择裤长后按回车继续...")
                            input()
                        else:
                            raise
                
                if '腰型' in key and value:
                    try:
                        await browser.page.get_by_text(value).click()
                        print(f"<<< 已选择: {value}")
                        await asyncio.sleep(0.3)
                    except Exception as e:
                        print(f"⚠️ 选择腰型 '{value}' 失败: {e}")
                        if self.debug_mode:
                            print("请手动选择腰型后按回车继续...")
                            input()
                        else:
                            raise
            
            sku = dom.get('sku', '')
            if sku:
                try:
                    await browser.page.get_by_role("textbox", name="请输入").nth(1).fill(sku)
                    print(f"<<< 已填写: 货号 -> {sku}")
                    await asyncio.sleep(0.3)
                except Exception as e:
                    print(f"填写货号失败: {e}")
            
            fabric = product.get('fabric', [])
            if not fabric:
                fabric = dom.get('fabric', [])
            
            if fabric:
                print(f"面料成分: {fabric}")
                try:
                    if isinstance(fabric, list) and len(fabric) > 0:
                        await self._fill_fabric_composition(browser, fabric)
                    else:
                        print(f"⚠️ 警告: 面料数据格式异常: {fabric}")
                        raise ValueError("面料数据格式异常，不是有效的列表")
                except Exception as e:
                    print(f"⚠️ 填写面料失败: {e}")
                    if self.debug_mode:
                        print("请手动选择面料后按回车继续...")
                        input()
                    else:
                        raise
            
            # 智能裁剪功能暂时关闭
            # try:
            #     crop_btn = browser.page.get_by_text("从1:1主图智能裁剪")
            #     if await crop_btn.count() > 0:
            #         await crop_btn.click()
            #         print("已点击智能裁剪按钮")
            #         await asyncio.sleep(2)
            # except Exception as e:
            #     print(f"智能裁剪失败: {e}")
            
            # 上传主图视频
            try:
                video_info = product.get('video', {})
                video_path = video_info.get('path', '')
                if video_path and Path(video_path).exists():
                    video_btn = browser.page.get_by_text("上传主图视频")
                    if await video_btn.count() > 0:
                        await video_btn.click()
                        await asyncio.sleep(0.5)
                        await video_btn.set_input_files([video_path])
                        print(f"已上传主图视频: {Path(video_path).name}")
                        await asyncio.sleep(2)
                    else:
                        print("未找到上传主图视频按钮")
                else:
                    print("没有主图视频或视频文件不存在")
            except Exception as e:
                print(f"上传主图视频失败: {e}")
                
        except Exception as e:
            print(f"属性填写错误: {e}")
        
        await self.wait_for_user("属性填写完成")

    async def _upload_detail_images(self, browser: DouyinBrowser, product: Dict):
        images_config = config_manager.get('images', {})
        max_detail = images_config.get('max_detail', 20)
        
        detail_images = product.get('images', {}).get('detail', [])[:max_detail]
        if not detail_images:
            print("警告: 没有详情图")
            return
        
        image_paths = []
        for img in detail_images:
            img_path = img.get('path', '')
            if img_path and Path(img_path).exists():
                image_paths.append(img_path)
            else:
                print(f"详情图文件不存在: {img_path}")
        
        if not image_paths:
            print("警告: 详情图文件不存在")
            return
        
        print(f"将上传 {len(image_paths)} 张详情图:")
        for i, p in enumerate(image_paths[:5], 1):
            print(f"  {i}. {Path(p).name}")
        if len(image_paths) > 5:
            print(f"  ... 还有 {len(image_paths) - 5} 张")
        
        await asyncio.sleep(1)
        
        try:
            detail_container = browser.page.locator('[id="goodsEditScrollContainer-图文信息"]')
            
            if await detail_container.count() > 0:
                file_input = detail_container.locator('input[type="file"]').first
                if await file_input.count() > 0:
                    await file_input.set_input_files(image_paths)
                    print(f"已上传 {len(image_paths)} 张详情图")
                    await asyncio.sleep(3)
                else:
                    print("未找到详情图上传input")
            else:
                print("未找到图文信息容器，尝试其他方式...")
                all_file_inputs = browser.page.locator('input[type="file"]').nth(1)
                await all_file_inputs.set_input_files(image_paths)
                print(f"已上传 {len(image_paths)} 张详情图")
                await asyncio.sleep(3)
                
            print("详情图上传完成")
        except Exception as e:
            print(f"详情图上传错误: {e}")
        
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
        
        if size_lower in ['xs', 's', 'm', 'l', 'xl', 'xxl', 'xxxl', 'xxxxl', '5xs', '4xs', '3xs', '2xs']:
            return "英码"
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
        final_price = config_manager.calculate_price(original_price)
        
        print(f"原价: ¥{original_price}, 售价: ¥{final_price}")
        
        colors = []
        sizes = product.get('sizes', [])
        
        color_attr = next((c for c in attributes if '颜色' in c.get('key', '')), None)
        if color_attr:
            colors = color_attr.get('value', '').split()
        
        if not colors:
            colors = ['默认']
        
        print(f"颜色: {colors}")
        print(f"尺码: {sizes}")
        
        size_type = self._detect_size_type(sizes)
        print(f"检测到尺码类型: {size_type}")
        
        try:
            for color in colors:
                try:
                    color_input = browser.page.locator('[id="skuValue-颜色分类"]').get_by_role("textbox")
                    await color_input.fill(color.strip())
                    print(f"填写颜色: {color}")
                    await asyncio.sleep(0.3)
                    
                    confirm_btn = browser.page.get_by_role("button", name="确定")
                    if await confirm_btn.count() > 0:
                        await confirm_btn.first.click()
                        print(f"已确认颜色: {color}")
                        await asyncio.sleep(0.5)
                except Exception as e:
                    print(f"填写颜色失败: {e}")
            
            try:
                size_wrapper = browser.page.locator('[id="skuValue-尺码大小"] .ecom-g-cascader-multiple-wrapper')
                if await size_wrapper.count() > 0:
                    await size_wrapper.click()
                    print("打开尺码选择器")
                    await asyncio.sleep(1)
                    
                    try:
                        size_type_btn = browser.page.get_by_role("menuitem", name=size_type)
                        if await size_type_btn.count() > 0:
                            await size_type_btn.click()
                            print(f"<<< 已选择: 尺码类型 -> {size_type}")
                            await asyncio.sleep(0.5)
                    except Exception as e:
                        print(f"选择尺码类型失败: {e}")
                    
                    for size in sizes[:15]:
                        try:
                            menuitem = browser.page.get_by_role("menuitem", name=size, exact=True)
                            if await menuitem.count() > 0:
                                await menuitem.click()
                                print(f"选择尺码: {size}")
                        except:
                            try:
                                menuitem2 = browser.page.get_by_role("menuitem", name=size)
                                if await menuitem2.count() > 0:
                                    await menuitem2.first.click()
                                    print(f"选择尺码: {size}")
                            except:
                                print(f"未找到尺码: {size}")
                    
                    confirm_btn = browser.page.get_by_role("button", name="确定")
                    if await confirm_btn.count() > 0:
                        await confirm_btn.first.click()
                        print("确认尺码")
                        await asyncio.sleep(0.5)
            except Exception as e:
                print(f"设置尺码失败: {e}")
            
            default_stock = config_manager.get('upload.default_stock', 200)
            
            try:
                price_input = browser.page.get_by_placeholder("价格", exact=True)
                await price_input.fill(str(final_price))
                print(f"<<< 已填写: 价格 -> {final_price}")
                await asyncio.sleep(0.3)
            except Exception as e:
                print(f"填写价格失败: {e}")
            
            try:
                stock_input = browser.page.get_by_role("spinbutton", name="现货库存")
                await stock_input.fill(str(default_stock))
                print(f"<<< 已填写: 库存 -> {default_stock}")
                await asyncio.sleep(0.3)
            except Exception as e:
                print(f"填写库存失败: {e}")
            
            try:
                stock_type = browser.page.get_by_role("radio", name="付款减库存")
                if await stock_type.count() > 0:
                    await stock_type.check()
                    print("<<< 已选择: 库存类型 -> 付款减库存")
                    await asyncio.sleep(0.3)
            except Exception as e:
                print(f"设置库存类型失败: {e}")
                
        except Exception as e:
            print(f"SKU设置错误: {e}")
        
        await self.wait_for_user("SKU设置完成")

    async def _submit_product(self, browser: DouyinBrowser):
        try:
            submit_btn = browser.page.get_by_role("button", name="发布商品")
            if await submit_btn.count() > 0:
                await submit_btn.click()
                print("已点击发布商品按钮")
                await asyncio.sleep(5)
                print("商品发布请求已提交!")
            else:
                print("未找到发布按钮，可能需要先保存草稿")
        except Exception as e:
            print(f"发布错误: {e}")


if __name__ == '__main__':
    import sys
    debug = '--debug' in sys.argv
    uploader = ProductUploader(debug_mode=debug)
    print(f"调试模式: {'开启' if debug else '关闭'}")
    print("请通过API调用上传功能")
