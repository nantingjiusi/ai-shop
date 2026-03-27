import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any

from database import UploadLogDAO, UploadResultDAO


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

        self._setup_operation_logger()
        self._initialized = True

    def _setup_operation_logger(self):
        self.operation_logger = logging.getLogger('upload_operation')
        self.operation_logger.setLevel(logging.INFO)

        if not self.operation_logger.handlers:
            handler = logging.StreamHandler()
            handler.setLevel(logging.INFO)
            formatter = logging.Formatter(
                '%(asctime)s - %(levelname)s - %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            handler.setFormatter(formatter)
            self.operation_logger.addHandler(handler)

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

        try:
            UploadLogDAO.log(
                task_id=product_name,
                product_name=product_name,
                status='failed',
                message=error,
                json_path=json_path
            )
        except Exception as exc:
            self.operation_logger.error(f"记录到数据库失败: {exc}")

    def log_step(self, step_name: str, details: Optional[Dict[str, Any]] = None):
        self.log_operation(f"步骤: {step_name}", details)

    def save_upload_result(
        self,
        product_name: str,
        success: bool,
        title: str = "",
        price: float = 0,
        error: str = "",
        json_path: str = ""
    ):
        try:
            UploadResultDAO.create(
                product_name=product_name,
                success=success,
                title=title,
                price=price,
                error=error,
                json_path=json_path,
            )
        except Exception as exc:
            self.operation_logger.error(f"保存上传结果到数据库失败: {exc}")

        try:
            UploadLogDAO.log(
                task_id=product_name,
                product_name=product_name,
                status='success' if success else 'failed',
                message=error if error else (f"成功上传: {title}" if success else ""),
                json_path=json_path
            )
        except Exception as exc:
            self.operation_logger.error(f"记录上传日志到数据库失败: {exc}")

    def get_upload_results(self) -> list:
        return UploadResultDAO.list_all()

    def get_today_results(self) -> list:
        return UploadResultDAO.list_today()


upload_logger = UploadLogger()
