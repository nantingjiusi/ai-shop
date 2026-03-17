#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
SQLite Database Module
提供数据持久化存储，替代 JSON 文件
"""

import sqlite3
import json
import threading
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, List, Any

BASE_DIR = Path(__file__).parent.resolve()
DB_FILE = BASE_DIR / "data.db"
MIGRATION_MARKER = BASE_DIR / ".migrated"


class Database:
    """SQLite 数据库管理类"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self._local = threading.local()
        self._init_database()
    
    def _get_connection(self) -> sqlite3.Connection:
        """获取线程本地的数据库连接"""
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            self._local.connection = sqlite3.connect(str(DB_FILE), check_same_thread=False)
            self._local.connection.row_factory = sqlite3.Row
        return self._local.connection
    
    def _init_database(self):
        """初始化数据库，创建表结构"""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        # 配置表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 任务队列表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                folder_path TEXT NOT NULL,
                folder_name TEXT NOT NULL,
                shop_name TEXT,
                sku TEXT,
                title TEXT,
                price TEXT,
                status TEXT DEFAULT 'pending',
                retry_count INTEGER DEFAULT 0,
                error TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                reset_at TIMESTAMP
            )
        ''')
        
        # 已处理任务表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS processed_tasks (
                task_id TEXT PRIMARY KEY,
                folder_name TEXT NOT NULL,
                folder_path TEXT,
                shop_name TEXT,
                sku TEXT,
                title TEXT,
                completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 爬取记录表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scrape_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id TEXT,
                url TEXT,
                status TEXT,
                folder_path TEXT,
                error TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 上传记录表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS upload_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT,
                product_name TEXT,
                status TEXT,
                message TEXT,
                json_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # 商品管理表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shop_name TEXT,
                sku TEXT,
                title TEXT,
                douyin_title TEXT,
                url TEXT,
                douyin_url TEXT,
                folder_path TEXT,
                json_path TEXT UNIQUE,
                shop_profile_id TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 创建索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_upload_logs_task ON upload_logs(task_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_scrape_logs_item ON scrape_logs(item_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_products_updated ON products(updated_at)')
        
        # 迁移：添加缺失的列
        self._migrate_add_columns(cursor)
        
        conn.commit()
        print("[Database] 数据库初始化完成")
    
    def _migrate_add_columns(self, cursor):
        """迁移：添加缺失的列"""
        try:
            # 检查 processed_tasks 表是否有 folder_path 列
            cursor.execute("PRAGMA table_info(processed_tasks)")
            columns = [row[1] for row in cursor.fetchall()]
            if 'folder_path' not in columns:
                cursor.execute("ALTER TABLE processed_tasks ADD COLUMN folder_path TEXT")
                print("[Database] 已添加 folder_path 列到 processed_tasks 表")
        except Exception as e:
            print(f"[Database] 迁移列失败: {e}")

        try:
            cursor.execute("PRAGMA table_info(products)")
            columns = [row[1] for row in cursor.fetchall()]
            if columns and 'douyin_title' not in columns:
                cursor.execute("ALTER TABLE products ADD COLUMN douyin_title TEXT")
                print("[Database] 已添加 douyin_title 列到 products 表")
        except Exception as e:
            print(f"[Database] 迁移列失败(products): {e}")
    
    def execute(self, query: str, parameters: tuple = ()) -> sqlite3.Cursor:
        """执行 SQL 语句"""
        conn = self._get_connection()
        cursor = conn.execute(query, parameters)
        conn.commit()
        return cursor
    
    def fetchone(self, query: str, parameters: tuple = ()) -> Optional[Dict]:
        """查询单条记录"""
        conn = self._get_connection()
        cursor = conn.execute(query, parameters)
        row = cursor.fetchone()
        return dict(row) if row else None
    
    def fetchall(self, query: str, parameters: tuple = ()) -> List[Dict]:
        """查询多条记录"""
        conn = self._get_connection()
        cursor = conn.execute(query, parameters)
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
    
    def close(self):
        """关闭当前线程的数据库连接"""
        if hasattr(self._local, 'connection') and self._local.connection:
            self._local.connection.close()
            self._local.connection = None


# 全局数据库实例
db = Database()


# ============================================================================
# 配置相关操作
# ============================================================================

class ConfigDAO:
    """配置数据访问对象"""
    
    @staticmethod
    def get(key: str, default=None):
        """获取配置值"""
        row = db.fetchone("SELECT value FROM config WHERE key = ?", (key,))
        if row:
            try:
                return json.loads(row['value'])
            except:
                return row['value']
        return default
    
    @staticmethod
    def set(key: str, value):
        """设置配置值"""
        json_value = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
        db.execute(
            "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES (?, ?, ?)",
            (key, json_value, datetime.now().isoformat())
        )
    
    @staticmethod
    def get_all() -> Dict[str, Any]:
        """获取所有配置"""
        rows = db.fetchall("SELECT key, value FROM config")
        result = {}
        for row in rows:
            try:
                result[row['key']] = json.loads(row['value'])
            except:
                result[row['key']] = row['value']
        return result


# ============================================================================
# 任务队列相关操作
# ============================================================================

class TaskDAO:
    """任务数据访问对象"""
    
    @staticmethod
    def add_task(task: Dict) -> bool:
        """添加任务"""
        try:
            db.execute('''
                INSERT INTO tasks 
                (task_id, folder_path, folder_name, shop_name, sku, title, price, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                task['task_id'],
                task['folder_path'],
                task['folder_name'],
                task.get('shop_name', ''),
                task.get('sku', ''),
                task.get('title', ''),
                task.get('price', ''),
                task.get('status', 'pending'),
                task.get('created_at', datetime.now().isoformat())
            ))
            return True
        except sqlite3.IntegrityError:
            # 任务已存在
            return False
    
    @staticmethod
    def get_task(task_id: str) -> Optional[Dict]:
        """获取单个任务"""
        return db.fetchone("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
    
    @staticmethod
    def get_pending_tasks() -> List[Dict]:
        """获取所有待处理任务"""
        return db.fetchall(
            "SELECT * FROM tasks WHERE status = 'pending' ORDER BY created_at",
            ()
        )
    
    @staticmethod
    def get_all_tasks() -> List[Dict]:
        """获取所有任务"""
        return db.fetchall("SELECT * FROM tasks ORDER BY created_at")
    
    @staticmethod
    def update_status(task_id: str, status: str, error: str = None):
        """更新任务状态"""
        if status == 'processing':
            db.execute(
                "UPDATE tasks SET status = ?, started_at = ? WHERE task_id = ?",
                (status, datetime.now().isoformat(), task_id)
            )
        elif status in ['completed', 'failed']:
            db.execute(
                "UPDATE tasks SET status = ?, completed_at = ? WHERE task_id = ?",
                (status, datetime.now().isoformat(), task_id)
            )
        else:
            db.execute(
                "UPDATE tasks SET status = ? WHERE task_id = ?",
                (status, task_id)
            )
        
        if error:
            db.execute(
                "UPDATE tasks SET error = ?, retry_count = retry_count + 1 WHERE task_id = ?",
                (error, task_id)
            )
    
    @staticmethod
    def remove_task(task_id: str):
        """删除任务"""
        db.execute("DELETE FROM tasks WHERE task_id = ?", (task_id,))
    
    @staticmethod
    def clear_tasks():
        """清空所有任务"""
        db.execute("DELETE FROM tasks")
    
    @staticmethod
    def reset_processing_tasks():
        """重置所有处理中任务为待处理（系统重启时调用）"""
        db.execute('''
            UPDATE tasks 
            SET status = 'pending', reset_at = ?, started_at = NULL
            WHERE status = 'processing'
        ''', (datetime.now().isoformat(),))
        return db._get_connection().total_changes


# ============================================================================
# 已处理任务相关操作
# ============================================================================

class ProcessedTaskDAO:
    """已处理任务数据访问对象"""
    
    @staticmethod
    def add_processed(task: Dict):
        """添加已处理任务"""
        db.execute('''
            INSERT OR REPLACE INTO processed_tasks 
            (task_id, folder_name, folder_path, shop_name, sku, title, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            task['task_id'],
            task.get('folder_name', ''),
            task.get('folder_path', ''),
            task.get('shop_name', ''),
            task.get('sku', ''),
            task.get('title', ''),
            task.get('completed_at', datetime.now().isoformat())
        ))
    
    @staticmethod
    def is_processed(task_id: str) -> bool:
        """检查任务是否已处理"""
        row = db.fetchone(
            "SELECT 1 FROM processed_tasks WHERE task_id = ?",
            (task_id,)
        )
        return row is not None
    
    @staticmethod
    def get_all() -> List[Dict]:
        """获取所有已处理任务"""
        return db.fetchall("SELECT * FROM processed_tasks ORDER BY completed_at DESC")
    
    @staticmethod
    def remove(task_id: str):
        """删除已处理记录"""
        db.execute("DELETE FROM processed_tasks WHERE task_id = ?", (task_id,))
    
    @staticmethod
    def clear():
        """清空所有已处理记录"""
        db.execute("DELETE FROM processed_tasks")
    
    @staticmethod
    def count() -> int:
        """获取已处理任务数量"""
        row = db.fetchone("SELECT COUNT(*) as count FROM processed_tasks")
        return row['count'] if row else 0


# ============================================================================
# 爬取记录相关操作
# ============================================================================

class ScrapeLogDAO:
    """爬取日志数据访问对象"""
    
    @staticmethod
    def log(item_id: str, url: str, status: str, folder_path: str = None, error: str = None):
        """记录爬取日志"""
        db.execute('''
            INSERT INTO scrape_logs (item_id, url, status, folder_path, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (item_id, url, status, folder_path, error, datetime.now().isoformat()))
    
    @staticmethod
    def get_recent(limit: int = 100) -> List[Dict]:
        """获取最近的爬取记录"""
        return db.fetchall(
            "SELECT * FROM scrape_logs ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )


# ============================================================================
# 上传记录相关操作
# ============================================================================

class UploadLogDAO:
    """上传日志数据访问对象"""
    
    @staticmethod
    def log(task_id: str, product_name: str, status: str, message: str = None, json_path: str = None):
        """记录上传日志"""
        db.execute('''
            INSERT INTO upload_logs (task_id, product_name, status, message, json_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (task_id, product_name, status, message, json_path, datetime.now().isoformat()))
    
    @staticmethod
    def get_recent(limit: int = 100) -> List[Dict]:
        """获取最近的上传记录"""
        return db.fetchall(
            "SELECT * FROM upload_logs ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )


# ============================================================================
# 商品管理相关操作
# ============================================================================

class ProductDAO:
    """商品管理数据访问对象"""

    @staticmethod
    def upsert(item: Dict[str, Any]):
        json_path = item.get("json_path", "")
        if not json_path:
            return False
        existing = db.fetchone("SELECT id FROM products WHERE json_path = ?", (json_path,))
        now = datetime.now().isoformat()
        if existing:
            db.execute(
                """
                UPDATE products SET
                    shop_name=?,
                    sku=?,
                    title=?,
                    douyin_title=?,
                    url=?,
                    douyin_url=?,
                    folder_path=?,
                    shop_profile_id=?,
                    updated_at=?
                WHERE json_path=?
                """,
                (
                    item.get("shop_name", ""),
                    item.get("sku", ""),
                    item.get("title", ""),
                    item.get("douyin_title", ""),
                    item.get("url", ""),
                    item.get("douyin_url", ""),
                    item.get("folder_path", ""),
                    item.get("shop_profile_id", ""),
                    now,
                    json_path,
                )
            )
        else:
            db.execute(
                """
                INSERT INTO products
                (shop_name, sku, title, douyin_title, url, douyin_url, folder_path, json_path, shop_profile_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.get("shop_name", ""),
                    item.get("sku", ""),
                    item.get("title", ""),
                    item.get("douyin_title", ""),
                    item.get("url", ""),
                    item.get("douyin_url", ""),
                    item.get("folder_path", ""),
                    json_path,
                    item.get("shop_profile_id", ""),
                    now,
                    now,
                )
            )
        return True

    @staticmethod
    def list_all(limit: int = 500):
        return db.fetchall("SELECT * FROM products ORDER BY updated_at DESC LIMIT ?", (limit,))

    @staticmethod
    def update_fields(json_path: str, title: Optional[str] = None, douyin_title: Optional[str] = None, douyin_url: Optional[str] = None):
        row = db.fetchone("SELECT * FROM products WHERE json_path = ?", (json_path,))
        if not row:
            return None
        data = dict(row)
        if title is not None:
            data["title"] = title
        if douyin_title is not None:
            data["douyin_title"] = douyin_title
        if douyin_url is not None:
            data["douyin_url"] = douyin_url
        data["updated_at"] = datetime.now().isoformat()
        db.execute(
            "UPDATE products SET title=?, douyin_title=?, douyin_url=?, updated_at=? WHERE json_path=?",
            (data["title"], data["douyin_title"], data["douyin_url"], data["updated_at"], json_path)
        )
        return data

    @staticmethod
    def delete(json_path: str):
        db.execute("DELETE FROM products WHERE json_path = ?", (json_path,))
        return True


# ============================================================================
# 数据迁移
# ============================================================================

def migrate_from_json():
    """从 JSON 文件迁移数据到数据库"""
    if MIGRATION_MARKER.exists():
        print("[Database] 数据已迁移，跳过")
        return
    
    print("[Database] 开始从 JSON 迁移数据...")
    
    # 迁移配置
    config_file = BASE_DIR / "config.json"
    if config_file.exists():
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
            for key, value in config.items():
                ConfigDAO.set(key, value)
            print(f"[Database] 已迁移 {len(config)} 条配置")
        except Exception as e:
            print(f"[Database] 配置迁移失败: {e}")
    
    # 迁移任务队列
    task_queue_dir = BASE_DIR / "task_queue" / "task_queue_data"
    pending_file = task_queue_dir / "pending_tasks.json"
    if pending_file.exists():
        try:
            with open(pending_file, 'r', encoding='utf-8') as f:
                tasks = json.load(f)
            for task in tasks:
                # 重置处理中任务为待处理
                if task.get('status') == 'processing':
                    task['status'] = 'pending'
                TaskDAO.add_task(task)
            print(f"[Database] 已迁移 {len(tasks)} 个任务")
        except Exception as e:
            print(f"[Database] 任务队列迁移失败: {e}")
    
    # 迁移已处理任务
    processed_file = task_queue_dir / "processed_tasks.json"
    if processed_file.exists():
        try:
            with open(processed_file, 'r', encoding='utf-8') as f:
                processed = json.load(f)
            for task_id, info in processed.items():
                if isinstance(info, dict):
                    info['task_id'] = task_id
                else:
                    # 旧格式是字符串（时间戳）
                    info = {'task_id': task_id, 'completed_at': info}
                ProcessedTaskDAO.add_processed(info)
            print(f"[Database] 已迁移 {len(processed)} 个已处理任务")
        except Exception as e:
            print(f"[Database] 已处理任务迁移失败: {e}")
    
    # 创建迁移标记
    MIGRATION_MARKER.touch()
    print("[Database] 数据迁移完成")


# 启动时自动迁移
migrate_from_json()
