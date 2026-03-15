import os
import json
import uuid
import threading
import time
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict
from database import TaskDAO, ProcessedTaskDAO

BASE_DIR = Path(__file__).parent.resolve()
QUEUE_DIR = BASE_DIR / "task_queue_data"
QUEUE_DIR.mkdir(exist_ok=True)


def _get_product_info(folder_path: str) -> Dict:
    """从 info.json 中读取商品信息"""
    try:
        info_path = Path(folder_path) / "info.json"
        if not info_path.exists():
            return {}
        with open(info_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data
    except Exception as e:
        print(f"读取商品信息失败: {folder_path}, error: {e}")
        return {}


def _get_task_id(folder_path: str) -> str:
    """生成任务唯一标识: shop_name + sku -> folder_name"""
    data = _get_product_info(folder_path)
    
    shop_name = data.get('shop_name', '') or ''
    sku = data.get('sku', '') or ''
    
    # 使用 shop_name + sku 作为唯一标识
    if shop_name and sku:
        return f"{shop_name}_{sku}"
    
    # 如果没有 shop_name 或 sku，使用文件夹名
    folder_name = Path(folder_path).name
    return folder_name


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

    def add_task(self, folder_path: str) -> Optional[str]:
        """添加任务到队列"""
        folder_name = Path(folder_path).name
        task_id = _get_task_id(folder_path)
        
        # 检查是否已处理
        if self.is_processed(folder_path):
            print(f"商品已处理，跳过: {task_id}")
            return None

        # 检查是否已在队列中
        existing = TaskDAO.get_task(task_id)
        if existing:
            print(f"商品已在队列中，跳过: {task_id}")
            return None

        # 读取商品信息
        product_info = _get_product_info(folder_path)
        
        task = {
            'task_id': task_id,
            'folder_path': folder_path,
            'folder_name': folder_name,
            'shop_name': product_info.get('shop_name', ''),
            'sku': product_info.get('sku', ''),
            'title': product_info.get('title', ''),
            'price': product_info.get('price', ''),
            'status': 'pending',
            'created_at': datetime.now().isoformat(),
            'retry_count': 0
        }
        
        if TaskDAO.add_task(task):
            print(f"添加任务成功: {task_id}")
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

    def mark_completed(self, task_id: str):
        """标记任务完成"""
        task = TaskDAO.get_task(task_id)
        if task:
            # 从任务表删除
            TaskDAO.remove_task(task_id)
            
            # 添加到已处理表
            ProcessedTaskDAO.add_processed({
                'task_id': task_id,
                'folder_name': task.get('folder_name', ''),
                'folder_path': task.get('folder_path', ''),
                'shop_name': task.get('shop_name', ''),
                'sku': task.get('sku', ''),
                'title': task.get('title', ''),
                'completed_at': datetime.now().isoformat()
            })
            print(f"任务完成: {task_id}")

    def mark_failed(self, task_id: str, error: str = None):
        """标记任务失败"""
        task = TaskDAO.get_task(task_id)
        if task:
            retry_count = task.get('retry_count', 0) + 1
            if retry_count >= 3:
                # 超过重试次数，从队列移除
                TaskDAO.remove_task(task_id)
                print(f"任务失败超过3次，已移除: {task_id}")
            else:
                # 更新状态和错误信息
                TaskDAO.update_status(task_id, 'failed', error)
                print(f"任务失败，已记录错误: {task_id}")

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
            'auto_upload_enabled': self._auto_upload_enabled
        }

    def get_all_tasks(self) -> List[Dict]:
        """获取所有任务"""
        return TaskDAO.get_all_tasks()

    def get_processed_tasks(self) -> Dict:
        """获取已处理任务列表"""
        tasks = ProcessedTaskDAO.get_all()
        return {t['task_id']: t for t in tasks}

    def clear_queue(self):
        """清空队列"""
        TaskDAO.clear_tasks()
        print("队列已清空")

    def set_auto_upload(self, enabled: bool):
        """设置自动上传"""
        self._auto_upload_enabled = enabled

    def is_auto_upload_enabled(self) -> bool:
        """是否启用自动上传"""
        return self._auto_upload_enabled

    def get_processed_count(self) -> int:
        """获取已处理任务数量"""
        return ProcessedTaskDAO.count()

    def reset_processed_record(self, task_id: str = None):
        """重置已处理记录"""
        if task_id:
            ProcessedTaskDAO.remove(task_id)
            print(f"重置已处理记录: {task_id}")
        else:
            ProcessedTaskDAO.clear()
            print("重置所有已处理记录")

    def remove_task(self, task_id: str) -> bool:
        """从队列中移除指定任务"""
        existing = TaskDAO.get_task(task_id)
        if existing:
            TaskDAO.remove_task(task_id)
            print(f"移除任务: {task_id}")
            return True
        return False

    def retry_failed_task(self, task_id: str) -> bool:
        """将失败任务重新投递到队列（重置为 pending 状态）"""
        task = TaskDAO.get_task(task_id)
        if task and task.get('status') == 'failed':
            # 重置状态为 pending，清空错误信息，重置重试计数
            TaskDAO.update_status(task_id, 'pending')
            # 重置重试计数为 0
            from database import db
            db.execute(
                "UPDATE tasks SET retry_count = 0, error = NULL WHERE task_id = ?",
                (task_id,)
            )
            print(f"失败任务已重新投递到队列: {task_id}")
            return True
        return False

    def get_failed_tasks(self) -> List[Dict]:
        """获取所有失败的任务"""
        from database import db
        return db.fetchall("SELECT * FROM tasks WHERE status = 'failed' ORDER BY created_at DESC")


task_queue_manager = TaskQueueManager.get_instance()
