# Checklist

## 数据库层
- [ ] `wash_label_cache` 表已创建，包含 template_id, fabric_text, image_path, created_at 字段
- [ ] `wash_label_cache` 表有 UNIQUE(template_id, fabric_text) 约束
- [ ] `WashLabelCacheDAO` 实现 list_all, get_by_key, create, delete, clear, exists 方法
- [ ] `_format_fabric_text()` 函数正确处理标准面料数组
- [ ] `_format_fabric_text()` 函数正确处理含空 percent 的情况（用100-已知整数和计算其他）
- [ ] `_format_fabric_text()` 函数正确处理空数组/null

## 后端 API
- [ ] GET /api/wash-label/strategy 返回策略配置（无配置时返回空数组）
- [ ] PUT /api/wash-label/strategy 正确保存策略到 config 表
- [ ] GET /api/wash-label/cache 返回缓存列表（含 template_name 联表信息）
- [ ] DELETE /api/wash-label/cache/{id} 正确删除单条记录
- [ ] DELETE /api/wash-label/cache 清空全部缓存
- [ ] POST /api/wash-label/generate-with-fabric 根据模板+面料生成图片并缓存

## 采集流程集成
- [ ] on_scrape_success 回调中调用 generate_for_json
- [ ] generate_for_json 正确读取 info.json 中的 fabric 数据
- [ ] generate_for_json 正确执行策略匹配逻辑
- [ ] 策略匹配按顺序执行，第一个匹配成功即返回
- [ ] 缓存命中时直接返回已有图片路径，不重新生成
- [ ] 缓存未命中时生成新图片并写入缓存
- [ ] 生成的图片路径正确回写到 info.json 的 wash_label_image 字段

## 前端策略配置
- [ ] 策略列表按顺序展示
- [ ] keyword 类型策略可输入多个关键词（逗号分隔）
- [ ] fallback 类型策略只选模板无关键词
- [ ] 模板下拉可选中已有的 wash_label_templates
- [ ] 支持添加新策略项
- [ ] 支持编辑已有策略项
- [ ] 支持删除策略项
- [ ] 策略变更后保存到后端

## 前端缓存管理
- [ ] 缓存列表展示 template_name, fabric_text, created_at
- [ ] 每条记录可单独删除
- [ ] 有清空全部缓存按钮
- [ ] 删除后列表即时更新

## 功能验证
- [ ] 测试：标题含"牛仔裤"匹配到对应模板
- [ ] 测试：标题含"T恤"匹配到 fallback
- [ ] 测试：相同面料+相同模板第二次不重新生成
- [ ] 测试：面料 "聚酯纤维95% 氨纶5%" 格式化正确
