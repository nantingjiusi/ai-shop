# 引入内置小型数据库规格

## Why

当前系统使用 JSON 文件存储所有数据（配置、任务队列、已处理记录等），存在以下问题：
1. **并发问题**: 多个进程/线程同时读写 JSON 文件可能导致数据损坏
2. **查询效率**: JSON 文件不适合复杂查询，随着数据量增加性能下降
3. **数据一致性**: 没有事务支持，部分写入失败可能导致数据不一致
4. **扩展性**: 难以支持更复杂的数据关系和查询需求

引入内置小型数据库可以：
- 提供 ACID 事务支持，保证数据一致性
- 支持并发读写，提高系统稳定性
- 提供更高效的查询能力
- 为未来功能扩展打下基础

## What Changes

### 新增组件
- SQLite 数据库模块（Python 内置，无需额外依赖）
- 数据库迁移脚本
- 数据访问层 (DAO)

### 修改组件
- **BREAKING**: 任务队列存储从 JSON 改为数据库
- **BREAKING**: 配置存储从 JSON 改为数据库
- **BREAKING**: 已处理记录从 JSON 改为数据库
- 爬取器输出可选择同时写入数据库

### 数据迁移
- 启动时自动检测并迁移现有 JSON 数据到数据库
- 保留 JSON 文件作为备份

## Impact

- Affected specs: 任务队列管理、配置管理、数据持久化
- Affected code: 
  - `task_queue/__init__.py`
  - `config_manager.py`
  - `main.py` (API 端点)
  - `scraper_17zwd.py` (可选)

## ADDED Requirements

### Requirement: SQLite 数据库集成

The system SHALL provide a built-in SQLite database for data persistence.

#### Scenario: Database initialization
- **WHEN** the system starts
- **THEN** it SHALL check for database file existence
- **AND** create tables if they don't exist
- **AND** migrate existing JSON data if present

#### Scenario: Task queue persistence
- **WHEN** a task is added/updated/removed
- **THEN** the change SHALL be persisted to the database
- **AND** survive system restarts

#### Scenario: Configuration persistence
- **WHEN** configuration is updated
- **THEN** the change SHALL be persisted to the database
- **AND** be immediately available to all components

#### Scenario: Concurrent access
- **WHEN** multiple threads access the database
- **THEN** SQLite's built-in locking SHALL prevent data corruption

### Requirement: Data Migration

The system SHALL automatically migrate existing JSON data to the database.

#### Scenario: First startup with existing data
- **GIVEN** existing `config.json` and task queue JSON files
- **WHEN** the system starts for the first time with database
- **THEN** it SHALL import all data into SQLite
- **AND** create a `.migrated` marker file
- **AND** keep original JSON files as backup

### Requirement: Database Schema

The database SHALL have the following schema:

**Table: `config`**
- `key` (TEXT PRIMARY KEY): 配置键名
- `value` (TEXT): 配置值（JSON 序列化）
- `updated_at` (TIMESTAMP): 最后更新时间

**Table: `tasks`**
- `task_id` (TEXT PRIMARY KEY): 任务唯一标识 (shop_name_sku)
- `folder_path` (TEXT): 商品文件夹路径
- `folder_name` (TEXT): 文件夹名
- `shop_name` (TEXT): 店铺名
- `sku` (TEXT): SKU
- `title` (TEXT): 商品标题
- `price` (TEXT): 商品价格
- `status` (TEXT): 状态 (pending/processing/completed/failed)
- `retry_count` (INTEGER): 重试次数
- `error` (TEXT): 错误信息
- `created_at` (TIMESTAMP): 创建时间
- `started_at` (TIMESTAMP): 开始处理时间
- `completed_at` (TIMESTAMP): 完成时间
- `reset_at` (TIMESTAMP): 重置时间

**Table: `processed_tasks`**
- `task_id` (TEXT PRIMARY KEY): 任务唯一标识
- `folder_name` (TEXT): 文件夹名
- `shop_name` (TEXT): 店铺名
- `sku` (TEXT): SKU
- `title` (TEXT): 商品标题
- `completed_at` (TIMESTAMP): 完成时间

**Table: `upload_logs`** (可选扩展)
- `id` (INTEGER PRIMARY KEY AUTOINCREMENT)
- `task_id` (TEXT): 关联任务
- `product_name` (TEXT): 商品名
- `status` (TEXT): 状态 (success/failed)
- `message` (TEXT): 日志消息
- `created_at` (TIMESTAMP): 创建时间

## MODIFIED Requirements

### Requirement: Task Queue Manager

**Current**: 使用 JSON 文件存储
**Modified**: 使用 SQLite 数据库存储

#### Scenario: System restart recovery
- **GIVEN** system was restarted while tasks were processing
- **WHEN** the system starts
- **THEN** all processing tasks SHALL be reset to pending status
- **AND** be available for reprocessing

### Requirement: Configuration Manager

**Current**: 使用 `config.json` 文件
**Modified**: 使用 SQLite 数据库

#### Scenario: Configuration access
- **WHEN** any component reads configuration
- **THEN** it SHALL read from the database
- **AND** maintain the same API interface

## REMOVED Requirements

### Requirement: JSON File Storage
**Reason**: Replaced by SQLite database
**Migration**: Data automatically migrated on first startup

## Technical Considerations

### Why SQLite?
1. **零配置**: Python 内置，无需安装额外服务
2. **单文件**: 数据存储在单个 `.db` 文件中，易于备份和迁移
3. **足够性能**: 对于本系统的数据量完全足够
4. **ACID**: 完整的事务支持
5. **并发**: 支持多线程读写（通过锁机制）

### Alternative Options Considered
- **PostgreSQL/MySQL**: 过重，需要独立服务
- **MongoDB**: 需要额外安装，不适合小型应用
- **LevelDB/RocksDB**: 键值存储，查询能力有限

### Migration Strategy
1. 启动时检查 `.migrated` 文件
2. 如果不存在，读取所有 JSON 文件
3. 将数据插入 SQLite
4. 创建 `.migrated` 标记
5. 保留原 JSON 作为备份

### Rollback Plan
- 保留 JSON 文件备份
- 提供导出脚本可以从数据库导出回 JSON
