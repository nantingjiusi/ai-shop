import json
import threading
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

from config_manager import config_manager
from database import TaskDAO, ProcessedTaskDAO, PricingStrategyDAO, db, dump_price_strategy_snapshot
from task_queue.priority import prioritize_pending_task

BASE_DIR = Path(__file__).parent.resolve()


def _get_product_info(folder_path: str) -> Dict:
    """从 info.json 读取商品信息"""
    try:
        info_path = Path(folder_path) / "info.json"
        if not info_path.exists():
            return {}
        with open(info_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"读取商品信息失败: {folder_path}, error: {e}")
        return {}


def _get_task_id(folder_path: str) -> str:
    """生成任务唯一标识: shop_name + sku + item_id"""
    data = _get_product_info(folder_path)

    shop_name = (data.get('shop_name') or '').strip()
    sku = (data.get('sku') or '').strip()
    folder_name = Path(folder_path).name
    item_id = ''

    if '_item_' in folder_name:
        item_id = folder_name.split('_item_')[-1].strip()
        if '\\' in item_id:
            item_id = item_id.split('\\')[0].strip()
        if '/' in item_id:
            item_id = item_id.split('/')[0].strip()

    if shop_name and sku and item_id:
        return f"{shop_name}_{sku}_{item_id}"
    if shop_name and sku:
        return f"{shop_name}_{sku}"
    return folder_name


def _extract_item_id(folder_name: str) -> str:
    if '_item_' not in folder_name:
        return ''
    item_id = folder_name.split('_item_')[-1].strip()
    if '\\' in item_id:
        item_id = item_id.split('\\')[0].strip()
    if '/' in item_id:
        item_id = item_id.split('/')[0].strip()
    return item_id


def _build_task_id_from_record(record: Dict) -> str:
    folder_path = record.get('folder_path', '') or ''
    if folder_path:
        return _get_task_id(folder_path)

    shop_name = (record.get('shop_name') or '').strip()
    sku = (record.get('sku') or '').strip()
    folder_name = (record.get('folder_name') or '').strip()
    item_id = _extract_item_id(folder_name)

    if shop_name and sku and item_id:
        return f"{shop_name}_{sku}_{item_id}"
    if shop_name and sku:
        return f"{shop_name}_{sku}"
    return record.get('task_id', '') or folder_name


class TaskQueueManager:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self._processing = False
        self._auto_upload_enabled = False
        self._reset_processing_tasks()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def _reset_processing_tasks(self):
        """系统启动时重置处理中任务为待处理"""
        count = TaskDAO.reset_processing_tasks()
        if count > 0:
            print(f"[TaskQueue] 系统启动，已重置 {count} 个处理中任务为待处理状态")

    def is_processed(self, folder_path: str) -> bool:
        """检查商品是否已处理"""
        task_id = _get_task_id(folder_path)
        return ProcessedTaskDAO.is_processed(task_id)

    def _resolve_strategy_binding(self, strategy_binding: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if strategy_binding:
            return {
                'price_strategy_id': strategy_binding.get('price_strategy_id'),
                'price_strategy_name': strategy_binding.get('price_strategy_name', ''),
                'price_strategy_snapshot': strategy_binding.get('price_strategy_snapshot', ''),
            }

        strategy = None
        strategies = PricingStrategyDAO.list_all(enabled_only=True)
        if strategies:
            strategy = strategies[0]
        else:
            legacy = config_manager.normalize_price_strategy(config_manager.get_price_strategy())
            if legacy.get('percentage') or legacy.get('fixed_fee') or legacy.get('min_profit'):
                strategy = legacy | {'name': legacy.get('name') or '默认策略'}

        if not strategy:
            return {
                'price_strategy_id': None,
                'price_strategy_name': '',
                'price_strategy_snapshot': '',
            }

        return {
            'price_strategy_id': strategy.get('id'),
            'price_strategy_name': strategy.get('name', ''),
            'price_strategy_snapshot': dump_price_strategy_snapshot(strategy),
        }

    def add_task(self, folder_path: str, strategy_binding: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """添加任务到队列"""
        folder_name = Path(folder_path).name
        task_id = _get_task_id(folder_path)

        if self.is_processed(folder_path):
            print(f"商品已处理，跳过: {task_id}")
            return None

        existing = TaskDAO.get_task(task_id)
        if existing:
            print(f"商品已在队列中，跳过: {task_id}")
            return None

        product_info = _get_product_info(folder_path)
        resolved_strategy = self._resolve_strategy_binding(strategy_binding)
        task = {
            'task_id': task_id,
            'folder_path': folder_path,
            'folder_name': folder_name,
            'shop_name': product_info.get('shop_name', ''),
            'sku': product_info.get('sku', ''),
            'title': product_info.get('title', ''),
            'price': product_info.get('price', ''),
            'price_strategy_id': resolved_strategy.get('price_strategy_id'),
            'price_strategy_name': resolved_strategy.get('price_strategy_name', ''),
            'price_strategy_snapshot': resolved_strategy.get('price_strategy_snapshot', ''),
            'status': 'pending',
            'created_at': datetime.now().isoformat(),
            'retry_count': 0,
        }

        if TaskDAO.add_task(task):
            print(f"添加任务到队列: {task_id}")
            return task_id
        return None

    def add_tasks_batch(self, folder_paths: List[str]) -> int:
        """批量添加任务"""
        added_count = 0
        for folder_path in folder_paths:
            if self.add_task(folder_path):
                added_count += 1
        return added_count

    def get_next_task(self) -> Optional[Dict]:
        """获取下一个待处理任务"""
        pending = TaskDAO.get_pending_tasks()
        if pending:
            task = pending[0]
            TaskDAO.update_status(task['task_id'], 'processing')
            return task
        return None

    def mark_completed(self, task_id: str, douyin_item_id: str = '', douyin_url: str = ''):
        """标记任务完成"""
        task = TaskDAO.get_task(task_id)
        if not task:
            return

        TaskDAO.remove_task(task_id)
        ProcessedTaskDAO.add_processed({
            'task_id': task_id,
            'folder_name': task.get('folder_name', ''),
            'folder_path': task.get('folder_path', ''),
            'shop_name': task.get('shop_name', ''),
            'sku': task.get('sku', ''),
            'title': task.get('title', ''),
            'completed_at': datetime.now().isoformat(),
            'douyin_item_id': douyin_item_id,
            'douyin_url': douyin_url,
        })
        print(f"任务已完成: {task_id}")

    def mark_failed(self, task_id: str, error: str = None):
        """标记任务失败"""
        task = TaskDAO.get_task(task_id)
        if not task:
            return

        max_retries = max(0, int(config_manager.get('upload.retry_times', 3) or 0))
        retry_count = task.get('retry_count', 0) + 1
        if retry_count > max_retries:
            TaskDAO.update_status(task_id, 'failed', error)
            db.execute(
                "UPDATE tasks SET retry_count = ?, error = ? WHERE task_id = ?",
                (retry_count, error, task_id)
            )
            print(f"任务失败超过重试次数，已标记为失败: {task_id}")
        else:
            TaskDAO.update_status(task_id, 'pending', error)
            db.execute(
                "UPDATE tasks SET retry_count = ?, error = ? WHERE task_id = ?",
                (retry_count, error, task_id)
            )
            print(f"任务失败，已重置为待重试: {task_id} (第{retry_count}次，共{max_retries}次)")

    def update_failed_reason(self, task_id: str, new_error: str) -> int:
        """更新任务失败原因，同店铺+同SKU的任务统一修改，返回修改数量"""
        task = TaskDAO.get_task(task_id)
        if not task:
            return 0

        shop_id = task.get('shop_id', '')
        shop_name = task.get('shop_name', '')
        sku = task.get('sku', '')

        if not sku:
            TaskDAO.update_error(task_id, new_error)
            return 1

        if shop_id:
            cursor = db.execute(
                "UPDATE tasks SET error = ? WHERE sku = ? AND shop_id = ? AND status = 'failed'",
                (new_error, sku, shop_id)
            )
            count = cursor.rowcount
        elif shop_name:
            cursor = db.execute(
                "UPDATE tasks SET error = ? WHERE sku = ? AND shop_name = ? AND status = 'failed'",
                (new_error, sku, shop_name)
            )
            count = cursor.rowcount
        else:
            cursor = db.execute(
                "UPDATE tasks SET error = ? WHERE sku = ? AND shop_id IS NULL AND shop_name IS NULL AND status = 'failed'",
                (new_error, sku)
            )
            count = cursor.rowcount
        identifier = shop_id or shop_name or '(无)'
        print(f"已更新 {count} 个任务的失败原因（店铺:{identifier}, SKU:{sku}）")
        return count

    def get_queue_status(self) -> Dict:
        """获取队列状态"""
        all_tasks = TaskDAO.get_all_tasks()
        pending = sum(1 for t in all_tasks if t['status'] == 'pending')
        processing = sum(1 for t in all_tasks if t['status'] == 'processing')
        failed = sum(1 for t in all_tasks if t['status'] == 'failed')
        return {
            'pending': pending,
            'processing': processing,
            'failed': failed,
            'total': len(all_tasks),
            'auto_upload_enabled': self._auto_upload_enabled,
        }

    def get_all_tasks(self) -> List[Dict]:
        """获取全部任务"""
        return TaskDAO.get_all_tasks()

    def get_processed_tasks(self) -> Dict:
        """获取已处理任务列表"""
        tasks = ProcessedTaskDAO.get_all()
        return {t['task_id']: t for t in tasks}

    def clear_queue(self):
        """清空队列"""
        TaskDAO.clear_tasks()
        print("任务队列已清空")

    def set_auto_upload(self, enabled: bool):
        """设置自动上传"""
        self._auto_upload_enabled = enabled

    def is_auto_upload_enabled(self) -> bool:
        """是否开启自动上传"""
        return self._auto_upload_enabled

    def get_processed_count(self) -> int:
        """获取已处理任务数量"""
        return ProcessedTaskDAO.count()

    def reset_processed_record(self, task_id: str = None):
        """重置已处理记录"""
        if task_id:
            ProcessedTaskDAO.remove(task_id)
            print(f"已重置已处理记录: {task_id}")
        else:
            ProcessedTaskDAO.clear()
            print("已重置全部已处理记录")

    def remove_task(self, task_id: str) -> bool:
        """从队列中移除指定任务"""
        existing = TaskDAO.get_task(task_id)
        if existing:
            TaskDAO.remove_task(task_id)
            print(f"已移除任务: {task_id}")
            return True
        return False

    def retry_failed_task(self, task_id: str) -> bool:
        """将失败任务重置为 pending 并清空重试信息"""
        task = TaskDAO.get_task(task_id)
        if task and task.get('status') == 'failed':
            TaskDAO.update_status(task_id, 'pending')
            db.execute(
                "UPDATE tasks SET retry_count = 0, error = NULL WHERE task_id = ?",
                (task_id,)
            )
            print(f"失败任务已重置为待处理: {task_id}")
            return True
        return False

    def prioritize_task(self, task_id: str) -> bool:
        """Move a pending task to the front of the queue."""
        success = prioritize_pending_task(task_id)
        if success:
            print(f"[TaskQueue] prioritized task: {task_id}")
        return success

    def get_failed_tasks(self) -> List[Dict]:
        """获取全部失败任务"""
        return db.fetchall("SELECT * FROM tasks WHERE status = 'failed' ORDER BY created_at DESC")

    def get_task(self, task_id: str) -> Optional[Dict]:
        """根据task_id获取任务"""
        return db.fetchone("SELECT * FROM tasks WHERE task_id = ?", (task_id,))

    def repair_processed_task_ids(self) -> Dict:
        """按当前规则修正已完成任务的 task_id"""
        records = ProcessedTaskDAO.get_all()
        updated = 0
        merged = 0
        skipped = 0

        for record in records:
            old_task_id = record.get('task_id', '')
            new_task_id = _build_task_id_from_record(record)

            if not old_task_id or not new_task_id or old_task_id == new_task_id:
                skipped += 1
                continue

            existing = db.fetchone(
                "SELECT task_id, completed_at FROM processed_tasks WHERE task_id = ?",
                (new_task_id,)
            )

            if existing:
                db.execute("DELETE FROM processed_tasks WHERE task_id = ?", (old_task_id,))
                merged += 1
                continue

            db.execute(
                "UPDATE processed_tasks SET task_id = ? WHERE task_id = ?",
                (new_task_id, old_task_id)
            )
            updated += 1

        return {
            "total": len(records),
            "updated": updated,
            "merged": merged,
            "skipped": skipped,
        }


task_queue_manager = TaskQueueManager.get_instance()
