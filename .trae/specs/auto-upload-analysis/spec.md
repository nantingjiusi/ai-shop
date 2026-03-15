# 自动上传功能详细分析

## 概述

自动上传功能通过后台 Worker 进程自动从任务队列中获取商品，使用 Playwright 浏览器自动化技术，将商品信息填写到抖音小店后台并发布。

## 系统架构

### 核心组件

```
┌─────────────────┐      ┌──────────────────┐      ┌─────────────────┐
│  Task Queue     │─────>│  Upload Worker   │─────>│  Product        │
│  (任务队列)      │      │  (上传工作进程)   │      │  Uploader       │
└─────────────────┘      └──────────────────┘      └─────────────────┘
                                                        │
                                                        v
                                                ┌─────────────────┐
                                                │  Douyin Browser │
                                                │  (抖音小店后台)  │
                                                └─────────────────┘
```

### 数据流

1. **爬取器** → 将商品文件夹路径添加到任务队列
2. **任务队列** → 存储待处理任务（`pending_tasks.json`）
3. **Worker 进程** → 轮询队列，获取任务
4. **ProductUploader** → 执行上传流程
5. **抖音小店** → 浏览器自动化填写表单

## 任务队列管理

### 文件结构

```
task_queue/
├── task_queue_data/
│   ├── pending_tasks.json    # 待处理任务
│   ├── processed_tasks.json  # 已处理任务（记录已上传商品）
│   └── failed_tasks.json     # 失败任务（重试 3 次后移除此队列）
└── __init__.py               # TaskQueueManager 实现
```

### 任务数据结构

**pending_tasks.json**:
```json
[
  {
    "task_id": "uuid-1234-5678",
    "folder_path": "E:\\code\\ai-shop\\17zwd_output\\1_item_161466605",
    "folder_name": "1_item_161466605",
    "status": "pending",
    "created_at": "2024-03-15T10:30:00",
    "retry_count": 0
  }
]
```

**processed_tasks.json**:
```json
{
  "1_item_161466605": "2024-03-15T10:35:00",
  "2_item_161466606": "2024-03-15T10:40:00"
}
```

### 核心方法

| 方法 | 功能 |
|------|------|
| `add_task(folder_path)` | 添加单个任务，检查是否已处理 |
| `get_next_task()` | 获取下一个待处理任务，标记为 processing |
| `mark_completed(task_id)` | 标记完成，移入已处理记录 |
| `mark_failed(task_id, error)` | 标记失败，重试计数，3 次后移入失败队列 |
| `is_processed(folder_path)` | 检查是否已处理（防重复） |
| `set_auto_upload(enabled)` | 启用/禁用自动上传 |

## Worker 进程实现

### 主循环逻辑 (`main.py:run_upload_worker`)

```python
def run_upload_worker():
    # 1. 初始化配置
    cookie_str = config_manager.get('cookies', '')
    headless = config_manager.get('upload.headless', False)
    auto_publish = config_manager.get('upload.auto_publish', False)
    
    while not stop_event.is_set():
        # 2. 检查自动上传是否启用
        if not manager.is_auto_upload_enabled():
            time.sleep(1)
            continue
        
        # 3. 获取下一个任务
        task = manager.get_next_task()
        if task is None:
            time.sleep(2)
            continue
        
        # 4. 执行上传（每个任务独立浏览器实例）
        async def do_upload():
            async with DouyinBrowser(headless=headless) as browser:
                await browser.set_cookies(cookie_str)
                uploader = ProductUploader(debug_mode=False, auto_publish=auto_publish)
                json_path = os.path.join(folder_path, "info.json")
                result = await uploader.upload_single_product(json_path, browser)
                return result
        
        result = asyncio.run(do_upload())
        
        # 5. 处理结果
        if result.get('success'):
            manager.mark_completed(task_id)
        elif result.get('pending'):
            # 手动发布模式，跳过
            manager.mark_completed(task_id)
        else:
            # 失败，记录错误
            manager.mark_failed(task_id, result.get('error'))
        
        time.sleep(2)  # 任务间隔
```

### 关键特性

1. **独立浏览器实例**: 每个任务创建新的浏览器上下文，避免状态污染
2. **重试机制**: 失败任务最多
3. **防重复处理**: 通过 `processed_tasks.json` 记录已处理商品
4. **可停止控制**: 通过 `upload_worker_stop_event` 控制进程停止
5. **后台轮询**: 持续轮询队列，无任务时等待

## 商品上传详细流程

### 完整步骤 (`product_uploader.py:_upload_product`)

```
1. 打开上传页面
   ↓
2. 上传主图 (1-10 张)
   ↓
3. 填写标题 (AI 生成)
   ↓
4. 点击下一步 (系统自动选择类目)
   ↓
5. 填写属性 (厚度/裤型/裤长/腰型/货号/面料/视频)
   ↓
6. 上传详情图 (清空已有 + 上传新图)
   ↓
7. 设置 SKU (颜色/尺码/价格/库存)
   ↓
8. 发布商品 (自动/手动模式)
```

### 1. 主图上传 (`_upload_main_images`)

**数据来源**: `product['images']['main'][]`

**实现逻辑**:
```python
# 1. 收集所有主图路径
image_paths = [img['path'] for img in main_images if Path(img['path']).exists()]

# 2. 找到文件上传输入框
file_inputs = await browser.page.query_selector_all('input[type="file"]')

# 3. 批量上传（Playwright 支持多文件）
await file_inputs[0].set_input_files(image_paths)

# 4. 等待上传完成
await asyncio.sleep(5)
```

**配置控制**: `config['images']['max_main']` (默认 10 张)

### 2. 标题填写 (`_fill_title`)

**数据来源**: OCR 识别文本 → 豆包 AI 生成

**实现逻辑**:
```python
# 1. 提取 OCR 文本
ocr_texts = get_ocr_texts_from_json(product)

# 2. AI 生成标题
title = title_generator.generate_title(ocr_texts, product)

# 3. 找到标题输入框（多重兜底策略）
candidates = [
    browser.page.get_by_role("textbox", name="请输入 1-60 个字符"),
    browser.page.get_by_placeholder("请输入 1-60 个字符"),
    browser.page.locator('textarea[maxlength="60"]'),
]

# 4. 填写并失去焦点触发验证
await title_input.fill(title)
await browser.page.keyboard.press("Tab")
await asyncio.sleep(3)  # 等待系统响应
```

**长度限制**: 60 字符（30 汉字）

### 3. 属性填写 (`_fill_attributes`)

**数据来源**: `product['dom']['attributes'][]`

**填写的属性**:
- 厚度（常规/薄款/加厚）
- 裤型（直筒/铅笔/阔腿）
- 裤长（九分/七分/全长）
- 腰型（高腰/中腰/低腰）
- 货号（SKU 编号）
- 面料成分（聚酯纤维/棉等）

**实现逻辑**:
```python
# 通用属性选择函数
async def _select_attr_value(label: str, value: str):
    # 1. 点击属性标签
    label_loc = browser.page.get_by_text(label)
    await label_loc.first.click()
    
    # 2. 点击属性值
    locators = [
        browser.page.get_by_text(value, exact=True),
        browser.page.get_by_title(value),
        browser.page.get_by_text(value)
    ]
    for loc in locators:
        if await loc.count() > 0:
            await loc.first.click()
            return True

# 遍历所有属性
for attr in attributes:
    key = attr['key']  # 如："厚度"
    value = attr['value']  # 如："常规"
    
    if '厚度' in key and value:
        await _select_attr_value('厚度', value)
```

**货号填写**:
```python
sku = dom.get('sku', '')
await browser.page.get_by_role("textbox", name="请输入").nth(1).fill(sku)
```

### 4. 面料成分填写 (`_fill_fabric_composition`)

**数据来源**: `product['dom']['fabric'][]`

```json
{
  "fabric": [
    {"name": "聚酯纤维", "percent": "95"},
    {"name": "氨纶", "percent": "5"}
  ]
}
```

**面料别名映射** (`FABRIC_ALIASES`):
```python
{
    "莱赛尔": "莱赛尔纤维",
    "粘纤": "粘胶纤维",
    "聚酯": "聚酯纤维",
    "纯棉": "棉",
    "Modal": "莫代尔",
    # ...
}
```

**实现逻辑**:
```python
# 1. 点击面料材质标签
fabric_tab = browser.page.get_by_text("面料材质", exact=True)
await fabric_tab.click()

# 2. 定位面料容器
fabric_block = browser.page.locator('[attr-field-id="面料材质"]')

# 3. 遍历每个面料成分
for i, fabric_item in enumerate(fabric_list):
    fabric_name = fabric_item['name']  # "聚酯纤维"
    fabric_percent = fabric_item['percent']  # "95"
    
    # 4. 标准化名称
    normalized_name = _normalize_fabric_name(fabric_name)
    
    # 5. 找到或添加面料行
    fabric_rows = fabric_block.locator("div:has(input[type='search'])")
    while len(fabric_rows) < i + 1:
        add_btn = browser.page.get_by_text("添加材质")
        await add_btn.click()
        await asyncio.sleep(1.5)
    
    # 6. 选择面料
    selector = fabric_rows.nth(i).locator("input[type='search']")
    await selector.click()
    await selector.fill(normalized_name)
    
    # 7. 等待下拉框并选择
    dropdown = browser.page.locator('.ecom-g-select-dropdown')
    options = await dropdown.locator('.ecom-g-select-item').all()
    for option in options:
        option_text = await option.text_content()
        if normalized_name in option_text:
            await option.click()
            break
    
    # 8. 填写百分比
    percent_input = fabric_rows.nth(i).locator("input[type='text']")
    await percent_input.fill(str(fabric_percent))
```

### 5. 详情图上传 (`_upload_detail_images`)

**数据来源**: `product['images']['detail'][]`

**实现逻辑**:
```python
# 1. 定位详情图容器
detail_container = browser.page.locator('[id="goodsEditScrollContainer-图文信息"]')

# 2. 清空已有详情图
delete_btns = detail_container.locator(".styles_iconDelete__y_88a")
while await delete_btns.count() > 0:
    await delete_btns.first.click()
    confirm = browser.page.get_by_text("确定").first
    await confirm.click()
    await asyncio.sleep(0.2)

# 3. 批量上传新图
label = detail_container.locator("label:has-text('上传图片')")
await label.set_input_files(image_paths)  # 支持多文件

# 4. 等待上传完成
await asyncio.sleep(3)
```

**配置控制**: `config['images']['max_detail']` (默认 20 张)

### 6. SKU 设置 (`_fill_skus`)

**数据来源**:
- 颜色：`product['dom']['color_options'][]`
- 尺码：`product['sizes'][]`
- 价格：通过价格策略计算
- 库存：`config['upload']['default_stock']`

#### 价格计算逻辑

```python
# 获取价格策略
percentage = config['price_strategy']['percentage']  # 200.0 (%)
fixed = config['price_strategy']['fixed']  # 10.0
min_profit = config['price_strategy']['min_profit']  # 50.0

# 计算售价
original_price = float(product['price'])  # 批发价
calc_price = original_price * (1 + percentage / 100) + fixed
min_price = original_price + min_profit

# 取较高者
if calc_price - original_price < min_profit:
    final_price = min_price
else:
    final_price = calc_price
```

#### 颜色设置实现

```python
# 1. 收集颜色选项
color_options = dom.get('color_options', [])
color_items = []
for item in color_options:
    if isinstance(item, dict):
        name = item.get('name')  # "黑色"
        image = item.get('path')  # 本地图片路径
    color_items.append({"name": name, "image": image})

# 2. 打开颜色选择器
create_picker = color_container.locator(".style_forCreate__c19CW .ecom-g-cascader-picker")
await create_picker.click()

# 3. 输入并选择颜色
input_loc = dropdown.locator("input.ecom-g-cascader-input")
await input_loc.fill(color_name)
menuitem = dropdown.get_by_role("menuitem", name=color_name, exact=True)
await menuitem.click()

# 4. 如果颜色不存在，创建新颜色
if not found:
    create_btn = dropdown.get_by_text("创建类型")
    await create_btn.click()
    name_input = browser.page.get_by_role("textbox", name="请输入规格值")
    await name_input.fill(color_name)
    add_icon = browser.page.locator(".styles_addSKUNameEdit__u7cgM > span > .icon")
    await add_icon.click()

# 5. 上传颜色图片（如果有）
if image_path and Path(image_path).exists():
    upload_input = row.locator("input[type='file']")
    await upload_input.set_input_files(image_path)
```

#### 尺码设置实现

```python
# 1. 检测尺码类型
size_type = _detect_size_type(sizes)  # "英码"/"欧码"/"中国码"等

# 2. 打开尺码选择器
size_wrapper = browser.page.locator('[id="skuValue-尺码大小"] .ecom-g-cascader-multiple-wrapper')
await size_wrapper.click()

# 3. 选择尺码类型
size_type_btn = browser.page.get_by_role("menuitem", name=size_type)
await size_type_btn.click()

# 4. 选择具体尺码
for size in sizes:
    menuitem = browser.page.get_by_role("menuitem", name=size, exact=True)
    await menuitem.click()

# 5. 确认选择
confirm_btn = browser.page.get_by_role("button", name="确定")
await confirm_btn.click()
```

#### 批量设置

```python
# 1. 填写价格
price_input = browser.page.get_by_placeholder("价格", exact=True)
await price_input.fill(str(final_price))

# 2. 填写库存
stock_input = browser.page.get_by_role("spinbutton", name="现货库存")
await stock_input.fill(str(default_stock))  # 200

# 3. 点击批量设置
batch_btn = browser.page.get_by_role("button", name="批量设置")
await batch_btn.click()

# 4. 设置库存类型
stock_type = browser.page.get_by_role("radio", name="付款减库存")
await stock_type.check()

# 5. 设置上下架状态
publish_radio = browser.page.get_by_role("radio", name="下架")
await publish_radio.check()
```

### 7. 发布商品 (`_submit_product`)

**自动发布模式**:
```python
if auto_publish:
    # 等待详情图上传完成
    wait_ms = config['upload']['detail_upload_wait_ms']  # 10000ms
    await asyncio.sleep(wait_ms / 1000)
    
    # 点击发布
    submit_btn = browser.page.get_by_role("button", name="发布商品")
    await submit_btn.click()
    await asyncio.sleep(5)
```

**手动发布模式**:
```python
if not auto_publish:
    return {"pending": True}  # 保持浏览器打开，等待手动操作
```

## API 端点

### 任务队列管理

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/task-queue/status` | GET | 获取队列状态 |
| `/api/task-queue/auto-upload` | POST | 启用/禁用自动上传 |
| `/api/task-queue/clear` | POST | 清空队列 |
| `/api/task-queue/reset-processed` | POST | 重置已处理记录 |
| `/api/task-queue/start-worker` | POST | 启动 Worker |
| `/api/task-queue/stop-worker` | POST | 停止 Worker |
| `/api/task-queue/processed-count` | GET | 获取已处理数量 |

### 上传控制

| 端点 | 方法 | 功能 |
|------|------|------|
| `/api/upload` | POST | 启动上传任务 |
| `/api/upload/status` | GET | 获取上传状态 |
| `/api/upload/stop` | POST | 停止上传 |
| `/api/upload/resume` | POST | 恢复上传 |

## 配置项

### 上传配置 (`config.json`)

```json
{
  "upload": {
    "retry_times": 3,              // 上传失败重试次数
    "retry_delay": 2000,           // 重试间隔 (ms)
    "delay_between_items": 3000,   // 商品间隔 (ms)
    "default_stock": 200,          // 默认库存
    "auto_publish": true,          // 自动发布
    "detail_upload_wait_ms": 10000, // 详情图上传后等待
    "auto_publish_wait_ms": 10000,  // 发布前等待
    "headless": false              // 无头模式
  },
  "images": {
    "max_main": 10,    // 最大主图数
    "max_detail": 50   // 最大详情图数
  },
  "price_strategy": {
    "percentage": 200,   // 加价百分比
    "fixed": 10,         // 固定加价
    "min_profit": 50     // 最低利润
  }
}
```

## 错误处理

### 重试机制

```python
for attempt in range(retry_times):
    try:
        result = await upload_single_product()
        if result['success']:
            break
    except Exception as e:
        if attempt < retry_times - 1:
            await asyncio.sleep(retry_delay / 1000)
        else:
            # 保存截图
            screenshot = _save_screenshot(browser, product_name, str(e))
            # 记录错误
            upload_logger.log_upload_error(product_name, str(e))
```

### 失败处理

1. **单次失败**: 记录错误，重试
2. **达到重试次数**: 保存截图，记录日志，标记任务失败
3. **Worker 异常**: 打印堆栈，继续处理下一个任务
4. **手动发布模式**: 跳过任务，不标记失败

## 调试模式

**开启方式**: `python main.py --debug`

**行为**:
- 每个步骤后暂停，等待手动操作
- 按回车键继续下一步
- 适合测试和排查问题

```python
async def wait_for_user(step_name: str):
    if not self.debug_mode:
        return
    
    print(f"\n调试模式：等待手动操作 - {step_name}")
    print("请手动完成操作，然后按回车继续...")
    input()
```

## 性能优化

1. **批量上传**: 主图和详情图使用多文件上传
2. **智能等待**: 使用 `asyncio.sleep()` 而非固定延迟
3. **防重复处理**: 已处理商品直接跳过
4. **独立浏览器**: 避免状态污染导致的错误
5. **错误恢复**: 属性填写失败自动重试一次

## 总结

自动上传功能通过以下机制实现高效、可靠的商品上架：

1. **任务队列**: 解耦爬取和上传，支持批量处理
2. **Worker 进程**: 后台持续运行，自动获取任务
3. **浏览器自动化**: Playwright 精确模拟人工操作
4. **智能填写**: AI 生成标题，自动识别属性
5. **错误处理**: 重试机制、失败记录、截图保存
6. **灵活配置**: 支持自动/手动发布、价格策略、库存设置

整个流程高度自动化，同时保留了手动干预的灵活性（调试模式、手动发布模式）。
