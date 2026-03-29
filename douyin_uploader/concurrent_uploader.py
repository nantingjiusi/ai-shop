import asyncio
import datetime
import json
import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional, Callable
from pathlib import Path


class ConcurrentUploaderManager:
    def __init__(
        self,
        max_workers: int = 2,
        delay_between_tasks: float = 1.0,
        headless: bool = False,
        cookie: str = "",
        auto_publish: bool = False,
        price_strategy: Optional[Dict[str, Any]] = None,
        price_strategy_id: Optional[str] = None,
        price_strategy_name: str = "",
        logger: Optional[Callable] = None,
        should_stop: Optional[Callable[[], bool]] = None,
        status_callback: Optional[Callable] = None,
        runtime_logger: Optional[Callable] = None,
    ):
        self.max_workers = max_workers
        self.delay_between_tasks = delay_between_tasks
        self.headless = headless
        self.cookie = cookie
        self.auto_publish = auto_publish
        self.price_strategy = price_strategy
        self.price_strategy_id = price_strategy_id
        self.price_strategy_name = price_strategy_name
        self.logger = logger or print
        self.should_stop = should_stop
        self.status_callback = status_callback
        self.runtime_logger = runtime_logger
        self._results = []
        self._lock = threading.Lock()
        self._stopped = False

    def _do_upload_sync(self, json_file: Path, index: int) -> Dict[str, Any]:
        if self._stopped or (self.should_stop and self.should_stop()):
            return {
                "success": False,
                "file": str(json_file),
                "error": "stopped",
                "index": index,
            }

        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result = loop.run_until_complete(self._upload_single_async(json_file, index))
            finally:
                loop.close()
            return result

        except Exception as e:
            self.logger(f"并行上传异常 [{index}]: {json_file.parent.name}, error: {e}")
            return {
                "success": False,
                "file": json_file.parent.name,
                "error": str(e),
                "index": index,
            }

    async def _upload_single_async(self, json_file: Path, index: int) -> Dict[str, Any]:
        from product_uploader import ProductUploader
        from browser_client import DouyinBrowser

        browser = DouyinBrowser(headless=self.headless, logger=self.logger)
        await browser.__aenter__()
        await browser.set_cookies(self.cookie)

        uploader = ProductUploader(
            debug_mode=False,
            auto_publish=self.auto_publish,
            price_strategy=self.price_strategy,
            price_strategy_id=self.price_strategy_id,
            price_strategy_name=self.price_strategy_name,
        )
        uploader.runtime_logger = self.runtime_logger or self.logger

        try:
            result = await uploader.upload_single_product(str(json_file), browser)
            is_pending = isinstance(result, dict) and result.get("pending")
            return {
                "success": not is_pending,
                "file": json_file.parent.name,
                "result": result,
                "pending": is_pending,
                "index": index,
            }
        finally:
            try:
                await browser.__aexit__(None, None, None)
            except Exception:
                pass

    def upload_batch(self, json_files: List[Path]) -> List[Dict[str, Any]]:
        results = []
        if not json_files:
            return results

        self.logger(f"开始并行上传 {len(json_files)} 个商品，并发数: {self.max_workers}")

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                executor.submit(self._do_upload_sync, json_file, i): json_file
                for i, json_file in enumerate(json_files)
            }

            for future in as_completed(futures):
                json_file = futures[future]
                try:
                    result = future.result()
                    results.append(result)

                    with self._lock:
                        self._results.append(result)

                    if self.status_callback:
                        self.status_callback(result)

                    if result.get("pending"):
                        self.logger(f"并行上传需要暂停: {result['file']}")
                    elif result.get("success"):
                        self.logger(f"并行上传成功: {result['file']}")
                    else:
                        self.logger(f"并行上传失败: {result['file']}, error: {result.get('error')}")

                    if self.delay_between_tasks > 0 and not result.get("pending"):
                        time.sleep(self.delay_between_tasks)

                except Exception as e:
                    self.logger(f"并行上传任务执行异常: {e}")
                    results.append({
                        "success": False,
                        "file": json_file.parent.name if json_file else "",
                        "error": str(e),
                        "index": 0,
                    })

        return results

    def stop(self):
        self._stopped = True

    def get_results(self) -> List[Dict[str, Any]]:
        return self._results.copy()


class UploadWorkerThread:
    def __init__(
        self,
        worker_id: int,
        stop_event: threading.Event,
        task_queue_manager,
        upload_status: Dict[str, Any],
        upload_broadcast_guard: threading.Lock,
        config_manager,
        logger: Optional[Callable] = None,
    ):
        self.worker_id = worker_id
        self.stop_event = stop_event
        self.task_queue_manager = task_queue_manager
        self.upload_status = upload_status
        self.upload_broadcast_guard = upload_broadcast_guard
        self.config_manager = config_manager
        self.logger = logger or print
        self._thread: Optional[threading.Thread] = None
        self._running = False

    def _validate_product_required_fields(self, json_path: str) -> tuple:
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except Exception as exc:
            return False, f"读取商品信息失败: {exc}"

        if not isinstance(payload, dict):
            return False, "颜色图缺失，商品信息格式无效"

        dom = payload.get("dom") if isinstance(payload.get("dom"), dict) else {}
        color_options = dom.get("color_options") or payload.get("color_options") or []
        if not isinstance(color_options, list) or not color_options:
            return False, "颜色图缺失，color_options 不存在或为空"

        invalid_items = []
        for index, item in enumerate(color_options, start=1):
            if not isinstance(item, dict):
                invalid_items.append(f"第{index}项")
                continue

            image_value = (
                item.get("image")
                or item.get("path")
                or item.get("image_path")
                or item.get("img")
                or item.get("url")
                or ""
            )
            if not str(image_value).strip():
                invalid_items.append(item.get("name") or item.get("color") or f"第{index}项")

        if len(invalid_items) == len(color_options):
            return False, f"颜色图缺失，color_options 未采集到图片: {', '.join(invalid_items[:5])}"

        fabric = payload.get("fabric")
        if not self._has_valid_fabric_entries(fabric):
            dom_fabric = dom.get("fabric")
            if not self._has_valid_fabric_entries(dom_fabric):
                return False, "面料信息缺失，fabric 不存在或为空"

        return True, ""

    def _has_valid_fabric_entries(self, fabric_value) -> bool:
        if not isinstance(fabric_value, list) or not fabric_value:
            return False
        for item in fabric_value:
            if isinstance(item, dict):
                name = str(item.get("name") or "").strip()
                percent = str(item.get("percent") or "").strip()
                if name or percent:
                    return True
            elif str(item).strip():
                return True
        return False

    def _should_stop_upload_for_doubao_error(self, error: str) -> bool:
        text = str(error or "").strip()
        if not text:
            return False
        keywords = [
            "豆包", "DoubanAPIError", "API 调用失败", "API返回空标题",
            "API Key", "模型未配置", "标题生成失败", "ark.cn-beijing.volces.com",
        ]
        return any(keyword in text for keyword in keywords)

    def run(self):
        import sys
        from product_uploader import ProductUploader
        from browser_client import DouyinBrowser
        from database import load_price_strategy_snapshot

        self._running = True
        browser = None
        browser_headless = None

        uploader = ProductUploader(debug_mode=("--debug" in sys.argv), auto_publish=False)

        self.logger(f"[Worker-{self.worker_id}] 启动")

        while not self.stop_event.is_set():
            if not self.task_queue_manager.is_auto_upload_enabled():
                time.sleep(1)
                continue

            task = self.task_queue_manager.get_next_task()
            if task is None:
                time.sleep(2)
                continue

            folder_path = task["folder_path"]
            task_id = task["task_id"]
            self.logger(f"[Worker-{self.worker_id}] 开始上传: {folder_path}")

            if self.stop_event.is_set():
                self._restore_interrupted_task(task_id)
                break

            json_path = os.path.join(folder_path, "info.json")
            is_valid, validation_error = self._validate_product_required_fields(json_path)
            if not is_valid:
                self.task_queue_manager.mark_failed(task_id, validation_error)
                self.logger(f"[Worker-{self.worker_id}] 上传失败: {folder_path}, error: {validation_error}")
                time.sleep(2)
                continue

            try:
                if self.stop_event.is_set():
                    self._restore_interrupted_task(task_id)
                    break

                current_cookie_str = self.config_manager.get("cookies", "") or ""
                current_headless = self.config_manager.get("upload.headless", self.config_manager.get("upload_headless", False))
                current_auto_publish = self.config_manager.get("upload.auto_publish", self.config_manager.get("auto_publish", False))
                current_strategy = load_price_strategy_snapshot(task.get("price_strategy_snapshot"))

                uploader.auto_publish = current_auto_publish
                uploader.price_strategy = current_strategy
                uploader.price_strategy_id = task.get("price_strategy_id")
                uploader.price_strategy_name = task.get("price_strategy_name", "")

                if browser is not None and browser_headless is not None and browser_headless != current_headless:
                    try:
                        asyncio.run(browser.__aexit__(None, None, None))
                    except Exception:
                        pass
                    browser = None
                    browser_headless = None

                if browser is None:
                    browser = DouyinBrowser(headless=current_headless, logger=self.logger)
                    asyncio.run(browser.__aenter__())
                    browser_headless = current_headless
                    asyncio.run(browser.set_cookies(current_cookie_str))
                    asyncio.run(asyncio.sleep(3))
                    asyncio.run(browser.goto(uploader.upload_url))
                    asyncio.run(browser.wait_for_load_state())

                result = asyncio.run(uploader.upload_single_product(json_path, browser))

                if result.get("success"):
                    douyin_item_id = result.get("douyin_item_id", "")
                    douyin_url = result.get("douyin_url", "")
                    self.task_queue_manager.mark_completed(task_id, douyin_item_id, douyin_url)
                    self.logger(f"[Worker-{self.worker_id}] 上传成功: {folder_path}")
                else:
                    error_msg = result.get("error", "Unknown error")
                    self.task_queue_manager.mark_failed(task_id, error_msg)
                    self.logger(f"[Worker-{self.worker_id}] 上传失败: {folder_path}, error: {error_msg}")

                    if result.get("stop_worker") or self._should_stop_upload_for_doubao_error(error_msg):
                        self.logger(f"[Worker-{self.worker_id}] 豆包 API 报错，停止 Worker")
                        self.task_queue_manager.set_auto_upload(False)
                        break

            except Exception as exc:
                error_msg = str(exc)
                self.task_queue_manager.mark_failed(task_id, error_msg)
                self.logger(f"[Worker-{self.worker_id}] 上传异常: {folder_path}, error: {exc}")
                if browser is not None:
                    try:
                        asyncio.run(browser.__aexit__(None, None, None))
                    except Exception:
                        pass
                    browser = None
                    browser_headless = None

                if self._should_stop_upload_for_doubao_error(error_msg):
                    self.logger(f"[Worker-{self.worker_id}] 豆包 API 报错，停止 Worker")
                    self.task_queue_manager.set_auto_upload(False)
                    break

            time.sleep(2)

        if browser is not None:
            try:
                asyncio.run(browser.__aexit__(None, None, None))
            except Exception:
                pass

        self._running = False
        self.logger(f"[Worker-{self.worker_id}] 停止")

    def _restore_interrupted_task(self, task_id: str):
        from database import db
        db.execute(
            """
            UPDATE tasks
            SET status = 'pending',
                error = NULL,
                started_at = NULL,
                completed_at = NULL,
                reset_at = ?
            WHERE task_id = ?
            """,
            (datetime.now().isoformat(), task_id),
        )

    def start(self):
        self._thread = threading.Thread(target=self.run, daemon=True)
        self._thread.start()

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()


class ConcurrentUploadWorker:
    def __init__(
        self,
        max_workers: int = 2,
        delay_between_tasks: float = 1.0,
        logger: Optional[Callable] = None,
        runtime_logger: Optional[Callable] = None,
        should_stop: Optional[Callable[[], bool]] = None,
        upload_status: Optional[Dict[str, Any]] = None,
        upload_broadcast_guard: Optional[threading.Lock] = None,
    ):
        self.max_workers = max_workers
        self.delay_between_tasks = delay_between_tasks
        self.logger = logger or print
        self.runtime_logger = runtime_logger
        self.should_stop = should_stop
        self.upload_status = upload_status
        self.upload_broadcast_guard = upload_broadcast_guard
        self._workers: List[UploadWorkerThread] = []
        self._stop_event: Optional[threading.Event] = None
        self._lock = threading.Lock()
        self._stopped = False

    def start(self, task_queue_manager, config_manager):
        self._stop_event = threading.Event()

        for i in range(self.max_workers):
            worker = UploadWorkerThread(
                worker_id=i + 1,
                stop_event=self._stop_event,
                task_queue_manager=task_queue_manager,
                upload_status=self.upload_status,
                upload_broadcast_guard=self.upload_broadcast_guard,
                config_manager=config_manager,
                logger=self.logger,
            )
            worker.start()
            self._workers.append(worker)

        self.logger(f"启动了 {self.max_workers} 个上传 Worker")

    def stop(self):
        if self._stop_event:
            self._stop_event.set()

        for worker in self._workers:
            if worker.is_alive():
                self.logger(f"等待 Worker-{worker.worker_id} 停止...")

        self._stopped = True
        self.logger("所有 Worker 已停止")

    def is_running(self) -> bool:
        if self._stopped:
            return False
        return any(w.is_alive() for w in self._workers)

    def get_active_count(self) -> int:
        return sum(1 for w in self._workers if w.is_alive())
