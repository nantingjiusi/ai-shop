import os
import time
import queue
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional, Callable
from pathlib import Path


class ConcurrentScraperManager:
    def __init__(
        self,
        output_folder: str,
        headless: bool,
        max_workers: int = 3,
        delay_between_tasks: float = 0.2,
        cookie: str = "",
        logger: Optional[Callable] = None,
        should_stop: Optional[Callable[[], bool]] = None,
        warning_logger: Optional[Callable[[Dict[str, Any]], None]] = None,
        status_callback: Optional[Callable] = None,
        input_file: str = "",
        on_success_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ):
        self.output_folder = output_folder
        self.headless = headless
        self.max_workers = max_workers
        self.delay_between_tasks = delay_between_tasks
        self.cookie = cookie
        self.logger = logger or print
        self.should_stop = should_stop
        self.warning_logger = warning_logger
        self.status_callback = status_callback
        self.input_file = input_file
        self.on_success_callback = on_success_callback
        self._results: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self._stopped = False
        self._completed_offsets: List[int] = []

    def scrape_batch(self, tasks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        results = []
        if not tasks:
            return results

        self.logger(f"开始并行采集 {len(tasks)} 个任务，并发数: {self.max_workers}")

        def scrape_single_in_thread(task: Dict[str, Any]) -> Dict[str, Any]:
            url = task["link"]
            idx = task["offset"]

            if self._stopped or (self.should_stop and self.should_stop()):
                return {
                    "success": False,
                    "url": url,
                    "folder": None,
                    "error": "stopped",
                    "offset": idx
                }

            try:
                from scraper_17zwd import Scraper17zwd, parse_cookies, _set_playwright_browsers_path
                from playwright.sync_api import sync_playwright

                _set_playwright_browsers_path()
                cookies = parse_cookies(self.cookie) if self.cookie else []

                with sync_playwright() as p:
                    browser = p.chromium.launch(
                        headless=self.headless,
                        args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                    )
                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                        viewport={"width": 1920, "height": 1080},
                        locale="zh-CN",
                    )
                    if cookies:
                        context.add_cookies(cookies)
                    page = context.new_page()

                    scraper = Scraper17zwd(
                        output_folder=self.output_folder,
                        headless=self.headless,
                        logger=self.logger,
                        should_stop=lambda: self._stopped or (self.should_stop and self.should_stop()),
                        warning_logger=self.warning_logger,
                    )

                    result = scraper.scrape_product(page, url, idx)
                    browser.close()

                    return {
                        "success": result.get("success", False),
                        "url": url,
                        "folder": result.get("folder"),
                        "error": result.get("error"),
                        "offset": idx,
                        "item_id": result.get("item_id", ""),
                        "title": result.get("title", ""),
                    }

            except Exception as e:
                self.logger(f"并行采集异常 [{idx}]: {url}, error: {e}")
                if self.warning_logger:
                    self.warning_logger({
                        "code": "scrape_exception",
                        "message": f"采集异常: {str(e)}",
                        "detail": {"url": url, "offset": idx},
                    })
                return {
                    "success": False,
                    "url": url,
                    "folder": None,
                    "error": str(e),
                    "offset": idx,
                }

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(scrape_single_in_thread, task): task for task in tasks}

            for future in as_completed(futures):
                task = futures[future]
                try:
                    result = future.result()
                    results.append(result)

                    with self._lock:
                        self._results.append(result)

                    if result.get("success") and result.get("folder"):
                        self.logger(f"并行采集成功: {result['url']}")
                        if self.on_success_callback:
                            try:
                                self.on_success_callback(result)
                            except Exception as cb_err:
                                self.logger(f"成功回调执行失败: {cb_err}")
                        offset = result.get("offset", -1)
                        if offset >= 0 and self.input_file:
                            try:
                                from database import ScrapeCompletedOffsetDAO
                                ScrapeCompletedOffsetDAO.mark_completed(self.input_file, offset)
                                self._completed_offsets.append(offset)
                            except Exception as db_err:
                                self.logger(f"保存完成 offset 失败: {db_err}")
                    else:
                        error_msg = result.get('error', '')
                        if error_msg != 'stopped':
                            self.logger(f"并行采集失败: {result['url']}, error: {error_msg}")

                    if self.delay_between_tasks > 0:
                        time.sleep(self.delay_between_tasks)

                except Exception as e:
                    self.logger(f"并行采集任务执行异常: {e}")
                    results.append({
                        "success": False,
                        "url": task.get("link", ""),
                        "folder": None,
                        "error": str(e),
                        "offset": task.get("offset", 0),
                    })

        return results

    def get_completed_offsets(self) -> List[int]:
        return sorted(self._completed_offsets)

    def get_max_successful_offset(self) -> int:
        max_offset = -1
        for result in self._results:
            if result.get("success") and result.get("folder"):
                offset = result.get("offset", -1)
                if offset > max_offset:
                    max_offset = offset
        return max_offset

    def get_all_offsets_completed(self) -> List[int]:
        return [r.get("offset", -1) for r in self._results if r.get("success") and r.get("folder")]

    def stop(self):
        self._stopped = True

    def get_results(self) -> List[Dict[str, Any]]:
        return self._results.copy()
