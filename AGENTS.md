# AGENTS.md

## Hard Rules

1. All edited text files must be saved as `UTF-8` without BOM.
2. Chinese text must remain Chinese. Do not replace Chinese with:
   - `?`
   - mojibake / garbled text
   - ASCII placeholders
   - English temporary text unless the file was already English-only
3. Before finishing any edit that touches Chinese strings, verify:
   - file encoding is `UTF-8`
   - file has no BOM
   - no newly introduced repeated question marks or obvious garbled Chinese remains
4. Do not claim a fix is complete until the file is re-read from disk and checked.
5. For scraper/log text, preserve readable Chinese in:
   - logs
   - regex literals containing Chinese words
   - comments
   - exception messages
6. This repository has had repeated corruption where Chinese UI text was overwritten with question marks. Treat that as a release-blocking defect:
   - do not bulk-rewrite Chinese-heavy files through shell text replacement unless the file is re-opened and checked after write
   - prefer precise patches for Vue/Python/JSON files containing Chinese
   - if a file shows any question-mark corruption after an edit, keep fixing before doing anything else
7. Do not use `git checkout`, `git restore`, `git show > file`, or any other Git-based file overwrite/recovery on user work files unless the user explicitly approves it first.
8. If Git is used with user approval to inspect history, do not write historical content back into workspace files through shell redirection. Prefer explicit UTF-8 writes and re-open the file for verification.
9. Any command or tool usage that reads, writes, rewrites, patches, creates, appends, or otherwise touches repository text files must preserve `UTF-8` semantics end to end.
10. Any text file write must be performed as `UTF-8` without BOM. Do not rely on shell defaults, console code pages, locale defaults, redirected command output, or editor defaults for encoding.
11. Before any file-touching command that could implicitly transcode text, stop and choose an explicitly `UTF-8`-safe method instead.
12. If a file already contains mojibake or garbled Chinese, do not spread that corruption to new lines or helper code while making unrelated changes.
13. For Chinese-heavy files, prefer precise in-place patches over bulk rewriting the whole file into memory unless explicitly required for a targeted repair.

## Project Stack

- **Frontend**: Vue 3 + Vite + Naive UI
- **Backend**: Python FastAPI
- **Database**: SQLite

## Frontend Rules (Vue 3 + Vite + Naive UI)

1. 所有 Vue 组件使用 `<script setup>` 语法。
2. 使用 Naive UI 组件库时，组件名以 `N` 开头，如 `NButton`、`NCard`、`NSelect`。
3. 样式使用 `scoped` 属性避免污染全局样式。
4. 中文字符串直接写在模板和脚本中，不使用 `{{ $t('xxx') }}` 或 i18n 除非项目已配置国际化。
5. Vue 文件保存为 `UTF-8` 无 BOM。
6. **前后端必须闭合**：每个 API 功能必须有对应的前端组件支持，包括但不限于：
   - API 有参数，前端必须有对应的输入控件
   - API 有多种模式（如无头模式），前端必须有切换开关
   - API 返回状态，前端必须显示
   - 禁止出现后端有功能但前端没有入口或配置的情况

## Backend Rules (Python FastAPI)

1. **禁止把全部代码堆在 `main.py`**。按功能拆分到独立文件：
   - API 路由 → `routes/xxx.py`
   - 数据模型 → `models/xxx.py`
   - 工具函数 → `utils/xxx.py`
   - 数据库操作 → `database/xxx.py`
   - scraper 逻辑 → `scraper_17zwd.py` 等独立文件
2. `main.py` 只保留应用入口、路由注册、中间件配置、全局状态初始化。
3. 新增功能先考虑是否已有相似模块，避免重复代码。
4. Python 文件保存为 `UTF-8` 无 BOM。

## Encoding Rules

1. **禁止出现任何 unicode 转义序列**（如 `\u5546`、`\u94fa`），所有中文必须以实际字符形式存在。
2. **禁止出现 mojibake 乱码**（如 `缂`、`鍐`、`濮`、`绗` 等字符是乱码标志）。
3. 所有文本文件必须是 `UTF-8` 无 BOM 编码。
4. 搜索文件时用正则 `\uXXXX` 检查是否遗漏转义序列。
5. 写入文件时必须显式指定 `encoding='utf-8'`。

## Required Verification

After editing files with Chinese text, run all of the following:

1. Encoding check — 确认文件为 `UTF-8` 无 BOM
2. BOM check — 文件开头无 `\xef\xbb\xbf`
3. Search for repeated question marks and common mojibake in edited files
4. Syntax check if the file is code
5. Confirm any file-touching command in this turn used an explicitly UTF-8-safe path

## 并发配置规则

所有并发相关配置必须存储到数据库 `config` 表，使用 `ConfigDAO`：

```python
from database import ConfigDAO

# 读取
max_workers = ConfigDAO.get("scraper.concurrent_workers", 3)

# 写入
ConfigDAO.set("scraper.concurrent_workers", 3)
ConfigDAO.set("upload.concurrent_workers", 2)
```

配置项：
| 配置键 | 默认值 | 说明 |
|--------|--------|------|
| `scraper.concurrent_workers` | 3 | 采集并发数 |
| `upload.concurrent_workers` | 2 | 上传并发数 |

## Response Rule

If any of the above checks fail, report failure directly and continue fixing. Do not say it is done.