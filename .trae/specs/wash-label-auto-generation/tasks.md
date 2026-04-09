# Tasks

## 任务1: 数据库层
- [x] 1.1: 在 `database.py` 的 `_init_database()` 中添加 `wash_label_cache` 表（id, template_id, fabric_text, image_path, created_at，UNIQUE(template_id, fabric_text)）
- [x] 1.2: 在 `database.py` 中添加 `WashLabelCacheDAO`（list_all, get_by_key, create, delete, clear, exists）
- [x] 1.3: 添加面料格式化辅助函数 `_format_fabric_text(fabric_list)` → 返回 "棉50% 聚酯纤维50%" 格式字符串，按 percent 降序，percent 为空的成分用 100-已知整数和 计算"其他"占比

## 任务2: 后端 API 扩展
- [x] 2.1: 在 `routes/wash_label.py` 中新增策略相关接口：
  - `GET /api/wash-label/strategy` - 获取策略配置
  - `PUT /api/wash-label/strategy` - 更新策略配置
- [x] 2.2: 新增缓存相关接口：
  - `GET /api/wash-label/cache` - 列出缓存记录
  - `DELETE /api/wash-label/cache/{id}` - 删除单条
  - `DELETE /api/wash-label/cache` - 清空全部
- [x] 2.3: 新增 `POST /api/wash-label/generate-with-fabric` - 根据模板ID+面料生成水洗标

## 任务3: 采集流程集成
- [x] 3.1: 在 `routes/wash_label.py` 新增 `_generate_for_info_json(json_path)` 函数：
  - 读取 info.json
  - 从 config 获取策略链，执行匹配逻辑
  - 格式化面料文本
  - 检查缓存 → 命中则直接返回路径
  - 未命中则生成图片，存入缓存，返回路径
  - 将路径写入 info.json 的 `wash_label_image` 字段
- [x] 3.2: 在 `main.py` 的两处 `on_scrape_success` 回调中调用 `_generate_for_info_json`
- [x] 3.3: 确保仅在采集完全成功（所有图片下载完）后才触发

## 任务4: 前端策略配置面板
- [x] 4.1: 新增 `WashLabelStrategyPanel.vue`（Tab 切换：策略配置 + 缓存管理）
- [x] 4.2: 展示策略列表（按顺序），支持添加/删除策略项
- [x] 4.3: 添加/编辑策略项（keyword 类型：关键词输入 + 模板下拉；fallback 类型：模板下拉）
- [x] 4.4: 展示缓存记录列表（template_name, fabric_text, created_at）
- [x] 4.5: 删除单条缓存和清空全部缓存功能
- [x] 4.6: 在 App.vue 导航中添加"水洗标策略"入口

## 任务5: 测试与验证
- [ ] 5.1: 手动测试策略匹配（keyword 匹配、fallback、兜底）
- [ ] 5.2: 手动测试面料格式化（标准/空值/含空 percent）
- [ ] 5.3: 手动测试缓存复用（相同模板+面料不重复生成）
- [ ] 5.4: 验证采集后自动生成流程正确触发

## Task Dependencies
- 任务2 依赖 任务1（需要 WashLabelCacheDAO）
- 任务3 依赖 任务2（需要 API 接口）
- 任务4 依赖 任务1 和 任务2（需要 DAO 和 API）
