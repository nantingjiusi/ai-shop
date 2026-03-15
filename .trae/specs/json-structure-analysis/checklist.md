# 验证清单

以下是对 JSON 文件结构分析准确性的验证点：

- [x] **顶层字段验证**: 包含 title, shop_name, sku, sizes, price, url, scraped_at, main_count, detail_count, video_count, images, videos, dom, raw_html
- [x] **images.main 结构验证**: 每个主图包含 url, path, text_cn 三个字段
- [x] **images.detail 结构验证**: 每个详情图包含 url, path, text_cn 三个字段
- [x] **dom.attributes 验证**: 属性数组，每个元素包含 key 和 value
- [x] **dom.size_options 验证**: 尺码选项数组，包含 size 和 price
- [x] **dom.color_options 验证**: 颜色选项数组，包含 name, image, path
- [x] **dom.fabric 验证**: 面料成分数组，包含 name 和 percent
- [x] **数据来源验证**: 确认 API 提取、DOM 解析、图片下载、OCR 识别四个数据源
- [x] **文件结构验证**: 确认输出目录包含 info.json + 图片文件 + raw.html
- [x] **使用场景验证**: 确认上传器如何使用各个字段

所有验证点已通过代码审查确认。
