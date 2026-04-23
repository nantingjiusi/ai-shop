#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""抖店商机关联自动化 API"""

import asyncio
import json
import logging
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException, WebSocket
from pydantic import BaseModel

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from database import BusinessOpportunityLogDAO

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/business-opportunity", tags=["business_opportunity"])

BUSINESS_CENTER_URL = "https://fxg.jinritemai.com/ffa/bu/NewBusinessCenter/Records?activeTab=auto_sign_up&btm_ppre=a0.b0.c0.d0&btm_pre=..c0.d0&source=business_center"
ITEMS_PER_PAGE = 10
DEFAULT_TIMEOUT = 5000
PAGE_LOAD_TIMEOUT = 30000

RETRY_DELAY = 2
LOOP_DELAY = 3
PAGE_ACTION_DELAY = 1.5

automation_state = {
    "running": False,
    "stopped": False,
    "headless": True,
    "progress": {
        "current": 0,
        "total": 0,
        "current_keyword": "",
        "logs": []
    },
    "ws_clients": []
}
automation_lock = threading.Lock()
ws_broadcast_lock = threading.Lock()
thread_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="business_opp_")


async def broadcast_automation_status():
    with ws_broadcast_lock:
        if automation_state["ws_clients"]:
            data = {
                "running": automation_state["running"],
                "headless": automation_state["headless"],
                "progress": automation_state["progress"].copy()
            }
            disconnected = []
            for client in automation_state["ws_clients"]:
                try:
                    await client.send_json(data)
                except Exception:
                    disconnected.append(client)
            for client in disconnected:
                automation_state["ws_clients"].remove(client)


def broadcast_automation_status_sync():
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.create_task(broadcast_automation_status())
        else:
            loop.run_until_complete(broadcast_automation_status())
    except Exception:
        pass


async def websocket_business_opportunity(websocket: WebSocket):
    await websocket.accept()
    automation_state["ws_clients"].append(websocket)
    try:
        await websocket.send_json({
            "running": automation_state["running"],
            "headless": automation_state["headless"],
            "progress": automation_state["progress"].copy()
        })

        while True:
            data = await websocket.receive()
            if "text" in data and data["text"] == "ping":
                await websocket.send_text("pong")
    except Exception:
        pass
    finally:
        if websocket in automation_state["ws_clients"]:
            automation_state["ws_clients"].remove(websocket)


def get_shanghai_time():
    return datetime.now(timezone(timedelta(hours=8)))


def _parse_cookies(cookie_str: str):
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
    except Exception:
        pass

    return cookies


class StartRequest(BaseModel):
    keywords: List[str]
    filter_keyword: str
    headless: Optional[bool] = True


class AssociationResult(BaseModel):
    success: bool
    processed_keywords: int
    total_associated: int
    failed_keywords: List[str]
    errors: List[str]


def log_message(msg: str, level: str = "INFO"):
    timestamp = get_shanghai_time().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = {
        "time": timestamp,
        "level": level,
        "message": msg
    }
    logger.log(getattr(logging, level), f"[商机关联] {msg}")

    with automation_lock:
        automation_state["progress"]["logs"].append(log_entry)

        if len(automation_state["progress"]["logs"]) > 500:
            automation_state["progress"]["logs"] = automation_state["progress"]["logs"][-500:]

    broadcast_automation_status_sync()


async def select_opportunity_keyword(page, keyword: str) -> bool:
    try:
        from playwright.async_api import TimeoutError as PlaywrightTimeout
        log_message(f"点击商机词: {keyword}")

        await page.wait_for_load_state("domcontentloaded", timeout=10000)
        await page.wait_for_timeout(2000)

        keyword_locator = page.get_by_text(keyword, exact=False)
        await keyword_locator.first.wait_for(timeout=5000)
        await keyword_locator.first.click()

        await page.wait_for_timeout(1000 + PAGE_ACTION_DELAY)
        log_message(f"商机词点击成功: {keyword}")
        return True
    except Exception as e:
        log_message(f"点击商机词失败: {keyword}, 错误: {str(e)}", "ERROR")
        return False


async def click_associate_product_button(page) -> bool:
    try:
        log_message("点击【关联商品】按钮")
        associate_button = page.get_by_role("button", name="关联商品")
        await associate_button.click()
        await page.wait_for_timeout(500 + PAGE_ACTION_DELAY)
        log_message("【关联商品】按钮点击成功")
        return True
    except Exception as e:
        log_message(f"点击【关联商品】按钮失败: {str(e)}", "ERROR")
        return False


async def enter_filter_keyword(page, filter_keyword: str) -> bool:
    try:
        log_message(f"输入筛选关键词: {filter_keyword}")

        search_box = page.get_by_role("textbox", name="商品信息").first
        await search_box.wait_for(timeout=5000)
        await search_box.click()
        await page.wait_for_timeout(PAGE_ACTION_DELAY)
        await search_box.fill(filter_keyword)
        await page.wait_for_timeout(500 + PAGE_ACTION_DELAY)

        log_message(f"筛选关键词输入成功: {filter_keyword}")
        return True
    except Exception as e:
        log_message(f"输入筛选关键词失败: {str(e)}", "ERROR")
        return False


async def select_items_per_page(page, count: int = ITEMS_PER_PAGE) -> bool:
    try:
        log_message(f"选择每页 {count} 条")

        await page.locator("span").filter(has_text='条/页').first.click()
        await page.wait_for_timeout(1000 + PAGE_ACTION_DELAY)

        option_list = page.locator('.auxo-select-item-option-content').filter(has_text=f'{count} 条/页')
        await option_list.first.click()

        await page.wait_for_timeout(500 + PAGE_ACTION_DELAY)
        log_message(f"每页 {count} 条选择成功")
        return True
    except Exception as e:
        error_msg = str(e)
        if "auxo-spin" in error_msg and "intercepts pointer events" in error_msg:
            log_message("检测到加载遮罩，商机可能已无更多商品可选，标记为完成")
            return "exhausted"
        log_message(f"选择每页条数失败: {error_msg}", "ERROR")
        return False


async def select_all_visible_products(page) -> bool:
    try:
        log_message("勾选所有商品")
        checkbox = page.locator("th.auxo-table-selection-column input[type='checkbox']")

        if not await checkbox.is_enabled():
            log_message("复选框被禁用，商机可能已无更多商品可选")
            return "exhausted"

        await checkbox.wait_for(timeout=5000)
        await checkbox.check()
        await page.wait_for_timeout(300 + PAGE_ACTION_DELAY)

        log_message("商品全选成功")
        return True
    except Exception as e:
        error_msg = str(e)
        if "disabled" in error_msg or "not enabled" in error_msg:
            log_message("复选框被禁用，商机可能已无更多商品可选")
            return "exhausted"
        log_message(f"选中全部商品失败: {error_msg}", "ERROR")
        return False


async def submit_selection(page) -> bool:
    try:
        submit_button = page.get_by_role("button", name="提交")
        if not await submit_button.is_enabled():
            log_message("提交按钮不可用，等待商品加载")
            await page.wait_for_timeout(2000)

        log_message("点击【提交】按钮")
        await submit_button.click()
        await page.wait_for_timeout(2000)

        dialog_closed = False
        try:
            confirm_dialog = page.locator('.auxo-modal-confirm-title')
            await confirm_dialog.wait_for(timeout=5000, state='attached')
            log_message("检测到提交成功对话框，尝试关闭")
            cancel_button = page.locator('.auxo-modal-footer-btn-wrapper .auxo-btn').nth(1)
            await cancel_button.wait_for(timeout=3000)
            await cancel_button.click()
            await page.wait_for_timeout(500 + PAGE_ACTION_DELAY)
            log_message("对话框已关闭")
            dialog_closed = True
        except Exception as e:
            log_message(f"对话框处理异常: {str(e)[:100]}")
            try:
                cancel_button = page.get_by_role("dialog").get_by_role("button", name="取消")
                if await cancel_button.is_visible(timeout=2000):
                    await cancel_button.click()
                    await page.wait_for_timeout(300 + PAGE_ACTION_DELAY)
                    log_message("对话框已关闭")
                    dialog_closed = True
            except Exception:
                pass

        if not dialog_closed:
            log_message("对话框未正确关闭，标记需要重试")
            return False

        return True
    except Exception as e:
        log_message(f"提交选择失败: {str(e)}", "ERROR")
        return False


async def is_products_exhausted(page) -> bool:
    try:
        checkbox = page.get_by_role("row", name="商品信息 当前到手价 类目 品牌").get_by_label("", exact=True)
        try:
            is_checked = await checkbox.is_checked(timeout=2000)
        except Exception:
            is_checked = False
        return not is_checked
    except Exception:
        return True


async def navigate_to_business_center(page):
    log_message(f"导航到商机中心: {BUSINESS_CENTER_URL}")
    await page.goto(BUSINESS_CENTER_URL, timeout=PAGE_LOAD_TIMEOUT, wait_until="domcontentloaded")
    await page.wait_for_load_state("domcontentloaded")
    await page.wait_for_timeout(3000)
    log_message("商机中心页面加载完成")


async def associate_products_for_keyword(
    page,
    keyword: str,
    filter_keyword: str,
    max_attempts: int = 50
) -> Dict[str, Any]:
    from playwright.async_api import TimeoutError as PlaywrightTimeout

    log_message(f"========== 开始处理关键词: {keyword} ==========")
    attempt = 0
    total_associated = 0
    success = False

    while attempt < max_attempts:
        if automation_state["stopped"]:
            log_message(f"检测到停止信号，退出关键词 {keyword} 的处理")
            break

        attempt += 1
        try:
            with automation_lock:
                automation_state["progress"]["current_keyword"] = keyword

            log_message(f"第 {attempt} 次尝试处理关键词: {keyword}")

            clicked = await select_opportunity_keyword(page, keyword)
            if not clicked:
                log_message(f"第 {attempt} 次: 点击商机词失败，准备重试")
                await page.wait_for_timeout(RETRY_DELAY)
                continue

            button_clicked = await click_associate_product_button(page)
            if not button_clicked:
                log_message(f"第 {attempt} 次: 点击关联商品按钮失败，准备重试")
                await page.wait_for_timeout(RETRY_DELAY)
                continue

            keyword_entered = await enter_filter_keyword(page, filter_keyword)
            if not keyword_entered:
                log_message(f"第 {attempt} 次: 输入筛选关键词失败，准备重试")
                await page.wait_for_timeout(RETRY_DELAY)
                continue

            page_selected = await select_items_per_page(page, ITEMS_PER_PAGE)
            if page_selected == "exhausted":
                log_message("商机已无更多商品可选，退出关键词处理")
                break
            if not page_selected:
                log_message(f"第 {attempt} 次: 选择每页条数失败，准备重试")
                await page.wait_for_timeout(RETRY_DELAY)
                continue

            all_selected = await select_all_visible_products(page)
            if all_selected == "exhausted":
                log_message("商机已无更多商品可选，退出关键词处理")
                break
            if not all_selected:
                log_message(f"第 {attempt} 次: 选中全部商品失败，准备重试")
                await page.wait_for_timeout(RETRY_DELAY)
                continue

            submitted = await submit_selection(page)
            if submitted:
                total_associated += ITEMS_PER_PAGE
                success = True
                log_message(f"关键词 '{keyword}' 第 {attempt} 次尝试成功，关联 {ITEMS_PER_PAGE} 个商品")
                await page.wait_for_timeout(RETRY_DELAY)
            else:
                log_message(f"第 {attempt} 次: 提交失败，准备重试")
                await page.wait_for_timeout(RETRY_DELAY)

        except PlaywrightTimeout:
            log_message(f"第 {attempt} 次尝试时超时: {keyword}", "WARNING")
            await page.wait_for_timeout(RETRY_DELAY)
        except Exception as e:
            log_message(f"第 {attempt} 次尝试时出错: {str(e)}", "ERROR")
            await page.wait_for_timeout(RETRY_DELAY)

    log_message(f"========== 关键词 {keyword} 处理完成: {'成功' if success else '失败'}, 尝试次数: {attempt}, 关联总数: {total_associated} ==========")

    return {
        "success": success,
        "count": total_associated,
        "attempts": attempt,
        "error": None if success else "达到最大尝试次数"
    }


async def run_automation(keywords: List[str], filter_keyword: str, headless: bool = True):
    from playwright.async_api import async_playwright
    from config_manager import config_manager

    cookie_str = config_manager.get('cookies', '')

    log_message("=" * 60)
    log_message(f"[run_automation] 开始执行 | 关键词数: {len(keywords)} | 筛选词: {filter_keyword} | 无头模式: {headless}")
    log_message(f"[run_automation] Cookie 长度: {len(cookie_str) if cookie_str else 0}")
    log_message("=" * 60)

    result = {
        "success": True,
        "processed_keywords": 0,
        "total_associated": 0,
        "failed_keywords": [],
        "errors": []
    }

    async with async_playwright() as p:
        for i, keyword in enumerate(keywords):
            if automation_state["stopped"]:
                log_message("检测到全局停止信号，退出自动化")
                break

            with automation_lock:
                automation_state["progress"]["current"] = i + 1
                automation_state["progress"]["total"] = len(keywords)

            log_message(f"进度更新: {i + 1}/{len(keywords)} | 当前: {keyword}")
            log_message("正在启动新的浏览器实例...")

            launch_args = [
                '--start-maximized',
                '--disable-popup-blocking',
                '--no-sandbox'
            ]

            if not headless:
                launch_args.append('--disable-blink-features=AutomationControlled')

            browser = await p.chromium.launch(
                headless=headless,
                args=launch_args
            )
            log_message("浏览器已启动")

            context_options = {
                'ignore_https_errors': True
            }

            if not headless:
                context_options['no_viewport'] = True
            else:
                context_options['viewport'] = {"width": 1920, "height": 1200}
                context_options['device_scale_factor'] = 1

            context = await browser.new_context(**context_options)
            page = await context.new_page()

            if cookie_str:
                cookies = _parse_cookies(cookie_str)
                if cookies:
                    await context.add_cookies(cookies)
                    log_message(f"Cookie 设置成功，共 {len(cookies)} 条")

            try:
                await navigate_to_business_center(page)
                keyword_result = await associate_products_for_keyword(page, keyword, filter_keyword)

                if keyword_result["success"]:
                    result["processed_keywords"] += 1
                    result["total_associated"] += keyword_result["count"]
                    log_message(f"关键词成功: {keyword}, 本次关联: {keyword_result['count']}, 累计: {result['total_associated']}")
                else:
                    result["failed_keywords"].append(keyword)
                    result["errors"].append(keyword_result.get("error", "未知错误"))
                    result["success"] = False
                    log_message(f"关键词失败: {keyword}", "WARNING")

            except Exception as e:
                log_message(f"关键词 {keyword} 处理出错: {str(e)}", "ERROR")
                result["failed_keywords"].append(keyword)
                result["errors"].append(str(e))
                result["success"] = False
            finally:
                log_message("关闭浏览器")
                await context.close()
                await browser.close()
                log_message("浏览器已关闭，准备处理下一个关键词")

            await asyncio.sleep(LOOP_DELAY)

    log_message("=" * 60)
    log_message(f"自动化任务完成 | 成功: {result['processed_keywords']} | 失败: {len(result['failed_keywords'])} | 总关联: {result['total_associated']}")
    log_message("=" * 60)

    return result


def run_automation_in_thread(keywords: List[str], filter_keyword: str, headless: bool = True):
    log_message("创建新的事件循环线程")
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        result = loop.run_until_complete(run_automation(keywords, filter_keyword, headless))
        log_message(f"事件循环执行完成: 成功={result.get('success')}, 处理={result.get('processed_keywords')}, 关联={result.get('total_associated')}")
        return result
    except Exception as e:
        log_message(f"线程内执行出错: {str(e)}", "ERROR")
        return {
            "success": False,
            "processed_keywords": 0,
            "total_associated": 0,
            "failed_keywords": list(keywords),
            "errors": [str(e)]
        }
    finally:
        with automation_lock:
            automation_state["running"] = False
            automation_state["progress"]["current"] = 0
        log_message("事件循环线程结束，running 已重置")
        loop.close()


@router.post("/start", response_model=AssociationResult)
async def start_automation(request: StartRequest):
    if automation_state["running"]:
        raise HTTPException(status_code=400, detail="自动化任务正在运行中，请先停止当前任务")

    if not request.keywords:
        raise HTTPException(status_code=400, detail="关键词列表不能为空")

    headless = request.headless if request.headless is not None else True

    log_message("-" * 40)
    log_message("收到启动请求")
    log_message(f"关键词列表: {request.keywords}")
    log_message(f"筛选关键词: {request.filter_keyword}")
    log_message(f"无头模式: {headless}")
    log_message("-" * 40)

    with automation_lock:
        automation_state["running"] = True
        automation_state["stopped"] = False
        automation_state["headless"] = headless
        automation_state["progress"] = {
            "current": 0,
            "total": len(request.keywords),
            "current_keyword": "",
            "logs": []
        }

    for keyword in request.keywords:
        log_id = BusinessOpportunityLogDAO.create(keyword, request.filter_keyword)
        log_message(f"创建日志记录: keyword={keyword}, log_id={log_id}")

    future = thread_pool.submit(run_automation_in_thread, request.keywords, request.filter_keyword, headless)

    return AssociationResult(
        success=True,
        processed_keywords=0,
        total_associated=0,
        failed_keywords=[],
        errors=[],
        message="自动化任务已启动，请通过 /status 查看进度"
    )


@router.get("/status")
async def get_status():
    with automation_lock:
        return {
            "running": automation_state["running"],
            "headless": automation_state["headless"],
            "progress": {
                "current": automation_state["progress"]["current"],
                "total": automation_state["progress"]["total"],
                "current_keyword": automation_state["progress"]["current_keyword"],
                "logs": automation_state["progress"]["logs"][-50:] if automation_state["progress"]["logs"] else []
            }
        }


@router.post("/stop")
async def stop_automation():
    if not automation_state["running"]:
        raise HTTPException(status_code=400, detail="没有正在运行的自动化任务")

    log_message("=" * 40)
    log_message("收到停止请求，正在停止自动化...")
    log_message("=" * 40)

    with automation_lock:
        automation_state["stopped"] = True

    return {"message": "停止指令已发送，请等待当前操作完成后停止"}


@router.get("/logs")
async def get_logs(limit: int = 100):
    logs = BusinessOpportunityLogDAO.get_recent(limit=limit)
    return {"logs": logs}


@router.post("/clear-logs")
async def clear_logs():
    BusinessOpportunityLogDAO.clear()
    with automation_lock:
        automation_state["progress"]["logs"] = []
    return {"message": "日志已清空"}


@router.get("/config")
async def get_config():
    return {
        "retry_delay": RETRY_DELAY,
        "loop_delay": LOOP_DELAY,
        "page_action_delay": PAGE_ACTION_DELAY,
        "items_per_page": ITEMS_PER_PAGE,
        "page_load_timeout": PAGE_LOAD_TIMEOUT
    }
