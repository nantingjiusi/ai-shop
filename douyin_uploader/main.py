import os
import sys
import json
import asyncio
import threading
import time
import logging
from pathlib import Path
from typing import Optional, Dict, List, Any
from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

# logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
uvicorn_access_logger = logging.getLogger("uvicorn.access")
uvicorn_error_logger = logging.getLogger("uvicorn.error")

# disable uvicorn access logs
uvicorn_access_logger.setLevel(logging.WARNING)
uvicorn_access_logger.disabled = True

# reduce framework default log noise
logging.getLogger("uvicorn").setLevel(logging.WARNING)
logging.getLogger("fastapi").setLevel(logging.WARNING)

BASE_DIR = Path(__file__).parent.resolve()
FRONTEND_DIR = BASE_DIR / "frontend" / "dist"

print(f"BASE_DIR: {BASE_DIR}")
print(f"FRONTEND_DIR: {FRONTEND_DIR}")
print(f"FRONTEND_DIR exists: {FRONTEND_DIR.exists()}")

app = FastAPI(title="Douyin Uploader System")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class PriceStrategy(BaseModel):
    percentage: float
    fixed: float
    min_profit: float

class UploadRequest(BaseModel):
    json_dir: str
    start_index: int = 0

class ConfigUpdate(BaseModel):
    key: str
    value: Any

class LoginRequest(BaseModel):
    cookie: Optional[str] = None
    interactive: bool = False

class ShopProfileRequest(BaseModel):
    shop_id: Optional[str] = None
    shop_name: str
    extra_prompt: str = ""
    require_menswear: bool = False
    required_keywords: List[str] = []
    attributes: List[Dict[str, Any]] = []

upload_status = {
    "running": False,
    "current": 0,
    "total": 0,
    "results": [],
    "ws_clients": [],
    "paused": False
}

scraper_status = {
    "running": False,
    "current": 0,
    "total": 0,
    "logs": [],
    "ws_clients": [],
    "file_offset": 0,
    "mode": "links",
    "current_file": ""
}

scraper_stop_event = None

color_options_status = {
    "running": False,
    "current": 0,
    "total": 0,
    "logs": [],
    "results": [],
    "ws_clients": []
}

@app.get("/")
async def root():
    if FRONTEND_DIR.exists():
        return FileResponse(str(FRONTEND_DIR / "index.html"))
    return {"message": "\u6296\u97f3\u5546\u54c1\u4e0a\u4f20\u4e0e\u91c7\u96c6\u670d\u52a1", "version": "1.0.0"}

@app.get("/api/config")
async def get_config():
    try:
        from config_manager import config_manager
        cfg = config_manager.config or {}
        upload = cfg.get("upload") or {}
        
        # backfill legacy flat config keys into upload config
        if upload.get("auto_publish") is None:
            upload["auto_publish"] = cfg.get("auto_publish", False)
        if upload.get("headless") is None:
            upload["headless"] = cfg.get("upload_headless", False)
        # ensure pants type fallback config exists
        if "pants_type_fallback" not in upload:
            upload["pants_type_fallback"] = {"\u5f2f\u5200\u88e4": "\u9614\u817f\u88e4"}
        if "default_pants_type_fallback" not in upload:
            upload["default_pants_type_fallback"] = "\u76f4\u7b52\u88e4"
            
        cfg["upload"] = upload
        
        # keep compatibility fields for old frontend
        cfg["auto_publish"] = upload.get("auto_publish", False)
        cfg["upload_headless"] = upload.get("headless", False)
        
        return JSONResponse(content=cfg)
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.post("/api/config")
async def update_config(update: ConfigUpdate):
    from config_manager import config_manager
    key = update.key
    if key == "auto_publish":
        key = "upload.auto_publish"
    elif key == "upload_headless":
        key = "upload.headless"
    config_manager.set(key, update.value)
    return {"success": True, "key": key, "value": update.value}

@app.get("/api/shops")
async def get_shops():
    from shop_manager import shop_manager
    return {"success": True, "shops": shop_manager.get_profiles()}

@app.post("/api/shops")
async def upsert_shop(profile: ShopProfileRequest):
    from shop_manager import shop_manager
    data = {
        "extra_prompt": profile.extra_prompt or "",
        "require_menswear": bool(profile.require_menswear),
        "required_keywords": profile.required_keywords or [],
        "attributes": profile.attributes or []
    }
    shops = shop_manager.upsert_profile(profile.shop_name, data, profile.shop_id)
    return {"success": True, "shops": shops}

@app.delete("/api/shops")
async def delete_shop(shop_id: str):
    from shop_manager import shop_manager
    shops = shop_manager.delete_profile(shop_id)
    return {"success": True, "shops": shops}

@app.get("/api/config/price-strategy")
async def get_price_strategy():
    from config_manager import config_manager
    return config_manager.get_price_strategy()

@app.post("/api/config/price-strategy")
async def update_price_strategy(strategy: PriceStrategy):
    from config_manager import config_manager
    config_manager.set('price_strategy', {
        'percentage': strategy.percentage,
        'fixed': strategy.fixed,
        'min_profit': strategy.min_profit
    })
    return {"success": True, "strategy": strategy}

@app.get("/api/config/douban")
async def get_douban_config():
    from config_manager import config_manager
    return {
        "api_key": "*****" if config_manager.get('douban.api_key') else "",
        "model": config_manager.get('douban.model', ''),
        "has_key": bool(config_manager.get('douban.api_key') and config_manager.get('douban.model'))
    }

@app.post("/api/config/douban")
async def update_douban_config(api_key: str = None, model: str = None):
    from config_manager import config_manager
    if api_key:
        config_manager.set('douban.api_key', api_key)
    if model:
        config_manager.set('douban.model', model)
    return {"success": True}

@app.post("/api/login")
async def login(request: LoginRequest):
    from douyin_login import DouyinLogin
    login_handler = DouyinLogin()
    
    if request.interactive:
        result = await login_handler.login_interactive()
    else:
        result = await login_handler.login_with_cookie(request.cookie)
    
    return {"success": result}

@app.post("/api/login/refresh")
async def refresh_cookie():
    from douyin_login import DouyinLogin
    login_handler = DouyinLogin()
    new_cookie = await login_handler.refresh_cookies()
    return {"success": True, "cookie": new_cookie}

@app.post("/api/upload")
async def start_upload(request: UploadRequest):
    if upload_status["running"]:
        return {"success": False, "message": "failed"}
    
    json_dir = request.json_dir
    if not json_dir:
        json_dir = str(BASE_DIR.parent / "17zwd_output")
    
    json_files = list(Path(json_dir).glob('*/info.json'))
    upload_status["running"] = True
    upload_status["paused"] = False
    upload_status["current"] = request.start_index
    upload_status["total"] = len(json_files)
    upload_status["results"] = []
    
    asyncio.create_task(run_upload_task(json_dir, request.start_index))
    
    return {"success": True, "total": len(json_files), "start_index": request.start_index}

async def run_upload_task(json_dir: str, start_index: int):
    try:
        from config_manager import config_manager
        from product_uploader import ProductUploader
        from browser_client import DouyinBrowser
        
        cookie_str = config_manager.get('cookies', '')
        headless = config_manager.get('upload.headless', config_manager.get('upload_headless', False))
        
        print("log")
        print("[Upload] \u5f00\u59cb\u4e0a\u4f20\u4efb\u52a1")
        print(f"[Upload] \u4e0a\u4f20\u76ee\u5f55: {json_dir}")
        print(f"[Upload] \u65e0\u5934\u6a21\u5f0f: {headless}")
        print(f"[Upload] Cookie\u957f\u5ea6: {len(cookie_str) if cookie_str else 0}")
        async with DouyinBrowser(headless=headless) as browser:
            print("[Upload] \u6d4f\u89c8\u5668\u5df2\u542f\u52a8")
            await browser.set_cookies(cookie_str)
            
            auto_publish = config_manager.get('upload.auto_publish', config_manager.get('auto_publish', False))
            uploader = ProductUploader(debug_mode=('--debug' in sys.argv), auto_publish=auto_publish)
            json_files = sorted(Path(json_dir).glob('*/info.json'))
            
            print("[Upload] \u5df2\u8bfb\u53d6\u5546\u54c1\u5217\u8868")
            
            for i, json_file in enumerate(json_files):
                if i < start_index:
                    continue
                
                upload_status["current"] = i + 1
                await broadcast_status()
                
                result = await uploader.upload_single_product(str(json_file), browser)
                upload_status["results"].append({
                    "file": json_file.parent.name,
                    "result": result
                })
                await broadcast_status()
                
                if isinstance(result, dict) and result.get("pending"):
                    upload_status["paused"] = True
                    upload_status["running"] = False
                    await broadcast_status()
                    # manual publish mode wait
                    while upload_status["paused"]:
                        await asyncio.sleep(1)
                    # exit if task already stopped
                    if not upload_status["running"]:
                        return
                elif result.get('success') and auto_publish:
                    # handle browser after auto publish
                    try:
                        post_publish_wait_ms = config_manager.get('upload.post_publish_wait_ms', 10000)
                        keep_browser = config_manager.get('upload.keep_browser_open_after_publish', False)
                        if keep_browser:
                            print(f"[Upload] \u81ea\u52a8\u53d1\u5e03\u6210\u529f\uff0c\u6309\u914d\u7f6e\u4fdd\u7559\u6d4f\u89c8\u5668\u5e76\u7b49\u5f85 {post_publish_wait_ms}ms")
                            print(f"[Upload] \u4fdd\u7559\u6d4f\u89c8\u5668\u7b49\u5f85: {post_publish_wait_ms}ms")
                        else:
                            print(f"[Upload] \u81ea\u52a8\u53d1\u5e03\u6210\u529f\uff0c\u7b49\u5f85 {post_publish_wait_ms}ms \u540e\u5173\u95ed\u6d4f\u89c8\u5668")
                            print(f"[Upload] \u53d1\u5e03\u540e\u5173\u95ed\u6d4f\u89c8\u5668\u5012\u8ba1\u65f6: {post_publish_wait_ms}ms")
                            await browser.__aexit__(None, None, None)
                            print("[Upload] \u6d4f\u89c8\u5668\u5df2\u5173\u95ed\uff0c\u51c6\u5907\u91cd\u5efa")
                            browser = DouyinBrowser(headless=headless)
                            await browser.__aenter__()
                            await browser.set_cookies(cookie_str)
                    except Exception as e:
                        print(f"[Upload] \u81ea\u52a8\u53d1\u5e03\u540e\u7b49\u5f85\u6d41\u7a0b\u5f02\u5e38: {e}")
                        print(f"[Upload] \u4fdd\u7559\u6216\u91cd\u5efa\u6d4f\u89c8\u5668\u5931\u8d25: {e}")
                    await asyncio.sleep(uploader.delay_between / 1000)
    except Exception as e:
        print(f"[Upload] \u4e0a\u4f20\u4efb\u52a1\u5f02\u5e38: {e}")
        print(f"[Upload] \u5f02\u5e38\u5bf9\u5e94\u76ee\u5f55: {json_dir}")
        traceback.print_exc()
        upload_status["error"] = str(e)
    finally:
        print("log")
        upload_status["running"] = False
        await broadcast_status()

async def broadcast_status():
    status = {
        "running": upload_status["running"],
        "paused": upload_status["paused"],
        "current": upload_status["current"],
        "total": upload_status["total"],
        "results": upload_status["results"][-10:]
    }
    for client in upload_status["ws_clients"]:
        try:
            await client.send_json(status)
        except:
            pass

@app.websocket("/ws/status")
async def websocket_status(websocket: WebSocket):
    await websocket.accept()
    upload_status["ws_clients"].append(websocket)
    try:
        await websocket.send_json({
            "running": upload_status["running"],
            "current": upload_status["current"],
            "total": upload_status["total"],
            "results": upload_status["results"][-10:]
        })
        
        while True:
            data = await websocket.receive()
            if "text" in data and data["text"] == "ping":
                await websocket.send_text("pong")
    except:
        pass
    finally:
        if websocket in upload_status["ws_clients"]:
            upload_status["ws_clients"].remove(websocket)

@app.get("/api/upload/status")
async def get_upload_status():
    return {

        "running": upload_status["running"],
        "paused": upload_status["paused"],
        "current": upload_status["current"],
        "total": upload_status["total"],
        "results": upload_status["results"][-10:]
    }

@app.post("/api/upload/stop")
async def stop_upload():
    upload_status["running"] = False
    upload_status["paused"] = False
    return {"success": True}

@app.post("/api/upload/resume")
async def resume_upload():
    if upload_status["paused"]:
        upload_status["paused"] = False
        upload_status["running"] = True
        await broadcast_status()
        return {"success": True}
    return {"success": False, "message": "not paused"}

@app.get("/api/products")
async def list_products(json_dir: str = None):
    if not json_dir:
        json_dir = str(BASE_DIR.parent / "17zwd_output")
    
    products = []
    for json_file in Path(json_dir).glob('*/info.json'):
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                products.append({
                    "name": json_file.parent.name,
                    "title": data.get('title', ''),
                    "price": data.get('price', ''),
                    "sizes": data.get('sizes', []),
                    "main_count": data.get('main_count', 0),
                    "detail_count": data.get('detail_count', 0)
                })
        except:
            pass
    
    return products

@app.get("/api/products/summary")
async def list_products_summary(page: int = 1, page_size: int = 20, shop_name: str = "", shop_profile_id: str = "", title_keyword: str = ""):
    from database import ProductDAO
    return ProductDAO.list_page(
        page=page,
        page_size=page_size,
        shop_name=shop_name,
        shop_profile_id=shop_profile_id,
        title_keyword=title_keyword
    )

@app.get("/api/products/detail")
async def get_product_detail(json_path: str):
    if not json_path:
        return {"success": False, "message": "json_path required"}
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data["json_path"] = json_path
        return {"success": True, "data": data}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.post("/api/products/update")
async def update_product_fields(json_path: str, title: str = None, douyin_title: str = None, douyin_url: str = None):
    if not json_path:
        return {"success": False, "message": "json_path required"}
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if title is not None:
            data["title"] = title
        if douyin_title is not None:
            data["douyin_title"] = douyin_title
        if douyin_url is not None:
            data["douyin_url"] = douyin_url
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        try:
            from database import ProductDAO
            ProductDAO.upsert({
                "shop_name": data.get("shop_name", ""),
                "sku": data.get("sku", ""),
                "title": data.get("title", ""),
                "douyin_title": data.get("douyin_title", ""),
                "url": data.get("url", ""),
                "douyin_url": data.get("douyin_url", ""),
                "folder_path": data.get("folder", "") or data.get("folder_path", ""),
                "json_path": json_path,
                "shop_profile_id": data.get("shop_profile_id", ""),
            })
        except Exception:
            pass
        return {"success": True, "data": data}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.post("/api/products/import-folder")
async def import_products_from_folder(folder_path: str):
    if not folder_path or not os.path.exists(folder_path):
        return {"success": False, "message": "folder_path not found"}
    from database import ProductDAO
    count = 0
    for json_file in Path(folder_path).glob('*/info.json'):
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            ProductDAO.upsert({
                "shop_name": data.get("shop_name", ""),
                "sku": data.get("sku", ""),
                "title": data.get("title", ""),
                "douyin_title": data.get("douyin_title", ""),
                "url": data.get("url", ""),
                "douyin_url": data.get("douyin_url", ""),
                "folder_path": str(json_file.parent),
                "json_path": str(json_file),
                "shop_profile_id": data.get("shop_profile_id", ""),
            })
            count += 1
        except Exception:
            pass
    return {"success": True, "count": count}

@app.post("/api/products/create")
async def create_product_record(shop_name: str = "", sku: str = "", title: str = "", url: str = "",
                               douyin_title: str = "", douyin_url: str = "", folder_path: str = "", json_path: str = "",
                               shop_profile_id: str = ""):
    from database import ProductDAO
    ok = ProductDAO.upsert({
        "shop_name": shop_name,
        "sku": sku,
        "title": title,
        "douyin_title": douyin_title,
        "url": url,
        "douyin_url": douyin_url,
        "folder_path": folder_path,
        "json_path": json_path,
        "shop_profile_id": shop_profile_id,
    })
    return {"success": ok}

@app.post("/api/products/delete")
async def delete_product_record(json_path: str):
    if not json_path:
        return {"success": False, "message": "json_path required"}
    from database import ProductDAO
    ProductDAO.delete(json_path)
    return {"success": True}

@app.get("/api/files/json-dirs")
async def get_json_dirs():
    dirs = []
    parent_dir = BASE_DIR.parent
    
    for item in parent_dir.iterdir():
        if item.is_dir():
            json_files = list(item.glob('*/info.json'))
            if json_files:
                dirs.append({
                    "path": str(item),
                    "name": item.name,
                    "count": len(json_files)
                })
    
    return dirs

@app.get("/api/logs/results")
async def get_upload_results():
    from logger import upload_logger
    return upload_logger.get_upload_results()

@app.get("/api/logs/results/today")
async def get_today_results():
    from logger import upload_logger
    return upload_logger.get_today_results()

class ScrapeRequest(BaseModel):
    links: Optional[List[str]] = []
    input_file: Optional[str] = ""
    cookie: str = ""
    output_folder: Optional[str] = None
    headless: Optional[bool] = None
    shop_id: Optional[str] = ""

class ColorOptionsRequest(BaseModel):
    folder_path: str
    cookie: str = ""
    headless: Optional[bool] = None

class ColorOptionsLinksRequest(BaseModel):
    links: List[str]
    cookie: str = ""
    output_folder: Optional[str] = None
    headless: Optional[bool] = None

def _scan_color_folder(folder_path: str) -> List[Dict[str, Any]]:
    items = []
    if not folder_path:
        return items
    try:
        for root, _, files in os.walk(folder_path):
            if "info.json" not in files:
                continue
            json_path = os.path.join(root, "info.json")
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = {}
            url = data.get("url") or data.get("link") or ""
            shop_name = data.get("shop_name") or data.get("shopname") or data.get("shopName") or ""
            sku = data.get("sku") or data.get("goods_no") or data.get("item_no") or ""
            items.append({
                "folder": root,
                "json_path": json_path,
                "url": url,
                "shop_name": shop_name,
                "sku": sku
            })
    except Exception as e:
        print(f"[ColorOptions] \u8bfb\u53d6\u5546\u54c1\u5217\u8868\u5931\u8d25: {e}")
        print(f"[ColorOptions] \u5f02\u5e38\u8be6\u60c5: {e}")

async def broadcast_scraper_status():
    status = {
        "running": scraper_status["running"],
        "current": scraper_status["current"],
        "total": scraper_status["total"],
        "logs": scraper_status["logs"][-20:],
        "file_offset": scraper_status.get("file_offset", 0),
        "mode": scraper_status.get("mode", "links"),
        "current_file": scraper_status.get("current_file", "")
    }
    for client in scraper_status["ws_clients"]:
        try:
            await client.send_json(status)
        except:
            pass

async def broadcast_color_options_status():
    status = {
        "running": color_options_status["running"],
        "current": color_options_status["current"],
        "total": color_options_status["total"],
        "logs": color_options_status["logs"][-20:],
        "results": color_options_status["results"][-20:]
    }
    for client in color_options_status["ws_clients"]:
        try:
            await client.send_json(status)
        except:
            pass

@app.post("/api/scrape")
async def start_scrape(request: ScrapeRequest):
    if scraper_status["running"]:
        return {"success": False, "message": "Scraper is running"}
    import threading

    scraper_status["mode"] = "file" if request.input_file else "links"
    import threading
    global scraper_stop_event
    
    scraper_status["running"] = True
    scraper_status["current"] = 0
    scraper_status["logs"] = []
    scraper_status["current_file"] = request.input_file if request.input_file else ""
    scraper_status["file_offset"] = 0
    scraper_stop_event = threading.Event()

    asyncio.create_task(run_scraper_task(
        links=request.links,
        input_file=request.input_file if request.input_file else "",
        cookie=request.cookie,
        output_folder=request.output_folder,
        headless=request.headless,
        shop_id=request.shop_id or ""
    ))

    if request.input_file:
        return {"success": True, "mode": "file", "file": request.input_file}
    return {"success": True, "mode": "links", "total": len(request.links)}

@app.post("/api/color-options/scan-folder")
async def scan_color_folder(folder_path: str):
    items = _scan_color_folder(folder_path)
    return {"success": True, "count": len(items), "items": items}

@app.post("/api/color-options/start")
async def start_color_options(request: ColorOptionsRequest):
    if color_options_status["running"]:
        return {"success": False, "message": "Color options task is running"}
    folder_path = request.folder_path
    if not folder_path or not os.path.exists(folder_path):
        return {"success": False, "message": "folder_path not found"}

    color_options_status["running"] = True
    color_options_status["current"] = 0
    color_options_status["total"] = 0
    color_options_status["logs"] = []
    color_options_status["results"] = []

    asyncio.create_task(run_color_options_task(
        folder_path=folder_path,
        cookie=request.cookie,
        headless=request.headless
    ))
    return {"success": True}

@app.post("/api/color-options/start-links")
async def start_color_options_links(request: ColorOptionsLinksRequest):
    if color_options_status["running"]:
        return {"success": False, "message": "Color options task is running"}
    if not request.links:
        return {"success": False, "message": "links is empty"}

    color_options_status["running"] = True
    color_options_status["current"] = 0
    color_options_status["total"] = 0
    color_options_status["logs"] = []
    color_options_status["results"] = []

    asyncio.create_task(run_color_options_task_links(
        links=request.links,
        cookie=request.cookie,
        output_folder=request.output_folder,
        headless=request.headless
    ))
    return {"success": True}

@app.post("/api/color-options/stop")
async def stop_color_options():
    color_options_status["running"] = False
    return {"success": True}

@app.get("/api/color-options/status")
async def get_color_options_status():
    return {
        "running": color_options_status["running"],
        "current": color_options_status["current"],
        "total": color_options_status["total"],
        "logs": color_options_status["logs"][-20:],
        "results": color_options_status["results"][-20:]
    }

@app.websocket("/ws/color-options")
async def websocket_color_options(websocket: WebSocket):
    await websocket.accept()
    color_options_status["ws_clients"].append(websocket)
    try:
        await websocket.send_json({
            "running": color_options_status["running"],
            "current": color_options_status["current"],
            "total": color_options_status["total"],
            "logs": color_options_status["logs"][-20:],
            "results": color_options_status["results"][-20:]
        })
        while True:
            data = await websocket.receive()
            if "text" in data and data["text"] == "ping":
                await websocket.send_text("pong")
    except:
        pass
    finally:
        if websocket in color_options_status["ws_clients"]:
            color_options_status["ws_clients"].remove(websocket)

async def run_color_options_task(folder_path: str, cookie: str, headless: Optional[bool]):
    try:
        from scraper_17zwd import Scraper17zwd, parse_cookies, _set_playwright_browsers_path, load_scraper_config
        import threading
        import queue

        log_queue = queue.Queue()
        saved_config = load_scraper_config()
        if not cookie and saved_config.get("cookie"):
            cookie = saved_config["cookie"]
        if headless is None:
            headless = saved_config.get('scraper_headless', False)

        items = _scan_color_folder(folder_path)
        color_options_status["total"] = len(items)

        def log_msg(msg):
            log_queue.put(msg)
            print(f"[ColorOptions] {msg}")
            # duplicate legacy log removed
        _set_playwright_browsers_path()
        cookies = parse_cookies(cookie) if cookie else []

        from playwright.sync_api import sync_playwright

        def run_in_thread():
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(
                        headless=headless,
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
                        output_folder=folder_path,
                        headless=headless,
                        logger=log_msg,
                        should_stop=lambda: not color_options_status["running"]
                    )

                    for idx, item in enumerate(items):
                        if not color_options_status["running"]:
                            break
                        url = item.get("url")
                        json_path = item.get("json_path")
                        if not url:
                            log_msg(f"\u7f3a\u5c11\u539f\u59cb\u94fe\u63a5\uff0c\u8df3\u8fc7\u5f53\u524d JSON: {json_path}")
                            log_msg(f"\u5f53\u524d JSON \u672a\u63d0\u4f9b url \u5b57\u6bb5: {json_path}")
                            continue

                        log_msg(f"\u5f00\u59cb\u8865\u5199\u989c\u8272\u56fe\u7ed3\u679c: {json_path}")
                        log_msg(f"\u989c\u8272\u56fe\u6765\u6e90\u94fe\u63a5: {url}")

                        # \u5c06\u65b0\u83b7\u53d6\u7684 color_options \u56de\u5199\u5230 info.json
                        if json_path and os.path.exists(json_path):
                            try:
                                with open(json_path, "r", encoding="utf-8") as f:
                                    data = json.load(f)
                            except Exception:
                                data = {}
                            if color_options:
                                data["color_options"] = color_options
                                try:
                                    with open(json_path, "w", encoding="utf-8") as f:
                                        json.dump(data, f, ensure_ascii=False, indent=2)
                                except Exception as e:
                                    log_msg(f"\u5199\u56de JSON \u5931\u8d25: {json_path}, error={e}")
                                    log_msg(f"\u4fdd\u5b58 JSON \u5931\u8d25: {json_path}, error={e}")
                        color_options_status["current"] = idx + 1
                        color_options_status["results"].append({
                            "url": url,
                            "json_path": json_path,
                            "count": len(color_options)
                        })
                    browser.close()
            except Exception as e:
                log_msg(f"\u989c\u8272\u56fe\u8865\u5199\u4efb\u52a1\u5f02\u5e38: {e}")
                log_msg(f"\u989c\u8272\u56fe\u8865\u5199\u6d41\u7a0b\u5f02\u5e38: {e}")
        t = threading.Thread(target=run_in_thread, daemon=True)
        t.start()

        while t.is_alive():
            while not log_queue.empty():
                color_options_status["logs"].append(log_queue.get())
            await broadcast_color_options_status()
            await asyncio.sleep(0.5)

        while not log_queue.empty():
            color_options_status["logs"].append(log_queue.get())

    except Exception as e:
        color_options_status["logs"].append(f"\u989c\u8272\u56fe\u8865\u5199\u5f02\u5e38: {e}")
        color_options_status["logs"].append(f"\u989c\u8272\u56fe\u8865\u5199\u5f02\u5e38: {e}")
        color_options_status["running"] = False
        await broadcast_color_options_status()

async def run_color_options_task_links(links: List[str], cookie: str, output_folder: Optional[str], headless: Optional[bool]):
    try:
        from scraper_17zwd import (
            Scraper17zwd, parse_cookies, _set_playwright_browsers_path,
            load_scraper_config, safe_filename, extract_name_from_url
        )
        import threading
        import queue

        log_queue = queue.Queue()
        saved_config = load_scraper_config()
        if not cookie and saved_config.get("cookie"):
            cookie = saved_config["cookie"]
        if headless is None:
            headless = saved_config.get('scraper_headless', False)

        default_output = str(BASE_DIR.parent / "17zwd_output")
        if not output_folder:
            output_folder = saved_config.get("output_folder") or default_output
        output_folder = os.path.normpath(output_folder)
        os.makedirs(output_folder, exist_ok=True)

        color_options_status["total"] = len(links)

        def log_msg(msg):
            log_queue.put(msg)
            print(f"[ColorOptions] {msg}")
            # duplicate legacy log removed
        _set_playwright_browsers_path()
        cookies = parse_cookies(cookie) if cookie else []

        from playwright.sync_api import sync_playwright

        def run_in_thread():
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(
                        headless=headless,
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
                        output_folder=output_folder,
                        headless=headless,
                        logger=log_msg,
                        should_stop=lambda: not color_options_status["running"]
                    )

                    for idx, url in enumerate(links):
                        if not color_options_status["running"]:
                            break
                        url = (url or "").strip()
                        if not url:
                            color_options_status["current"] = idx + 1
                            continue

                        folder_name = f"{idx + 1}_{safe_filename(extract_name_from_url(url))}"
                        folder_path = os.path.join(output_folder, folder_name)
                        os.makedirs(folder_path, exist_ok=True)

                        log_msg(f"\u5f00\u59cb\u4ece\u94fe\u63a5\u6293\u53d6\u989c\u8272\u56fe: {url}")
                        log_msg(f"\u5f00\u59cb\u4e0b\u8f7d\u989c\u8272\u56fe: {url}")

                        info_path = os.path.join(folder_path, "info.json")
                        data = {"url": url, "color_options": color_options}
                        try:
                            with open(info_path, "w", encoding="utf-8") as f:
                                json.dump(data, f, ensure_ascii=False, indent=2)
                        except Exception as e:
                            log_msg(f"\u5199\u5165 info.json \u5931\u8d25: {info_path}, error={e}")
                            log_msg(f"\u4fdd\u5b58 info.json \u5931\u8d25: {info_path}, error={e}")
                        color_options_status["current"] = idx + 1
                        color_options_status["results"].append({
                            "url": url,
                            "json_path": info_path,
                            "count": len(color_options)
                        })
                    browser.close()
            except Exception as e:
                log_msg(f"\u94fe\u63a5\u6a21\u5f0f\u989c\u8272\u56fe\u4efb\u52a1\u5f02\u5e38: {e}")
                log_msg(f"\u989c\u8272\u56fe\u94fe\u63a5\u4efb\u52a1\u5931\u8d25\u8be6\u60c5: {e}")
        t = threading.Thread(target=run_in_thread, daemon=True)
        t.start()

        while t.is_alive():
            while not log_queue.empty():
                color_options_status["logs"].append(log_queue.get())
            await broadcast_color_options_status()
            await asyncio.sleep(0.5)

        while not log_queue.empty():
            color_options_status["logs"].append(log_queue.get())

    except Exception as e:
        color_options_status["logs"].append(f"\u989c\u8272\u56fe\u4efb\u52a1\u5f02\u5e38: {e}")
        color_options_status["logs"].append(f"\u989c\u8272\u56fe\u4efb\u52a1\u8be6\u60c5: {e}")
        color_options_status["running"] = False
        await broadcast_color_options_status()

async def run_scraper_task(links: Optional[List[str]], input_file: str, cookie: str, output_folder: str, headless: bool, shop_id: str = ""):
    try:
        import threading
        import queue
        from scraper_17zwd import (
            Scraper17zwd, parse_cookies, _set_playwright_browsers_path,
            load_tasks_from_file, load_scraper_config, save_scraper_config
        )

        log_queue = queue.Queue()

        saved_config = load_scraper_config()

        if not cookie and saved_config.get("cookie"):
            cookie = saved_config["cookie"]
        
        default_output = str(BASE_DIR.parent / "17zwd_output")
        saved_output = saved_config.get("output_folder", "")
        
        print(f"[DEBUG] output_folder input: {repr(output_folder)}")
        print(f"[DEBUG] saved_output: {repr(saved_output)}")
        
        def use_requested_path(path):
            if not path:
                return default_output
            
            path = os.path.normpath(path)
            
            if not os.path.exists(path):
                try:
                    os.makedirs(path, exist_ok=True)
                    print(f"[DEBUG] Created directory: {path}")
                except Exception as e:
                    print(f"[DEBUG] Failed to create directory: {e}")
                    return default_output
            
            return path
        
        if not output_folder:
            output_folder = use_requested_path(saved_output)
            print(f"[DEBUG] Using: {output_folder}")
        else:
            output_folder = use_requested_path(output_folder)
            print(f"[DEBUG] Using: {output_folder}")
        
        if headless is None:
            headless = saved_config.get('scraper_headless', False)

        _set_playwright_browsers_path()
        os.makedirs(output_folder, exist_ok=True)
        cookies = parse_cookies(cookie) if cookie else []

        def log_msg(msg):
            log_queue.put(msg)
            print(f"[Scraper] {msg}")
            import sys
            sys.stdout.flush()

        log_msg(f"\u5f00\u59cb\u5546\u54c1\u91c7\u96c6 (headless={headless})")
        log_msg(f"\u91c7\u96c6\u542f\u52a8\u53c2\u6570: headless={headless}")
        from playwright.sync_api import sync_playwright

        def run_in_thread():
            global scraper_stop_event
            try:
                log_msg("\u6b63\u5728\u542f\u52a8 Playwright...")
                with sync_playwright() as p:
                    log_msg("Playwright \u5df2\u542f\u52a8")
                    browser = p.chromium.launch(
                        headless=headless,
                        args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                    )
                    log_msg("\u6d4f\u89c8\u5668\u542f\u52a8\u6210\u529f")
                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                        viewport={"width": 1920, "height": 1080},
                        locale="zh-CN",
                    )
                    if cookies:
                        context.add_cookies(cookies)
                    log_msg("\u6d4f\u89c8\u5668\u4e0a\u4e0b\u6587\u521b\u5efa\u5b8c\u6210")
                    page = context.new_page()

                    def should_stop():
                        return (scraper_stop_event is not None and scraper_stop_event.is_set()) or (not scraper_status["running"])

                    scraper = Scraper17zwd(
                        output_folder=output_folder,
                        headless=headless,
                        logger=log_msg,
                        should_stop=should_stop
                    )
                    scraper.shop_profile_id = shop_id or ""

                    if input_file:
                        log_msg(f"\u5f00\u59cb\u8bfb\u53d6\u4efb\u52a1\u6587\u4ef6: {input_file}")
                        log_msg(f"\u6b63\u5728\u8bfb\u53d6\u4efb\u52a1\u6587\u4ef6: {input_file}")
                        last_offset = -1
                        file_state = saved_config.get("file_state", {})
                        if input_file in file_state:
                            last_offset = file_state[input_file]
                            log_msg(f"\u7ee7\u7eed\u4ece\u4e0a\u6b21\u504f\u79fb\u5f00\u59cb\u8bfb\u53d6: {last_offset}")
                            log_msg(f"\u6587\u4ef6\u72b6\u6001\u5f02\u5e38\uff0c\u91cd\u7f6e\u504f\u79fb: {last_offset}")
                            log_msg(f"\u504f\u79fb\u91cd\u7f6e\u4e3a: {last_offset}")
                            log_msg(f"\u6062\u590d\u8bfb\u53d6\u4f4d\u7f6e: {last_offset}")
                        
                        print(f"[DEBUG] input_file: {input_file}")
                        print(f"[DEBUG] file_state: {file_state}")
                        print(f"[DEBUG] last_offset: {last_offset}")

                        while scraper_status["running"]:
                            print(f"[DEBUG] Loop running: scraper_stop_event={scraper_stop_event}, is_set={scraper_stop_event.is_set() if scraper_stop_event else 'None'}, running={scraper_status['running']}")
                            if scraper_stop_event and scraper_stop_event.is_set():
                                log_msg("\u91c7\u96c6\u5df2\u6536\u5230\u505c\u6b62\u4fe1\u53f7\uff0c\u9000\u51fa\u8f6e\u8be2")
                                break
                            
                            tasks = load_tasks_from_file(input_file, last_offset)
                            if not tasks:
                                log_msg("\u91c7\u96c6\u7ebf\u7a0b\u68c0\u6d4b\u5230\u505c\u6b62\u4fe1\u53f7\uff0c\u7ed3\u675f\u5f53\u524d\u6587\u4ef6\u8bfb\u53d6")
                                should_break = False
                                for _ in range(30):
                                    if (scraper_stop_event and scraper_stop_event.is_set()) or (not scraper_status["running"]):
                                        should_break = True
                                        break
                                    time.sleep(0.1)
                                if should_break:
                                    log_msg("\u5df2\u6210\u529f\u5c06\u5546\u54c1\u52a0\u5165\u5f85\u4e0a\u4f20\u5217\u8868")
                                    break
                                continue

                            scraper_status["total"] = len(tasks)
                            log_msg(f"\u4ece\u6587\u4ef6\u8bfb\u53d6\u5230 {len(tasks)} \u4e2a\u5019\u9009\u4efb\u52a1")
                            log_msg(f"\u5f85\u5904\u7406\u4efb\u52a1\u6570: {len(tasks)}")
                            for task in tasks:
                                if not scraper_status["running"]:
                                    # repaired corrupted line
                                    break

                                url = task["link"]
                                idx = task["offset"]
                                scraper_status["current"] = idx + 1
                                scraper_status["file_offset"] = task["offset"]
                                log_msg(f"\u6b63\u5728\u5904\u7406\u6587\u4ef6\u4e2d\u7684\u5546\u54c1\u94fe\u63a5: {url}")
                                log_msg(f"\u5f00\u59cb\u5904\u7406\u5546\u54c1\u94fe\u63a5: {url}")
                                result = scraper.scrape_product(page, url, idx)
                                log_msg(f"\u5f00\u59cb\u91c7\u96c6\u7b2c {idx+1} \u4e2a\u5546\u54c1: {url}")
                                log_msg(f"\u91c7\u96c6\u5e8f\u53f7 {idx+1}: {url}")
                                if result.get('success'):
                                    folder_path = result.get('folder')
                                    if folder_path:
                                        try:
                                            queue_manager = get_task_queue()
                                            task_id = queue_manager.add_task(folder_path)
                                            if task_id:
                                                log_msg(f"\u91c7\u96c6\u6210\u529f\uff0c\u51c6\u5907\u52a0\u5165\u4e0a\u4f20\u961f\u5217: {folder_path}")
                                                log_msg(f"\u91c7\u96c6\u7ed3\u679c\u76ee\u5f55: {folder_path}")
                                                last_offset = task["offset"]
                                                file_state[input_file] = last_offset
                                                saved_config["file_state"] = file_state
                                                saved_config["last_input_file"] = input_file
                                                saved_config["last_offset"] = last_offset
                                                save_scraper_config(saved_config)
                                            else:
                                                log_msg(f"\u5df2\u52a0\u5165\u5230\u4e0a\u4f20\u961f\u5217: {folder_path}")
                                                log_msg(f"\u5df2\u5165\u961f\u5217\u5e76\u8bb0\u5f55\u76ee\u5f55: {folder_path}")
                                                last_offset = task["offset"]
                                                file_state[input_file] = last_offset
                                                saved_config["file_state"] = file_state
                                                saved_config["last_input_file"] = input_file
                                                saved_config["last_offset"] = last_offset
                                                save_scraper_config(saved_config)
                                        except Exception as e:
                                            log_msg(f"\u4fdd\u5b58\u504f\u79fb\u914d\u7f6e\u5931\u8d25: {e}")
                                            log_msg("\u8df3\u8fc7\u5f53\u524d\u4efb\u52a1\uff0c\u7ee7\u7eed\u5904\u7406\u540e\u7eed\u94fe\u63a5")

                                time.sleep(0.2)
                            
                            if not scraper_status["running"]:
                                log_msg("\u91c7\u96c6\u4efb\u52a1\u5df2\u505c\u6b62\uff0c\u7ed3\u675f\u5f53\u524d\u8f6e\u8be2")
                                break
                            
                            log_msg("\u6ca1\u6709\u65b0\u4efb\u52a1\uff0c\u7b49\u5f85\u4e2d...")
                            should_break = False
                            for _ in range(30):
                                if (scraper_stop_event and scraper_stop_event.is_set()) or (not scraper_status["running"]):
                                    should_break = True
                                    break
                                time.sleep(0.1)
                            if should_break:
                                log_msg("\u91c7\u96c6\u4efb\u52a1\u5df2\u505c\u6b62\uff0c\u7ed3\u675f\u7b49\u5f85")
                                break
                    else:
                        scraper_status["total"] = len(links)
                        scraper_status["current"] = 0
                        # \u6279\u91cf\u5904\u7406\u624b\u52a8\u7c98\u8d34\u7684\u94fe\u63a5
                        log_msg(f"\u5f00\u59cb\u5904\u7406 {len(links)} \u4e2a\u94fe\u63a5")
                        for i, url in enumerate(links):
                            if not scraper_status["running"]:
                                # repaired corrupted line
                                break

                            scraper_status["current"] = i + 1
                            log_msg(f"\u5f00\u59cb\u5904\u7406\u5546\u54c1\u94fe\u63a5: {url}")
                            log_msg(f"\u5f00\u59cb\u91c7\u96c6\u5546\u54c1: {url}")
                            try:
                                result = scraper.scrape_product(page, url, i)
                                log_msg(f"\u6b63\u5728\u5904\u7406\u7b2c {i+1}/{len(links)} \u4e2a\u94fe\u63a5: {url}")
                                log_msg(f"\u5904\u7406\u8fdb\u5ea6 {i+1}/{len(links)}: {url}")
                                if result.get('success'):
                                    folder_path = result.get('folder')
                                    if folder_path:
                                        try:
                                            queue_manager = get_task_queue()
                                            task_id = queue_manager.add_task(folder_path)
                                            if task_id:
                                                log_msg(f"\u91c7\u96c6\u6210\u529f\uff0c\u51c6\u5907\u52a0\u5165\u4e0a\u4f20\u961f\u5217: {folder_path}")
                                                log_msg(f"\u91c7\u96c6\u76ee\u5f55: {folder_path}")
                                        except Exception as e:
                                            log_msg(f"\u52a0\u5165\u4e0a\u4f20\u961f\u5217\u5931\u8d25: {e}")
                                            log_msg(f"\u961f\u5217\u5904\u7406\u5f02\u5e38: {e}")
                                else:
                                    log_msg(f"\u91c7\u96c6\u5931\u8d25: {result}")
                            except Exception as ex:
                                log_msg(f"\u91c7\u96c6\u5931\u8d25: {str(ex)}")
                                log_msg(f"\u91c7\u96c6\u5f02\u5e38\u8be6\u60c5: {str(ex)}")
                            time.sleep(2)

                    browser.close()
                    # repaired corrupted line
                    # repaired corrupted line
            except Exception as e:
                log_msg(f"\u6587\u4ef6\u8f6e\u8be2\u91c7\u96c6\u5f02\u5e38: {str(e)}")
                log_msg(f"\u8f6e\u8be2\u5f02\u5e38\u8be6\u60c5: {str(e)}")
                log_msg(traceback.format_exc())

        thread = threading.Thread(target=run_in_thread)
        thread.start()

        async def process_logs():
            try:
                while thread.is_alive() or not log_queue.empty():
                    while not log_queue.empty():
                        try:
                            msg = log_queue.get_nowait()
                            await _log_scraper(msg)
                            await broadcast_scraper_status()
                        except:
                            pass
                    if thread.is_alive():
                        await asyncio.sleep(0.1)
            except:
                pass

        asyncio.create_task(process_logs())

    except Exception as e:
        await _log_scraper(f"\u91c7\u96c6\u8bf7\u6c42\u6267\u884c\u5f02\u5e38: {str(e)}")
        await _log_scraper(f"\u91c7\u96c6\u5f02\u5e38\u8be6\u60c5: {str(e)}")
async def _log_scraper(message: str):
    scraper_status["logs"].append({
        "time": time.strftime("%H:%M:%S"),
        "message": message
    })
    await broadcast_scraper_status()

@app.websocket("/ws/scraper")
async def websocket_scraper(websocket: WebSocket):
    await websocket.accept()
    scraper_status["ws_clients"].append(websocket)
    try:
        await websocket.send_json({"running": scraper_status["running"], "current": scraper_status["current"], "total": scraper_status["total"], "logs": scraper_status["logs"][-20:], "file_offset": scraper_status.get("file_offset", 0), "mode": scraper_status.get("mode", "links"), "current_file": scraper_status.get("current_file", "")})

        while True:
            data = await websocket.receive()
            if "text" in data and data["text"] == "ping":
                await websocket.send_text("pong")
    except:
        pass
    finally:
        if websocket in scraper_status["ws_clients"]:
            scraper_status["ws_clients"].remove(websocket)

@app.get("/api/scrape/status")
async def get_scraper_status():
    return {
        "running": scraper_status["running"],
        "current": scraper_status["current"],
        "total": scraper_status["total"],
        "logs": scraper_status["logs"][-20:],
        "file_offset": scraper_status.get("file_offset", 0),
        "mode": scraper_status.get("mode", "links"),
        "current_file": scraper_status.get("current_file", "")
    }

@app.post("/api/scrape/stop")
async def stop_scraper():
    print("=" * 50)
    print("STOP REQUEST RECEIVED!")
    print("=" * 50)
    
    global scraper_stop_event
    
    scraper_status["running"] = False
    
    if scraper_stop_event:
        scraper_stop_event.set()
        print("stop_event set")
    
    print("Returning success")
    return {"success": True}

@app.post("/api/scrape/reset")
async def reset_scraper():
    global scraper_stop_event
    scraper_status["running"] = False
    scraper_status["current"] = 0
    scraper_status["total"] = 0
    scraper_status["logs"] = []
    scraper_status["file_offset"] = 0
    scraper_status["current_file"] = ""
    scraper_stop_event = None
    return {"success": True}

@app.get("/api/scrape/file-state")
async def get_file_state():
    from scraper_17zwd import load_scraper_config
    config = load_scraper_config()
    return {"file_state": config.get("file_state", {}), "last_input_file": config.get("last_input_file", ""), "last_offset": config.get("last_offset", 0)}

@app.get("/api/scrape/config")
async def get_scraper_config():
    from scraper_17zwd import load_scraper_config
    config = load_scraper_config()
    output_folder = config.get("output_folder", "17zwd_output")
    
    default_output = str(BASE_DIR.parent / "17zwd_output")
    if not output_folder or not os.path.exists(output_folder) or not os.access(output_folder, os.W_OK):
        output_folder = default_output
    
    return {
        "cookie": config.get("cookie", ""),
        "output_folder": output_folder,
        "headless": config.get("headless", True)
    }

@app.post("/api/scrape/config")
async def save_scraper_config(cookie: str = None, output_folder: str = None, headless: bool = None):
    from scraper_17zwd import load_scraper_config, save_scraper_config as save_config
    config = load_scraper_config()
    if cookie is not None:
        config["cookie"] = cookie
    if output_folder is not None:
        config["output_folder"] = output_folder
    if headless is not None:
        config["headless"] = headless
    save_config(config)
    return {"success": True}

@app.post("/api/scrape/update-config")
async def update_scraper_config(cookie: str = None, output_folder: str = None, input_file: str = None, headless: bool = None):
    from scraper_17zwd import load_scraper_config, save_scraper_config as save_config
    config = load_scraper_config()
    if cookie is not None:
        config["cookie"] = cookie
    if output_folder is not None:
        output_folder = os.path.normpath(output_folder)
        config["output_folder"] = output_folder
    if input_file is not None:
        config["last_input_file"] = input_file
    if headless is not None:
        config["headless"] = headless
    save_config(config)
    return {"success": True, "output_folder": config.get("output_folder")}

@app.post("/api/scrape/file-state/reset")
async def reset_file_offset(file_path: str):
    from scraper_17zwd import load_scraper_config, save_scraper_config as save_config
    config = load_scraper_config()
    file_state = config.get("file_state", {})
    if file_path in file_state:
        del file_state[file_path]
        config["file_state"] = file_state
        save_config(config)
    return {"success": True, "file_path": file_path}

import tkinter as tk
from tkinter import filedialog

def select_folder_gui():
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    folder = filedialog.askdirectory()
    root.destroy()
    return folder

def select_folders_gui():
    """Get current file polling state."""
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    folder = filedialog.askdirectory(title="\u9009\u62e9\u8981\u626b\u63cf\u7684\u5546\u54c1\u76ee\u5f55")
    root.destroy()
    return folder

def select_file_gui():
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    file_path = filedialog.askopenfilename(filetypes=[("Text files", "*.txt"), ("JSONL files", "*.jsonl"), ("All files", "*.*")])
    root.destroy()
    return file_path

@app.get("/api/scrape/select-folder")
async def select_folder():
    import threading
    result = {}
    def run():
        result['folder'] = select_folder_gui()
    t = threading.Thread(target=run)
    t.start()
    t.join()
    return {"folder": result.get('folder', '')}

@app.get("/api/scrape/select-folders-batch")
async def select_folders_batch():
    """Stop current upload task."""
    import threading
    result = {}
    def run():
        result['parent_folder'] = select_folders_gui()
    t = threading.Thread(target=run)
    t.start()
    t.join()
    
    parent_folder = result.get('parent_folder', '')
    if not parent_folder:
        return {"folders": []}
    
# helper
    folders = []
    try:
        for item in os.listdir(parent_folder):
            item_path = os.path.join(parent_folder, item)
            if os.path.isdir(item_path):
                # helper
                info_json_path = os.path.join(item_path, "info.json")
                if os.path.exists(info_json_path):
                    folders.append(item_path)
    except Exception as e:
        print(f"\u5546\u54c1\u6570\u636e\u5165\u5e93\u5931\u8d25: {e}")
        print(f"\u5165\u5e93\u5f02\u5e38\u8be6\u60c5: {e}")
    return {"folders": folders, "parent_folder": parent_folder}

@app.get("/api/scrape/select-file")
async def select_file():
    import threading
    result = {}
    def run():
        result['file_path'] = select_file_gui()
    t = threading.Thread(target=run)
    t.start()
    t.join()
    return {"file_path": result.get('file_path', '')}

task_queue_instance = None
upload_worker_thread = None
upload_worker_stop_event = None

def get_task_queue():
    global task_queue_instance
    if task_queue_instance is None:
        from task_queue import task_queue_manager
        task_queue_instance = task_queue_manager
    return task_queue_instance

@app.get("/api/task-queue/status")
async def get_task_queue_status():
    manager = get_task_queue()
    status = manager.get_queue_status()
    tasks = manager.get_all_tasks()
    return {
        "status": status,
        "tasks": tasks[:20]
    }

@app.post("/api/task-queue/auto-upload")
async def set_auto_upload(enabled: bool = False):
    if isinstance(enabled, str):
        enabled = enabled.lower() == 'true'
    manager = get_task_queue()
    manager.set_auto_upload(enabled)
    return {"success": True, "enabled": enabled}

@app.post("/api/task-queue/clear")
async def clear_task_queue():
    manager = get_task_queue()
    manager.clear_queue()
    return {"success": True}

@app.post("/api/task-queue/reset-processed")
async def reset_processed_record(folder_name: str = ""):
    folder_name = folder_name if folder_name else None
    manager = get_task_queue()
    manager.reset_processed_record(folder_name)
    return {"success": True, "folder_name": folder_name}

@app.get("/api/task-queue/processed-count")
async def get_processed_count():
    manager = get_task_queue()
    return {"count": manager.get_processed_count()}

@app.get("/api/task-queue/processed-tasks")
async def get_processed_tasks():
    """Get processed task count."""
    manager = get_task_queue()
    processed = manager.get_processed_tasks()
    return {"tasks": processed}

@app.post("/api/task-queue/remove-task")
async def remove_task(task_id: str):
    """Reset processed record by task_id."""
    manager = get_task_queue()
    success = manager.remove_task(task_id)
    return {"success": success, "task_id": task_id}

@app.post("/api/task-queue/reset-processed-by-id")
async def reset_processed_by_id(task_id: str):
    """Repair processed task ids."""
    manager = get_task_queue()
    manager.reset_processed_record(task_id)
    return {"success": True, "task_id": task_id}

@app.post("/api/task-queue/repair-processed-task-ids")
async def repair_processed_task_ids():
    """\u6839\u636e\u6587\u4ef6\u5939\u3001shop_name\u3001sku \u548c item_id \u751f\u6210 task_id"""
    manager = get_task_queue()
    result = manager.repair_processed_task_ids()
    return {"success": True, **result}
@app.post("/api/task-queue/add-to-queue")
async def add_to_queue(folder_path: str):
    """Manually add a product folder to the upload queue."""
    manager = get_task_queue()
    print(f"[API] add folder to upload queue: {folder_path}")
    task_id = manager.add_task(folder_path)
    print(f"[API] add result: task_id={task_id}, success={task_id is not None}")
    return {"success": task_id is not None, "task_id": task_id}
@app.get("/api/task-queue/failed-tasks")
async def get_failed_tasks():
    """Get failed tasks list."""
    manager = get_task_queue()
    failed_tasks = manager.get_failed_tasks()
    return {"success": True, "tasks": failed_tasks}

@app.post("/api/task-queue/retry-failed")
async def retry_failed_task(task_id: str):
    """Retry a failed task."""
    manager = get_task_queue()
    success = manager.retry_failed_task(task_id)
    return {"success": success, "task_id": task_id}

# ============================================================================
# helper
# ============================================================================

@app.get("/api/database/stats")
async def get_database_stats():
    """Remove task record by task_id."""
    from database import db, TaskDAO, ProcessedTaskDAO, ConfigDAO, UploadLogDAO, ScrapeLogDAO
    
    try:
        # helper
        tasks_count = db.fetchone("SELECT COUNT(*) as count FROM tasks")
        processed_count = db.fetchone("SELECT COUNT(*) as count FROM processed_tasks")
        config_count = db.fetchone("SELECT COUNT(*) as count FROM config")
        upload_logs_count = db.fetchone("SELECT COUNT(*) as count FROM upload_logs")
        scrape_logs_count = db.fetchone("SELECT COUNT(*) as count FROM scrape_logs")
        
        # helper
        status_dist = db.fetchall("SELECT status, COUNT(*) as count FROM tasks GROUP BY status")
        
        return {
            "success": True,
            "stats": {
                "tasks": tasks_count['count'] if tasks_count else 0,
                "processed": processed_count['count'] if processed_count else 0,
                "config": config_count['count'] if config_count else 0,
                "upload_logs": upload_logs_count['count'] if upload_logs_count else 0,
                "scrape_logs": scrape_logs_count['count'] if scrape_logs_count else 0,
                "status_distribution": {s['status']: s['count'] for s in status_dist}
            }
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

@app.get("/api/database/upload-logs")
async def get_upload_logs(limit: int = 100):
    """Get recent upload logs."""
    from database import UploadLogDAO
    logs = UploadLogDAO.get_recent(limit)
    return {"success": True, "logs": logs}

@app.get("/api/database/scrape-logs")
async def get_scrape_logs(limit: int = 100):
    """Get recent scrape logs."""
    from database import ScrapeLogDAO
    logs = ScrapeLogDAO.get_recent(limit)
    return {"success": True, "logs": logs}

@app.post("/api/database/export")
async def export_database():
    """Export database content."""
    from database import db, TaskDAO, ProcessedTaskDAO, ConfigDAO
    import json
    from datetime import datetime
    
    try:
        backup = {
            "export_time": datetime.now().isoformat(),
            "config": ConfigDAO.get_all(),
            "tasks": TaskDAO.get_all_tasks(),
            "processed_tasks": ProcessedTaskDAO.get_all()
        }
        
        backup_file = Path(__file__).parent / f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(backup_file, 'w', encoding='utf-8') as f:
            json.dump(backup, f, ensure_ascii=False, indent=2)
        
        return {
            "success": True,
            "backup_file": str(backup_file),
            "stats": {
                "tasks": len(backup["tasks"]),
                "processed": len(backup["processed_tasks"]),
                "config": len(backup["config"])
            }
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

def run_upload_worker():
    global upload_worker_stop_event
    try:
        from config_manager import config_manager
        from product_uploader import ProductUploader
        from browser_client import DouyinBrowser

        manager = get_task_queue()
        cookie_str = config_manager.get('cookies', '')
        headless = config_manager.get('upload.headless', config_manager.get('upload_headless', False))
        auto_publish = config_manager.get('upload.auto_publish', config_manager.get('auto_publish', False))
        
        # helper
        uploader = ProductUploader(debug_mode=('--debug' in sys.argv), auto_publish=auto_publish)
        
        # helper
        browser = None

        while upload_worker_stop_event is None or not upload_worker_stop_event.is_set():
            if not manager.is_auto_upload_enabled():
                time.sleep(1)
                continue

            task = manager.get_next_task()
            if task is None:
                time.sleep(2)
                continue

            folder_path = task['folder_path']
            task_id = task['task_id']

            print(f"[Upload Worker] \u5f00\u59cb\u4e0a\u4f20: {folder_path}")
            # duplicate legacy log removed
            try:
                async def do_upload():
                    nonlocal browser
                    
                    # health check
                    if browser is not None:
                        try:
                            # rebuild browser if health check fails
                            await browser.page.evaluate('1')
                        except Exception as health_err:
                            print(f"[Upload Worker] \u6d4f\u89c8\u5668\u5065\u5eb7\u68c0\u67e5\u5931\u8d25: {health_err}")
                            print(f"[Upload Worker] \u5065\u5eb7\u68c0\u67e5\u8be6\u60c5: {health_err}")
                            old_browser = browser
                            browser = None  # mark browser invalid
                            try:
                                # ignore close error and continue recovery
                                await asyncio.wait_for(old_browser.__aexit__(None, None, None), timeout=2.0)
                                print("log")
                            except Exception as close_err:
                                print(f"[Upload Worker] \u5173\u95ed\u5f02\u5e38\u6d4f\u89c8\u5668\u5931\u8d25: {close_err}")
                                print(f"[Upload Worker] \u5173\u95ed\u5f02\u5e38\u8be6\u60c5: {close_err}")
                    # recreate browser if previous page flow already closed it
                    if browser is None:
                        print("log")
                        browser = DouyinBrowser(headless=headless)
                        await browser.__aenter__()
                        
                        # create a new browser instance
                        print("[Upload Worker] \u6d4f\u89c8\u5668\u5df2\u91cd\u5efa")
                        await asyncio.sleep(3)
                        
                        # restore cookies
                        await browser.set_cookies(cookie_str)
                        
                        # wait for cookies to take effect
                        print("[Upload Worker] Cookie \u5df2\u6062\u590d")
                        await asyncio.sleep(2)
                        
                        # open upload page
                        print("[Upload Worker] \u6b63\u5728\u6253\u5f00\u4e0a\u4f20\u9875\u9762")
                        await browser.goto(uploader.upload_url)
                        await browser.wait_for_load_state()
                        
                        # wait for page to become stable
                        page_wait_ms = config_manager.get('upload.page_load_wait_ms', 5000)
                        print(f"[Upload Worker] \u7b49\u5f85\u9875\u9762\u7a33\u5b9a ({page_wait_ms}ms)...")
                        print(f"[Upload Worker] \u9875\u9762\u7b49\u5f85 {page_wait_ms}ms")
                    
                    json_path = os.path.join(folder_path, "info.json")
                    result = await uploader.upload_single_product(json_path, browser)
                    
                    # decide whether to keep browser after auto publish
                    if result.get('success') and auto_publish:
                        try:
                            post_publish_wait_ms = config_manager.get('upload.post_publish_wait_ms', 10000)
                            keep_browser = config_manager.get('upload.keep_browser_open_after_publish', False)
                            if keep_browser:
                                print(f"[Upload Worker] \u81ea\u52a8\u53d1\u5e03\u6210\u529f\uff0c\u6309\u914d\u7f6e\u4fdd\u7559\u6d4f\u89c8\u5668\u5e76\u7b49\u5f85 {post_publish_wait_ms}ms")
                                print(f"[Upload Worker] \u4fdd\u7559\u6d4f\u89c8\u5668\u7b49\u5f85: {post_publish_wait_ms}ms")
                            else:
                                print(f"[Upload Worker] \u81ea\u52a8\u53d1\u5e03\u6210\u529f\uff0c\u7b49\u5f85 {post_publish_wait_ms}ms \u540e\u5173\u95ed\u6d4f\u89c8\u5668")
                                print(f"[Upload Worker] \u53d1\u5e03\u540e\u7b49\u5f85: {post_publish_wait_ms}ms")
                                await browser.__aexit__(None, None, None)
                                print("[Upload Worker] \u6d4f\u89c8\u5668\u5df2\u5173\u95ed")
                                browser = None
                        except Exception as e:
                            print(f"[Upload Worker] \u53d1\u5e03\u540e\u7b49\u5f85\u5904\u7406\u5931\u8d25: {e}")
                            print(f"[Upload Worker] \u7b49\u5f85\u5904\u7406\u5f02\u5e38\u8be6\u60c5: {e}")
                    return result

                result = asyncio.run(do_upload())

                if result.get('success'):
                    manager.mark_completed(task_id)
                    print(f"[Upload Worker] \u4e0a\u4f20\u6210\u529f: {folder_path}")
                    print(f"[Upload Worker] \u5df2\u5b8c\u6210\u4efb\u52a1: {folder_path}")
                    error_msg = result.get('error', 'Unknown error')
                    if result.get('pending'):
                        manager.mark_completed(task_id)
                        print(f"[Upload Worker] \u5546\u54c1\u5904\u4e8e\u5f85\u624b\u52a8\u53d1\u5e03\u72b6\u6001: {folder_path}")
                        print(f"[Upload Worker] \u5df2\u6807\u8bb0\u5b8c\u6210: {folder_path}")
                        manager.mark_failed(task_id, error_msg)
                        print(f"[Upload Worker] \u6807\u8bb0\u5931\u8d25: {folder_path}, error: {error_msg}")
                        print(f"[Upload Worker] \u5931\u8d25\u8be6\u60c5: {folder_path}, error: {error_msg}")
                        if browser is not None:
                            try:
                                asyncio.run(browser.__aexit__(None, None, None))
                            except:
                                pass
                            browser = None

            except Exception as e:
                manager.mark_failed(task_id, str(e))
                print(f"[Upload Worker] \u4e0a\u4f20\u5931\u8d25: {folder_path}, error: {e}")
                print(f"[Upload Worker] \u5f02\u5e38\u8be6\u60c5: {folder_path}, error: {e}")
                if browser is not None:
                    try:
                        asyncio.run(browser.__aexit__(None, None, None))
                    except:
                        pass
                    browser = None

            time.sleep(2)
        
        # cleanup browser before worker exits
        if browser is not None:
            try:
                asyncio.run(browser.__aexit__(None, None, None))
            except:
                pass

    except Exception as e:
        print(f"[Upload Worker] Worker\u5f02\u5e38: {e}")
        print(f"[Upload Worker] \u5f02\u5e38\u8be6\u60c5: {e}")
@app.post("/api/task-queue/start-worker")
async def start_upload_worker():
    global upload_worker_thread, upload_worker_stop_event

    if upload_worker_thread is not None and upload_worker_thread.is_alive():
        return {"success": True, "message": "ok"}

    upload_worker_stop_event = threading.Event()
    upload_worker_thread = threading.Thread(target=run_upload_worker, daemon=True)
    upload_worker_thread.start()

    return {"success": True, "message": "ok"}

@app.post("/api/task-queue/stop-worker")
async def stop_upload_worker():
    global upload_worker_stop_event

    if upload_worker_stop_event:
        upload_worker_stop_event.set()

    return {"success": True, "message": "ok"}

if FRONTEND_DIR.exists():
    print(f"Serving frontend from: {FRONTEND_DIR}")
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:
    print(f"WARNING: Frontend directory not found at {FRONTEND_DIR}")

@app.get("/api/test")
async def test_endpoint():
    print(f"[DEBUG] /api/test called!")
    return {"message": "Server is alive", "time": time.strftime("%H:%M:%S")}

if __name__ == "__main__":
    import uvicorn
    import json
    from pathlib import Path
    
    # read server host and port from local config
    config_file = Path(__file__).parent / "config.json"
    server_host = "0.0.0.0"
    server_port = 8000
    
    try:
        if config_file.exists():
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                server_host = config.get('server', {}).get('host', '0.0.0.0')
                server_port = config.get('server', {}).get('port', 8000)
    except Exception as e:
        print("log")
    
    print("="*60)
    print(f"SERVER STARTING - {server_host}:{server_port}")
    print("="*60)
    uvicorn.run(app, host=server_host, port=server_port, access_log=False)

















