#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""SQLite database module."""

import sqlite3
import json
import threading
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, List, Any

BASE_DIR = Path(__file__).parent.resolve()
DB_FILE = BASE_DIR / "data.db"

def get_shanghai_time():
    """Get current time in Shanghai timezone (UTC+8)"""
    return datetime.now(timezone(timedelta(hours=8)))


class Database:
    """SQLite database singleton."""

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
        """Get a thread-local database connection."""
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            self._local.connection = sqlite3.connect(str(DB_FILE), check_same_thread=False)
            self._local.connection.row_factory = sqlite3.Row
        return self._local.connection

    def _init_database(self):
        """Initialize tables and indexes."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                folder_path TEXT NOT NULL,
                folder_name TEXT NOT NULL,
                shop_name TEXT,
                sku TEXT,
                title TEXT,
                price TEXT,
                price_strategy_id INTEGER,
                price_strategy_name TEXT,
                price_strategy_snapshot TEXT,
                status TEXT DEFAULT 'pending',
                retry_count INTEGER DEFAULT 0,
                error TEXT,
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                reset_at TIMESTAMP
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS processed_tasks (
                task_id TEXT PRIMARY KEY,
                folder_name TEXT NOT NULL,
                folder_path TEXT,
                shop_name TEXT,
                sku TEXT,
                title TEXT,
                completed_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scrape_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id TEXT,
                url TEXT,
                status TEXT,
                folder_path TEXT,
                error TEXT,
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scrape_warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT DEFAULT 'scrape',
                category TEXT DEFAULT '',
                code TEXT,
                message TEXT,
                item_id TEXT,
                sku TEXT,
                title TEXT,
                url TEXT,
                folder_path TEXT,
                task_id TEXT,
                json_path TEXT,
                detail_json TEXT,
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS upload_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT,
                product_name TEXT,
                status TEXT,
                message TEXT,
                json_path TEXT,
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS upload_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                product_name TEXT,
                json_path TEXT,
                success INTEGER DEFAULT 0,
                title TEXT,
                price REAL DEFAULT 0,
                error TEXT,
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_logs (
                date TEXT PRIMARY KEY,
                content TEXT DEFAULT '',
                file_path TEXT DEFAULT '',
                updated_at TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS pricing_strategies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                percentage REAL DEFAULT 0,
                fixed_fee REAL DEFAULT 0,
                min_profit REAL DEFAULT 0,
                enabled INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                updated_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shop_name TEXT,
                sku TEXT,
                title TEXT,
                douyin_title TEXT,
                url TEXT,
                douyin_url TEXT,
                douyin_item_id TEXT,
                source_price REAL,
                douyin_price REAL,
                price_strategy_id INTEGER,
                price_strategy_name TEXT,
                price_strategy_snapshot TEXT,
                status TEXT DEFAULT 'active',
                folder_path TEXT,
                json_path TEXT UNIQUE,
                shop_profile_id TEXT,
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime')),
                updated_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS shop_details (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shop_id TEXT UNIQUE NOT NULL,
                salesperson TEXT,
                min_order TEXT,
                shipping_type TEXT,
                payment_type TEXT,
                rating INTEGER DEFAULT 0,
                last_contact_at TEXT,
                contract_start TEXT,
                contract_end TEXT,
                logo_image TEXT,
                remarks TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS shop_contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shop_id TEXT NOT NULL,
                contact_type TEXT NOT NULL,
                contact_value TEXT,
                contact_image TEXT,
                contact_name TEXT,
                contact_position TEXT,
                is_primary INTEGER DEFAULT 0,
                is_valid INTEGER DEFAULT 1,
                last_used_at TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS knowledge_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                color TEXT DEFAULT '#3b82f6',
                sort_order INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS knowledge_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT DEFAULT '',
                category TEXT DEFAULT '',
                tags TEXT DEFAULT '',
                is_pinned INTEGER DEFAULT 0,
                view_count INTEGER DEFAULT 0,
                created_at TEXT DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS size_chart_supplements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL,
                json_path TEXT NOT NULL,
                size_chart_path TEXT NOT NULL,
                supplemented_at TEXT DEFAULT (datetime('now', 'localtime')),
                UNIQUE(task_id)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS title_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                json_path TEXT NOT NULL,
                title TEXT NOT NULL,
                cached_at TEXT DEFAULT (datetime('now', 'localtime')),
                UNIQUE(json_path)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS excel_process_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL,
                original_filename TEXT,
                output_path TEXT,
                header_row INTEGER DEFAULT 1,
                title_column TEXT,
                data_columns TEXT,
                prompt TEXT,
                total_rows INTEGER DEFAULT 0,
                processed_rows INTEGER DEFAULT 0,
                success_rows INTEGER DEFAULT 0,
                failed_rows INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                error_message TEXT,
                test_mode INTEGER DEFAULT 0,
                max_title_length INTEGER DEFAULT 60,
                max_length_action TEXT DEFAULT 'truncate',
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT (datetime('now', 'localtime'))
            )
        ''')
        columns = [row['name'] for row in self.fetchall("PRAGMA table_info(excel_process_records)")]
        if 'test_mode' not in columns:
            self.execute("ALTER TABLE excel_process_records ADD COLUMN test_mode INTEGER DEFAULT 0")
        if 'max_title_length' not in columns:
            self.execute("ALTER TABLE excel_process_records ADD COLUMN max_title_length INTEGER DEFAULT 60")
        if 'max_length_action' not in columns:
            self.execute("ALTER TABLE excel_process_records ADD COLUMN max_length_action TEXT DEFAULT 'truncate'")

        cursor.execute("PRAGMA table_info(excel_process_records)")
        columns = [row['name'] for row in self.fetchall("PRAGMA table_info(excel_process_records)")]
        if 'original_filename' not in columns:
            self.execute("ALTER TABLE excel_process_records ADD COLUMN original_filename TEXT")
        if 'cursor' not in columns:
            self.execute("ALTER TABLE excel_process_records ADD COLUMN cursor INTEGER DEFAULT 0")

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scrape_completed_offsets (
                input_file TEXT NOT NULL,
                offset INTEGER NOT NULL,
                completed_at TEXT DEFAULT (datetime('now', 'localtime')),
                PRIMARY KEY (input_file, offset)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS scrape_retry_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,
                warning_id INTEGER,
                status TEXT DEFAULT 'pending',
                title TEXT DEFAULT '',
                item_id TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS wash_label_templates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                width INTEGER DEFAULT 450,
                height INTEGER DEFAULT 600,
                title TEXT DEFAULT '',
                product_name TEXT DEFAULT '',
                fabric TEXT DEFAULT '',
                lining TEXT DEFAULT '',
                color TEXT DEFAULT '',
                size TEXT DEFAULT '',
                standard TEXT DEFAULT '',
                safety_level TEXT DEFAULT '',
                wash_instruction TEXT DEFAULT '',
                brand TEXT DEFAULT '',
                manufacturer TEXT DEFAULT '',
                address TEXT DEFAULT '',
                wash_30 INTEGER DEFAULT 1,
                no_bleach INTEGER DEFAULT 1,
                line_dry INTEGER DEFAULT 1,
                no_dry_clean INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now', 'localtime')),
                updated_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS wash_label_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                template_id INTEGER NOT NULL,
                fabric_text TEXT NOT NULL,
                image_path TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (template_id) REFERENCES wash_label_templates(id),
                UNIQUE(template_id, fabric_text)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS wash_label_strategy (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                output_dir TEXT NOT NULL DEFAULT 'uploads/wash_labels',
                strategy_chain TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        cursor.execute("INSERT OR IGNORE INTO wash_label_strategy (id, output_dir, strategy_chain) VALUES (1, 'uploads/wash_labels', '[]')")

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS business_opportunity_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                filter_keyword TEXT,
                associated_count INTEGER DEFAULT 0,
                status TEXT DEFAULT 'pending',
                error TEXT,
                started_at TEXT,
                completed_at TEXT,
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )
        ''')

        self._migrate_add_columns(cursor)
        self._create_indexes(cursor)

        conn.commit()
        print('[Database] database initialized')

    def _create_indexes(self, cursor):
        """Create indexes after schema migrations are complete."""
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_upload_logs_task ON upload_logs(task_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_upload_results_timestamp ON upload_results(timestamp)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_daily_logs_updated ON daily_logs(updated_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_scrape_logs_item ON scrape_logs(item_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_scrape_warnings_item ON scrape_warnings(item_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_products_updated ON products(updated_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_products_strategy_id ON products(price_strategy_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_pricing_strategies_enabled ON pricing_strategies(enabled)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_shop_details_shop_id ON shop_details(shop_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_shop_contacts_shop_id ON shop_contacts(shop_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_shop_contacts_type ON shop_contacts(contact_type)')

    def _migrate_add_columns(self, cursor):
        """Add missing columns for old tables."""
        try:
            cursor.execute('PRAGMA table_info(processed_tasks)')
            columns = [row[1] for row in cursor.fetchall()]
            if 'folder_path' not in columns:
                cursor.execute('ALTER TABLE processed_tasks ADD COLUMN folder_path TEXT')
                print('[Database] added folder_path column to processed_tasks')
            if 'douyin_item_id' not in columns:
                cursor.execute('ALTER TABLE processed_tasks ADD COLUMN douyin_item_id TEXT')
                print('[Database] added douyin_item_id column to processed_tasks')
            if 'douyin_url' not in columns:
                cursor.execute('ALTER TABLE processed_tasks ADD COLUMN douyin_url TEXT')
                print('[Database] added douyin_url column to processed_tasks')
        except Exception as e:
            print(f'[Database] processed_tasks migration failed: {e}')

        try:
            cursor.execute('PRAGMA table_info(tasks)')
            columns = [row[1] for row in cursor.fetchall()]
            if columns and 'price_strategy_id' not in columns:
                cursor.execute('ALTER TABLE tasks ADD COLUMN price_strategy_id INTEGER')
                print('[Database] added price_strategy_id column to tasks')
            if columns and 'price_strategy_name' not in columns:
                cursor.execute('ALTER TABLE tasks ADD COLUMN price_strategy_name TEXT')
                print('[Database] added price_strategy_name column to tasks')
            if columns and 'price_strategy_snapshot' not in columns:
                cursor.execute('ALTER TABLE tasks ADD COLUMN price_strategy_snapshot TEXT')
                print('[Database] added price_strategy_snapshot column to tasks')
            if columns and 'shop_id' not in columns:
                cursor.execute('ALTER TABLE tasks ADD COLUMN shop_id TEXT')
                print('[Database] added shop_id column to tasks')
        except Exception as e:
            print(f'[Database] tasks migration failed: {e}')

        try:
            cursor.execute('PRAGMA table_info(products)')
            columns = [row[1] for row in cursor.fetchall()]
            if columns and 'douyin_title' not in columns:
                cursor.execute('ALTER TABLE products ADD COLUMN douyin_title TEXT')
                print('[Database] added douyin_title column to products')
            if columns and 'douyin_item_id' not in columns:
                cursor.execute('ALTER TABLE products ADD COLUMN douyin_item_id TEXT')
                print('[Database] added douyin_item_id column to products')
            if columns and 'status' not in columns:
                cursor.execute("ALTER TABLE products ADD COLUMN status TEXT DEFAULT 'active'")
                print('[Database] added status column to products')
            if columns and 'source_price' not in columns:
                cursor.execute('ALTER TABLE products ADD COLUMN source_price REAL')
                print('[Database] added source_price column to products')
            if columns and 'douyin_price' not in columns:
                cursor.execute('ALTER TABLE products ADD COLUMN douyin_price REAL')
                print('[Database] added douyin_price column to products')
            if columns and 'price_strategy_id' not in columns:
                cursor.execute('ALTER TABLE products ADD COLUMN price_strategy_id INTEGER')
                print('[Database] added price_strategy_id column to products')
            if columns and 'price_strategy_name' not in columns:
                cursor.execute('ALTER TABLE products ADD COLUMN price_strategy_name TEXT')
                print('[Database] added price_strategy_name column to products')
            if columns and 'price_strategy_snapshot' not in columns:
                cursor.execute('ALTER TABLE products ADD COLUMN price_strategy_snapshot TEXT')
                print('[Database] added price_strategy_snapshot column to products')
        except Exception as e:
            print(f'[Database] products migration failed: {e}')

        try:
            cursor.execute('PRAGMA table_info(scrape_warnings)')
            columns = [row[1] for row in cursor.fetchall()]
            if columns and 'source' not in columns:
                cursor.execute("ALTER TABLE scrape_warnings ADD COLUMN source TEXT DEFAULT 'scrape'")
                print('[Database] added source column to scrape_warnings')
            if columns and 'category' not in columns:
                cursor.execute("ALTER TABLE scrape_warnings ADD COLUMN category TEXT DEFAULT ''")
                print('[Database] added category column to scrape_warnings')
            if columns and 'task_id' not in columns:
                cursor.execute('ALTER TABLE scrape_warnings ADD COLUMN task_id TEXT')
                print('[Database] added task_id column to scrape_warnings')
            if columns and 'json_path' not in columns:
                cursor.execute('ALTER TABLE scrape_warnings ADD COLUMN json_path TEXT')
                print('[Database] added json_path column to scrape_warnings')
        except Exception as e:
            print(f'[Database] scrape_warnings migration failed: {e}')

    def execute(self, query: str, parameters: tuple = ()) -> sqlite3.Cursor:
        """Execute SQL and commit."""
        conn = self._get_connection()
        cursor = conn.execute(query, parameters)
        conn.commit()
        return cursor

    def fetchone(self, query: str, parameters: tuple = ()) -> Optional[Dict]:
        """Fetch one row."""
        conn = self._get_connection()
        cursor = conn.execute(query, parameters)
        row = cursor.fetchone()
        return dict(row) if row else None

    def fetchall(self, query: str, parameters: tuple = ()) -> List[Dict]:
        """Fetch all rows."""
        conn = self._get_connection()
        cursor = conn.execute(query, parameters)
        return [dict(row) for row in cursor.fetchall()]

    def close(self):
        """Close the current thread connection."""
        if hasattr(self._local, 'connection') and self._local.connection is not None:
            self._local.connection.close()
            self._local.connection = None


db = Database()


# ============================================================================
# Config DAO
# ============================================================================

class ConfigDAO:
    """Configuration persistence helpers."""

    @staticmethod
    def get(key: str, default=None):
        """Read a config value by key."""
        row = db.fetchone("SELECT value FROM config WHERE key = ?", (key,))
        if row:
            try:
                return json.loads(row['value'])
            except:
                return row['value']
        return default

    @staticmethod
    def set(key: str, value):
        """Persist a config value."""
        json_value = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
        db.execute(
            "INSERT OR REPLACE INTO config (key, value, updated_at) VALUES (?, ?, ?)",
            (key, json_value, get_shanghai_time().isoformat())
        )

    @staticmethod
    def get_all() -> Dict[str, Any]:
        """Return all config values."""
        rows = db.fetchall("SELECT key, value FROM config")
        result = {}
        for row in rows:
            try:
                result[row['key']] = json.loads(row['value'])
            except:
                result[row['key']] = row['value']
        return result


class ExcelProcessRecordDAO:
    """Excel process record persistence helpers."""

    @staticmethod
    def create(file_path: str, original_filename: str, header_row: int, title_column: str, data_columns: List[str], prompt: str, total_rows: int, test_mode: bool = False, max_title_length: int = 60, max_length_action: str = "truncate") -> int:
        """Create a new process record, return the id."""
        import json
        data_cols_json = json.dumps(data_columns, ensure_ascii=False)
        cursor = db.execute(
            """INSERT INTO excel_process_records
               (file_path, original_filename, header_row, title_column, data_columns, prompt, total_rows, status, started_at, test_mode, max_title_length, max_length_action)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'running', ?, ?, ?, ?)""",
            (file_path, original_filename, header_row, title_column, data_cols_json, prompt, total_rows, get_shanghai_time().isoformat(), 1 if test_mode else 0, max_title_length, max_length_action)
        )
        return cursor.lastrowid

    @staticmethod
    def update_success(record_id: int, output_path: str, success_rows: int, failed_rows: int):
        """Update record on success (all rows processed successfully)."""
        db.execute(
            """UPDATE excel_process_records
               SET status='completed', output_path=?, success_rows=?, failed_rows=?,
                   processed_rows=success_rows+failed_rows, completed_at=?
               WHERE id=?""",
            (output_path, success_rows, failed_rows, get_shanghai_time().isoformat(), record_id)
        )

    @staticmethod
    def update_partial_success(record_id: int, output_path: str, success_rows: int, failed_rows: int):
        """Update record when some rows failed (partial success)."""
        db.execute(
            """UPDATE excel_process_records
               SET status='partial', output_path=?, success_rows=?, failed_rows=?,
                   processed_rows=success_rows+failed_rows, completed_at=?
               WHERE id=?""",
            (output_path, success_rows, failed_rows, get_shanghai_time().isoformat(), record_id)
        )

    @staticmethod
    def update_stopped(record_id: int, output_path: str, success_rows: int, failed_rows: int):
        """Update record when manually stopped."""
        db.execute(
            """UPDATE excel_process_records
               SET status='stopped', output_path=?, success_rows=?, failed_rows=?,
                   processed_rows=success_rows+failed_rows, completed_at=?
               WHERE id=?""",
            (output_path, success_rows, failed_rows, get_shanghai_time().isoformat(), record_id)
        )

    @staticmethod
    def update_error(record_id: int, error_message: str):
        """Update record on error."""
        db.execute(
            """UPDATE excel_process_records
               SET status='error', error_message=?, completed_at=?
               WHERE id=?""",
            (error_message, get_shanghai_time().isoformat(), record_id)
        )

    @staticmethod
    def update_prompt(record_id: int, prompt: str):
        """Update prompt for a record."""
        db.execute(
            "UPDATE excel_process_records SET prompt=? WHERE id=?",
            (prompt, record_id)
        )

    @staticmethod
    def update_cursor(record_id: int, cursor: int):
        """Update cursor (start row) for a record."""
        db.execute(
            "UPDATE excel_process_records SET cursor=? WHERE id=?",
            (cursor, record_id)
        )

    @staticmethod
    def delete(record_id: int):
        """Delete a process record."""
        db.execute("DELETE FROM excel_process_records WHERE id=?", (record_id,))

    @staticmethod
    def get_recent(limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent process records."""
        rows = db.fetchall(
            "SELECT * FROM excel_process_records ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )
        import json
        result = []
        for row in rows:
            record = dict(row)
            if record.get('data_columns'):
                try:
                    record['data_columns'] = json.loads(record['data_columns'])
                except:
                    record['data_columns'] = []
            result.append(record)
        return result

    @staticmethod
    def get_by_id(record_id: int) -> Optional[Dict[str, Any]]:
        """Get a record by id."""
        row = db.fetchone("SELECT * FROM excel_process_records WHERE id=?", (record_id,))
        if row:
            import json
            record = dict(row)
            if record.get('data_columns'):
                try:
                    record['data_columns'] = json.loads(record['data_columns'])
                except:
                    record['data_columns'] = []
            return record
        return None


def normalize_price_strategy(strategy: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Normalize strategy payload for calculation and persistence."""
    strategy = dict(strategy or {})
    return {
        "id": strategy.get("id"),
        "name": str(strategy.get("name", "") or "").strip(),
        "percentage": float(strategy.get("percentage", 0) or 0),
        "fixed_fee": float(
            strategy.get("fixed_fee", strategy.get("fixed", 0)) or 0
        ),
        "min_profit": float(strategy.get("min_profit", 0) or 0),
        "enabled": bool(strategy.get("enabled", True)),
    }


def dump_price_strategy_snapshot(strategy: Optional[Dict[str, Any]]) -> str:
    return json.dumps(normalize_price_strategy(strategy), ensure_ascii=False)


def load_price_strategy_snapshot(snapshot: Any) -> Dict[str, Any]:
    if isinstance(snapshot, dict):
        return normalize_price_strategy(snapshot)
    if not snapshot:
        return normalize_price_strategy({})
    try:
        return normalize_price_strategy(json.loads(snapshot))
    except Exception:
        return normalize_price_strategy({})


def parse_price_value(value: Any) -> Optional[float]:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("¥", "").replace(",", "").strip()
    try:
        return float(text)
    except Exception:
        return None


class PricingStrategyDAO:
    """Database access for pricing strategies."""

    @staticmethod
    def list_all(enabled_only: bool = False) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM pricing_strategies"
        params: List[Any] = []
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY updated_at DESC, id DESC"
        rows = db.fetchall(sql, tuple(params))
        return [normalize_price_strategy(row) | {
            "created_at": row.get("created_at", ""),
            "updated_at": row.get("updated_at", "")
        } for row in rows]

    @staticmethod
    def get(strategy_id: Any) -> Optional[Dict[str, Any]]:
        if strategy_id in (None, ""):
            return None
        row = db.fetchone("SELECT * FROM pricing_strategies WHERE id = ?", (strategy_id,))
        if not row:
            return None
        return normalize_price_strategy(row) | {
            "created_at": row.get("created_at", ""),
            "updated_at": row.get("updated_at", "")
        }

    @staticmethod
    def create(strategy: Dict[str, Any]) -> Dict[str, Any]:
        normalized = normalize_price_strategy(strategy)
        now = get_shanghai_time().isoformat()
        cursor = db.execute(
            """
            INSERT INTO pricing_strategies
            (name, percentage, fixed_fee, min_profit, enabled, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalized["name"],
                normalized["percentage"],
                normalized["fixed_fee"],
                normalized["min_profit"],
                1 if normalized["enabled"] else 0,
                now,
                now,
            )
        )
        return PricingStrategyDAO.get(cursor.lastrowid)

    @staticmethod
    def update(strategy_id: Any, strategy: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        existing = PricingStrategyDAO.get(strategy_id)
        if not existing:
            return None
        normalized = normalize_price_strategy({**existing, **strategy, "id": strategy_id})
        db.execute(
            """
            UPDATE pricing_strategies
            SET name = ?, percentage = ?, fixed_fee = ?, min_profit = ?, enabled = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                normalized["name"],
                normalized["percentage"],
                normalized["fixed_fee"],
                normalized["min_profit"],
                1 if normalized["enabled"] else 0,
                get_shanghai_time().isoformat(),
                strategy_id,
            )
        )
        return PricingStrategyDAO.get(strategy_id)

    @staticmethod
    def delete(strategy_id: Any) -> bool:
        db.execute("DELETE FROM pricing_strategies WHERE id = ?", (strategy_id,))
        return True


# ============================================================================
# Task DAO
# ============================================================================

class TaskDAO:
    """Database access for queue tasks."""
    
    @staticmethod
    def add_task(task: Dict) -> bool:
        """Insert a task into the queue."""
        strategy_snapshot = task.get('price_strategy_snapshot')
        if isinstance(strategy_snapshot, dict):
            strategy_snapshot = dump_price_strategy_snapshot(strategy_snapshot)
        try:
            db.execute('''
                INSERT INTO tasks 
                (
                    task_id, folder_path, folder_name, shop_name, sku, title, price,
                    price_strategy_id, price_strategy_name, price_strategy_snapshot,
                    status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                task['task_id'],
                task['folder_path'],
                task['folder_name'],
                task.get('shop_name', ''),
                task.get('sku', ''),
                task.get('title', ''),
                task.get('price', ''),
                task.get('price_strategy_id'),
                task.get('price_strategy_name', ''),
                strategy_snapshot,
                task.get('status', 'pending'),
                task.get('created_at', get_shanghai_time().isoformat())
            ))
            return True
        except sqlite3.IntegrityError:
            return False
    
    @staticmethod
    def get_task(task_id: str) -> Optional[Dict]:
        """Fetch a task by task_id."""
        return db.fetchone("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
    
    @staticmethod
    def get_pending_tasks() -> List[Dict]:
        """Return pending tasks ordered by created_at."""
        return db.fetchall(
            "SELECT * FROM tasks WHERE status = 'pending' ORDER BY created_at",
            ()
        )
    
    @staticmethod
    def get_all_tasks() -> List[Dict]:
        """Return all tasks ordered by created_at."""
        return db.fetchall("SELECT * FROM tasks ORDER BY created_at")
    
    @staticmethod
    def update_status(task_id: str, status: str, error: str = None):
        """Update task status and related timestamps."""
        if status == 'processing':
            db.execute(
                "UPDATE tasks SET status = ?, started_at = ? WHERE task_id = ?",
                (status, get_shanghai_time().isoformat(), task_id)
            )
        elif status in ['completed', 'failed']:
            db.execute(
                "UPDATE tasks SET status = ?, completed_at = ? WHERE task_id = ?",
                (status, get_shanghai_time().isoformat(), task_id)
            )
        else:
            db.execute(
                "UPDATE tasks SET status = ? WHERE task_id = ?",
                (status, task_id)
            )
        
        if error is not None:
            db.execute(
                "UPDATE tasks SET error = ? WHERE task_id = ?",
                (error, task_id)
            )
    
    @staticmethod
    def remove_task(task_id: str):
        """Delete a task by task_id."""
        db.execute("DELETE FROM tasks WHERE task_id = ?", (task_id,))
    
    @staticmethod
    def clear_tasks():
        """Delete all tasks."""
        db.execute("DELETE FROM tasks")
    
    @staticmethod
    def reset_processing_tasks():
        """Reset processing tasks back to pending."""
        db.execute('''
            UPDATE tasks 
            SET status = 'pending', reset_at = ?, started_at = NULL
            WHERE status = 'processing'
        ''', (get_shanghai_time().isoformat(),))
        return db._get_connection().total_changes


# ============================================================================
# Processed Task DAO
# ============================================================================

class ProcessedTaskDAO:
    """Database access for processed tasks."""
    
    @staticmethod
    def add_processed(task: Dict):
        """Insert or replace a processed task record."""
        db.execute('''
            INSERT OR REPLACE INTO processed_tasks
            (task_id, folder_name, folder_path, shop_name, sku, title, completed_at, douyin_item_id, douyin_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            task['task_id'],
            task.get('folder_name', ''),
            task.get('folder_path', ''),
            task.get('shop_name', ''),
            task.get('sku', ''),
            task.get('title', ''),
            task.get('completed_at', get_shanghai_time().isoformat()),
            task.get('douyin_item_id', ''),
            task.get('douyin_url', '')
        ))
    
    @staticmethod
    def is_processed(task_id: str) -> bool:
        """Return whether the task has been processed."""
        row = db.fetchone(
            "SELECT 1 FROM processed_tasks WHERE task_id = ?",
            (task_id,)
        )
        return row is not None
    
    @staticmethod
    def get_all() -> List[Dict]:
        """Return all processed tasks ordered by completion time."""
        return db.fetchall("SELECT * FROM processed_tasks ORDER BY completed_at DESC")
    
    @staticmethod
    def remove(task_id: str):
        """Delete one processed task record."""
        db.execute("DELETE FROM processed_tasks WHERE task_id = ?", (task_id,))
    
    @staticmethod
    def clear():
        """Delete all processed task records."""
        db.execute("DELETE FROM processed_tasks")
    
    @staticmethod
    def count() -> int:
        """Return processed task count."""
        row = db.fetchone("SELECT COUNT(*) as count FROM processed_tasks")
        return row['count'] if row else 0

    @staticmethod
    def has_successful_sku(shop_name: str, sku: str) -> bool:
        """Check if there's a successful task with the same shop_name and sku."""
        if not shop_name or not sku:
            return False
        row = db.fetchone(
            "SELECT 1 FROM processed_tasks WHERE shop_name = ? AND sku = ? LIMIT 1",
            (shop_name, sku)
        )
        return row is not None


# ============================================================================
# Scrape Log DAO
# ============================================================================

class ScrapeLogDAO:
    """Database access for scrape logs."""
    
    @staticmethod
    def log(item_id: str, url: str, status: str, folder_path: str = None, error: str = None):
        """Insert one scrape log entry."""
        db.execute('''
            INSERT INTO scrape_logs (item_id, url, status, folder_path, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (item_id, url, status, folder_path, error, get_shanghai_time().isoformat()))
    
    @staticmethod
    def get_recent(limit: int = 100) -> List[Dict]:
        """Return recent scrape log entries."""
        return db.fetchall(
            "SELECT * FROM scrape_logs ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )


class ScrapeWarningDAO:
    """Persist warning records for traceability."""

    @staticmethod
    def log(
        code: str,
        message: str,
        item_id: str = "",
        sku: str = "",
        title: str = "",
        url: str = "",
        folder_path: str = "",
        detail: Optional[Dict[str, Any]] = None,
        source: str = "scrape",
        category: str = "",
        task_id: str = "",
        json_path: str = ""
    ):
        db.execute(
            '''
            INSERT INTO scrape_warnings
            (source, category, code, message, item_id, sku, title, url, folder_path, task_id, json_path, detail_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                source or "scrape",
                category or "",
                code,
                message,
                item_id or "",
                sku or "",
                title or "",
                url or "",
                folder_path or "",
                task_id or "",
                json_path or "",
                json.dumps(detail or {}, ensure_ascii=False),
                get_shanghai_time().isoformat(),
            )
        )

    @staticmethod
    def get_recent(limit: int = 100) -> List[Dict]:
        return db.fetchall(
            "SELECT * FROM scrape_warnings ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )

    @staticmethod
    def add(
        source: str = "scrape",
        category: str = "",
        code: str = "",
        message: str = "",
        item_id: str = "",
        sku: str = "",
        title: str = "",
        url: str = "",
        folder_path: str = "",
        task_id: str = "",
        json_path: str = "",
        detail_json: str = "{}"
    ):
        db.execute(
            '''
            INSERT INTO scrape_warnings
            (source, category, code, message, item_id, sku, title, url, folder_path, task_id, json_path, detail_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                source or "scrape",
                category or "",
                code,
                message,
                item_id or "",
                sku or "",
                title or "",
                url or "",
                folder_path or "",
                task_id or "",
                json_path or "",
                detail_json or "{}",
                get_shanghai_time().isoformat(),
            )
        )

    @staticmethod
    def delete(warning_id: int):
        db.execute("DELETE FROM scrape_warnings WHERE id = ?", (warning_id,))


class ScrapeRetryQueueDAO:
    """Database access for scrape retry queue."""

    @staticmethod
    def add(url: str, warning_id: int = None, title: str = "", item_id: str = ""):
        existing = db.fetchone(
            "SELECT id, status FROM scrape_retry_queue WHERE url = ?",
            (url,)
        )
        if existing:
            if existing["status"] == "pending":
                return
            db.execute("UPDATE scrape_retry_queue SET status='pending', warning_id=?, title=?, item_id=? WHERE id=?",
                       (warning_id, title, item_id, existing["id"]))
            return
        db.execute(
            "INSERT INTO scrape_retry_queue (url, warning_id, title, item_id) VALUES (?, ?, ?, ?)",
            (url, warning_id, title, item_id)
        )

    @staticmethod
    def get_pending() -> List[Dict[str, Any]]:
        return db.fetchall(
            "SELECT * FROM scrape_retry_queue WHERE status = 'pending' ORDER BY created_at ASC"
        )

    @staticmethod
    def count() -> int:
        row = db.fetchone("SELECT COUNT(*) as cnt FROM scrape_retry_queue WHERE status = 'pending'")
        return row["cnt"] if row else 0

    @staticmethod
    def remove(url: str):
        db.execute("DELETE FROM scrape_retry_queue WHERE url = ?", (url,))

    @staticmethod
    def clear():
        db.execute("DELETE FROM scrape_retry_queue")

    @staticmethod
    def get_all() -> List[Dict[str, Any]]:
        return db.fetchall("SELECT * FROM scrape_retry_queue ORDER BY created_at DESC")


class ScrapeCompletedOffsetDAO:
    """Database access for tracking completed scrape offsets per input file."""

    @staticmethod
    def mark_completed(input_file: str, offset: int):
        """Mark an offset as completed for the given input file."""
        db.execute(
            '''
            INSERT OR IGNORE INTO scrape_completed_offsets (input_file, offset, completed_at)
            VALUES (?, ?, ?)
            ''',
            (input_file, offset, get_shanghai_time().isoformat())
        )

    @staticmethod
    def mark_completed_batch(input_file: str, offsets: List[int]):
        """Mark multiple offsets as completed."""
        for offset in offsets:
            ScrapeCompletedOffsetDAO.mark_completed(input_file, offset)

    @staticmethod
    def get_completed_offsets(input_file: str) -> List[int]:
        """Get all completed offsets for the given input file."""
        rows = db.fetchall(
            "SELECT offset FROM scrape_completed_offsets WHERE input_file = ? ORDER BY offset",
            (input_file,)
        )
        return [row["offset"] for row in rows]

    @staticmethod
    def get_next_start_offset(input_file: str) -> int:
        """Get the next offset to start from based on completed offsets."""
        completed = ScrapeCompletedOffsetDAO.get_completed_offsets(input_file)
        if not completed:
            return 0
        max_offset = max(completed)
        has_gap = any(i not in completed for i in range(max_offset + 1))
        return max_offset + 1 if not has_gap else 0

    @staticmethod
    def clear_completed_offsets(input_file: str):
        """Clear all completed offsets for the given input file (for reset)."""
        db.execute(
            "DELETE FROM scrape_completed_offsets WHERE input_file = ?",
            (input_file,)
        )

    @staticmethod
    def is_offset_completed(input_file: str, offset: int) -> bool:
        """Check if a specific offset is completed."""
        rows = db.fetchall(
            "SELECT 1 FROM scrape_completed_offsets WHERE input_file = ? AND offset = ?",
            (input_file, offset)
        )
        return len(rows) > 0


# ============================================================================
# Upload Log DAO
# ============================================================================

class UploadLogDAO:
    """Database access for upload logs."""
    
    @staticmethod
    def log(task_id: str, product_name: str, status: str, message: str = None, json_path: str = None):
        """Insert one upload log entry."""
        db.execute('''
            INSERT INTO upload_logs (task_id, product_name, status, message, json_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (task_id, product_name, status, message, json_path, get_shanghai_time().isoformat()))
    
    @staticmethod
    def get_recent(limit: int = 100) -> List[Dict]:
        """Return recent upload log entries."""
        return db.fetchall(
            "SELECT * FROM upload_logs ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )


class UploadResultDAO:
    """Database access for upload result history."""

    @staticmethod
    def create(
        product_name: str,
        success: bool,
        title: str = "",
        price: float = 0,
        error: str = "",
        json_path: str = "",
        timestamp: Optional[str] = None
    ):
        now = timestamp or get_shanghai_time().strftime('%Y-%m-%d %H:%M:%S')
        db.execute(
            '''
            INSERT INTO upload_results
            (timestamp, product_name, json_path, success, title, price, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                now,
                product_name,
                json_path,
                1 if success else 0,
                title if success else "",
                float(price or 0) if success else 0,
                error or "",
                get_shanghai_time().isoformat(),
            )
        )

    @staticmethod
    def list_all(limit: int = 500) -> List[Dict[str, Any]]:
        return db.fetchall(
            "SELECT timestamp, product_name, json_path, success, title, price, error FROM upload_results ORDER BY timestamp DESC, id DESC LIMIT ?",
            (limit,)
        )

    @staticmethod
    def list_today(limit: int = 500) -> List[Dict[str, Any]]:
        today = get_shanghai_time().strftime('%Y-%m-%d')
        return db.fetchall(
            """
            SELECT timestamp, product_name, json_path, success, title, price, error
            FROM upload_results
            WHERE timestamp LIKE ?
            ORDER BY timestamp DESC, id DESC
            LIMIT ?
            """,
            (f"{today}%", limit)
        )


class DailyLogDAO:
    """Database access for daily markdown logs."""

    @staticmethod
    def upsert(date: str, content: str = "", file_path: str = ""):
        now = get_shanghai_time().isoformat()
        existing = db.fetchone("SELECT date FROM daily_logs WHERE date = ?", (date,))
        if existing:
            db.execute(
                "UPDATE daily_logs SET content = ?, file_path = ?, updated_at = ? WHERE date = ?",
                (content or "", file_path or "", now, date)
            )
        else:
            db.execute(
                """
                INSERT INTO daily_logs (date, content, file_path, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (date, content or "", file_path or "", now, now)
            )

    @staticmethod
    def get(date: str) -> Optional[Dict[str, Any]]:
        return db.fetchone("SELECT * FROM daily_logs WHERE date = ?", (date,))

    @staticmethod
    def list_all() -> List[Dict[str, Any]]:
        return db.fetchall("SELECT * FROM daily_logs ORDER BY date DESC")

    @staticmethod
    def delete(date: str):
        db.execute("DELETE FROM daily_logs WHERE date = ?", (date,))


# ============================================================================
# Product DAO
# ============================================================================

class ProductDAO:
    """Database access for product records."""

    @staticmethod
    def upsert(item: Dict[str, Any]):
        json_path = item.get("json_path", "")
        if not json_path:
            return False
        existing = db.fetchone("SELECT * FROM products WHERE json_path = ?", (json_path,))
        now = get_shanghai_time().isoformat()
        status = item.get("status")
        if existing and status is None:
            status = existing.get("status") or "active"
        if not status:
            status = "active"
        source_price = parse_price_value(item.get("source_price", existing.get("source_price") if existing else None))
        douyin_price = parse_price_value(item.get("douyin_price", existing.get("douyin_price") if existing else None))
        strategy_snapshot = item.get("price_strategy_snapshot", existing.get("price_strategy_snapshot") if existing else None)
        if isinstance(strategy_snapshot, dict):
            strategy_snapshot = dump_price_strategy_snapshot(strategy_snapshot)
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
                    douyin_item_id=?,
                    source_price=?,
                    douyin_price=?,
                    price_strategy_id=?,
                    price_strategy_name=?,
                    price_strategy_snapshot=?,
                    status=?,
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
                    item.get("douyin_item_id", ""),
                    source_price,
                    douyin_price,
                    item.get("price_strategy_id", existing.get("price_strategy_id") if existing else None),
                    item.get("price_strategy_name", existing.get("price_strategy_name", "") if existing else ""),
                    strategy_snapshot,
                    status,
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
                (
                    shop_name, sku, title, douyin_title, url, douyin_url, douyin_item_id,
                    source_price, douyin_price, price_strategy_id, price_strategy_name, price_strategy_snapshot,
                    status, folder_path, json_path, shop_profile_id, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.get("shop_name", ""),
                    item.get("sku", ""),
                    item.get("title", ""),
                    item.get("douyin_title", ""),
                    item.get("url", ""),
                    item.get("douyin_url", ""),
                    item.get("douyin_item_id", ""),
                    source_price,
                    douyin_price,
                    item.get("price_strategy_id"),
                    item.get("price_strategy_name", ""),
                    strategy_snapshot,
                    status,
                    item.get("folder_path", ""),
                    json_path,
                    item.get("shop_profile_id", ""),
                    now,
                    now,
                )
            )
        return True

    @staticmethod
    def _add_preview_url(item: Dict[str, Any]) -> Dict[str, Any]:
        json_path = item.get("json_path", "")
        if json_path:
            json_file = Path(json_path)
            if json_file.exists():
                try:
                    with open(json_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        main_list = data.get("images", {}).get("main", [])
                        if main_list and isinstance(main_list[0], dict):
                            item["preview_url"] = f"/api/products/image-proxy?path={Path(main_list[0].get('path', '')).as_posix()}"
                        else:
                            item["preview_url"] = ""
                except Exception:
                    item["preview_url"] = ""
            else:
                item["preview_url"] = ""
        else:
            item["preview_url"] = ""
        return item

    def get_by_json_path(json_path: str) -> Optional[Dict[str, Any]]:
        return db.fetchone("SELECT * FROM products WHERE json_path = ?", (json_path,))

    @staticmethod
    def list_all(limit: Optional[int] = 500):
        if limit is None:
            return db.fetchall("SELECT * FROM products ORDER BY updated_at DESC")
        return db.fetchall("SELECT * FROM products ORDER BY updated_at DESC LIMIT ?", (limit,))

    @staticmethod
    def list_page(
        page: int = 1,
        page_size: int = 20,
        shop_name: str = "",
        shop_profile_id: str = "",
        title_keyword: str = "",
        sku_keyword: str = "",
        douyin_item_id_keyword: str = "",
        status: str = "",
        source_price_min: float = None,
        source_price_max: float = None,
        merge_same_sku: bool = False,
    ):
        page = max(1, int(page or 1))
        page_size = max(1, min(100, int(page_size or 20)))
        offset = (page - 1) * page_size

        where_sql, params = ProductDAO._build_where_sql(
            shop_name=shop_name,
            shop_profile_id=shop_profile_id,
            title_keyword=title_keyword,
            sku_keyword=sku_keyword,
            douyin_item_id_keyword=douyin_item_id_keyword,
            status=status,
            source_price_min=source_price_min,
            source_price_max=source_price_max,
        )

        raw_total_row = db.fetchone(
            f"SELECT COUNT(*) AS total FROM products {where_sql}",
            params
        )
        raw_total = int(raw_total_row.get("total", 0))

        if merge_same_sku:
            all_items = db.fetchall(
                f"SELECT * FROM products {where_sql} ORDER BY updated_at DESC",
                tuple(params)
            )

            group_map = {}
            for item in all_items:
                key = f"{item.get('shop_name', '')}_{item.get('sku', '')}"
                if key not in group_map:
                    group_map[key] = []
                group_map[key].append(item)

            merged_items = []
            for key, group in group_map.items():
                first_item = dict(group[0])
                first_item['_group_key'] = key
                first_item['_group_size'] = len(group)
                first_item['_group_items'] = [dict(item) for item in group]
                merged_items.append(first_item)

            merged_total = len(merged_items)
            total = merged_total
            pages = max(1, (total + page_size - 1) // page_size)
            paginated_items = merged_items[offset:offset + page_size]
            items = paginated_items
        else:
            items = db.fetchall(
                f"SELECT * FROM products {where_sql} ORDER BY updated_at DESC LIMIT ? OFFSET ?",
                tuple(list(params) + [page_size, offset])
            )
            total = raw_total
            pages = max(1, (total + page_size - 1) // page_size)
            merged_total = total

        for item in items:
            item = ProductDAO._add_preview_url(item)
            if item.get('_group_items'):
                item['_group_items'] = [ProductDAO._add_preview_url(sub) for sub in item['_group_items']]

        return {
            "items": items,
            "total": total,
            "raw_total": raw_total,
            "merged_total": merged_total,
            "page": page,
            "page_size": page_size,
            "pages": pages,
        }

    @staticmethod
    def list_for_export(
        shop_name: str = "",
        shop_profile_id: str = "",
        title_keyword: str = "",
        sku_keyword: str = "",
        douyin_item_id_keyword: str = "",
        status: str = ""
    ) -> List[Dict[str, Any]]:
        result = ProductDAO.list_page(
            page=1,
            page_size=100,
            shop_name=shop_name,
            shop_profile_id=shop_profile_id,
            title_keyword=title_keyword,
            sku_keyword=sku_keyword,
            douyin_item_id_keyword=douyin_item_id_keyword,
            status=status,
        )
        total = result["total"]
        if total <= result["page_size"]:
            return result["items"]
        where_sql, params = ProductDAO._build_where_sql(
            shop_name=shop_name,
            shop_profile_id=shop_profile_id,
            title_keyword=title_keyword,
            sku_keyword=sku_keyword,
            douyin_item_id_keyword=douyin_item_id_keyword,
            status=status,
        )
        return db.fetchall(
            f"SELECT * FROM products {where_sql} ORDER BY updated_at DESC",
            params,
        )

    @staticmethod
    def _build_where_sql(
        shop_name: str = "",
        shop_profile_id: str = "",
        title_keyword: str = "",
        sku_keyword: str = "",
        douyin_item_id_keyword: str = "",
        status: str = "",
        source_price_min: float = None,
        source_price_max: float = None,
    ):
        where_clauses = []
        params: List[Any] = []

        if shop_profile_id:
            where_clauses.append("(shop_profile_id = ? OR (IFNULL(shop_profile_id, '') = '' AND shop_name = ?))")
            params.extend([shop_profile_id, shop_name])
        elif shop_name:
            where_clauses.append("shop_name = ?")
            params.append(shop_name)

        if title_keyword:
            where_clauses.append("douyin_title LIKE ?")
            params.append(f"%{title_keyword}%")

        if sku_keyword:
            where_clauses.append("sku LIKE ?")
            params.append(f"%{sku_keyword}%")

        if douyin_item_id_keyword:
            where_clauses.append("douyin_item_id LIKE ?")
            params.append(f"%{douyin_item_id_keyword}%")

        if status:
            where_clauses.append("IFNULL(status, 'active') = ?")
            params.append(status)

        if source_price_min is not None:
            where_clauses.append("source_price >= ?")
            params.append(float(source_price_min))

        if source_price_max is not None:
            where_clauses.append("source_price <= ?")
            params.append(float(source_price_max))

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        return where_sql, tuple(params)

    @staticmethod
    def update_fields(
        json_path: str,
        title: Optional[str] = None,
        douyin_title: Optional[str] = None,
        douyin_url: Optional[str] = None,
        douyin_item_id: Optional[str] = None,
        status: Optional[str] = None
    ):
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
        if douyin_item_id is not None:
            data["douyin_item_id"] = douyin_item_id
        if status is not None:
            data["status"] = status
        data["updated_at"] = get_shanghai_time().isoformat()
        db.execute(
            "UPDATE products SET title=?, douyin_title=?, douyin_url=?, douyin_item_id=?, status=?, updated_at=? WHERE json_path=?",
            (data["title"], data["douyin_title"], data["douyin_url"], data.get("douyin_item_id", ""), data.get("status", "active"), data["updated_at"], json_path)
        )
        return data

    @staticmethod
    def set_status(json_path: str, status: str):
        normalized_status = (status or "").strip() or "active"
        db.execute(
            "UPDATE products SET status = ?, updated_at = ? WHERE json_path = ?",
            (normalized_status, get_shanghai_time().isoformat(), json_path)
        )
        return db.fetchone("SELECT * FROM products WHERE json_path = ?", (json_path,))

    @staticmethod
    def delete(json_path: str):
        db.execute("DELETE FROM products WHERE json_path = ?", (json_path,))
        return True


# ============================================================================
# Shop Detail DAO
# ============================================================================

class ShopDetailDAO:
    """Database access for shop details."""

    @staticmethod
    def get(shop_id: str) -> Optional[Dict[str, Any]]:
        return db.fetchone("SELECT * FROM shop_details WHERE shop_id = ?", (shop_id,))

    @staticmethod
    def upsert(shop_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        now = get_shanghai_time().isoformat()
        existing = ShopDetailDAO.get(shop_id)
        if existing:
            db.execute("""
                UPDATE shop_details SET
                    salesperson=?, min_order=?, shipping_type=?, payment_type=?,
                    rating=?, last_contact_at=?, contract_start=?, contract_end=?,
                    logo_image=?, remarks=?, updated_at=?
                WHERE shop_id=?
            """, (
                data.get('salesperson', ''),
                data.get('min_order', ''),
                data.get('shipping_type', ''),
                data.get('payment_type', ''),
                data.get('rating', 0) or 0,
                data.get('last_contact_at', ''),
                data.get('contract_start', ''),
                data.get('contract_end', ''),
                data.get('logo_image', ''),
                data.get('remarks', ''),
                now,
                shop_id,
            ))
        else:
            db.execute("""
                INSERT INTO shop_details
                (shop_id, salesperson, min_order, shipping_type, payment_type,
                 rating, last_contact_at, contract_start, contract_end,
                 logo_image, remarks, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                shop_id,
                data.get('salesperson', ''),
                data.get('min_order', ''),
                data.get('shipping_type', ''),
                data.get('payment_type', ''),
                data.get('rating', 0) or 0,
                data.get('last_contact_at', ''),
                data.get('contract_start', ''),
                data.get('contract_end', ''),
                data.get('logo_image', ''),
                data.get('remarks', ''),
                now,
                now,
            ))
        return ShopDetailDAO.get(shop_id)

    @staticmethod
    def delete(shop_id: str):
        db.execute("DELETE FROM shop_details WHERE shop_id = ?", (shop_id,))
        return True


# ============================================================================
# Shop Contact DAO
# ============================================================================

class ShopContactDAO:
    """Database access for shop contacts."""

    CONTACT_TYPES = ['phone', 'mobile', 'qq', 'qq_group', 'wechat_id', 'wechat_qr', 'email', 'address', 'business_address', 'other']

    @staticmethod
    def list_by_shop(shop_id: str) -> List[Dict[str, Any]]:
        return db.fetchall(
            "SELECT * FROM shop_contacts WHERE shop_id = ? ORDER BY is_primary DESC, created_at",
            (shop_id,)
        )

    @staticmethod
    def get(contact_id: int) -> Optional[Dict[str, Any]]:
        return db.fetchone("SELECT * FROM shop_contacts WHERE id = ?", (contact_id,))

    @staticmethod
    def create(data: Dict[str, Any]) -> Dict[str, Any]:
        now = get_shanghai_time().isoformat()
        cursor = db.execute("""
            INSERT INTO shop_contacts
            (shop_id, contact_type, contact_value, contact_image,
             contact_name, contact_position, is_primary, is_valid, last_used_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data.get('shop_id', ''),
            data.get('contact_type', ''),
            data.get('contact_value', ''),
            data.get('contact_image', ''),
            data.get('contact_name', ''),
            data.get('contact_position', ''),
            1 if data.get('is_primary') else 0,
            1 if data.get('is_valid', True) else 0,
            data.get('last_used_at', ''),
            now,
        ))
        contact_id = cursor.lastrowid
        return ShopContactDAO.get(contact_id)

    @staticmethod
    def update(contact_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        existing = ShopContactDAO.get(contact_id)
        if not existing:
            return None
        db.execute("""
            UPDATE shop_contacts SET
                contact_type=?, contact_value=?, contact_image=?,
                contact_name=?, contact_position=?, is_primary=?, is_valid=?, last_used_at=?
            WHERE id=?
        """, (
            data.get('contact_type', existing['contact_type']),
            data.get('contact_value', existing['contact_value']),
            data.get('contact_image', existing['contact_image']),
            data.get('contact_name', existing['contact_name']),
            data.get('contact_position', existing['contact_position']),
            1 if data.get('is_primary', existing['is_primary']) else 0,
            1 if data.get('is_valid', existing['is_valid']) else 0,
            data.get('last_used_at', existing.get('last_used_at', '')),
            contact_id,
        ))
        return ShopContactDAO.get(contact_id)

    @staticmethod
    def delete(contact_id: int):
        db.execute("DELETE FROM shop_contacts WHERE id = ?", (contact_id,))
        return True

    @staticmethod
    def delete_by_shop(shop_id: str):
        db.execute("DELETE FROM shop_contacts WHERE shop_id = ?", (shop_id,))
        return True

    @staticmethod
    def count_by_type(shop_id: str) -> Dict[str, int]:
        rows = db.fetchall(
            "SELECT contact_type, COUNT(*) as cnt FROM shop_contacts WHERE shop_id = ? AND is_valid=1 GROUP BY contact_type",
            (shop_id,)
        )
        return {row['contact_type']: row['cnt'] for row in rows}


# ============================================================================
# Knowledge Base DAO
# ============================================================================

class KnowledgeCategoryDAO:
    """Database access for knowledge categories."""

    @staticmethod
    def list_all() -> List[Dict[str, Any]]:
        return db.fetchall("SELECT * FROM knowledge_categories ORDER BY sort_order, id", ())

    @staticmethod
    def get(category_id: int) -> Optional[Dict[str, Any]]:
        return db.fetchone("SELECT * FROM knowledge_categories WHERE id = ?", (category_id,))

    @staticmethod
    def create(data: Dict[str, Any]) -> Dict[str, Any]:
        now = get_shanghai_time().isoformat()
        cursor = db.execute("""
            INSERT INTO knowledge_categories (name, color, sort_order, created_at)
            VALUES (?, ?, ?, ?)
        """, (
            data.get('name', ''),
            data.get('color', '#3b82f6'),
            data.get('sort_order', 0),
            now,
        ))
        category_id = cursor.lastrowid
        return KnowledgeCategoryDAO.get(category_id)

    @staticmethod
    def update(category_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        existing = KnowledgeCategoryDAO.get(category_id)
        if not existing:
            return None
        db.execute("""
            UPDATE knowledge_categories SET name=?, color=?, sort_order=? WHERE id=?
        """, (
            data.get('name', existing['name']),
            data.get('color', existing['color']),
            data.get('sort_order', existing['sort_order']),
            category_id,
        ))
        return KnowledgeCategoryDAO.get(category_id)

    @staticmethod
    def delete(category_id: int):
        db.execute("DELETE FROM knowledge_categories WHERE id = ?", (category_id,))
        return True


class KnowledgeNoteDAO:
    """Database access for knowledge notes."""

    @staticmethod
    def list_all(category: str = None, keyword: str = None) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM knowledge_notes WHERE 1=1"
        params = []
        if category:
            sql += " AND category = ?"
            params.append(category)
        if keyword:
            sql += " AND (title LIKE ? OR content LIKE ?)"
            params.extend([f'%{keyword}%', f'%{keyword}%'])
        sql += " ORDER BY is_pinned DESC, updated_at DESC"
        return db.fetchall(sql, tuple(params))

    @staticmethod
    def get(note_id: int) -> Optional[Dict[str, Any]]:
        note = db.fetchone("SELECT * FROM knowledge_notes WHERE id = ?", (note_id,))
        if note:
            db.execute("UPDATE knowledge_notes SET view_count = view_count + 1 WHERE id = ?", (note_id,))
        return note

    @staticmethod
    def create(data: Dict[str, Any]) -> Dict[str, Any]:
        now = get_shanghai_time().isoformat()
        cursor = db.execute("""
            INSERT INTO knowledge_notes (title, content, category, tags, is_pinned, view_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data.get('title', ''),
            data.get('content', ''),
            data.get('category', ''),
            data.get('tags', ''),
            1 if data.get('is_pinned') else 0,
            0,
            now,
            now,
        ))
        note_id = cursor.lastrowid
        return KnowledgeNoteDAO.get(note_id)

    @staticmethod
    def update(note_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        existing = KnowledgeNoteDAO.get(note_id)
        if not existing:
            return None
        now = get_shanghai_time().isoformat()
        db.execute("""
            UPDATE knowledge_notes SET title=?, content=?, category=?, tags=?, is_pinned=?, updated_at=?
            WHERE id=?
        """, (
            data.get('title', existing['title']),
            data.get('content', existing['content']),
            data.get('category', existing['category']),
            data.get('tags', existing['tags']),
            1 if data.get('is_pinned') else 0,
            now,
            note_id,
        ))
        return KnowledgeNoteDAO.get(note_id)

    @staticmethod
    def delete(note_id: int):
        db.execute("DELETE FROM knowledge_notes WHERE id = ?", (note_id,))
        return True

    @staticmethod
    def toggle_pin(note_id: int) -> Optional[Dict[str, Any]]:
        note = KnowledgeNoteDAO.get(note_id)
        if not note:
            return None
        new_pinned = 0 if note['is_pinned'] else 1
        db.execute("UPDATE knowledge_notes SET is_pinned = ? WHERE id = ?", (new_pinned, note_id))
        return KnowledgeNoteDAO.get(note_id)


class SizeChartSupplementDAO:

    @staticmethod
    def add_supplement(task_id: str, json_path: str, size_chart_path: str):
        db.execute('''
            INSERT OR REPLACE INTO size_chart_supplements (task_id, json_path, size_chart_path, supplemented_at)
            VALUES (?, ?, ?, ?)
        ''', (task_id, json_path, size_chart_path, get_shanghai_time().isoformat()))

    @staticmethod
    def is_supplemented(task_id: str) -> bool:
        row = db.fetchone(
            "SELECT 1 FROM size_chart_supplements WHERE task_id = ?",
            (task_id,)
        )
        return row is not None

    @staticmethod
    def get_supplemented_task_ids() -> set:
        rows = db.fetchall("SELECT task_id FROM size_chart_supplements")
        return {row['task_id'] for row in rows}

    @staticmethod
    def get_supplement_info(task_id: str) -> Optional[Dict]:
        return db.fetchone(
            "SELECT * FROM size_chart_supplements WHERE task_id = ?",
            (task_id,)
        )


class TitleCacheDAO:

    @staticmethod
    def set_title(json_path: str, title: str):
        db.execute('''
            INSERT OR REPLACE INTO title_cache (json_path, title, cached_at)
            VALUES (?, ?, ?)
        ''', (json_path, title, get_shanghai_time().isoformat()))

    @staticmethod
    def get_title(json_path: str) -> Optional[str]:
        row = db.fetchone(
            "SELECT title FROM title_cache WHERE json_path = ?",
            (json_path,)
        )
        return row['title'] if row else None

    @staticmethod
    def has_title(json_path: str) -> bool:
        return TitleCacheDAO.get_title(json_path) is not None

    @staticmethod
    def delete_title(json_path: str):
        db.execute("DELETE FROM title_cache WHERE json_path = ?", (json_path,))

    @staticmethod
    def get_all_cached_titles() -> List[Dict]:
        return db.fetchall("SELECT * FROM title_cache ORDER BY cached_at DESC")


# ============================================================================
# Wash Label Template DAO
# ============================================================================

class WashLabelTemplateDAO:
    """Database access for wash label templates."""

    @staticmethod
    def list_all() -> List[Dict[str, Any]]:
        rows = db.fetchall("SELECT * FROM wash_label_templates ORDER BY name", ())
        return [WashLabelTemplateDAO._normalize_row(r) for r in rows]

    @staticmethod
    def get_by_id(template_id: int) -> Optional[Dict[str, Any]]:
        row = db.fetchone("SELECT * FROM wash_label_templates WHERE id = ?", (template_id,))
        return WashLabelTemplateDAO._normalize_row(row) if row else None

    @staticmethod
    def get_by_name(name: str) -> Optional[Dict[str, Any]]:
        row = db.fetchone("SELECT * FROM wash_label_templates WHERE name = ?", (name,))
        return WashLabelTemplateDAO._normalize_row(row) if row else None

    @staticmethod
    def _normalize_row(row: Dict[str, Any]) -> Dict[str, Any]:
        if not row:
            return row
        row = dict(row)
        for bool_field in ['wash_30', 'no_bleach', 'line_dry', 'no_dry_clean']:
            if bool_field in row:
                row[bool_field] = bool(row[bool_field])
        return row

    @staticmethod
    def create(data: Dict[str, Any]) -> Dict[str, Any]:
        now = get_shanghai_time().isoformat()
        cursor = db.execute(
            """
            INSERT INTO wash_label_templates
            (name, width, height, title, product_name, fabric, lining, color, size,
             standard, safety_level, wash_instruction, brand, manufacturer, address,
             wash_30, no_bleach, line_dry, no_dry_clean, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get('name', ''),
                int(data.get('width', 450)),
                int(data.get('height', 600)),
                data.get('title', ''),
                data.get('product_name', ''),
                data.get('fabric', ''),
                data.get('lining', ''),
                data.get('color', ''),
                data.get('size', ''),
                data.get('standard', ''),
                data.get('safety_level', ''),
                data.get('wash_instruction', ''),
                data.get('brand', ''),
                data.get('manufacturer', ''),
                data.get('address', ''),
                1 if data.get('wash_30', True) else 0,
                1 if data.get('no_bleach', True) else 0,
                1 if data.get('line_dry', True) else 0,
                1 if data.get('no_dry_clean', True) else 0,
                now, now,
            )
        )
        return WashLabelTemplateDAO.get_by_id(cursor.lastrowid)

    @staticmethod
    def update(template_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        existing = WashLabelTemplateDAO.get_by_id(template_id)
        if not existing:
            return None
        now = get_shanghai_time().isoformat()
        db.execute(
            """
            UPDATE wash_label_templates SET
                name=?, width=?, height=?, title=?, product_name=?, fabric=?,
                lining=?, color=?, size=?, standard=?, safety_level=?,
                wash_instruction=?, brand=?, manufacturer=?, address=?,
                wash_30=?, no_bleach=?, line_dry=?, no_dry_clean=?, updated_at=?
            WHERE id=?
            """,
            (
                data.get('name', existing['name']),
                int(data.get('width', existing['width'])),
                int(data.get('height', existing['height'])),
                data.get('title', existing['title']),
                data.get('product_name', existing['product_name']),
                data.get('fabric', existing['fabric']),
                data.get('lining', existing['lining']),
                data.get('color', existing['color']),
                data.get('size', existing['size']),
                data.get('standard', existing['standard']),
                data.get('safety_level', existing['safety_level']),
                data.get('wash_instruction', existing['wash_instruction']),
                data.get('brand', existing['brand']),
                data.get('manufacturer', existing['manufacturer']),
                data.get('address', existing['address']),
                1 if data.get('wash_30', True) else 0,
                1 if data.get('no_bleach', True) else 0,
                1 if data.get('line_dry', True) else 0,
                1 if data.get('no_dry_clean', True) else 0,
                now, template_id,
            )
        )
        return WashLabelTemplateDAO.get_by_id(template_id)

    @staticmethod
    def delete(template_id: int):
        db.execute("DELETE FROM wash_label_templates WHERE id = ?", (template_id,))
        return True


# ============================================================================
# Wash Label Cache DAO
# ============================================================================

def _format_fabric_text(fabric_list):
    """Format dom.fabric array into readable text.

    Handles float percent values (e.g., "51.3"). When "其他材质" (or similar)
    has a small percent, it represents the residual and should be excluded
    from the "其他" calculation.

    Examples:
        [{"name":"聚酯纤维","percent":"95"},{"name":"氨纶","percent":"5"}]
        -> "聚酯纤维95% 氨纶5%"

        [{"name":"棉","percent":"51.3"},{"name":"聚酯纤维","percent":"43"},{"name":"再生纤维素纤维","percent":"5.1"},{"name":"其他材质","percent":"0.6"}]
        -> "棉51.3% 聚酯纤维43% 再生纤维素纤维5.1%"
        (其他材质0.6%是残余量，不单独显示)

        [{"name":"棉","percent":"50"},{"name":"聚酯纤维","percent":""}]
        -> "棉50% 聚酯纤维50%" (空百分比的成分补充为 100-已知)
    """
    if not fabric_list:
        return ""

    known = []
    unknown_names = []

    for item in fabric_list:
        name = str(item.get("name", "")).strip() if item.get("name") else ""
        percent_str = str(item.get("percent", "")).strip() if item.get("percent") else ""

        if not name:
            continue

        if percent_str:
            try:
                p = float(percent_str)
                known.append((name, p))
            except ValueError:
                unknown_names.append(name)
        else:
            unknown_names.append(name)

    known.sort(key=lambda x: x[1], reverse=True)
    known_sum = sum(p for _, p in known)

    parts = []
    residual_shown = False

    for name, p in known:
        is_residual = "其他" in name or "其它" in name
        if is_residual and p < 1.0:
            continue
        parts.append(f"{name}{p}%")
        if is_residual:
            residual_shown = True

    if unknown_names and not residual_shown:
        other_percent = round(100 - known_sum, 1)
        if other_percent > 0:
            parts.append(f"其他{other_percent}%")

    return " ".join(parts)


class WashLabelCacheDAO:
    """Database access for wash label cache."""

    @staticmethod
    def list_all() -> List[Dict[str, Any]]:
        return db.fetchall("""
            SELECT c.*, t.name as template_name
            FROM wash_label_cache c
            LEFT JOIN wash_label_templates t ON c.template_id = t.id
            ORDER BY c.created_at DESC
        """, ())

    @staticmethod
    def get_by_key(template_id: int, fabric_text: str) -> Optional[Dict[str, Any]]:
        return db.fetchone(
            "SELECT * FROM wash_label_cache WHERE template_id = ? AND fabric_text = ?",
            (template_id, fabric_text)
        )

    @staticmethod
    def exists(template_id: int, fabric_text: str) -> bool:
        row = WashLabelCacheDAO.get_by_key(template_id, fabric_text)
        return row is not None

    @staticmethod
    def create(template_id: int, fabric_text: str, image_path: str) -> Dict[str, Any]:
        now = get_shanghai_time().isoformat()
        cursor = db.execute(
            "INSERT INTO wash_label_cache (template_id, fabric_text, image_path, created_at) VALUES (?, ?, ?, ?)",
            (template_id, fabric_text, image_path, now)
        )
        return WashLabelCacheDAO.get_by_key(template_id, fabric_text)

    @staticmethod
    def delete(cache_id: int):
        db.execute("DELETE FROM wash_label_cache WHERE id = ?", (cache_id,))
        return True

    @staticmethod
    def clear():
        db.execute("DELETE FROM wash_label_cache", ())
        return True


# ============================================================================
# Wash Label Strategy DAO
# ============================================================================

class WashLabelStrategyDAO:
    """Database access for wash label strategy."""

    @staticmethod
    def get_strategy() -> Dict[str, Any]:
        row = db.fetchone("SELECT output_dir, strategy_chain, updated_at FROM wash_label_strategy WHERE id = 1")
        if not row:
            return {"output_dir": "uploads/wash_labels", "strategy_chain": []}
        try:
            chain = json.loads(row["strategy_chain"])
        except Exception:
            chain = []
        return {
            "output_dir": row["output_dir"],
            "strategy_chain": chain,
            "updated_at": row.get("updated_at")
        }

    @staticmethod
    def save_strategy(output_dir: str, strategy_chain: List[Dict[str, Any]]):
        chain_json = json.dumps(strategy_chain, ensure_ascii=False)
        db.execute(
            "UPDATE wash_label_strategy SET output_dir = ?, strategy_chain = ?, updated_at = ? WHERE id = 1",
            (output_dir, chain_json, get_shanghai_time().isoformat())
        )
        return WashLabelStrategyDAO.get_strategy()


# ============================================================================
# Business Opportunity Log DAO
# ============================================================================

class BusinessOpportunityLogDAO:
    """Database access for business opportunity association logs."""

    @staticmethod
    def create(keyword: str, filter_keyword: str = "") -> int:
        now = get_shanghai_time().isoformat()
        cursor = db.execute(
            """INSERT INTO business_opportunity_logs (keyword, filter_keyword, status, started_at, created_at)
               VALUES (?, ?, 'running', ?, ?)""",
            (keyword, filter_keyword, now, now)
        )
        return cursor.lastrowid

    @staticmethod
    def update_success(log_id: int, associated_count: int):
        db.execute(
            """UPDATE business_opportunity_logs
               SET status='completed', associated_count=?, completed_at=?
               WHERE id=?""",
            (associated_count, get_shanghai_time().isoformat(), log_id)
        )

    @staticmethod
    def update_error(log_id: int, error: str):
        db.execute(
            """UPDATE business_opportunity_logs
               SET status='failed', error=?, completed_at=?
               WHERE id=?""",
            (error, get_shanghai_time().isoformat(), log_id)
        )

    @staticmethod
    def get_recent(limit: int = 100) -> List[Dict[str, Any]]:
        return db.fetchall(
            "SELECT * FROM business_opportunity_logs ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )

    @staticmethod
    def get_running() -> List[Dict[str, Any]]:
        return db.fetchall(
            "SELECT * FROM business_opportunity_logs WHERE status = 'running' ORDER BY created_at"
        )

    @staticmethod
    def clear():
        db.execute("DELETE FROM business_opportunity_logs")
        return True


# ============================================================================
# Legacy JSON migration
# ============================================================================

def migrate_from_json():
    """Import legacy JSON files into SQLite once."""
    if ConfigDAO.get("system.migration.legacy_import_done", False):
        print("[Database] migration flag exists in database, skip legacy JSON import")
        return

    print("[Database] start importing legacy JSON data")

    config_file = BASE_DIR / "config.json"
    if config_file.exists():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                config = json.load(f)
            for key, value in config.items():
                ConfigDAO.set(key, value)
            print(f"[Database] imported config entries: {len(config)}")
        except Exception as e:
            print(f"[Database] import config.json failed: {e}")

    scraper_config_file = BASE_DIR / "scraper_config.json"
    if scraper_config_file.exists():
        try:
            with open(scraper_config_file, "r", encoding="utf-8") as f:
                scraper_config = json.load(f)
            ConfigDAO.set("scraper", scraper_config)
            print("[Database] imported scraper config")
        except Exception as e:
            print(f"[Database] import scraper_config.json failed: {e}")

    upload_results_file = BASE_DIR / "logs" / "upload_results.json"
    if upload_results_file.exists():
        try:
            with open(upload_results_file, "r", encoding="utf-8") as f:
                upload_results = json.load(f)
            for item in upload_results:
                if not isinstance(item, dict):
                    continue
                UploadResultDAO.create(
                    product_name=item.get("product_name", ""),
                    success=bool(item.get("success")),
                    title=item.get("title", ""),
                    price=item.get("price", 0),
                    error=item.get("error", ""),
                    json_path=item.get("json_path", ""),
                    timestamp=item.get("timestamp"),
                )
            print(f"[Database] imported upload results: {len(upload_results)}")
        except Exception as e:
            print(f"[Database] import upload_results.json failed: {e}")

    daily_logs_dir = BASE_DIR / "daily_logs"
    if daily_logs_dir.exists():
        try:
            imported_count = 0
            for file_path in daily_logs_dir.glob("*.md"):
                content = file_path.read_text(encoding="utf-8")
                DailyLogDAO.upsert(file_path.stem, content, str(file_path))
                imported_count += 1
            print(f"[Database] imported daily logs: {imported_count}")
        except Exception as e:
            print(f"[Database] import daily_logs failed: {e}")

    task_queue_dir = BASE_DIR / "task_queue" / "task_queue_data"
    pending_file = task_queue_dir / "pending_tasks.json"
    if pending_file.exists():
        try:
            with open(pending_file, "r", encoding="utf-8") as f:
                tasks = json.load(f)
            for task in tasks:
                if task.get("status") == "processing":
                    task["status"] = "pending"
                TaskDAO.add_task(task)
            print(f"[Database] imported pending tasks: {len(tasks)}")
        except Exception as e:
            print(f"[Database] import pending_tasks.json failed: {e}")

    processed_file = task_queue_dir / "processed_tasks.json"
    if processed_file.exists():
        try:
            with open(processed_file, "r", encoding="utf-8") as f:
                processed = json.load(f)
            for task_id, info in processed.items():
                if isinstance(info, dict):
                    info["task_id"] = task_id
                else:
                    info = {"task_id": task_id, "completed_at": info}
                ProcessedTaskDAO.add_processed(info)
            print(f"[Database] imported processed tasks: {len(processed)}")
        except Exception as e:
            print(f"[Database] import processed_tasks.json failed: {e}")

    ConfigDAO.set("system.migration.legacy_import_done", True)
    print("[Database] legacy JSON import completed")

# Run legacy JSON migration on module load.
migrate_from_json()

