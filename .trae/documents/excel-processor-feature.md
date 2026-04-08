# 文档管理功能开发计划

## 需求概述
- 上传 Excel 文档
- 输入提示词（Prompt）
- 配置表头行、标题列、数据列
- 调用大模型逐条处理数据
- 结果写回 Excel
- 支持下载最终文档

## 实现步骤

### 后端 (main.py + 新文件 excel_processor.py)

1. **创建 `excel_processor.py`**
   - `read_excel(file_path, header_row)` - 读取 Excel，返回表头和数据
   - `write_excel(file_path, data, headers, output_path)` - 写入 Excel
   - `process_excel_data(data, prompt, douban_api_key, model)` - 调用 DoubanTitleGenerator 处理数据

2. **API 接口 (main.py)**
   - `POST /api/excel/upload` - 上传 Excel 文件，返回文件路径和预览数据
   - `POST /api/excel/process` - 处理 Excel 数据
     - 参数: `file_path`, `prompt`, `header_row`, `title_column`, `data_columns`
     - 调用大模型处理
     - 返回处理结果
   - `GET /api/excel/download/{file_id}` - 下载处理后的文件

3. **DoubanTitleGenerator 复用**
   - 复用现有的 `DoubanTitleGenerator.generate_title()` 方法

### 前端 (新建 ExcelProcessorPanel.vue)

1. **UI 组件**
   - 文件上传区域（拖拽或点击上传）
   - 预览区（显示上传的 Excel 前几行）
   - 配置表单：
     - 表头行号（默认1）
     - 标题列选择
     - 数据列选择（多选）
     - 提示词输入框
   - 处理按钮
   - 进度显示
   - 下载按钮

2. **Store (app.js)**
   - `uploadExcel(file)` - 上传文件
   - `processExcel(params)` - 处理数据
   - `downloadExcelResult(fileId)` - 下载结果

### 数据流
```
上传Excel → 读取预览 → 配置参数 → 输入提示词 → 逐条调用大模型 → 结果写回 → 生成新Excel → 下载
```

## 文件清单
- 后端新增: `excel_processor.py`
- 后端修改: `main.py` (添加 API)
- 前端新增: `ExcelProcessorPanel.vue`
- 前端修改: `app.js` (添加 store 方法)
