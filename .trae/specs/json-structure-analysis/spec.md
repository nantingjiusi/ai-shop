# 爬取商品 JSON 文件结构分析

## 概述

爬取器 (`scraper_17zwd.py`) 从 17 网爬取商品信息后，会在输出目录中为每个商品创建一个文件夹，文件夹内包含：
- `info.json` - 商品元数据和结构信息
- `main_*.jpg/png` - 主图文件
- `detail_*.jpg/png` - 详情图文件
- `video_*.mp4` - 视频文件（如果有）
- `color_*.jpg/png` - 颜色分类图片
- `raw.html` - 原始 HTML 快照

## info.json 完整结构

```json
{
  "title": "商品标题",
  "shop_name": "店铺名称",
  "sku": "货号/款号",
  "sizes": ["S", "M", "L", "XL"],
  "price": "59.00",
  "url": "https://xt.17zwd.com/item/123456",
  "scraped_at": "2024-03-15 10:30:00",
  "main_count": 5,
  "detail_count": 12,
  "video_count": 1,
  "images": {
    "main": [
      {
        "url": "https://.../image1.jpg",
        "path": "E:\\code\\ai-shop\\17zwd_output\\1_item_123\\main_1.jpg",
        "text_cn": "OCR 识别的中文文本"
      }
    ],
    "detail": [
      {
        "url": "https://.../image2.jpg",
        "path": "E:\\code\\ai-shop\\17zwd_output\\1_item_123\\detail_1.jpg",
        "text_cn": "OCR 识别的中文文本"
      }
    ]
  },
  "videos": [
    {
      "url": "https://.../video.mp4",
      "path": "E:\\code\\ai-shop\\17zwd_output\\1_item_123\\video_1.mp4"
    }
  ],
  "dom": {
    "attributes": [
      {"key": "厚度", "value": "常规"},
      {"key": "裤型", "value": "直筒"},
      {"key": "裤长", "value": "九分裤"},
      {"key": "腰型", "value": "中腰"},
      {"key": "货号", "value": "ABC123"}
    ],
    "size_options": [
      {"size": "S", "price": "59.00"},
      {"size": "M", "price": "59.00"},
      {"size": "L", "price": "59.00"}
    ],
    "color_options": [
      {
        "name": "黑色",
        "image": "https://.../black.jpg",
        "path": "E:\\code\\ai-shop\\17zwd_output\\1_item_123\\color_1.jpg"
      },
      {
        "name": "白色",
        "image": "https://.../white.jpg",
        "path": "E:\\code\\ai-shop\\17zwd_output\\1_item_123\\color_2.jpg"
      }
    ],
    "fabric": [
      {
        "name": "聚酯纤维",
        "percent": "95"
      },
      {
        "name": "氨纶",
        "percent": "5"
      }
    ],
    "wholesale_price": "59.00",
    "sku": "ABC123",
    "shop_name": "某某服饰"
  },
  "raw_html": "E:\\code\\ai-shop\\17zwd_output\\1_item_123\\raw.html"
}
```

## 字段详细说明

### 顶层字段

| 字段 | 类型 | 说明 | 来源 |
|------|------|------|------|
| `title` | string | 商品标题 | API + DOM |
| `shop_name` | string | 店铺名称 | API + DOM |
| `sku` | string | 货号/款号 | API + DOM |
| `sizes` | string[] | 尺码列表 | DOM 解析 |
| `price` | string | 批发价格 | API + DOM |
| `url` | string | 商品原始 URL | 输入参数 |
| `scraped_at` | string | 爬取时间戳 | 系统时间 |
| `main_count` | number | 主图数量 | 爬取统计 |
| `detail_count` | number | 详情图数量 | 爬取统计 |
| `video_count` | number | 视频数量 | 爬取统计 |
| `images` | object | 图片集合 | 下载生成 |
| `videos` | array | 视频文件列表 | 下载生成 |
| `dom` | object | DOM 解析数据 | DOM 快照 |
| `raw_html` | string | 原始 HTML 路径 | 文件保存 |

### images.main[] - 主图数组

每个主图对象包含：
- `url`: 图片原始 URL
- `path`: 本地绝对路径
- `text_cn`: OCR 识别的中文文本（用于 AI 标题生成）

### images.detail[] - 详情图数组

结构同主图，包含详情图片信息。

### dom.attributes[] - 商品属性数组

从页面 DOM 中提取的属性键值对，常见属性：
- 厚度（常规/薄款/加厚）
- 裤型（直筒/铅笔/阔腿）
- 裤长（九分/七分/全长）
- 腰型（高腰/中腰/低腰）
- 弹力（微弹/高弹/无弹）
- 面料（棉质感/牛仔/雪纺）

### dom.size_options[] - 尺码选项

包含每个尺码对应的价格信息：
```json
{"size": "M", "price": "59.00"}
```

### dom.color_options[] - 颜色选项

包含颜色名称和图片：
- `name`: 颜色名称（如：黑色、白色）
- `image`: 颜色图片 URL
- `path`: 下载的本地路径（如果有图片）

### dom.fabric[] - 面料成分

面料组成列表：
- `name`: 面料名称（如：聚酯纤维、棉、氨纶）
- `percent`: 百分比含量（如："95"、"5"）

## 数据来源

### 1. API 数据 (`_extract_product_info_via_api`)
- 调用 `https://xt.17zwd.com/api/item/{item_id}`
- 提取：title, shop_name, sku, price, sizes, color_options

### 2. DOM 快照 (`_save_dom_snapshot`)
- 通过 `page.evaluate()` 执行 JavaScript 提取
- 提取：attributes, size_options, fabric, wholesale_price

### 3. 图片下载
- 主图：从 `.index-introSwiper` 容器提取
- 详情图：从 `.index-goodsDetailInfoWrapper` 提取
- 颜色图：从颜色选择面板提取
- 视频：从 `<video>` 标签提取

### 4. OCR 识别
- 使用 pytesseract 对下载的图片进行文字识别
- 识别结果存储在 `images.*.text_cn` 字段

## 文件目录结构示例

```
17zwd_output/
├── 1_item_161466605/
│   ├── info.json
│   ├── main_1.jpg
│   ├── main_2.jpg
│   ├── main_3.jpg
│   ├── detail_1.jpg
│   ├── detail_2.jpg
│   ├── ...
│   ├── color_1.jpg
│   ├── color_2.jpg
│   ├── video_1.mp4
│   └── raw.html
├── 2_item_161466606/
│   └── ...
└── ...
```

## 在上传器中的使用

上传器 (`product_uploader.py`) 使用以下字段：

1. **主图上传**: `images.main[].path`
2. **详情图上传**: `images.detail[].path`
3. **标题生成**: `images.*.text_cn` → `title_generator.py`
4. **属性填写**: `dom.attributes[]`
5. **面料成分**: `dom.fabric[]`
6. **SKU 设置**: 
   - 颜色：`dom.color_options[]` 或 `color_options`
   - 尺码：`sizes`
   - 价格：通过 `price` 计算策略价
   - 货号：`dom.sku`
7. **视频上传**: `videos[].path`

## 注意事项

1. **路径绝对性**: 所有 `path` 字段都是绝对路径
2. **可选字段**: 
   - `videos` 可能为空数组
   - `dom.fabric` 可能为空数组
   - `text_cn` 可能为空字符串（OCR 失败或未启用）
3. **数据冗余**: `dom.sku` 和顶层 `sku` 可能重复，优先使用 API 数据
4. **图片扩展名**: 实际扩展名取决于原图，可能是 .jpg, .jpeg, .png
