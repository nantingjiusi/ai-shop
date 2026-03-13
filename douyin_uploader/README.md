# 抖音小店自动上架系统

基于 17网 JSON 数据自动上架商品到抖音小店

## 技术栈

- **后端**: FastAPI + Playwright
- **前端**: Vue 3 + Tailwind CSS + Vite
- **浏览器自动化**: Playwright

## 快速开始

### 1. 安装 Python 依赖

```bash
cd douyin_uploader
pip install -r requirements.txt
```

### 2. 安装前端依赖并构建

```bash
cd frontend
npm install
npm run build
```

### 3. 启动服务

```bash
cd ..
python main.py
```

服务将在 http://localhost:8000 启动

### 4. 开发模式（可选）

如果想同时运行前端开发服务器和后端：

```bash
# 终端1: 启动后端
python main.py

# 终端2: 启动前端开发服务器
cd frontend
npm run dev
```

前端开发服务器运行在 http://localhost:3000

## 功能说明

### 配置管理
- 价格策略配置（百分比/固定金额加价）
- Cookie 登录凭证管理
- 上传参数配置

### 商品列表
- 查看 17网爬取的商品数据
- 搜索和筛选商品

### 上传任务
- 一键批量上架商品
- 实时进度监控
- 上传结果记录

## 配置说明

配置文件: `config.json`

```json
{
  "price_strategy": {
    "type": "percentage",  // 或 "fixed"
    "value": 30,           // 加价百分比或金额
    "min_profit": 5        // 最低利润
  },
  "cookies": "你的抖音Cookie",
  "upload": {
    "retry_times": 3,
    "delay_between_items": 3000
  }
}
```

## 注意事项

1. 首次使用需要扫码登录获取 Cookie
2. Cookie 可能会过期，需要定期刷新
3. 上传过程中保持浏览器窗口可见
4. 请遵守抖音平台规则，合理使用自动化工具
