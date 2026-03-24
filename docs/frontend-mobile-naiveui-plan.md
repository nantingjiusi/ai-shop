# 前端移动端适配与 UI 统一改造计划（Markdown 版）

## 摘要
目标是把当前前端改造成可用的响应式界面，并统一到 Naive UI 组件体系，避免现有页面中自定义样式、原生表单、Tailwind 混搭导致的移动端体验不稳定、视觉不一致和维护成本高的问题。

本次计划分两条主线并行推进：
- 移动端适配：让手机和平板可正常使用
- UI 统一：将现有页面中的原生控件和自定义交互逐步替换为 Naive UI 组件

默认约束：
- 不改后端接口
- 不改业务逻辑
- 不新增独立移动端站点
- 保持桌面端功能完整

## 关键改动

### 1. 全局布局重构
涉及：
- `E:\code\ai-shop\douyin_uploader\frontend\src\App.vue`

改造内容：
- 桌面端保留左侧导航 + 右侧内容区
- 移动端改为顶部栏 + 抽屉菜单
- 当前页面标题、主操作入口放入顶部栏
- 菜单切换统一使用 Naive UI：
  - `n-layout`
  - `n-layout-sider`
  - `n-drawer`
  - `n-menu`
  - `n-button`
- 统一页面容器宽度、间距、滚动区域和安全区内边距

目标结果：
- 手机端不会出现左侧菜单挤压正文
- 导航切换方式统一
- 全局页面结构具备响应式基础

### 2. 全局 UI 组件体系统一为 Naive UI
这是新增的明确优化项，作为全局规范执行。

原则：
- 所有新改 UI 统一优先使用 Naive UI
- 现有核心页面中的原生控件逐步替换为 Naive UI
- 不再继续混用“原生表单 + Tailwind 按钮 + 局部自定义弹窗”的方式

统一组件范围：
- 输入类：
  - `n-input`
  - `n-input-number`
  - `n-select`
  - `n-switch`
  - `n-checkbox`
  - `n-radio`
- 布局类：
  - `n-space`
  - `n-grid`
  - `n-card`
  - `n-tabs`
  - `n-collapse`
- 反馈类：
  - `n-alert`
  - `n-message-provider`
  - `n-notification-provider`
  - `n-spin`
  - `n-empty`
- 数据展示类：
  - `n-data-table`
  - `n-statistic`
  - `n-tag`
  - `n-descriptions`
- 覆盖层：
  - `n-modal`
  - `n-drawer`
  - `n-popconfirm`

执行策略：
- 先替换当前要做适配的页面
- 保留 Tailwind 只用于间距、布局、少量响应式类
- 不再新增纯原生 `input/select/button/textarea` 作为主交互控件

目标结果：
- 视觉一致性提升
- 小屏交互更稳定
- 后续维护时不需要同时兼顾多套风格和行为

### 3. 商品爬取页移动端适配
涉及：
- `E:\code\ai-shop\douyin_uploader\frontend\src\components\ScrapePanel.vue`

改造内容：
- 所有表单区块改为 Naive UI 表单结构：
  - `n-form`
  - `n-form-item`
  - `n-input`
  - `n-select`
  - `n-switch`
  - `n-button`
- “链接输入 / 文件输入 / 商家选择 / 输出目录 / 日期筛选 / 操作按钮”按移动端单列堆叠
- 日志区改为独立卡片，移动端限制高度并支持滚动
- 按钮区改为：
  - 桌面端横排
  - 手机端纵排或双列
- 保留“记住上次选择的商家”逻辑
- 长路径、长链接、日志文本支持换行或滚动，不撑破布局

目标结果：
- 手机端可完整执行采集操作
- 不需要缩放页面才能点击控件
- 日志可读且不影响主操作

### 4. 工作看板页重排
涉及：
- `E:\code\ai-shop\douyin_uploader\frontend\src\components\WorkBoardPanel.vue`
- `E:\code\ai-shop\douyin_uploader\frontend\src\components\WorkBoardConfigPanel.vue`

改造内容：
- Todo 区块桌面端放左侧，移动端改为顶部卡片
- 看板指标区域改为 Naive UI 卡片和统计组件：
  - `n-card`
  - `n-statistic`
  - `n-grid`
- 配置页改成 Naive UI 表单编辑页：
  - 标题
  - 副标题
  - Todo 列表
- Todo 列表移动端优先展示，不再横向占据主布局
- 数据卡片在移动端改为 1 列或 2 列自适应

目标结果：
- 看板在手机上可读
- Todo 不遮挡主内容
- 配置页结构清晰，不再出现空白或错位

### 5. 配置管理页适配与 Naive 化
涉及：
- `E:\code\ai-shop\douyin_uploader\frontend\src\components\ConfigPanel.vue`

改造内容：
- 全部表单区块统一改成 Naive UI 表单
- 数量限制、豆包配置、扫码登录、上传配置分块改为 `n-card`
- 使用：
  - `n-input-number`
  - `n-input`
  - `n-switch`
  - `n-button`
  - `n-alert`
- 移动端所有双列区块降为单列
- “保存数量限制”等操作按钮固定在各自卡片底部，避免小屏被挤到不可见位置

目标结果：
- 配置页在手机端可完整编辑
- 表单布局不溢出
- UI 风格与其他页面统一

### 6. 商品管理页移动端重构
涉及：
- `E:\code\ai-shop\douyin_uploader\frontend\src\components\ProductManagerPanel.vue`

改造内容：
- 桌面端继续使用表格
- 移动端切换为卡片列表，不强行显示完整表格
- 卡片中展示核心字段：
  - `id`
  - 标题
  - 商家
  - 抖音商品ID
  - 状态
  - 更新时间
- 操作按钮统一为 Naive UI：
  - `n-button`
  - `n-popconfirm`
- 筛选区改为顶部折叠卡片或简化表单
- 详情展示统一为 Naive UI 描述区或模态框

目标结果：
- 手机端可以正常浏览和操作商品
- 不需要横向拖动大表格
- 删除、复制、查看详情等动作保持可用

### 7. 商家管理页适配
涉及：
- `E:\code\ai-shop\douyin_uploader\frontend\src\components\ShopManagerPanel.vue`

改造内容：
- 商家列表和编辑表单改为响应式布局
- 长提示词、长属性配置、测试区改为单列排列
- 使用 Naive UI 组件重构表单和操作按钮
- 测试区和说明区改成卡片，避免移动端文字堆叠

目标结果：
- 手机端可完成商家配置查看和编辑
- 表单区不会横向溢出

### 8. 通知、弹窗、日志与反馈统一
涉及全局前端页面

改造内容：
- 全局挂好：
  - `n-message-provider`
  - `n-notification-provider`
  - `n-dialog-provider`
- 统一消息提示调用方式，不再混用原生 `alert/confirm`
- 删除/危险操作统一改用 `n-popconfirm` 或 `n-dialog`
- 错误提示、采集告警、上传失败统一走 Naive UI 通知链路
- 日志区统一样式，使用卡片或滚动容器包裹

目标结果：
- 移动端弹层尺寸可控
- 不再出现某些页面因为 provider 缺失直接空白
- 整体交互反馈风格统一

## 实施顺序
按风险和收益排序，分 4 批完成：

### 第一批：全局基础
- `App.vue`
- 全局 provider
- 顶部栏 / 抽屉菜单
- 页面容器与响应式基础规则

### 第二批：高频操作页
- `ScrapePanel.vue`
- `WorkBoardPanel.vue`
- `WorkBoardConfigPanel.vue`

### 第三批：配置与管理页
- `ConfigPanel.vue`
- `ShopManagerPanel.vue`

### 第四批：复杂数据页
- `ProductManagerPanel.vue`

执行要求：
- 每批完成后都要构建验证
- 每批完成后都要做手机宽度手工检查
- 不允许先全量改完再统一排错

## 测试计划

### 视口验证
至少验证以下宽度：
- `390 x 844` 手机
- `768 x 1024` 平板
- `1280+` 桌面

### 页面检查项
逐页检查：
- 导航是否可打开/关闭
- 是否出现横向溢出
- 按钮是否能正常点击
- 表单是否能完整输入
- 日志区是否可滚动
- 弹窗是否超出屏幕

### 功能回归
重点验证：
- 商品爬取启动、停止、日志展示
- 商家选择缓存是否正常
- 配置保存是否正常
- 看板配置保存与展示是否正常
- 商品管理复制/删除/筛选是否正常
- 商家管理编辑和测试是否正常

### 构建与质量检查
每轮修改后执行：
- 前端构建：`npm run build`
- 编码检查：`UTF-8`
- BOM 检查：无 BOM
- 检查是否新增：
  - 重复问号占位
  - 替换字符
  - 中文乱码

## 默认假设
- 本次不做独立移动端路由
- 商品管理手机端采用卡片视图，而不是继续使用完整表格
- UI 统一以 Naive UI 为主，Tailwind 仅保留布局和响应式辅助作用
- 不调整后端接口结构
- 不做视觉重设计，只做结构重排、组件统一和可用性提升
