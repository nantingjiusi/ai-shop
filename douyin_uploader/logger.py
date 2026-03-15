import os
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any
from database import UploadLogDAO

BASE_DIR = Path(__file__).parent.resolve()
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

class UploadLogger:
    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self.log_dir = LOG_DIR
        self.upload_log_file = self.log_dir / "upload_results.json"
        self.operation_log_file = self.log_dir / f"operation_{datetime.now().strftime('%Y%m%d')}.log"

        self._setup_operation_logger()
        self._initialized = True

    def _setup_operation_logger(self):
        self.operation_logger = logging.getLogger('upload_operation')
        self.operation_logger.setLevel(logging.INFO)

        if not self.operation_logger.handlers:
            handler = logging.FileHandler(self.operation_log_file, encoding='utf-8')
            handler.setLevel(logging.INFO)

            formatter = logging.Formatter(
                '%(asctime)s - %(levelname)s - %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            handler.setFormatter(formatter)

            self.operation_logger.addHandler(handler)

            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.INFO)
            console_handler.setFormatter(formatter)
            self.operation_logger.addHandler(console_handler)

    def log_operation(self, operation: str, details: Optional[Dict[str, Any]] = None, level: str = 'info'):
        message = f"{operation}"
        if details:
            message += f" | {json.dumps(details, ensure_ascii=False)}"

        if level == 'error':
            self.operation_logger.error(message)
        elif level == 'warning':
            self.operation_logger.warning(message)
        else:
            self.operation_logger.info(message)

    def log_upload_start(self, product_name: str, json_path: str):
        self.log_operation("开始上传商品", {
            "product_name": product_name,
            "json_path": json_path
        })

    def log_upload_success(self, product_name: str, title: str, price: float):
        self.log_operation("上传成功", {
            "product_name": product_name,
            "title": title,
            "price": price
        })

    def log_upload_error(self, product_name: str, error: str, json_path: str):
        self.log_operation("上传失败", {
            "product_name": product_name,
            "error": error,
            "json_path": json_path
        }, level='error')
        
        # 同时记录到数据库
        try:
            UploadLogDAO.log(
                task_id=product_name,
                product_name=product_name,
                status='failed',
                message=error,
                json_path=json_path
            )
        except Exception as e:
            self.operation_logger.error(f"记录到数据库失败: {e}")

    def log_step(self, step_name: str, details: Optional[Dict[str, Any]] = None):
        self.log_operation(f"步骤: {step_name}", details)

    def save_upload_result(self, product_name: str, success: bool, title: str = "",
                           price: float = 0, error: str = "", json_path: str = ""):
        # 保存到 JSON 文件（兼容旧格式）
        results = self._load_results()

        result_entry = {
            "timestamp": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "product_name": product_name,
            "json_path": json_path,
            "success": success,
            "title": title if success else "",
            "price": price if success else 0,
            "error": error
        }

        results.append(result_entry)

        with open(self.upload_log_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        
        # 同时记录到数据库
        try:
            UploadLogDAO.log(
                task_id=product_name,
                product_name=product_name,
                status='success' if success else 'failed',
                message=error if error else (f"成功上传: {title}" if success else ""),
                json_path=json_path
            )
        except Exception as e:
            self.operation_logger.error(f"记录到数据库失败: {e}")

    def _load_results(self) -> list:
        if self.upload_log_file.exists():
            try:
                with open(self.upload_log_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return []
        return []

    def get_upload_results(self) -> list:
        return self._load_results()

    def get_today_results(self) -> list:
        today = datetime.now().strftime('%Y-%m-%d')
        results = self._load_results()
        return [r for r in results if r.get('timestamp', '').startswith(today)]

upload_logger = UploadLogger()
