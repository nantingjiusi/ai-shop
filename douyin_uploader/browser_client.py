import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright, Browser, Page, BrowserContext
from config_manager import config_manager
import os

class DouyinBrowser:
    def __init__(self, headless: bool = None, logger=None):
        self.headless = headless if headless is not None else config_manager.get('browser.headless', False)
        self.logger = logger
        self.playwright = None
        self.browser: Browser = None
        self.context: BrowserContext = None
        self.page: Page = None

    def _log(self, message: str):
        print(message)
        if callable(self.logger):
            try:
                self.logger(message)
            except Exception:
                pass
    
    async def __aenter__(self):
        self._log(f"[Browser] 开始初始化浏览器，无头模式: {self.headless}")
        try:
            self.playwright = await async_playwright().start()
            self._log(f"[Browser] Playwright启动成功")
        except Exception as e:
            self._log(f"[Browser] 启动Playwright失败: {e}")
            raise
        
        try:
            self.browser = await self.playwright.chromium.launch(
                headless=self.headless,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-dev-shm-usage'
                ]
            )
            self._log(f"[Browser] Chromium启动成功")
        except Exception as e:
            self._log(f"[Browser] 启动Chromium失败: {e}")
            raise
        
        try:
            self.context = await self.browser.new_context(
                viewport={'width': 1280, 'height': 800},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            )
            self.page = await self.context.new_page()
            self.page.set_default_timeout(config_manager.get('browser.timeout', 60000))
            self._log(f"[Browser] 浏览器上下文创建成功")
        except Exception as e:
            self._log(f"[Browser] 创建浏览器上下文失败: {e}")
            raise
        
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        cleanup_error = None

        if self.page:
            try:
                await self.page.close()
            except Exception as e:
                cleanup_error = e

        if self.context:
            try:
                await self.context.close()
            except Exception as e:
                cleanup_error = e

        if self.browser:
            try:
                await self.browser.close()
            except Exception as e:
                cleanup_error = e

        if self.playwright:
            try:
                await self.playwright.stop()
            except Exception as e:
                cleanup_error = e

        if exc_val is not None:
            raise exc_val from cleanup_error

        if cleanup_error is not None:
            raise cleanup_error
    
    async def set_cookies(self, cookie_str: str):
        self._log(f"[Browser] 开始设置Cookie，长度: {len(cookie_str) if cookie_str else 0}")
        self._log(f"[Browser] Cookie前500字符: {cookie_str[:500]}..." if cookie_str else "[Browser] 无Cookie")
        cookies = self._parse_cookies(cookie_str)
        self._log(f"[Browser] 解析后Cookie数量: {len(cookies)}")
        if cookies:
            await self.context.add_cookies(cookies)
            self._log(f"[Browser] Cookie设置完成")
        else:
            self._log(f"[Browser] 无Cookie可设置")
    
    def _parse_cookies(self, cookie_str: str):
        cookies = []
        if not cookie_str:
            return cookies
        
        try:
            if '=' in cookie_str and ';' in cookie_str:
                for part in cookie_str.split(';'):
                    part = part.strip()
                    if '=' in part:
                        key, value = part.split('=', 1)
                        cookies.append({
                            'name': key.strip(),
                            'value': value.strip(),
                            'domain': '.jinritemai.com',
                            'path': '/'
                        })
            else:
                cookie_data = json.loads(cookie_str)
                if isinstance(cookie_data, list):
                    for c in cookie_data:
                        cookies.append({
                            'name': c.get('name'),
                            'value': c.get('value'),
                            'domain': c.get('domain', '.jinritemai.com'),
                            'path': c.get('path', '/')
                        })
        except Exception as e:
            self._log(f"Cookie解析错误: {e}")
        
        return cookies
    
    async def goto(self, url: str, wait_until: str = 'domcontentloaded', timeout: int = 60000):
        self._log(f"[Browser] 开始导航到: {url}")
        self._log(f"[Browser] 等待状态: {wait_until}, 超时: {timeout}ms")
        try:
            await self.page.goto(url, wait_until=wait_until, timeout=timeout)
            current_url = self.page.url
            self._log(f"[Browser] 导航成功，当前URL: {current_url}")
        except Exception as e:
            self._log(f"[Browser] 导航到 {url} 失败: {e}")
            raise
    
    async def wait_for_selector(self, selector: str, timeout: int = None):
        await self.page.wait_for_selector(selector, timeout=timeout or config_manager.get('browser.timeout', 60000))
    
    async def click(self, selector: str):
        await self.page.click(selector)
    
    async def fill(self, selector: str, value: str):
        await self.page.fill(selector, value)
    
    async def upload_file(self, selector: str, file_path: str):
        await self.page.set_input_files(selector, file_path)
    
    async def get_text(self, selector: str):
        return await self.page.text_content(selector)
    
    async def screenshot(self, path: str):
        await self.page.screenshot(path=path)
    
    async def is_visible(self, selector: str):
        return await self.page.is_visible(selector)
    
    async def wait_for_load_state(self, state: str = 'domcontentloaded'):
        await self.page.wait_for_load_state(state)
    
    async def evaluate(self, script: str):
        return await self.page.evaluate(script)
    
    async def get_cookies(self):
        self._log(f"[Browser] 开始获取Cookie")
        cookies = await self.context.cookies()
        self._log(f"[Browser] 获取到Cookie数量: {len(cookies)}")
        if cookies:
            self._log(f"[Browser] 前3个Cookie: {[c['name'] for c in cookies[:3]]}")
        return cookies
    
    def export_cookies(self) -> str:
        if not self.context:
            self._log(f"[Browser] 无浏览器上下文，无法导出Cookie")
            return ""
        
        async def _get():
            cookies = await self.context.cookies()
            self._log(f"[Browser] 导出Cookie数量: {len(cookies)}")
            cookie_parts = [f"{c['name']}={c['value']}" for c in cookies]
            cookie_str = '; '.join(cookie_parts)
            self._log(f"[Browser] 导出Cookie长度: {len(cookie_str)}")
            self._log(f"[Browser] 导出Cookie前500字符: {cookie_str[:500]}..." if cookie_str else "[Browser] 无Cookie导出")
            return cookie_str
        
        return asyncio.run(_get())
