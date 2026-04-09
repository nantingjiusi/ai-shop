# 水洗标自动生成功能规格

## Why
商品采集后需要为每个商品生成水洗标，目前需要手动操作。应实现：
1. 根据标题关键词自动匹配水洗标模板
2. 从采集的 JSON 中提取面料成分自动填充
3. 模板+面料完全相同时复用已有图片，避免重复生成
4. 生成结果记录到数据库

## What Changes

### 1. 数据库新增表
- `wash_label_cache`: 存储已生成的水洗标缓存
  - `id`, `template_id`, `fabric_text`(面料格式化文本), `image_path`, `created_at`
  - UNIQUE(template_id, fabric_text) 唯一约束

### 2. 模板选择策略配置
- 存储在数据库 `config` 表，键名 `wash_label.strategy`
- **输出路径配置**：存储在 `config` 表，键名 `wash_label.output_dir`，默认 `uploads/wash_labels`
- 结构为**有序策略链**，按顺序匹配：
  ```json
  {
    "output_dir": "uploads/wash_labels",
    "strategy_chain": [
      {
        "type": "keyword",
        "keywords": ["牛仔裤", "裤子", "休闲裤"],
        "template_id": 1
      },
      {
        "type": "keyword",
        "keywords": ["T恤", "短袖", "长袖"],
        "template_id": 2
      },
      {
        "type": "fallback",
        "template_id": 3
      }
    ]
  }
  ```
- 匹配逻辑：
  - 遍历策略链，第一个 keyword 匹配到则使用对应模板
  - 所有 keyword 未匹配 → 使用 fallback 兜底策略
  - 若 fallback 也无 → 返回 null（不生成）

### 3. 面料格式化
- 输入：`dom.fabric` 数组 `[{name: "聚酯纤维", percent: "95"}, {name: "氨纶", percent: "5"}]`
- 输出：格式化文本 `"聚酯纤维95% 氨纶5%"`（按 percent 降序排列，percent 为空则排最后）
- **含空百分比的计算规则**：
  - 遍历已知成分，累加已知 percent 的**整数和**（字符串相加，避免浮点精度问题）
  - 用 100 减去已知整数和，得到"其他"成分的 percent
  - 若"其他"成分 > 0，则显示为"其他{其他}%"，且排在最后
  - 若"其他"成分 ≤ 0（如已知成分加起来超过100），则不显示其他，保留原 percent 为空的项
  - 例1：棉50%，聚酯纤维（空）→ 已知整数和=50，其他=50 → "棉50% 聚酯纤维50%"
  - 例2：棉50%，氨纶5%，黏胶纤维（空）→ 已知整数和=55，其他=45 → "棉50% 氨纶5% 黏胶纤维45%"
  - 例3：棉50%，聚酯纤维50%（均无空）→ "棉50% 聚酯纤维50%"，无其他
  - 例4：棉50%，聚酯纤维55%（无空，但加起来=105>100）→ "棉50% 聚酯纤维55%"，不计算其他
- 存储时使用格式化后的文本作为缓存 key

### 4. 采集流程集成
- 采集完成后（`on_scrape_success` 回调中），对每个商品 JSON：
  1. 读取标题 + `dom.fabric`
  2. 根据策略匹配模板
  3. 若匹配到模板：
     - 检查 `wash_label_cache` 是否已有 (template_id + fabric_text) 相同的记录
     - 有 → 复用已有图片路径
     - 无 → 调用 `_generate_image()` 生成新图片，写入 `wash_label_cache`
  4. 将生成的 `wash_label_image_path` 回写到 info.json 中（可选，供后续使用）

### 5. API 接口
- `GET /api/wash-label/strategy` - 获取策略配置
- `PUT /api/wash-label/strategy` - 更新策略配置
- `GET /api/wash-label/cache` - 列出缓存记录
- `DELETE /api/wash-label/cache/{id}` - 删除单条缓存
- `DELETE /api/wash-label/cache` - 清空全部缓存

### 6. 前端配置面板
- 新增 `WashLabelStrategyPanel.vue`（或在现有面板中扩展 Tab）
- 功能：
  - 策略列表展示（可拖拽排序）
  - 添加/编辑/删除策略项
  - 支持 keyword 和 fallback 两种类型
  - 模板下拉选择（从 wash_label_templates 列表读取）
  - 缓存管理（查看/删除记录）

## Impact

### Affected specs
- 商品采集流程 (scraper_17zwd.py, main.py)
- 水洗标功能 (wash_label.py, WashLabelPanel.vue)

### Affected code
- `database.py`: 新增 `wash_label_cache` 表和 `WashLabelCacheDAO`
- `main.py`: 在采集成功回调中集成水洗标生成逻辑
- `routes/wash_label.py`: 新增策略和缓存相关接口
- `frontend/src/components/`: 新增/扩展策略配置面板

## Requirements

### Requirement: 策略匹配
系统 SHALL 根据配置的策略链自动为商品选择水洗标模板。

#### Scenario: keyword 匹配
- **GIVEN** 策略配置为 `[{"type":"keyword","keywords":["牛仔裤"],"template_id":1}]`
- **WHEN** 商品标题为 "男童牛仔裤 2024新款"
- **THEN** 匹配到 keyword "牛仔裤"，使用 template_id=1 的模板

#### Scenario: 多关键词任一匹配
- **GIVEN** 策略配置为 `[{"type":"keyword","keywords":["牛仔裤","休闲裤"],"template_id":1}]`
- **WHEN** 商品标题为 "休闲裤 男童"
- **THEN** 匹配到 keyword "休闲裤"，使用 template_id=1 的模板

#### Scenario: 无匹配使用 fallback
- **GIVEN** 策略配置为 `[{"type":"keyword","keywords":["T恤"],"template_id":1},{"type":"fallback","template_id":2}]`
- **WHEN** 商品标题为 "男童运动鞋"
- **THEN** keyword 未匹配，使用 fallback 策略 template_id=2

#### Scenario: 完全无策略
- **GIVEN** 策略为空数组，无 fallback
- **WHEN** 商品标题为任意标题
- **THEN** 不生成水洗标

### Requirement: 面料格式化
系统 SHALL 将 `dom.fabric` 数组格式化为可读文本用于缓存 key。

#### Scenario: 标准面料
- **WHEN** `dom.fabric` = `[{"name":"聚酯纤维","percent":"95"},{"name":"氨纶","percent":"5"}]`
- **THEN** 格式化为 `"聚酯纤维95% 氨纶5%"`
- **AND** 按 percent 降序排列

#### Scenario: 含空百分比 - 计算其他成分
- **WHEN** `dom.fabric` = `[{"name":"棉","percent":"50"},{"name":"聚酯纤维","percent":""}]`
- **THEN** 已知整数和=50，其他=100-50=50
- **AND** 格式化为 `"棉50% 聚酯纤维50%"`（按已知降序，其他排最后）

#### Scenario: 含多成分空百分比
- **WHEN** `dom.fabric` = `[{"name":"棉","percent":"50"},{"name":"氨纶","percent":"5"},{"name":"黏胶纤维","percent":""}]`
- **THEN** 已知整数和=55，其他=100-55=45
- **AND** 格式化为 `"棉50% 氨纶5% 黏胶纤维45%"`

#### Scenario: 空面料
- **WHEN** `dom.fabric` = `[]` 或 null
- **THEN** 格式化为空字符串 `""`

### Requirement: 缓存复用
系统 SHALL 在模板和面料文本完全相同时复用已有水洗标图片。

#### Scenario: 缓存命中
- **GIVEN** 已存在 (template_id=1, fabric_text="棉50% 聚酯纤维50%") 的缓存记录
- **WHEN** 新商品使用相同模板和面料
- **THEN** 直接复用已有图片路径，不重新生成

#### Scenario: 缓存未命中
- **GIVEN** 无匹配的缓存记录
- **WHEN** 新商品使用模板+面料
- **THEN** 生成新图片，存入缓存

### Requirement: 采集后自动生成
系统 SHALL 在商品采集成功后自动触发水洗标生成流程。

#### Scenario: 采集成功
- **WHEN** `on_scrape_success` 回调被触发
- **THEN** 系统读取该商品的 info.json
- **AND** 执行策略匹配 → 面料格式化 → 缓存检查/生成流程
- **AND** 将结果路径写入 info.json 的 `wash_label_image` 字段
