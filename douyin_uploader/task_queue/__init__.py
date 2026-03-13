import os
import json
import uuid
import threading
import time
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict

BASE_DIR = Path(__file__).parent.resolve()
QUEUE_DIR = BASE_DIR / "task_queue_data"
QUEUE_DIR.mkdir(exist_ok=True)

PENDING_TASKS_FILE = QUEUE_DIR / "pending_tasks.json"
PROCESSED_TASKS_FILE = QUEUE_DIR / "processed_tasks.json"
FAILED_TASKS_FILE = QUEUE_DIR / "failed_tasks.json"


class TaskQueueManager:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self._task_queue = []
        self._processing = False
        self._auto_upload_enabled = False
        self._load_tasks()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def _load_tasks(self):
        if PENDING_TASKS_FILE.exists():
            try:
                with open(PENDING_TASKS_FILE, 'r', encoding='utf-8') as f:
                    self._task_queue = json.load(f)
            except Exception:
                self._task_queue = []

    def _save_pending_tasks(self):
        try:
            with open(PENDING_TASKS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self._task_queue, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存待处理任务失败: {e}")

    def _get_processed_tasks(self) -> Dict:
        if PROCESSED_TASKS_FILE.exists():
            try:
                with open(PROCESSED_TASKS_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def _save_processed_tasks(self, tasks: Dict):
        try:
            with open(PROCESSED_TASKS_FILE, 'w', encoding='utf-8') as f:
                json.dump(tasks, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存已处理任务失败: {e}")

    def is_processed(self, folder_path: str) -> bool:
        processed = self._get_processed_tasks()
        folder_name = Path(folder_path).name
        return folder_name in processed

    def add_task(self, folder_path: str) -> Optional[str]:
        folder_name = Path(folder_path).name
        if self.is_processed(folder_path):
            return None

        for task in self._task_queue:
            if task['folder_name'] == folder_name:
                return None

        task_id = str(uuid.uuid4())
        task = {
            'task_id': task_id,
            'folder_path': folder_path,
            'folder_name': folder_name,
            'status': 'pending',
            'created_at': datetime.now().isoformat(),
            'retry_count': 0
        }
        self._task_queue.append(task)
        self._save_pending_tasks()
        return task_id

    def add_tasks_batch(self, folder_paths: List[str]) -> int:
        added_count = 0
        for folder_path in folder_paths:
            if self.add_task(folder_path):
                added_count += 1
        return added_count

    def get_next_task(self) -> Optional[Dict]:
        for task in self._task_queue:
            if task['status'] == 'pending':
                task['status'] = 'processing'
                task['started_at'] = datetime.now().isoformat()
                self._save_pending_tasks()
                return task
        return None

    def mark_completed(self, task_id: str):
        task = self._find_task(task_id)
        if task:
            self._task_queue.remove(task)

            processed = self._get_processed_tasks()
            processed[task['folder_name']] = datetime.now().isoformat()
            self._save_processed_tasks(processed)

            self._save_pending_tasks()

    def mark_failed(self, task_id: str, error: str = None):
        task = self._find_task(task_id)
        if task:
            task['status'] = 'failed'
            task['error'] = error or 'Unknown error'
            task['failed_at'] = datetime.now().isoformat()
            task['retry_count'] = task.get('retry_count', 0) + 1
            if task['retry_count'] >= 3:
                self._task_queue.remove(task)
                self._save_failed_task(task)
            self._save_pending_tasks()

    def _find_task(self, task_id: str) -> Optional[Dict]:
        for task in self._task_queue:
            if task['task_id'] == task_id:
                return task
        return None

    def _save_failed_task(self, task: Dict):
        failed_tasks = []
        if FAILED_TASKS_FILE.exists():
            try:
                with open(FAILED_TASKS_FILE, 'r', encoding='utf-8') as f:
                    failed_tasks = json.load(f)
            except Exception:
                failed_tasks = []

        failed_tasks.append(task)
        try:
            with open(FAILED_TASKS_FILE, 'w', encoding='utf-8') as f:
                json.dump(failed_tasks, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存失败任务失败: {e}")

    def get_queue_status(self) -> Dict:
        pending = sum(1 for t in self._task_queue if t['status'] == 'pending')
        processing = sum(1 for t in self._task_queue if t['status'] == 'processing')
        failed = sum(1 for t in self._task_queue if t['status'] == 'failed')

        return {
            'pending': pending,
            'processing': processing,
            'failed': failed,
            'total': len(self._task_queue),
            'auto_upload_enabled': self._auto_upload_enabled
        }

    def get_all_tasks(self) -> List[Dict]:
        return self._task_queue.copy()

    def clear_queue(self):
        self._task_queue = []
        self._save_pending_tasks()

    def set_auto_upload(self, enabled: bool):
        self._auto_upload_enabled = enabled

    def is_auto_upload_enabled(self) -> bool:
        return self._auto_upload_enabled

    def get_processed_count(self) -> int:
        return len(self._get_processed_tasks())

    def reset_processed_record(self, folder_name: str = None):
        if folder_name:
            processed = self._get_processed_tasks()
            if folder_name in processed:
                del processed[folder_name]
                self._save_processed_tasks(processed)
        else:
            if PROCESSED_TASKS_FILE.exists():
                PROCESSED_TASKS_FILE.unlink()


task_queue_manager = TaskQueueManager.get_instance()
