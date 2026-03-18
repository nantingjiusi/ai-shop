import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

async def record_actions():
    print("=" * 60)
    print("Playwright 操作记录器")
    print("=" * 60)
    print("将打开浏览器，请手动操作页面。")
    print("操作完成后关闭窗口即可。")
    print("=" * 60)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={'width': 1280, 'height': 800}
        )
        page = await context.new_page()

        await page.goto("https://fxg.jinritemai.com/ffa/g/create")

        print("\n请在浏览器中进行操作...")
        print("完成后关闭浏览器窗口即可生成代码\n")

        await asyncio.sleep(999999)

        await browser.close()

if __name__ == '__main__':
    asyncio.run(record_actions())
