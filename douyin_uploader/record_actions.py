﻿import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

async def record_actions():
    print("=" * 60)
    print("Playwright 鎿嶄綔璁板綍鍣?")
    print("=" * 60)
    print("灏嗘墦寮€娴忚鍣紝璇锋墜鍔ㄦ搷浣?..")
    print("鎿嶄綔瀹屾垚鍚庡叧闂獥鍙ｅ嵆鍙?")
    print("=" * 60)
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={'width': 1280, 'height': 800}
        )
        page = await context.new_page()
        
        await page.goto("https://fxg.jinritemai.com/ffa/g/create")
        
        print("\n璇峰湪娴忚鍣ㄤ腑杩涜鎿嶄綔...")
        print("瀹屾垚鍚庡叧闂祻瑙堝櫒绐楀彛鍗冲彲鐢熸垚浠ｇ爜\n")
        
        await asyncio.sleep(999999)
        
        await browser.close()

if __name__ == '__main__':
    asyncio.run(record_actions())

