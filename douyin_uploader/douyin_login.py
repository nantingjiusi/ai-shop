import asyncio
from pathlib import Path
from browser_client import DouyinBrowser
from config_manager import config_manager

class DouyinLogin:
    def __init__(self):
        self.shop_url = "https://fxg.jinritemai.com/"
        self.product_url = "https://fxg.jinritemai.com/ffa/g/create"
        self.login_url = "https://fxg.jinritemai.com/login/common"
    
    async def login_with_cookie(self, cookie_str: str = None) -> bool:
        cookie_str = cookie_str or config_manager.get('cookies', '')
        
        if not cookie_str:
            print("未提供Cookie，请先手动登录并导出Cookie")
            return False
        
        async with DouyinBrowser() as browser:
            await browser.set_cookies(cookie_str)
            await browser.goto(self.shop_url)
            await asyncio.sleep(2)
            
            if await self._check_login(browser):
                print("Cookie登录成功!")
                return True
            else:
                print("Cookie已过期，请重新获取")
                return False
    
    async def login_interactive(self) -> bool:
        print("将打开浏览器，请扫码登录抖音商家后台...")
        print("登录完成后，程序会自动继续")
        
        async with DouyinBrowser(headless=False) as browser:
            await browser.goto(self.login_url)
            
            print("等待扫码登录中...（请在浏览器中完成登录）")
            
            max_wait = 120
            waited = 0
            check_interval = 2
            
            while waited < max_wait:
                await asyncio.sleep(check_interval)
                waited += check_interval
                
                try:
                    current_url = browser.page.url
                    print(f"当前URL: {current_url}")
                    
                    if 'login' not in current_url and 'fxg.jinritemai.com' in current_url:
                        print(f"检测到已登录，URL: {current_url}")
                        
                        cookies = await browser.context.cookies()
                        cookie_parts = [f"{c['name']}={c['value']}" for c in cookies if c['domain'].find('jinritemai') >= 0 or c['domain'].find('douyin') >= 0]
                        cookie_str = '; '.join(cookie_parts)
                        
                        if cookie_str:
                            config_manager.set('cookies', cookie_str)
                            print("登录成功! Cookie已保存到配置文件")
                            print(f"获取到 {len(cookies)} 个Cookie")
                            return True
                except Exception as e:
                    print(f"检查登录状态出错: {e}")
                    continue
            
            print("登录超时，请重新扫码")
            return False
    
    async def _check_login(self, browser: DouyinBrowser) -> bool:
        try:
            await browser.goto(self.shop_url)
            await asyncio.sleep(3)
            
            current_url = browser.page.url
            print(f"检查登录状态，当前URL: {current_url}")
            
            if 'login' not in current_url and 'fxg.jinritemai.com' in current_url:
                return True
            
            title = await browser.page.title()
            print(f"页面标题: {title}")
            
            if '登录' not in title:
                return True
                
            return False
        except Exception as e:
            print(f"检查登录状态异常: {e}")
            return False

    async def check_login_status(self) -> bool:
        """公开方法：检查当前Cookie是否有效，跳转到创建商品页面"""
        try:
            async with DouyinBrowser() as browser:
                cookie_str = config_manager.get('cookies', '')
                if cookie_str:
                    await browser.set_cookies(cookie_str)
                await browser.goto(self.product_url)
                await asyncio.sleep(3)
                current_url = browser.page.url
                print(f"检查登录状态，当前URL: {current_url}")
                if 'login' not in current_url and 'create' in current_url:
                    return True
                title = await browser.page.title()
                print(f"页面标题: {title}")
                if '登录' not in title:
                    return True
                return False
        except Exception as e:
            print(f"检查登录状态出错: {e}")
            return False

    async def refresh_cookies(self) -> str:
        print("正在刷新Cookie...")
        async with DouyinBrowser() as browser:
            cookie_str = config_manager.get('cookies', '')
            if cookie_str:
                await browser.set_cookies(cookie_str)
            
            await browser.goto(self.shop_url)
            await asyncio.sleep(3)
            
            cookies = await browser.context.cookies()
            cookie_parts = [f"{c['name']}={c['value']}" for c in cookies]
            new_cookie = '; '.join(cookie_parts)
            
            config_manager.set('cookies', new_cookie)
            print("Cookie刷新成功")
            return new_cookie

async def test_login():
    login = DouyinLogin()
    result = await login.login_with_cookie()
    print(f"登录测试结果: {result}")
    return result

if __name__ == '__main__':
    asyncio.run(test_login())
