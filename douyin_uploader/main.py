import os
import sys
import json
import asyncio
import threading
import time
import logging
import traceback
from datetime import datetime, timezone, timedelta
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional, Dict, List, Any
from fastapi import FastAPI, File, HTTPException, Query, UploadFile, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

def get_shanghai_time():
    """Get current time in Shanghai timezone (UTC+8)"""
    return datetime.now(timezone(timedelta(hours=8)))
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
DAILY_LOG_DIR = BASE_DIR / "daily_logs"
DEFAULT_OUTPUT_DIR = (BASE_DIR.parent / "17zwd_output").resolve()

print(f"BASE_DIR: {BASE_DIR}")
print(f"FRONTEND_DIR: {FRONTEND_DIR}")
print(f"FRONTEND_DIR exists: {FRONTEND_DIR.exists()}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    global app_event_loop, upload_broadcast_lock
    app_event_loop = asyncio.get_running_loop()
    if upload_broadcast_lock is None:
        upload_broadcast_lock = asyncio.Lock()

    from database import ExcelProcessRecordDAO
    running_records = ExcelProcessRecordDAO.get_recent(100)
    for record in running_records:
        if record.get('status') == 'running':
            ExcelProcessRecordDAO.update_stopped(
                record['id'],
                record.get('output_path', ''),
                record.get('success_rows', 0),
                record.get('total_rows', 0) - record.get('success_rows', 0) - record.get('failed_rows', 0)
            )
            print(f"[Startup] Fixed stuck record {record['id']}")

    yield


app = FastAPI(title="森畔货盘中台", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from routes.shop_details import router as shop_details_router
from routes.knowledge import router as knowledge_router
from routes.product_supplement import router as product_supplement_router
from routes.wash_label import router as wash_label_router
from routes.business_opportunity import router as business_opportunity_router, websocket_business_opportunity
app.include_router(shop_details_router)
app.include_router(knowledge_router)
app.include_router(product_supplement_router)
app.include_router(wash_label_router)
app.include_router(business_opportunity_router)
app.add_api_websocket_route("/ws/business-opportunity", websocket_business_opportunity)

class PriceStrategy(BaseModel):
    percentage: float
    fixed: float
    min_profit: float


class PricingStrategyRequest(BaseModel):
    name: str
    percentage: float = 0
    fixed_fee: float = 0
    min_profit: float = 0
    enabled: bool = True

class UploadRequest(BaseModel):
    json_dir: str
    start_index: int = 0
    price_strategy_id: Optional[int] = None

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
    title_prompt: str = ""
    required_keywords: List[str] = []
    attributes: List[Dict[str, Any]] = []
    remove_attribute_keys: List[str] = []
    attribute_key_mappings: List[Dict[str, str]] = []
    title_source_configs: List[Dict[str, Any]] = []


class DoubanConfigRequest(BaseModel):
    api_key: str = ""
    model: str = ""
    prompt_template: str = ""
    provider: str = "douban"
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = ""
    use_wash_check: bool = False


class TitleSourceTestRequest(BaseModel):
    json_path: str
    title_source_configs: List[Dict[str, Any]] = []


class ExcelProcessRequest(BaseModel):
    file_path: str
    original_filename: str = ""
    header_row: int = 1
    title_column: str = ""
    data_columns: List[str] = []
    prompt: str = ""
    failed_indices: List[int] = []
    record_id: int = None
    test_mode: bool = False
    total_rows: int = 0
    max_title_length: int = 75
    max_length_action: str = "truncate"


class DailyLogSaveRequest(BaseModel):
    date: str
    content: str = ""


class WorkBoardConfigRequest(BaseModel):
    title: str = "森畔货盘中台"
    subtitle: str = ""
    todoItems: List[Dict[str, Any]] = []
    sections: List[Dict[str, Any]] = []


def _normalize_price_strategy_payload(strategy: Dict[str, Any]) -> Dict[str, Any]:
    fixed_fee = strategy.get("fixed_fee", strategy.get("fixed", 0))
    return {
        "id": strategy.get("id"),
        "name": str(strategy.get("name", "") or "").strip(),
        "percentage": float(strategy.get("percentage", 0) or 0),
        "fixed_fee": float(fixed_fee or 0),
        "min_profit": float(strategy.get("min_profit", 0) or 0),
        "enabled": bool(strategy.get("enabled", True)),
    }


def _resolve_strategy_binding(
    strategy_id: Optional[int],
    strategy_snapshot: Optional[str] = None,
    strategy_name: str = "",
) -> Dict[str, Any]:
    from database import PricingStrategyDAO, dump_price_strategy_snapshot, load_price_strategy_snapshot

    if strategy_snapshot:
        normalized = load_price_strategy_snapshot(strategy_snapshot)
        return {
            "price_strategy_id": strategy_id if strategy_id is not None else normalized.get("id"),
            "price_strategy_name": strategy_name or normalized.get("name", ""),
            "price_strategy_snapshot": dump_price_strategy_snapshot(normalized),
        }

    strategy = PricingStrategyDAO.get(strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="未找到定价策略")
    return {
        "price_strategy_id": strategy["id"],
        "price_strategy_name": strategy["name"],
        "price_strategy_snapshot": dump_price_strategy_snapshot(strategy),
    }


def _get_default_pricing_strategy() -> Dict[str, Any]:
    from database import PricingStrategyDAO
    from config_manager import config_manager

    enabled_items = PricingStrategyDAO.list_all(enabled_only=True)
    if enabled_items:
        return config_manager.normalize_price_strategy(enabled_items[0])
    return config_manager.normalize_price_strategy(config_manager.get_price_strategy())


def _parse_price_value(raw_value: Any) -> Optional[float]:
    if raw_value in (None, ""):
        return None
    if isinstance(raw_value, (int, float)):
        return float(raw_value)
    text = str(raw_value).strip()
    if not text:
        return None
    text = text.replace("¥", "").replace(",", "").strip()
    try:
        return float(text)
    except Exception:
        return None


def _is_path_within(base_dir: Path, target: Path) -> bool:
    try:
        target.relative_to(base_dir)
        return True
    except ValueError:
        return False


def _resolve_safe_path(raw_path: str, *, should_exist: bool = True, enforce_allowed_dirs: bool = True) -> Path:
    if not raw_path:
        raise HTTPException(status_code=400, detail="path required")
    target = Path(raw_path).expanduser()
    try:
        target = target.resolve(strict=False if not should_exist else True)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="path not found") from exc
    if should_exist and not target.exists():
        raise HTTPException(status_code=404, detail="path not found")

    if enforce_allowed_dirs:
        # Allow only project workspace and default output directory.
        if not (
            _is_path_within(BASE_DIR.parent.resolve(), target)
            or _is_path_within(DEFAULT_OUTPUT_DIR, target)
        ):
            raise HTTPException(status_code=400, detail="path not allowed")
    return target


upload_status = {
    "running": False,
    "current": 0,
    "total": 0,
    "results": [],
    "logs": [],
    "ws_clients": [],
    "paused": False
}

app_event_loop = None
upload_broadcast_pending = False
upload_broadcast_guard = threading.Lock()
upload_broadcast_lock = None

SCRAPER_IDLE_TIMEOUT_SECONDS = 30 * 60
AUTO_UPLOAD_IDLE_TIMEOUT_SECONDS = 30 * 60
DEFAULT_DOUBAN_PROMPT_TEMPLATE = """你是一个电商标题优化专家。请根据以下商品信息，为商品生成一个30字以内的吸引人的抖音商品标题。

要求：
1. 标题不超过30个字
2. 必须包含商品类型（如：{product_types}等）
3. 包含商品核心卖点（面料、款式、功能等）
4. 语言简洁有力，适合抖音风格
5. 不要出现品牌名、旗舰店等违规词
6. 直接输出标题，不要有任何解释

商品信息来源：
{source_text}

商品价格：{price}
可选尺码：{sizes}
商家补充要求：{shop_prompt}"""


async def handle_browser_after_upload_result(browser, result, *, auto_publish, headless, cookie_str, log_prefix, recreate_after_close):
    if browser is None or not auto_publish or not isinstance(result, dict):
        return browser

    from browser_client import DouyinBrowser
    from config_manager import config_manager

    close_delay_ms = int(config_manager.get('upload.close_browser_delay_ms', config_manager.get('upload.post_publish_wait_ms', 10000)) or 0)
    keep_browser_on_failure = bool(config_manager.get('upload.keep_browser_open_on_failure', True))
    keep_browser_on_success = bool(config_manager.get('upload.keep_browser_open_after_publish', False))

    if result.get('success'):
        should_keep = keep_browser_on_success
        should_close = not keep_browser_on_success
    else:
        should_keep = keep_browser_on_failure
        should_close = not keep_browser_on_failure

    if should_keep:
        state_text = '成功' if result.get('success') else '失败'
        print(f"{log_prefix}上传{state_text}，按配置保留浏览器")
        return browser

    if should_close:
        state_text = '成功' if result.get('success') else '失败'
        effective_close_delay_ms = close_delay_ms if recreate_after_close else 0
        if effective_close_delay_ms > 0:
            print(f"{log_prefix}上传{state_text}，将于 {effective_close_delay_ms}ms 后关闭浏览器")
            await asyncio.sleep(effective_close_delay_ms / 1000)
        else:
            print(f"{log_prefix}上传{state_text}，立即关闭浏览器")

        try:
            await asyncio.wait_for(browser.__aexit__(None, None, None), timeout=5.0)
        except asyncio.TimeoutError:
            print(f"{log_prefix}关闭浏览器超时，继续后续任务")
        if not recreate_after_close:
            return None

        new_browser = DouyinBrowser(headless=headless)
        await new_browser.__aenter__()
        await new_browser.set_cookies(cookie_str)
        print(f"{log_prefix}浏览器已重新创建")
        return new_browser

    return browser

scraper_status = {
    "running": False,
    "current": 0,
    "total": 0,
    "logs": [],
    "warnings": [],
    "warning_event": None,
    "ws_clients": [],
    "file_offset": 0,
    "mode": "links",
    "current_file": "",
    "idle_timed_out": False,
    "idle_message": ""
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

excel_processor_status = {
    "running": False,
    "current": 0,
    "total": 0,
    "current_title": "",
    "errors": [],
    "completed_indices": [],
    "failed_indices": [],
    "ws_clients": [],
    "output_path": "",
    "file_path": "",
    "headers": [],
    "preview_data": [],
    "total_rows": 0,
    "header_row": 1,
    "title_column": "",
    "data_columns": [],
    "prompt": "",
    "logs": [],
}

excel_processor_stop_event = None

@app.get("/")
async def root():
    if FRONTEND_DIR.exists():
        return FileResponse(str(FRONTEND_DIR / "index.html"))
    return {"message": "抖音商品上传与采集服务", "version": "1.0.0"}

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
            upload["pants_type_fallback"] = {"默认": "休闲裤"}
        if "default_pants_type_fallback" not in upload:
            upload["default_pants_type_fallback"] = "休闲裤"
            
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


@app.get("/api/work-board")
async def get_work_board():
    from database import ConfigDAO

    default_value = {
        "title": "森畔货盘中台",
        "subtitle": "聚合采集、配置、看板、商品与任务的日常运营中心。",
        "todoItems": [
            {"id": "todo-1", "text": "选品上货", "done": False},
            {"id": "todo-2", "text": "跟进待处理任务", "done": False},
            {"id": "todo-3", "text": "复盘当天异常与修复项", "done": False},
        ],
        "sections": [
            {"id": "section-1", "title": "今日重点", "items": ["核对采集与上传状态", "检查商品与商家配置"]},
            {"id": "section-2", "title": "待办提醒", "items": ["处理失败任务与告警", "补充缺失的商品信息"]},
            {"id": "section-3", "title": "复盘记录", "items": ["整理日志与问题清单"]},
        ],
    }
    return {"success": True, "data": ConfigDAO.get("work_board_config", default_value)}


@app.post("/api/work-board")
async def save_work_board(request: WorkBoardConfigRequest):
    from database import ConfigDAO

    payload = request.model_dump()
    ConfigDAO.set("work_board_config", payload)
    return {"success": True, "data": payload}

@app.get("/api/shops")
async def get_shops():
    from shop_manager import shop_manager
    return {"success": True, "shops": shop_manager.get_profiles()}

@app.post("/api/shops")
async def upsert_shop(profile: ShopProfileRequest):
    from shop_manager import shop_manager
    data = {
        "extra_prompt": profile.extra_prompt or "",
        "title_prompt": profile.title_prompt or profile.extra_prompt or "",
        "required_keywords": profile.required_keywords or [],
        "attributes": profile.attributes or [],
        "remove_attribute_keys": profile.remove_attribute_keys or [],
        "attribute_key_mappings": profile.attribute_key_mappings or [],
        "title_source_configs": profile.title_source_configs or []
    }
    shops = shop_manager.upsert_profile(profile.shop_name, data, profile.shop_id)
    return {"success": True, "shops": shops}

@app.delete("/api/shops")
async def delete_shop(shop_id: str):
    from shop_manager import shop_manager
    shops = shop_manager.delete_profile(shop_id)
    return {"success": True, "shops": shops}


class BatchTitleSourceUpdateRequest(BaseModel):
    title_source_configs: List[Dict[str, Any]] = []


@app.post("/api/shops/batch-title-source")
async def batch_update_title_source(request: BatchTitleSourceUpdateRequest):
    from shop_manager import shop_manager
    profiles = shop_manager.get_profiles()
    for shop_id, profile in profiles.items():
        data = dict(profile)
        data["title_source_configs"] = request.title_source_configs or []
        shop_manager.upsert_profile(profile.get("shop_name", ""), data, shop_id)
    return {"success": True, "message": f"已更新 {len(profiles)} 个商家的标题来源配置"}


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

@app.get("/api/pricing-strategies")
async def list_pricing_strategies(enabled_only: bool = False):
    from database import PricingStrategyDAO
    return {"success": True, "items": PricingStrategyDAO.list_all(enabled_only=enabled_only)}


@app.post("/api/pricing-strategies")
async def create_pricing_strategy(request: PricingStrategyRequest):
    from database import PricingStrategyDAO
    item = PricingStrategyDAO.create(request.model_dump())
    return {"success": True, "item": item}


@app.put("/api/pricing-strategies/{strategy_id}")
async def update_pricing_strategy(strategy_id: int, request: PricingStrategyRequest):
    from database import PricingStrategyDAO
    item = PricingStrategyDAO.update(strategy_id, request.model_dump())
    if not item:
        raise HTTPException(status_code=404, detail="strategy not found")
    return {"success": True, "item": item}


@app.delete("/api/pricing-strategies/{strategy_id}")
async def delete_pricing_strategy(strategy_id: int):
    from database import PricingStrategyDAO
    PricingStrategyDAO.delete(strategy_id)
    return {"success": True}

@app.get("/api/config/douban")
async def get_douban_config():
    from config_manager import config_manager
    if config_manager.get('douban.prompt_template') is None:
        config_manager.set('douban.prompt_template', DEFAULT_DOUBAN_PROMPT_TEMPLATE)
    stored_api_key = config_manager.get('douban.api_key', '') or ''
    stored_openai_key = config_manager.get('douban.openai_api_key', '') or ''
    provider = config_manager.get('douban.provider', 'douban') or 'douban'
    douban_model = config_manager.get('douban.model', '') or ''
    openai_model = config_manager.get('douban.openai_model', '') or ''

    if provider == 'douban':
        has_key = bool(stored_api_key and douban_model)
    else:
        has_key = bool(stored_openai_key and openai_model)

    return {
        "api_key": stored_api_key,
        "model": douban_model if provider == 'douban' else openai_model,
        "douban_model": douban_model,
        "openai_model": openai_model,
        "prompt_template": config_manager.get('douban.prompt_template', DEFAULT_DOUBAN_PROMPT_TEMPLATE),
        "provider": provider,
        "openai_api_key": stored_openai_key,
        "openai_base_url": config_manager.get('douban.openai_base_url', 'https://api.deepseek.com') or '',
        "has_key": has_key,
        "use_wash_check": config_manager.get('douban.use_wash_check', False)
    }

@app.post("/api/config/douban")
async def update_douban_config(request: DoubanConfigRequest):
    from config_manager import config_manager
    existing_api_key = config_manager.get('douban.api_key', '') or ''
    incoming_api_key = (request.api_key or '').strip()
    if not incoming_api_key or incoming_api_key == '*****':
        incoming_api_key = existing_api_key
    existing_openai_key = config_manager.get('douban.openai_api_key', '') or ''
    incoming_openai_key = (request.openai_api_key or '').strip()
    if not incoming_openai_key or incoming_openai_key == '*****':
        incoming_openai_key = existing_openai_key

    config_manager.set('douban.api_key', incoming_api_key)
    config_manager.set('douban.prompt_template', request.prompt_template or DEFAULT_DOUBAN_PROMPT_TEMPLATE)
    config_manager.set('douban.provider', request.provider or 'douban')
    config_manager.set('douban.openai_api_key', incoming_openai_key)
    config_manager.set('douban.openai_base_url', request.openai_base_url or 'https://api.deepseek.com')

    if request.provider == 'douban':
        config_manager.set('douban.model', request.model or '')
    else:
        config_manager.set('douban.openai_model', request.openai_model or '')

    config_manager.set('douban.use_wash_check', request.use_wash_check)

    masked_key = ""
    if incoming_api_key:
        masked_key = incoming_api_key if len(incoming_api_key) <= 8 else f"{incoming_api_key[:6]}...{incoming_api_key[-4:]}"
    masked_openai_key = ""
    if incoming_openai_key:
        masked_openai_key = incoming_openai_key if len(incoming_openai_key) <= 8 else f"{incoming_openai_key[:6]}...{incoming_openai_key[-4:]}"
    print(f"[Douban Config] updated provider={request.provider}, douban_model={request.model or ''}, openai_model={request.openai_model or ''}, api_key={masked_key}, openai_key={masked_openai_key}")
    return {
        "success": True,
        "current_config": {
            "provider": request.provider or 'douban',
            "model": request.model or '' if request.provider == 'douban' else request.openai_model or '',
            "douban_model": request.model or '',
            "openai_model": request.openai_model or '',
            "api_key": masked_key,
            "openai_api_key": masked_openai_key,
            "openai_base_url": request.openai_base_url or 'https://api.deepseek.com',
            "has_key": bool((incoming_api_key and request.model) if request.provider == 'douban' else (incoming_openai_key and request.openai_model)),
            "use_wash_check": request.use_wash_check
        }
    }


@app.post("/api/config/douban/test")
async def test_douban_config():
    from title_generator import DoubanTitleGenerator
    from config_manager import config_manager
    try:
        current_provider = config_manager.get('douban.provider', 'douban')
        current_model = config_manager.get('douban.model', '') if current_provider == 'douban' else config_manager.get('douban.openai_model', '')
        current_key = config_manager.get('douban.api_key', '') if current_provider == 'douban' else config_manager.get('douban.openai_api_key', '')
        print(f"[Test] provider={current_provider}, model={current_model}, api_key={'有' if current_key else '无'}")

        generator = DoubanTitleGenerator()
        summary = generator.get_runtime_config_summary()
        print(f"[Test] generator state: provider={generator.provider}, model={generator.model}, openai_model={generator.openai_model}")
        provider = generator.provider
        if provider == "douban":
            if not summary.get("api_key"):
                return {"success": False, "message": "请先配置豆包 API Key"}
        else:
            if not summary.get("api_key"):
                return {"success": False, "message": "请先配置 OpenAI 兼容 API Key"}
        if not summary.get("model"):
            return {"success": False, "message": "请先配置模型 ID"}

        test_text = "测试商品信息"
        result = generator.generate_title_simple(
            source_text=test_text,
            price="99",
            sizes=["S", "M", "L"],
            user_prompt="这是一条测试数据"
        )
        return {
            "success": True,
            "message": f"连接成功 (Provider: {provider})",
            "model": summary.get("model", ""),
            "provider": provider,
            "test_result": result
        }
    except Exception as e:
        return {"success": False, "message": f"测试失败: {str(e)}"}


@app.post("/api/excel/upload")
async def upload_excel(file: UploadFile = File(...), header_row: int = 1):
    from excel_processor import excel_processor
    if not file:
        raise HTTPException(status_code=400, detail="No file provided")
    content = await file.read()
    original_filename = file.filename
    file_path = excel_processor.save_upload(content, file.filename)
    headers, data = excel_processor.read_excel(file_path, header_row=header_row)
    return {
        "success": True,
        "file_path": file_path,
        "original_filename": original_filename,
        "headers": headers,
        "preview": data[:10],
        "total_rows": len(data),
    }


@app.get("/api/excel/preview")
async def get_excel_preview(file_path: str, header_row: int = 1):
    from excel_processor import excel_processor
    try:
        headers, data = excel_processor.read_excel(file_path, header_row=header_row)
        return {
            "success": True,
            "headers": headers,
            "preview": data[:10],
            "total_rows": len(data),
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/excel/process")
async def process_excel(request: ExcelProcessRequest):
    global excel_processor_stop_event
    import threading
    import logging
    logger = logging.getLogger(__name__)

    from database import ExcelProcessRecordDAO

    logger.info(f"[Excel] process_excel called: file={request.file_path}, title_col={request.title_column}, data_cols={request.data_columns}")

    if excel_processor_status["running"]:
        logger.warning("[Excel] Task already running, rejecting")
        return {"success": False, "message": "已有任务正在运行，请等待完成或先停止"}

    record_id = ExcelProcessRecordDAO.create(
        file_path=request.file_path,
        original_filename=request.original_filename,
        header_row=request.header_row,
        title_column=request.title_column,
        data_columns=request.data_columns,
        prompt=request.prompt,
        total_rows=request.total_rows or 0
    )

    excel_processor_stop_event = threading.Event()

    excel_processor_status["running"] = True
    excel_processor_status["current"] = 0
    excel_processor_status["total"] = 0
    excel_processor_status["logs"] = []
    excel_processor_status["errors"] = []
    excel_processor_status["completed_indices"] = []
    excel_processor_status["failed_indices"] = []
    excel_processor_status["record_id"] = record_id
    await broadcast_excel_processor_status()

    task = asyncio.create_task(run_excel_processor_task(
        file_path=request.file_path,
        original_filename=request.original_filename,
        header_row=request.header_row,
        title_column=request.title_column,
        data_columns=request.data_columns,
        prompt=request.prompt,
        continue_from_record_id=record_id,
        test_mode=request.test_mode,
        max_title_length=request.max_title_length,
        max_length_action=request.max_length_action,
    ))
    task.add_done_callback(lambda t: logger.info(f"[Excel] Task completed with result: {t.result() if not t.exception() else t.exception()}"))

    logger.info("[Excel] Task created and scheduled")
    return {
        "success": True,
        "record_id": record_id,
        "message": "任务已启动，请通过状态接口查看进度"
    }


@app.post("/api/excel/retry-failed")
async def retry_failed_excel(request: ExcelProcessRequest):
    global excel_processor_stop_event
    import threading

    if excel_processor_status["running"]:
        return {"success": False, "message": "已有任务正在运行"}

    failed_indices = request.failed_indices
    if not failed_indices:
        return {"success": False, "message": "没有失败行需要重试"}

    excel_processor_stop_event = threading.Event()

    excel_processor_status["running"] = True
    excel_processor_status["current"] = 0
    excel_processor_status["total"] = 0
    excel_processor_status["logs"] = []
    excel_processor_status["errors"] = []
    excel_processor_status["completed_indices"] = []
    excel_processor_status["failed_indices"] = []
    excel_processor_status["record_id"] = request.record_id
    await broadcast_excel_processor_status()

    asyncio.create_task(run_excel_processor_task(
        file_path=request.file_path,
        original_filename=request.original_filename or "",
        header_row=request.header_row,
        title_column=request.title_column,
        data_columns=request.data_columns,
        prompt=request.prompt,
        continue_from_record_id=request.record_id,
        retry_failed_indices=failed_indices,
    ))

    return {"success": True, "record_id": request.record_id, "message": "重试任务已启动"}


@app.get("/api/excel/download")
async def download_excel(file_path: str):
    from fastapi.responses import FileResponse
    from pathlib import Path
    path = Path(file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path,
        filename=path.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


@app.post("/api/login")
async def login(request: LoginRequest):
    from douyin_login import DouyinLogin
    login_handler = DouyinLogin()

    if request.interactive:
        result = await login_handler.login_interactive()
    else:
        result = await login_handler.login_with_cookie(request.cookie)

    return {"success": result}

@app.post("/api/login/check")
async def check_login():
    from douyin_login import DouyinLogin
    login_handler = DouyinLogin()
    result = await login_handler.check_login_status()
    return {"success": result, "message": "登录有效" if result else "登录已失效"}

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

    from database import PricingStrategyDAO, dump_price_strategy_snapshot

    strategy = PricingStrategyDAO.get(request.price_strategy_id)
    if not strategy:
        return {"success": False, "message": "未找到定价策略"}

    json_dir = request.json_dir
    if not json_dir:
        json_dir = str(BASE_DIR.parent / "17zwd_output")

    json_files = list(Path(json_dir).glob('*/info.json'))
    upload_status["running"] = True
    upload_status["paused"] = False
    upload_status["current"] = request.start_index
    upload_status["total"] = len(json_files)
    upload_status["results"] = []
    upload_status["logs"] = []

    asyncio.create_task(
        run_upload_task(
            json_dir,
            request.start_index,
            {
                "price_strategy_id": strategy["id"],
                "price_strategy_name": strategy["name"],
                "price_strategy_snapshot": dump_price_strategy_snapshot(strategy),
            },
        )
    )

    return {"success": True, "total": len(json_files), "start_index": request.start_index}


async def run_upload_task(json_dir: str, start_index: int, strategy_binding: Dict[str, Any]):
    try:
        from config_manager import config_manager
        from product_uploader import ProductUploader
        from browser_client import DouyinBrowser
        from database import load_price_strategy_snapshot

        cookie_str = config_manager.get('cookies', '')
        headless = config_manager.get('upload.headless', config_manager.get('upload_headless', False))
        strategy_snapshot = load_price_strategy_snapshot(strategy_binding.get("price_strategy_snapshot"))

        def append_upload_log(message: str):
            message = str(message).rstrip()
            if not message:
                return
            upload_status["logs"].append({
                "time": time.strftime("%H:%M:%S"),
                "message": message
            })
            upload_status["logs"] = upload_status["logs"][-200:]
            try:
                asyncio.get_running_loop().create_task(broadcast_status())
            except Exception:
                pass

        append_upload_log("开始执行上传任务")
        append_upload_log(f"上传目录: {json_dir}")
        append_upload_log(f"无头模式: {headless}")
        append_upload_log(f"定价策略: {strategy_snapshot.get('name') or '未命名策略'}")
        append_upload_log(f"Cookie 长度: {len(cookie_str) if cookie_str else 0}")

        browser = None

        async def ensure_upload_browser():
            nonlocal browser
            if browser is not None:
                browser.logger = append_upload_log
                return browser
            browser = DouyinBrowser(headless=headless, logger=append_upload_log)
            await browser.__aenter__()
            append_upload_log("浏览器已启动")
            await browser.set_cookies(cookie_str)
            return browser

        auto_publish = config_manager.get('upload.auto_publish', config_manager.get('auto_publish', False))
        uploader = ProductUploader(
            debug_mode=('--debug' in sys.argv),
            auto_publish=auto_publish,
            price_strategy=strategy_snapshot,
            price_strategy_id=strategy_binding.get("price_strategy_id"),
            price_strategy_name=strategy_binding.get("price_strategy_name", ""),
        )
        uploader.runtime_logger = append_upload_log
        json_files = sorted(Path(json_dir).glob('*/info.json'))

        append_upload_log("开始遍历商品文件")

        from concurrent_uploader import ConcurrentUploaderManager

        uploader_manager = ConcurrentUploaderManager(
            max_workers=2,
            delay_between_tasks=uploader.delay_between / 1000,
            headless=headless,
            cookie=cookie_str,
            auto_publish=auto_publish,
            price_strategy=strategy_snapshot,
            price_strategy_id=strategy_binding.get("price_strategy_id"),
            price_strategy_name=strategy_binding.get("price_strategy_name", ""),
            logger=append_upload_log,
            runtime_logger=append_upload_log,
        )

        json_files_to_process = [json_file for i, json_file in enumerate(json_files) if i >= start_index]

        if start_index > 0:
            append_upload_log(f"从第 {start_index + 1} 个商品开始上传")

        all_results = []
        pause_requested = False

        for batch_start in range(0, len(json_files_to_process), 2):
            if upload_status.get("paused") or pause_requested:
                break

            batch = json_files_to_process[batch_start:batch_start + 2]
            batch_results = uploader_manager.upload_batch(batch)

            for result in batch_results:
                file_index = start_index + batch_start + result.get("index", 0)
                upload_status["current"] = file_index + 1
                upload_status["results"].append({
                    "file": result.get("file", ""),
                    "result": result.get("result")
                })

                if result.get("pending"):
                    upload_status["paused"] = True
                    upload_status["running"] = False
                    pause_requested = True
                    append_upload_log(f"上传需要暂停: {result.get('file')}")
                    break
                elif not result.get("success"):
                    append_upload_log(f"上传失败: {result.get('file')}, error: {result.get('error')}")
                else:
                    append_upload_log(f"已处理商品: {result.get('file')}")

            all_results.extend(batch_results)

            if batch_start + 2 < len(json_files_to_process):
                await broadcast_status()

        if not pause_requested:
            append_upload_log(f"所有 {len(json_files_to_process)} 个商品上传完成")
    except Exception as e:
        upload_status["logs"].append({
            "time": time.strftime("%H:%M:%S"),
            "message": f"上传任务执行失败: {e}"
        })
        upload_status["logs"].append({
            "time": time.strftime("%H:%M:%S"),
            "message": f"失败目录: {json_dir}"
        })
        traceback.print_exc()
        upload_status["error"] = str(e)
    finally:
        try:
            if 'browser' in locals() and browser is not None:
                await browser.__aexit__(None, None, None)
        except Exception:
            pass
        upload_status["running"] = False
        await broadcast_status()

async def broadcast_status():
    global upload_broadcast_lock
    if upload_broadcast_lock is None:
        upload_broadcast_lock = asyncio.Lock()

    async with upload_broadcast_lock:
        status = {
            "running": upload_status["running"],
            "paused": upload_status["paused"],
            "current": upload_status["current"],
            "total": upload_status["total"],
            "logs": upload_status["logs"][-50:],
            "results": upload_status["results"][-10:]
        }
        stale_clients = []
        for client in upload_status["ws_clients"]:
            try:
                await client.send_json(status)
            except Exception:
                stale_clients.append(client)
        for client in stale_clients:
            if client in upload_status["ws_clients"]:
                upload_status["ws_clients"].remove(client)


async def _broadcast_status_safe():
    global upload_broadcast_pending
    try:
        await broadcast_status()
    finally:
        with upload_broadcast_guard:
            upload_broadcast_pending = False


def schedule_upload_status_broadcast():
    global upload_broadcast_pending
    if app_event_loop is None:
        return
    with upload_broadcast_guard:
        if upload_broadcast_pending:
            return
        upload_broadcast_pending = True
    try:
        asyncio.run_coroutine_threadsafe(_broadcast_status_safe(), app_event_loop)
    except Exception:
        with upload_broadcast_guard:
            upload_broadcast_pending = False

@app.websocket("/ws/status")
async def websocket_status(websocket: WebSocket):
    await websocket.accept()
    upload_status["ws_clients"].append(websocket)
    try:
        await websocket.send_json({
            "running": upload_status["running"],
            "current": upload_status["current"],
            "total": upload_status["total"],
            "logs": upload_status["logs"][-50:],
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
        "logs": upload_status["logs"][-50:],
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
                main_list = data.get("images", {}).get("main", [])
                preview_url = ""
                if main_list and isinstance(main_list[0], dict):
                    preview_url = f"/api/products/image-proxy?path={Path(main_list[0].get('path', '')).as_posix()}"
                products.append({
                    "name": json_file.parent.name,
                    "title": data.get('title', ''),
                    "price": data.get('price', ''),
                    "sizes": data.get('sizes', []),
                    "main_count": data.get('main_count', 0),
                    "detail_count": data.get('detail_count', 0),
                    "preview_url": preview_url,
                })
        except:
            pass
    
    return products

@app.get("/api/products/summary")
async def list_products_summary(
    page: int = 1,
    page_size: int = 20,
    shop_name: str = "",
    shop_profile_id: str = "",
    title_keyword: str = "",
    sku_keyword: str = "",
    douyin_item_id_keyword: str = "",
    status: str = "",
    source_price_min: str = "",
    source_price_max: str = "",
    merge_same_sku: bool = False,
):
    min_price = None
    max_price = None
    if source_price_min:
        try:
            min_price = float(source_price_min)
        except (ValueError, TypeError):
            pass
    if source_price_max:
        try:
            max_price = float(source_price_max)
        except (ValueError, TypeError):
            pass

    from database import ProductDAO
    return ProductDAO.list_page(
        page=page,
        page_size=page_size,
        shop_name=shop_name,
        shop_profile_id=shop_profile_id,
        title_keyword=title_keyword,
        sku_keyword=sku_keyword,
        douyin_item_id_keyword=douyin_item_id_keyword,
        status=status,
        source_price_min=min_price,
        source_price_max=max_price,
        merge_same_sku=merge_same_sku,
    )


@app.get("/api/products/export-excel")
async def export_products_excel(
    shop_name: str = "",
    shop_profile_id: str = "",
    title_keyword: str = "",
    sku_keyword: str = "",
    douyin_item_id_keyword: str = "",
    status: str = ""
):
    from database import ProductDAO
    from douyin_report_repair import _write_xlsx

    items = ProductDAO.list_for_export(
        shop_name=shop_name,
        shop_profile_id=shop_profile_id,
        title_keyword=title_keyword,
        sku_keyword=sku_keyword,
        douyin_item_id_keyword=douyin_item_id_keyword,
        status=status,
    )

    rows = [[
        "id",
        "抖音商品ID",
        "商家名称",
        "SKU",
        "供货价",
        "商品标题",
        "抖音价格",
    ]]
    for item in items:
        rows.append([
            str(item.get("id", "") or ""),
            str(item.get("douyin_item_id", "") or ""),
            str(item.get("shop_name", "") or ""),
            str(item.get("sku", "") or ""),
            "" if item.get("source_price") in (None, "") else str(item.get("source_price")),
            str(item.get("title", "") or ""),
            "" if item.get("douyin_price") in (None, "") else str(item.get("douyin_price")),
        ])

    export_dir = BASE_DIR / "logs" / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    file_path = export_dir / f"products_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
    _write_xlsx(file_path, [("商品列表", rows)])

    return FileResponse(
        str(file_path),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=file_path.name,
    )


@app.get("/api/products/export-douyin-ids")
async def export_products_douyin_ids(
    shop_name: str = "",
    shop_profile_id: str = "",
    title_keyword: str = "",
    sku_keyword: str = "",
    douyin_item_id_keyword: str = "",
    status: str = ""
):
    from database import ProductDAO

    items = ProductDAO.list_for_export(
        shop_name=shop_name,
        shop_profile_id=shop_profile_id,
        title_keyword=title_keyword,
        sku_keyword=sku_keyword,
        douyin_item_id_keyword=douyin_item_id_keyword,
        status=status,
    )

    ids = []
    seen = set()
    for item in items:
        current_id = str(item.get("douyin_item_id", "") or "").strip()
        if not current_id or current_id in seen:
            continue
        seen.add(current_id)
        ids.append(current_id)

    return {
        "success": True,
        "count": len(ids),
        "content": ",".join(ids),
    }

@app.get("/api/products/detail")
async def get_product_detail(json_path: str):
    if not json_path:
        return {"success": False, "message": "json_path required"}
    try:
        safe_json_path = _resolve_safe_path(json_path, should_exist=True, enforce_allowed_dirs=False)
        with open(safe_json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data["json_path"] = str(safe_json_path)
        return {"success": True, "data": data}
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.get("/api/products/images")
async def get_product_images(folder_path: str = ""):
    if not folder_path:
        return {"success": False, "message": "folder_path required"}
    try:
        from pathlib import Path
        target_path = _resolve_safe_path(folder_path, should_exist=True, enforce_allowed_dirs=False)
        if target_path.is_file():
            target_path = target_path.parent

        json_path = target_path / "info.json"
        if not json_path.exists():
            return {"success": False, "message": "未找到 info.json"}

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        images = []
        main_list = data.get("images", {}).get("main", [])
        for img in main_list:
            if isinstance(img, dict):
                path = img.get("path", "")
            else:
                path = str(img)
            if path:
                p = Path(path)
                images.append(f"/api/products/image-proxy?path={p.as_posix()}")

        if not images:
            return {"success": False, "message": "未找到主图"}

        return {"success": True, "images": images}
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.get("/api/products/image-proxy")
async def image_proxy(path: str = ""):
    if not path:
        return {"success": False, "message": "path required"}
    try:
        safe_path = _resolve_safe_path(path, should_exist=True, enforce_allowed_dirs=False)
        from pathlib import Path
        if safe_path.is_file():
            ext = safe_path.suffix.lower()
            content_type_map = {
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.png': 'image/png',
                '.gif': 'image/gif',
                '.webp': 'image/webp',
                '.bmp': 'image/bmp',
            }
            content_type = content_type_map.get(ext, 'application/octet-stream')
            with open(safe_path, 'rb') as f:
                image_data = f.read()
            from starlette.responses import Response
            return Response(content=image_data, media_type=content_type)
        return {"success": False, "message": "not a file"}
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.get("/api/products/detail-images")
async def get_detail_images(folder_path: str = ""):
    if not folder_path:
        return {"success": False, "message": "folder_path required"}
    try:
        from pathlib import Path
        target_path = _resolve_safe_path(folder_path, should_exist=True, enforce_allowed_dirs=False)
        if target_path.is_file():
            target_path = target_path.parent

        json_path = target_path / "info.json"
        if not json_path.exists():
            return {"success": False, "message": "未找到 info.json"}

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        from pathlib import Path
        images = []
        detail_list = data.get("images", {}).get("detail", [])
        for img in detail_list:
            if isinstance(img, dict):
                path = img.get("path", "")
            else:
                path = str(img)
            if path:
                p = Path(path)
                images.append(f"/api/products/image-proxy?path={p.as_posix()}")

        if not images:
            return {"success": False, "message": "未找到详情图"}

        return {"success": True, "images": images}
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.post("/api/products/open-folder")
async def open_product_folder(folder_path: str = ""):
    if not folder_path:
        return {"success": False, "message": "folder_path required"}
    try:
        target_path = _resolve_safe_path(folder_path, should_exist=True, enforce_allowed_dirs=False)
        if target_path.is_file():
            target_path = target_path.parent
        os.startfile(str(target_path))
        return {"success": True, "path": str(target_path)}
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.post("/api/products/repair-douyin-ids")
async def repair_douyin_ids(report_path: str = ""):
    if not report_path:
        return {"success": False, "message": "report_path required"}
    try:
        from douyin_report_repair import repair_douyin_ids_from_report
        return repair_douyin_ids_from_report(report_path)
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.post("/api/products/update")
async def update_product_fields(
    json_path: str,
    title: str = None,
    douyin_title: str = None,
    douyin_url: str = None,
    douyin_item_id: str = None,
    status: str = None
):
    if not json_path:
        return {"success": False, "message": "json_path required"}
    normalized_status = None
    if status is not None:
        normalized_status = (status or "").strip() or "active"
        if normalized_status not in {"active", "off_shelf"}:
            return {"success": False, "message": "invalid status"}
    try:
        safe_json_path = _resolve_safe_path(json_path, should_exist=True, enforce_allowed_dirs=False)
        with open(safe_json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if title is not None:
            data["title"] = title
        if douyin_title is not None:
            data["douyin_title"] = douyin_title
        if douyin_url is not None:
            data["douyin_url"] = douyin_url
        if douyin_item_id is not None:
            data["douyin_item_id"] = douyin_item_id
        if normalized_status is not None:
            data["status"] = normalized_status
            data["local_status"] = normalized_status
        with open(safe_json_path, 'w', encoding='utf-8') as f:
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
                "douyin_item_id": data.get("douyin_item_id", ""),
                "status": data.get("status", data.get("local_status", "active")),
                "folder_path": data.get("folder", "") or data.get("folder_path", ""),
                "json_path": str(safe_json_path),
                "shop_profile_id": data.get("shop_profile_id", ""),
            })
        except Exception:
            pass
        data["json_path"] = str(safe_json_path)
        return {"success": True, "data": data}
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.post("/api/products/import-folder")
async def import_products_from_folder(folder_path: str):
    if not folder_path:
        return {"success": False, "message": "folder_path required"}
    from database import ProductDAO
    count = 0
    try:
        safe_folder_path = _resolve_safe_path(folder_path, should_exist=True, enforce_allowed_dirs=False)
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    for json_file in safe_folder_path.glob('*/info.json'):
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
                "douyin_item_id": data.get("douyin_item_id", ""),
                "source_price": data.get("price"),
                "folder_path": str(json_file.parent),
                "json_path": str(json_file),
                "shop_profile_id": data.get("shop_profile_id", ""),
            })
            count += 1
        except Exception:
            pass
    return {"success": True, "count": count}


@app.post("/api/products/backfill-prices")
async def backfill_product_prices(
    shop_name: str = "",
    shop_profile_id: str = "",
    title_keyword: str = "",
    sku_keyword: str = "",
    douyin_item_id_keyword: str = "",
    status: str = ""
):
    from database import ProductDAO, dump_price_strategy_snapshot, load_price_strategy_snapshot
    from config_manager import config_manager

    items = ProductDAO.list_for_export(
        shop_name=shop_name,
        shop_profile_id=shop_profile_id,
        title_keyword=title_keyword,
        sku_keyword=sku_keyword,
        douyin_item_id_keyword=douyin_item_id_keyword,
        status=status,
    )

    default_strategy = _get_default_pricing_strategy()
    updated_count = 0
    skipped_count = 0
    failed_count = 0

    for item in items:
        json_path = item.get("json_path", "")
        if not json_path or not os.path.exists(json_path):
            skipped_count += 1
            continue

        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            source_price = _parse_price_value(item.get("source_price"))
            if source_price is None:
                source_price = _parse_price_value(data.get("price"))

            strategy = load_price_strategy_snapshot(item.get("price_strategy_snapshot"))
            if not strategy or not any([
                strategy.get("id"),
                strategy.get("name"),
                strategy.get("percentage"),
                strategy.get("fixed_fee"),
                strategy.get("min_profit"),
            ]):
                strategy = default_strategy

            douyin_price = _parse_price_value(item.get("douyin_price"))
            if douyin_price is None and source_price is not None:
                douyin_price = config_manager.calculate_price(source_price, strategy)

            if source_price is None and douyin_price is None:
                skipped_count += 1
                continue

            ProductDAO.upsert({
                "shop_name": item.get("shop_name", "") or data.get("shop_name", ""),
                "sku": item.get("sku", "") or data.get("sku", ""),
                "title": item.get("title", "") or data.get("title", ""),
                "douyin_title": item.get("douyin_title", "") or data.get("douyin_title", ""),
                "url": item.get("url", "") or data.get("url", ""),
                "douyin_url": item.get("douyin_url", "") or data.get("douyin_url", ""),
                "douyin_item_id": item.get("douyin_item_id", "") or data.get("douyin_item_id", ""),
                "source_price": source_price,
                "douyin_price": douyin_price,
                "price_strategy_id": item.get("price_strategy_id") or strategy.get("id"),
                "price_strategy_name": item.get("price_strategy_name", "") or strategy.get("name", ""),
                "price_strategy_snapshot": item.get("price_strategy_snapshot") or dump_price_strategy_snapshot(strategy),
                "status": item.get("status", "") or data.get("status", data.get("local_status", "active")),
                "folder_path": item.get("folder_path", "") or str(Path(json_path).parent),
                "json_path": json_path,
                "shop_profile_id": item.get("shop_profile_id", "") or data.get("shop_profile_id", ""),
            })
            updated_count += 1
        except Exception:
            failed_count += 1

    return {
        "success": True,
        "updated": updated_count,
        "skipped": skipped_count,
        "failed": failed_count,
    }

@app.post("/api/products/create")
async def create_product_record(shop_name: str = "", sku: str = "", title: str = "", url: str = "",
                               douyin_title: str = "", douyin_url: str = "", douyin_item_id: str = "", status: str = "active", folder_path: str = "", json_path: str = "",
                               shop_profile_id: str = "", source_price: float = None, douyin_price: float = None,
                               price_strategy_id: int = None, price_strategy_name: str = "", price_strategy_snapshot: str = ""):
    from database import ProductDAO
    ok = ProductDAO.upsert({
        "shop_name": shop_name,
        "sku": sku,
        "title": title,
        "douyin_title": douyin_title,
        "url": url,
        "douyin_url": douyin_url,
        "douyin_item_id": douyin_item_id,
        "source_price": source_price,
        "douyin_price": douyin_price,
        "price_strategy_id": price_strategy_id,
        "price_strategy_name": price_strategy_name,
        "price_strategy_snapshot": price_strategy_snapshot,
        "status": status or "active",
        "folder_path": folder_path,
        "json_path": json_path,
        "shop_profile_id": shop_profile_id,
    })
    return {"success": ok}


@app.post("/api/products/set-status")
async def set_product_status(json_path: str, status: str):
    if not json_path:
        return {"success": False, "message": "json_path required"}
    normalized_status = (status or "").strip() or "active"
    if normalized_status not in {"active", "off_shelf"}:
        return {"success": False, "message": "invalid status"}
    try:
        safe_json_path = _resolve_safe_path(json_path, should_exist=False, enforce_allowed_dirs=False)
        data = {}
        if safe_json_path.exists():
            with open(safe_json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            data["status"] = normalized_status
            data["local_status"] = normalized_status
            with open(safe_json_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        from database import ProductDAO
        row = ProductDAO.set_status(str(safe_json_path), normalized_status)
        return {"success": True, "data": row or data, "status": normalized_status}
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    except Exception as e:
        return {"success": False, "message": str(e)}

@app.post("/api/products/delete")
async def delete_product_record(json_path: str):
    if not json_path:
        return {"success": False, "message": "json_path required"}
    try:
        safe_json_path = _resolve_safe_path(json_path, should_exist=False, enforce_allowed_dirs=False)
    except HTTPException as exc:
        return {"success": False, "message": exc.detail}
    from database import ProductDAO
    ProductDAO.delete(str(safe_json_path))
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

def _normalize_daily_log_date(date_text: str) -> str:
    normalized = (date_text or "").strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="date required")
    try:
        return time.strftime("%Y-%m-%d", time.strptime(normalized, "%Y-%m-%d"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="date must be YYYY-MM-DD") from exc


def _daily_log_path(date_text: str) -> Path:
    from database import ConfigDAO

    normalized_date = _normalize_daily_log_date(date_text)
    log_dir = ConfigDAO.get("daily_logs.directory") or str(DAILY_LOG_DIR)
    return Path(log_dir) / f"{normalized_date}.md"


@app.get("/api/daily-logs")
async def list_daily_logs():
    from database import DailyLogDAO

    items = []
    for item in DailyLogDAO.list_all():
        content = item.get("content", "") or ""
        preview_lines = [line.strip() for line in content.splitlines() if line.strip()]
        preview = preview_lines[0][:120] if preview_lines else ""
        items.append({
            "date": item.get("date", ""),
            "path": item.get("file_path", ""),
            "preview": preview,
            "updated_at": item.get("updated_at", ""),
            "size": len(content.encode("utf-8"))
        })
    return {"success": True, "items": items}


@app.get("/api/daily-logs/detail")
async def get_daily_log_detail(date: str):
    from database import DailyLogDAO

    normalized_date = _normalize_daily_log_date(date)
    item = DailyLogDAO.get(normalized_date)
    return {
        "success": True,
        "date": normalized_date,
        "content": (item or {}).get("content", ""),
        "path": (item or {}).get("file_path", str(_daily_log_path(normalized_date)))
    }


@app.post("/api/daily-logs/save")
async def save_daily_log(request: DailyLogSaveRequest):
    from database import DailyLogDAO, get_shanghai_time

    normalized_date = _normalize_daily_log_date(request.date)
    path = _daily_log_path(normalized_date)
    content = request.content or ""
    DailyLogDAO.upsert(normalized_date, content, str(path))
    return {
        "success": True,
        "date": normalized_date,
        "path": str(path),
        "updated_at": get_shanghai_time().isoformat(),
        "size": len(content.encode("utf-8"))
    }


@app.delete("/api/daily-logs")
async def delete_daily_log(date: str):
    from database import DailyLogDAO

    normalized_date = _normalize_daily_log_date(date)
    DailyLogDAO.delete(normalized_date)
    return {"success": True, "date": normalized_date}


@app.post("/api/title-source/test")
async def test_title_source_extraction(request: TitleSourceTestRequest):
    json_path = (request.json_path or "").strip()
    if not json_path:
        raise HTTPException(status_code=400, detail="json_path required")

    path = Path(json_path)
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="json file not found")

    try:
        with path.open("r", encoding="utf-8") as f:
            product_data = json.load(f)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"failed to read json: {exc}") from exc

    from title_generator import DoubanTitleGenerator

    generator = DoubanTitleGenerator()
    details = generator.extract_title_source_details(product_data, request.title_source_configs or [])
    normalized = generator.normalize_title_source_configs(request.title_source_configs or [])

    return {
        "success": True,
        "json_path": str(path),
        "normalized_configs": normalized,
        "items": details["items"],
        "combined": details["combined"]
    }


@app.get("/api/scrape/warnings")
async def get_scrape_warnings(limit: int = 200, keyword: str = "", source: str = ""):
    from database import ScrapeWarningDAO

    limit = max(1, min(limit, 1000))
    keyword = (keyword or "").strip().lower()
    source = (source or "").strip().lower()
    rows = ScrapeWarningDAO.get_recent(limit=1000)
    items = []

    for row in rows:
        detail_text = row.get("detail_json") or "{}"
        try:
            detail = json.loads(detail_text)
        except Exception:
            detail = {}

        item = {
            "id": row.get("id"),
            "source": row.get("source") or "scrape",
            "category": row.get("category") or "",
            "code": row.get("code") or "",
            "message": row.get("message") or "",
            "item_id": row.get("item_id") or "",
            "sku": row.get("sku") or "",
            "title": row.get("title") or "",
            "url": row.get("url") or "",
            "folder_path": row.get("folder_path") or "",
            "task_id": row.get("task_id") or "",
            "json_path": row.get("json_path") or "",
            "created_at": row.get("created_at") or "",
            "detail": detail,
        }

        if source and item["source"] != source:
            continue

        if keyword:
            haystack = " ".join([
                item["source"],
                item["category"],
                item["code"],
                item["message"],
                item["task_id"],
                item["item_id"],
                item["sku"],
                item["title"],
                item["url"],
                item["folder_path"],
                item["json_path"],
                json.dumps(detail, ensure_ascii=False),
            ]).lower()
            if keyword not in haystack:
                continue

        items.append(item)
        if len(items) >= limit:
            break

    return {
        "success": True,
        "items": items,
        "total": len(items),
        "keyword": keyword,
        "source": source,
        "limit": limit,
    }


@app.post("/api/wash-label/retry")
async def retry_wash_label(request: dict):
    """Retry wash label generation for a warning item by json_path or url.

    Returns {"success": True} if retry succeeds (warning auto-removed on success).
    """
    json_path = request.get("json_path", "")
    url = request.get("url", "")
    warning_id = request.get("warning_id")

    if not json_path and not url:
        return {"success": False, "message": "需要提供 json_path 或 url"}

    try:
        from routes.wash_label import generate_wash_label_for_folder
        from database import ScrapeWarningDAO

        folder_path = None
        if json_path and os.path.exists(json_path):
            folder_path = os.path.dirname(json_path)

        if not folder_path and url:
            return {"success": False, "message": "无法确定文件夹路径"}

        success = generate_wash_label_for_folder(folder_path, url)

        if success and warning_id:
            try:
                ScrapeWarningDAO.delete(int(warning_id))
            except Exception:
                pass

        if success:
            return {"success": True, "message": "水洗标生成成功"}
        else:
            return {"success": False, "message": "水洗标生成失败，请检查策略配置"}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"success": False, "message": f"重试异常: {e}"}


@app.post("/api/upload/clear-screenshots")
async def clear_error_screenshots():
    """Clear all error screenshots."""
    screenshot_dir = Path(__file__).parent / "logs" / "screenshots"
    deleted_count = 0
    if screenshot_dir.exists():
        for f in screenshot_dir.iterdir():
            if f.is_file():
                try:
                    f.unlink()
                    deleted_count += 1
                except Exception:
                    pass
    return {"success": True, "deleted_count": deleted_count}

class ScrapeRequest(BaseModel):
    links: Optional[List[str]] = []
    input_file: Optional[str] = ""
    cookie: str = ""
    output_folder: Optional[str] = None
    headless: Optional[bool] = None
    shop_id: Optional[str] = ""


class ScrapeLinkExportRequest(BaseModel):
    list_url: str
    output_file: Optional[str] = None
    target_date: str = ""
    cookie: str = ""
    headless: Optional[bool] = None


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
        print(f"[ColorOptions] 读取商品列表失败: {e}")
        print(f"[ColorOptions] 异常详情: {e}")

async def broadcast_scraper_status():
    status = {
        "running": scraper_status["running"],
        "current": scraper_status["current"],
        "total": scraper_status["total"],
        "logs": scraper_status["logs"][-20:],
        "warnings": scraper_status.get("warnings", [])[-20:],
        "warning_event": scraper_status.get("warning_event"),
        "file_offset": scraper_status.get("file_offset", 0),
        "mode": scraper_status.get("mode", "links"),
        "current_file": scraper_status.get("current_file", ""),
        "idle_timed_out": scraper_status.get("idle_timed_out", False),
        "idle_message": scraper_status.get("idle_message", "")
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
    scraper_status["warnings"] = []
    scraper_status["warning_event"] = None
    scraper_status["current_file"] = request.input_file if request.input_file else ""
    scraper_status["file_offset"] = 0
    scraper_status["idle_timed_out"] = False
    scraper_status["idle_message"] = ""
    scraper_stop_event = threading.Event()

    all_links = list(request.links) if request.links else []
    from database import ScrapeRetryQueueDAO
    retry_items = ScrapeRetryQueueDAO.get_pending()
    if retry_items:
        retry_urls = [item["url"] for item in retry_items]
        all_links.extend(retry_urls)
        scraper_status.setdefault("logs", []).append(f"[重试队列] 加载了 {len(retry_urls)} 条待采链接")

    asyncio.create_task(run_scraper_task(
        links=all_links,
        input_file=request.input_file if request.input_file else "",
        cookie=request.cookie,
        output_folder=request.output_folder,
        headless=request.headless,
        shop_id=request.shop_id or ""
    ))

    if request.input_file:
        return {"success": True, "mode": "file", "file": request.input_file}
    return {"success": True, "mode": "links", "total": len(request.links)}


@app.post("/api/scrape/extract-links")
async def extract_scrape_links(request: ScrapeLinkExportRequest):
    from scraper_17zwd import (
        extract_list_page_links_to_file,
        load_scraper_config,
    )

    list_url = (request.list_url or "").strip()
    if not list_url:
        return {"success": False, "message": "list_url is required"}

    saved_config = load_scraper_config()
    cookie = request.cookie or saved_config.get("cookie", "")
    headless = saved_config.get("headless", True) if request.headless is None else request.headless
    output_file = (request.output_file or "").strip()
    target_date = (request.target_date or "").strip()

    if not output_file:
        output_dir = saved_config.get("output_folder") or str(BASE_DIR.parent / "17zwd_output")
        os.makedirs(output_dir, exist_ok=True)
        output_file = os.path.join(
            output_dir,
            f"links_{time.strftime('%Y%m%d_%H%M%S')}.txt"
        )

    try:
        result = await asyncio.to_thread(
            extract_list_page_links_to_file,
            list_url,
            output_file,
            cookie,
            headless,
            target_date,
            print,
        )
        return result
    except Exception as e:
        return {"success": False, "message": str(e)}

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
                            log_msg(f"缺少原始链接，跳过当前 JSON: {json_path}")
                            log_msg(f"当前 JSON 未提供 url 字段: {json_path}")
                            continue

                        log_msg(f"开始补写颜色图结果: {json_path}")
                        log_msg(f"颜色图来源链接 {url}")

                        # 将新获取的 color_options 回写到 info.json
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
                                    log_msg(f"写回 JSON 失败: {json_path}, error={e}")
                                    log_msg(f"保存 JSON 失败: {json_path}, error={e}")
                        color_options_status["current"] = idx + 1
                        color_options_status["results"].append({
                            "url": url,
                            "json_path": json_path,
                            "count": len(color_options)
                        })
                    browser.close()
            except Exception as e:
                log_msg(f"颜色图补写任务异常: {e}")
                log_msg(f"颜色图补写流程异常: {e}")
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
        color_options_status["logs"].append(f"颜色图补写异常: {e}")
        color_options_status["logs"].append(f"颜色图补写详情: {e}")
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

                        log_msg(f"开始从链接抓取颜色图: {url}")
                        log_msg(f"开始下载颜色图: {url}")

                        info_path = os.path.join(folder_path, "info.json")
                        data = {"url": url, "color_options": color_options}
                        try:
                            with open(info_path, "w", encoding="utf-8") as f:
                                json.dump(data, f, ensure_ascii=False, indent=2)
                        except Exception as e:
                            log_msg(f"写入 info.json 失败: {info_path}, error={e}")
                            log_msg(f"保存 info.json 失败: {info_path}, error={e}")
                        color_options_status["current"] = idx + 1
                        color_options_status["results"].append({
                            "url": url,
                            "json_path": info_path,
                            "count": len(color_options)
                        })
                    browser.close()
            except Exception as e:
                log_msg(f"链接模式颜色图任务异常: {e}")
                log_msg(f"颜色图链接任务失败详情: {e}")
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
        color_options_status["logs"].append(f"颜色图任务异常: {e}")
        color_options_status["logs"].append(f"颜色图任务详情: {e}")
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
            log_queue.put({"type": "log", "message": msg})
            print(msg)
            import sys
            sys.stdout.flush()

        def warn_msg(payload):
            warning = dict(payload or {})
            warning.setdefault("type", "warning")
            warning.setdefault("source", "scrape")
            warning.setdefault("category", "scrape_error")
            log_queue.put(warning)
            print(f"[告警] {warning.get('message', '')}")
            import sys
            sys.stdout.flush()

        log_msg(f"开始执行商品采集任务 (headless={headless})")
        log_msg(f"当前浏览器配置: headless={headless}")
        from playwright.sync_api import sync_playwright

        def run_in_thread():
            global scraper_stop_event
            try:
                log_msg("正在启动 Playwright...")
                with sync_playwright() as p:
                    log_msg("Playwright 已启动")
                    browser = p.chromium.launch(
                        headless=headless,
                        args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
                    )
                    log_msg("浏览器已启动")
                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                        viewport={"width": 1920, "height": 1080},
                        locale="zh-CN",
                    )
                    if cookies:
                        context.add_cookies(cookies)
                    log_msg("浏览器上下文已创建")
                    page = context.new_page()

                    def should_stop():
                        return (scraper_stop_event is not None and scraper_stop_event.is_set()) or (not scraper_status["running"])

                    scraper = Scraper17zwd(
                        output_folder=output_folder,
                        headless=headless,
                        logger=log_msg,
                        should_stop=should_stop,
                        warning_logger=warn_msg,
                    )
                    scraper.shop_profile_id = shop_id or ""

                    if input_file:
                        log_msg(f"开始读取任务文件: {input_file}")
                        log_msg(f"正在读取任务文件: {input_file}")

                        from database import ScrapeCompletedOffsetDAO

                        last_offset = ScrapeCompletedOffsetDAO.get_next_start_offset(input_file)
                        if last_offset > 0:
                            log_msg(f"从数据库恢复进度，继续从 offset: {last_offset} 开始")

                        idle_since = None

                        while scraper_status["running"]:
                            print(f"[DEBUG] Loop running: scraper_stop_event={scraper_stop_event}, is_set={scraper_stop_event.is_set() if scraper_stop_event else 'None'}, running={scraper_status['running']}")
                            if scraper_stop_event and scraper_stop_event.is_set():
                                log_msg("采集已收到停止信号，退出循环")
                                break
                            
                            tasks = load_tasks_from_file(input_file, 0)
                            if not tasks:
                                if idle_since is None:
                                    idle_since = time.time()
                                    log_msg("暂未发现新任务，继续等待...")
                                idle_seconds = time.time() - idle_since
                                if idle_seconds >= SCRAPER_IDLE_TIMEOUT_SECONDS:
                                    timeout_minutes = SCRAPER_IDLE_TIMEOUT_SECONDS // 60
                                    timeout_message = f"{timeout_minutes} 分钟内没有新任务，自动采集已停止"
                                    scraper_status["idle_timed_out"] = True
                                    scraper_status["idle_message"] = timeout_message
                                    scraper_status["running"] = False
                                    log_msg(timeout_message)
                                    break
                                time.sleep(1)
                                continue

                            idle_since = None

                            completed_in_db = set(ScrapeCompletedOffsetDAO.get_completed_offsets(input_file))
                            tasks = [t for t in tasks if t.get("offset", -1) not in completed_in_db]
                            if not tasks:
                                log_msg("本轮任务均已完成，跳过")
                                if idle_since is None:
                                    idle_since = time.time()
                                    log_msg("开始计算空闲超时...")
                                idle_seconds = time.time() - idle_since
                                if idle_seconds >= SCRAPER_IDLE_TIMEOUT_SECONDS:
                                    timeout_minutes = SCRAPER_IDLE_TIMEOUT_SECONDS // 60
                                    timeout_message = f"{timeout_minutes} 分钟内没有新任务，自动采集已停止"
                                    scraper_status["idle_timed_out"] = True
                                    scraper_status["idle_message"] = timeout_message
                                    scraper_status["running"] = False
                                    log_msg(timeout_message)
                                    break
                                time.sleep(1)
                                continue

                            scraper_status["total"] = len(tasks)
                            log_msg(f"本轮读取到 {len(tasks)} 条任务")
                            log_msg(f"待处理任务数量: {len(tasks)}")

                            from concurrent_scraper import ConcurrentScraperManager
                            from database import ConfigDAO

                            def on_scrape_success(result):
                                folder_path = result.get('folder')
                                scrape_url = result.get('url', '')
                                if scrape_url:
                                    try:
                                        from database import ScrapeRetryQueueDAO
                                        ScrapeRetryQueueDAO.remove(scrape_url)
                                    except Exception:
                                        pass
                                if folder_path:
                                    try:
                                        queue_manager = get_task_queue()
                                        task_id = queue_manager.add_task(folder_path)
                                        if task_id:
                                            log_msg(f"采集成功，已加入上传队列: {folder_path}")
                                        else:
                                            log_msg(f"采集成功，但加入上传队列失败: {folder_path}")
                                    except Exception as e:
                                        log_msg(f"加入上传队列异常: {e}")

                                    try:
                                        from routes.wash_label import generate_wash_label_for_folder
                                        wash_result = generate_wash_label_for_folder(folder_path, scrape_url)
                                        if not wash_result:
                                            log_msg(f"水洗标生成失败: {scrape_url}")
                                    except Exception as e:
                                        log_msg(f"生成水洗标异常: {e}")

                            scraper_max_workers = ConfigDAO.get("scraper.concurrent_workers", 3)

                            concurrent_manager = ConcurrentScraperManager(
                                output_folder=output_folder,
                                headless=headless,
                                max_workers=scraper_max_workers,
                                delay_between_tasks=0.2,
                                cookie=cookie,
                                logger=log_msg,
                                should_stop=should_stop,
                                warning_logger=warn_msg,
                                input_file=input_file,
                                on_success_callback=on_scrape_success,
                            )

                            batch_results = concurrent_manager.scrape_batch(tasks)

                            for result in batch_results:
                                if not result.get('success'):
                                    error_message = result.get("error") or result.get("url", "")
                                    if error_message and error_message != 'stopped':
                                        if scraper_status["running"] and not (scraper_stop_event and scraper_stop_event.is_set()):
                                            warn_msg({
                                                "code": "scrape_failed",
                                                "message": f"采集失败，未生成商品目录: {error_message}",
                                                "detail": {
                                                    "url": result.get("url", ""),
                                                    "item_id": result.get("item_id", ""),
                                                    "title": result.get("title", ""),
                                                    "folder_path": result.get("folder", ""),
                                                },
                                            })
                                            log_msg(f"采集失败，未生成商品目录: {error_message}")

                            if not scraper_status["running"]:
                                log_msg("采集已收到停止信号，退出当前任务循环")
                                break

                            log_msg("等待下一轮文件轮询...")
                            should_break = False
                            for _ in range(30):
                                if (scraper_stop_event and scraper_stop_event.is_set()) or (not scraper_status["running"]):
                                    should_break = True
                                    break
                                time.sleep(0.1)
                            if should_break:
                                log_msg("采集已收到停止信号，退出等待循环")
                                break
                    else:
                        scraper_status["total"] = len(links)
                        scraper_status["current"] = 0
                        log_msg(f"开始处理 {len(links)} 条链接 (并行模式)")

                        from concurrent_scraper import ConcurrentScraperManager
                        from database import ConfigDAO
                        scraper_max_workers = ConfigDAO.get("scraper.concurrent_workers", 3)
                        def on_scrape_success(result):
                            scrape_url = result.get('url', '')
                            folder_path = result.get('folder')
                            if scrape_url:
                                try:
                                    from database import ScrapeRetryQueueDAO
                                    ScrapeRetryQueueDAO.remove(scrape_url)
                                except Exception:
                                    pass
                            if folder_path:
                                try:
                                    from task_queue import _get_task_id
                                    from database import ProcessedTaskDAO, TaskDAO
                                    tid = _get_task_id(folder_path)
                                    if ProcessedTaskDAO.is_processed(tid):
                                        ProcessedTaskDAO.remove(tid)
                                        log_msg(f"旧记录已处理，移除: {tid}")
                                    if TaskDAO.get_task(tid):
                                        TaskDAO.remove_task(tid)
                                        log_msg(f"旧队列任务已移除: {tid}")
                                    queue_manager = get_task_queue()
                                    task_id = queue_manager.add_task(folder_path)
                                    if task_id:
                                        log_msg(f"采集成功，已加入上传队列: {folder_path}")
                                    else:
                                        log_msg(f"添加队列失败，未知原因: {tid}")
                                except Exception as e:
                                    log_msg(f"加入上传队列异常: {e}")

                                try:
                                    from routes.wash_label import generate_wash_label_for_folder
                                    wash_result = generate_wash_label_for_folder(folder_path, result.get('url', ''))
                                    if not wash_result:
                                        log_msg(f"水洗标生成失败: {result.get('url', '')}")
                                except Exception as e:
                                    log_msg(f"生成水洗标异常: {e}")
                        link_tasks = [{"link": url, "offset": i} for i, url in enumerate(links)]

                        concurrent_manager = ConcurrentScraperManager(
                            output_folder=output_folder,
                            headless=headless,
                            max_workers=scraper_max_workers,
                            delay_between_tasks=0.2,
                            cookie=cookie,
                            logger=log_msg,
                            should_stop=should_stop,
                            warning_logger=warn_msg,
                            on_success_callback=on_scrape_success,
                        )

                        batch_results = concurrent_manager.scrape_batch(link_tasks)

                        for result in batch_results:
                            scraper_status["current"] = result.get("offset", 0) + 1
                            if not result.get('success'):
                                error_msg = result.get('error', '')
                                if error_msg and error_msg != 'stopped':
                                    warn_msg({
                                        "code": "scrape_failed",
                                        "message": f"采集失败: {error_msg}",
                                        "detail": {
                                            "url": result.get("url", ""),
                                            "item_id": result.get("item_id", ""),
                                            "title": result.get("title", ""),
                                            "folder_path": result.get("folder", ""),
                                        },
                                    })
                                    log_msg(f"采集失败: {error_msg}")

                        scraper_status["running"] = False
                        scraper_status["idle_timed_out"] = False
                        log_msg(f"所有 {len(links)} 条链接采集完成")

                    browser.close()
            except Exception as e:
                log_msg(f"文件轮询采集异常: {str(e)}")
                log_msg(f"轮询异常详情: {str(e)}")
                log_msg(traceback.format_exc())

        thread = threading.Thread(target=run_in_thread)
        thread.start()

        async def process_logs():
            try:
                while thread.is_alive() or not log_queue.empty():
                    while not log_queue.empty():
                        try:
                            item = log_queue.get_nowait()
                            if isinstance(item, dict) and item.get("type") == "warning":
                                await _warn_scraper(item)
                            else:
                                message = item.get("message") if isinstance(item, dict) else item
                                await _log_scraper(message)
                        except:
                            pass
                    if thread.is_alive():
                        await asyncio.sleep(0.1)
            except:
                pass

        asyncio.create_task(process_logs())

    except Exception as e:
        await _log_scraper(f"采集请求执行异常: {str(e)}")
        await _log_scraper(f"采集异常详情: {str(e)}")
async def _log_scraper(message: str):
    scraper_status["logs"].append({
        "time": time.strftime("%H:%M:%S"),
        "message": message
    })
    await broadcast_scraper_status()

def _persist_warning_record(source: str, category: str, code: str, message: str, detail: Optional[dict] = None):
    detail = detail or {}
    try:
        from database import ScrapeWarningDAO
        ScrapeWarningDAO.log(
            source=source or "scrape",
            category=category or "",
            code=code,
            message=message,
            item_id=detail.get("item_id", ""),
            sku=detail.get("sku", ""),
            title=detail.get("title", ""),
            url=detail.get("url", ""),
            folder_path=detail.get("folder_path", ""),
            task_id=detail.get("task_id", ""),
            json_path=detail.get("json_path", ""),
            detail=detail,
        )
    except Exception:
        pass


async def _warn_scraper(warning: dict):
    detail = warning.get("detail") or {}
    warning_item = {
        "id": warning.get("id") or str(int(time.time() * 1000)),
        "time": time.strftime("%H:%M:%S"),
        "source": warning.get("source", "scrape"),
        "category": warning.get("category", ""),
        "code": warning.get("code", "scraper_warning"),
        "message": warning.get("message", "采集警告"),
        "detail": detail,
    }
    _persist_warning_record(
        warning_item["source"],
        warning_item["category"],
        warning_item["code"],
        warning_item["message"],
        detail,
    )
    scraper_status["warnings"].append(warning_item)
    scraper_status["warning_event"] = warning_item
    scraper_status["logs"].append({
        "time": warning_item["time"],
        "message": f"[告警] {warning_item['message']}",
    })
    await broadcast_scraper_status()

@app.websocket("/ws/scraper")
async def websocket_scraper(websocket: WebSocket):
    await websocket.accept()
    scraper_status["ws_clients"].append(websocket)
    try:
        await websocket.send_json({
            "running": scraper_status["running"],
            "current": scraper_status["current"],
            "total": scraper_status["total"],
            "logs": scraper_status["logs"][-20:],
            "warnings": scraper_status.get("warnings", [])[-20:],
            "warning_event": scraper_status.get("warning_event"),
            "file_offset": scraper_status.get("file_offset", 0),
            "mode": scraper_status.get("mode", "links"),
            "current_file": scraper_status.get("current_file", ""),
            "idle_timed_out": scraper_status.get("idle_timed_out", False),
            "idle_message": scraper_status.get("idle_message", "")
        })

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
        "warnings": scraper_status.get("warnings", [])[-20:],
        "warning_event": scraper_status.get("warning_event"),
        "file_offset": scraper_status.get("file_offset", 0),
        "mode": scraper_status.get("mode", "links"),
        "current_file": scraper_status.get("current_file", ""),
        "idle_timed_out": scraper_status.get("idle_timed_out", False),
        "idle_message": scraper_status.get("idle_message", "")
    }

@app.post("/api/scrape/stop")
async def stop_scraper():
    print("=" * 50)
    print("STOP REQUEST RECEIVED!")
    print("=" * 50)

    global scraper_stop_event

    scraper_status["running"] = False


@app.post("/api/scrape/retry")
async def retry_scrape(request: dict):
    """Add a URL to the scrape retry queue."""
    url = request.get("url", "").strip()
    if not url:
        return {"success": False, "message": "URL 为空"}

    from database import ScrapeRetryQueueDAO
    ScrapeRetryQueueDAO.add(url=url, warning_id=request.get("warning_id"))
    count = ScrapeRetryQueueDAO.count()
    return {"success": True, "message": f"已加入待采队列，共 {count} 条"}


@app.get("/api/scrape/retry-queue")
async def get_retry_queue():
    """Get current retry queue."""
    from database import ScrapeRetryQueueDAO
    items = ScrapeRetryQueueDAO.get_pending()
    urls = [item["url"] for item in items]
    return {"success": True, "count": len(items), "urls": urls}


@app.post("/api/scrape/retry-queue/clear")
async def clear_retry_queue():
    """Clear the retry queue."""
    from database import ScrapeRetryQueueDAO
    ScrapeRetryQueueDAO.clear()
    return {"success": True}


@app.get("/api/scrape/status")
async def get_scraper_status():
    if scraper_stop_event:
        scraper_stop_event.set()
        print("stop_event set")

    await broadcast_scraper_status()
    print("Returning success")
    return {"success": True}

@app.post("/api/scrape/reset")
async def reset_scraper():
    global scraper_stop_event
    scraper_status["running"] = False
    scraper_status["current"] = 0
    scraper_status["total"] = 0
    scraper_status["logs"] = []
    scraper_status["warnings"] = []
    scraper_status["warning_event"] = None
    scraper_status["file_offset"] = 0
    scraper_status["current_file"] = ""
    scraper_status["idle_timed_out"] = False
    scraper_status["idle_message"] = ""
    scraper_stop_event = None
    await broadcast_scraper_status()
    return {"success": True}


async def broadcast_excel_processor_status():
    status = {
        "running": excel_processor_status["running"],
        "current": excel_processor_status["current"],
        "total": excel_processor_status["total"],
        "current_title": excel_processor_status["current_title"],
        "errors": excel_processor_status["errors"][-20:],
        "completed_indices": excel_processor_status["completed_indices"],
        "failed_indices": excel_processor_status["failed_indices"],
        "output_path": excel_processor_status["output_path"],
        "file_path": excel_processor_status["file_path"],
        "headers": excel_processor_status.get("headers", []),
        "preview_data": excel_processor_status.get("preview_data", []),
        "total_rows": excel_processor_status.get("total_rows", 0),
        "header_row": excel_processor_status.get("header_row", 1),
        "title_column": excel_processor_status.get("title_column", ""),
        "data_columns": excel_processor_status.get("data_columns", []),
        "prompt": excel_processor_status.get("prompt", ""),
        "logs": excel_processor_status.get("logs", []),
        "record_id": excel_processor_status.get("record_id"),
    }
    for client in excel_processor_status["ws_clients"]:
        try:
            await client.send_json(status)
        except:
            pass


def add_excel_log(message):
    """Add a log message to the status and broadcast."""
    from database import get_shanghai_time
    excel_processor_status["logs"].append({
        "time": get_shanghai_time().strftime("%H:%M:%S"),
        "message": message
    })
    if len(excel_processor_status["logs"]) > 100:
        excel_processor_status["logs"] = excel_processor_status["logs"][-100:]
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(broadcast_excel_processor_status())
        else:
            asyncio.run(broadcast_excel_processor_status())
    except:
        pass


def calc_visual_width(text: str) -> int:
    """Calculate visual width: Chinese/Japanese/Korean chars = 2, others = 1"""
    width = 0
    for char in text:
        if '\u4e00' <= char <= '\u9fff':
            width += 2
        elif '\u3000' <= char <= '\u303f':
            width += 2
        elif '\uff00' <= char <= '\uffef':
            width += 2
        else:
            width += 1
    return width


def truncate_by_visual_width(text: str, max_width: int) -> str:
    """Truncate string by visual width, ensuring Chinese chars fit within limit"""
    width = 0
    result = []
    for char in text:
        if '\u4e00' <= char <= '\u9fff' or '\u3000' <= char <= '\u303f' or '\uff00' <= char <= '\uffef':
            char_width = 2
        else:
            char_width = 1
        if width + char_width > max_width:
            break
        result.append(char)
        width += char_width
    return ''.join(result)


@app.websocket("/ws/excel-processor")
async def websocket_excel_processor(websocket: WebSocket):
    await websocket.accept()
    excel_processor_status["ws_clients"].append(websocket)
    try:
        await websocket.send_json({
            "running": excel_processor_status["running"],
            "current": excel_processor_status["current"],
            "total": excel_processor_status["total"],
            "current_title": excel_processor_status["current_title"],
            "errors": excel_processor_status["errors"][-20:],
            "completed_indices": excel_processor_status["completed_indices"],
            "failed_indices": excel_processor_status["failed_indices"],
            "output_path": excel_processor_status["output_path"],
            "file_path": excel_processor_status["file_path"],
            "headers": excel_processor_status.get("headers", []),
            "preview_data": excel_processor_status.get("preview_data", []),
            "total_rows": excel_processor_status.get("total_rows", 0),
            "header_row": excel_processor_status.get("header_row", 1),
            "title_column": excel_processor_status.get("title_column", ""),
            "data_columns": excel_processor_status.get("data_columns", []),
            "prompt": excel_processor_status.get("prompt", ""),
            "logs": excel_processor_status.get("logs", []),
        })

        while True:
            data = await websocket.receive()
            if "text" in data and data["text"] == "ping":
                await websocket.send_text("pong")
    except:
        pass
    finally:
        if websocket in excel_processor_status["ws_clients"]:
            excel_processor_status["ws_clients"].remove(websocket)


@app.get("/api/excel-processor/status")
async def get_excel_processor_status():
    return {
        "running": excel_processor_status["running"],
        "current": excel_processor_status["current"],
        "total": excel_processor_status["total"],
        "current_title": excel_processor_status["current_title"],
        "errors": excel_processor_status["errors"][-20:],
        "completed_indices": excel_processor_status["completed_indices"],
        "failed_indices": excel_processor_status["failed_indices"],
        "output_path": excel_processor_status["output_path"],
        "file_path": excel_processor_status["file_path"],
        "record_id": excel_processor_status.get("record_id"),
        "headers": excel_processor_status.get("headers", []),
        "preview_data": excel_processor_status.get("preview_data", []),
        "total_rows": excel_processor_status.get("total_rows", 0),
        "header_row": excel_processor_status.get("header_row", 1),
        "title_column": excel_processor_status.get("title_column", ""),
        "data_columns": excel_processor_status.get("data_columns", []),
        "prompt": excel_processor_status.get("prompt", ""),
        "logs": excel_processor_status.get("logs", []),
    }


@app.get("/api/excel/records")
async def get_excel_process_records(limit: int = 20):
    from database import ExcelProcessRecordDAO
    records = ExcelProcessRecordDAO.get_recent(limit)
    return {"success": True, "records": records}


@app.get("/api/excel/record/{record_id}")
async def get_excel_process_record(record_id: int):
    from database import ExcelProcessRecordDAO
    record = ExcelProcessRecordDAO.get_by_id(record_id)
    if not record:
        return {"success": False, "message": "记录不存在"}
    return {"success": True, "record": record}


@app.post("/api/excel/record/{record_id}/prompt")
async def update_excel_record_prompt(record_id: int, prompt: str = Query(...)):
    from database import ExcelProcessRecordDAO
    record = ExcelProcessRecordDAO.get_by_id(record_id)
    if not record:
        return {"success": False, "message": "记录不存在"}
    ExcelProcessRecordDAO.update_prompt(record_id, prompt)
    return {"success": True}


@app.delete("/api/excel/record/{record_id}")
async def delete_excel_record(record_id: int):
    from database import ExcelProcessRecordDAO
    record = ExcelProcessRecordDAO.get_by_id(record_id)
    if not record:
        return {"success": False, "message": "记录不存在"}
    ExcelProcessRecordDAO.delete(record_id)
    return {"success": True}


@app.post("/api/excel/continue")
async def continue_excel_process(record_id: int, cursor: int = None):
    global excel_processor_stop_event
    import threading

    if excel_processor_status["running"]:
        return {"success": False, "message": "已有任务正在运行"}

    from database import ExcelProcessRecordDAO
    record = ExcelProcessRecordDAO.get_by_id(record_id)
    if not record:
        return {"success": False, "message": "记录不存在"}

    excel_processor_stop_event = threading.Event()

    excel_processor_status["running"] = True
    excel_processor_status["current"] = 0
    excel_processor_status["total"] = 0
    excel_processor_status["logs"] = []
    excel_processor_status["errors"] = []
    excel_processor_status["completed_indices"] = []
    excel_processor_status["failed_indices"] = []
    await broadcast_excel_processor_status()

    asyncio.create_task(run_excel_processor_task(
        file_path=record["file_path"],
        original_filename=record.get("original_filename", ""),
        header_row=record["header_row"],
        title_column=record["title_column"],
        data_columns=record["data_columns"],
        prompt=record["prompt"],
        continue_from_record_id=record_id,
        cursor=cursor if cursor is not None else record.get("cursor", 0),
        test_mode=record.get("test_mode", False),
        max_title_length=record.get("max_title_length", 60),
        max_length_action=record.get("max_length_action", "truncate"),
    ))

    return {"success": True, "message": "继续处理任务已启动"}


@app.post("/api/excel/record/{record_id}/cursor")
async def update_excel_cursor(record_id: int, cursor: int = Query(...)):
    from database import ExcelProcessRecordDAO
    record = ExcelProcessRecordDAO.get_by_id(record_id)
    if not record:
        return {"success": False, "message": "记录不存在"}
    ExcelProcessRecordDAO.update_cursor(record_id, cursor)
    return {"success": True, "cursor": cursor}


@app.post("/api/excel-processor/stop")
async def stop_excel_processor():
    global excel_processor_stop_event
    if excel_processor_stop_event:
        excel_processor_stop_event.set()
    excel_processor_status["running"] = False
    await broadcast_excel_processor_status()
    return {"success": True}


@app.post("/api/excel/update-status")
async def update_excel_processor_status(
    file_path: str = None,
    headers: List[str] = None,
    preview_data: List = None,
    total_rows: int = None,
    header_row: int = None,
    title_column: str = None,
    data_columns: List[str] = None,
    prompt: str = None,
):
    if file_path is not None:
        excel_processor_status["file_path"] = file_path
    if headers is not None:
        excel_processor_status["headers"] = headers
    if preview_data is not None:
        excel_processor_status["preview_data"] = preview_data
    if total_rows is not None:
        excel_processor_status["total_rows"] = total_rows
    if header_row is not None:
        excel_processor_status["header_row"] = header_row
    if title_column is not None:
        excel_processor_status["title_column"] = title_column
    if data_columns is not None:
        excel_processor_status["data_columns"] = data_columns
    if prompt is not None:
        excel_processor_status["prompt"] = prompt
    return {"success": True}


async def run_excel_processor_task(
    file_path: str,
    original_filename: str,
    header_row: int,
    title_column: str,
    data_columns: List[str],
    prompt: str,
    continue_from_record_id: int = None,
    cursor: int = None,
    retry_failed_indices: List[int] = None,
    test_mode: bool = False,
    max_title_length: int = 75,
    max_length_action: str = "truncate",
):
    global excel_processor_stop_event

    from excel_processor import excel_processor
    from database import ConfigDAO, ExcelProcessRecordDAO

    excel_processor_status["running"] = True
    excel_processor_status["current"] = 0
    excel_processor_status["total"] = 0
    excel_processor_status["current_title"] = ""
    excel_processor_status["errors"] = []
    excel_processor_status["completed_indices"] = []
    excel_processor_status["failed_indices"] = []
    excel_processor_status["output_path"] = ""
    excel_processor_status["file_path"] = file_path
    excel_processor_status["header_row"] = header_row
    excel_processor_status["title_column"] = title_column
    excel_processor_status["data_columns"] = data_columns
    excel_processor_status["prompt"] = prompt
    excel_processor_status["logs"] = []

    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"[Excel] Task started: file={file_path}, header_row={header_row}, title_col={title_column}")

    await broadcast_excel_processor_status()

    from database import ExcelProcessRecordDAO

    add_excel_log(f"任务开始: {file_path} (调试模式: {test_mode})")

    record_id = None
    try:
        headers, data = excel_processor.read_excel(file_path, header_row=header_row)
        total = len(data)
        logger.info(f"[Excel] read_excel result: {len(headers)} headers, {total} rows, first row: {data[0] if data else 'empty'}")
        excel_processor_status["total"] = total
        excel_processor_status["total_rows"] = total
        excel_processor_status["headers"] = headers
        excel_processor_status["preview_data"] = data[:10] if data else []

        if test_mode:
            logger.info(f"[Excel] Test mode enabled, processing {total} rows")

        record_id = continue_from_record_id
        if not record_id:
            record_id = ExcelProcessRecordDAO.create(
                file_path=file_path,
                original_filename=original_filename,
                header_row=header_row,
                title_column=title_column,
                data_columns=data_columns,
                prompt=prompt,
                total_rows=total,
                test_mode=test_mode,
                max_title_length=max_title_length,
                max_length_action=max_length_action,
            )
        excel_processor_status["record_id"] = record_id

        generator = None if test_mode else __import__('title_generator', fromlist=['DoubanTitleGenerator']).DoubanTitleGenerator()
        results = []
        completed = []
        failed = []
        errors = []

        skipped_count = 0
        if retry_failed_indices is not None:
            skipped_count = -1
            logger.info(f"[Excel] Retrying failed rows: {retry_failed_indices[:10]}...")
        elif cursor is not None:
            skipped_count = cursor
            logger.info(f"[Excel] Using custom cursor: starting from row {skipped_count + 1}")
        elif continue_from_record_id:
            existing_record = ExcelProcessRecordDAO.get_by_id(continue_from_record_id)
            if existing_record and existing_record.get("success_rows", 0) > 0:
                skipped_count = existing_record.get("success_rows", 0)
                logger.info(f"[Excel] Continuing from record {continue_from_record_id}, skipping {skipped_count} already processed rows")

        for idx, row in enumerate(data):
            if skipped_count >= 0 and idx < skipped_count:
                continue
            if retry_failed_indices is not None and idx not in retry_failed_indices:
                continue

            if excel_processor_stop_event and excel_processor_stop_event.is_set():
                logger.info(f"[Excel] Stop event set, breaking at row {idx+1}")
                break

            excel_processor_status["current"] = idx + 1

            combined_texts = []
            for col in data_columns:
                val = row.get(col, "")
                if val is not None and str(val).strip():
                    combined_texts.append(str(val))

            if not combined_texts:
                errors.append({"row": idx + 1, "error": "No data in selected columns"})
                failed.append(idx)
                continue

            source_text = "\n".join(combined_texts)
            excel_processor_status["current_title"] = source_text[:50]

            try:
                full_prompt = f"[数据列内容]\n{source_text}\n\n[商家要求]\n{prompt}"
                logger.info(f"[Excel] Row {idx+1}/{total} prompt: {full_prompt[:100]}...")
                loop = asyncio.get_event_loop()
                if test_mode:
                    await asyncio.sleep(0.3)
                    new_title = source_text
                    add_excel_log(f"[调试] 第 {idx+1}/{total} 行 → {source_text[:30]}...")
                else:
                    new_title = await loop.run_in_executor(
                        None,
                        lambda: generator.generate_title_simple(
                            source_text=source_text,
                            price=str(row.get("价格", "")),
                            sizes=[],
                            user_prompt=prompt,
                        )
                    )
                    title_len = calc_visual_width(new_title)
                    if max_title_length > 0 and title_len > max_title_length:
                        if max_length_action == "retry":
                            add_excel_log(f"标题过长(视觉宽度{title_len})，重试...")
                            if max_title_length > 0:
                                retry_prompt = prompt + " (标题必须控制在{}字以内)".format(max_title_length)
                            else:
                                retry_prompt = prompt
                            try:
                                new_title = await loop.run_in_executor(
                                    None,
                                    lambda: generator.generate_title_simple(
                                        source_text=source_text,
                                        price=str(row.get("价格", "")),
                                        sizes=[],
                                        user_prompt=retry_prompt,
                                    )
                                )
                            except Exception as retry_err:
                                logger.warning(f"[Excel] Retry failed: {retry_err}")
                        else:
                            new_title = truncate_by_visual_width(new_title, max_title_length)
                            add_excel_log(f"标题过长(视觉宽度{title_len})，已截断到{max_title_length}")
                    logger.info(f"[Excel] Row {idx+1}/{total} prompt: {source_text[:50]}... → output: {new_title}")
                    add_excel_log(f"第 {idx+1}/{total} 行 → {source_text[:25]}... → {new_title}")
                results.append({"index": idx, title_column: new_title})
                completed.append(idx)
            except Exception as e:
                logger.error(f"[Excel] Row {idx+1} error: {e}")
                add_excel_log(f"第 {idx+1} 行失败 → {source_text[:25]}... → 错误: {str(e)[:50]}")
                errors.append({"row": idx + 1, "error": str(e)})
                failed.append(idx)

            if (idx + 1) % 5 == 0 or idx == total - 1:
                excel_processor_status["completed_indices"] = completed.copy()
                excel_processor_status["failed_indices"] = failed.copy()
                await broadcast_excel_processor_status()
                add_excel_log(f"进度: {idx+1}/{total}, 成功 {len(completed)}, 失败 {len(failed)}")
                logger.info(f"[Excel] Progress: {idx+1}/{total}, completed={len(completed)}, failed={len(failed)}")

        logger.info(f"[Excel] Loop finished. Writing output... results count={len(results)}")
        existing_output = None
        if continue_from_record_id:
            record = ExcelProcessRecordDAO.get_by_id(continue_from_record_id)
            if record:
                existing_output = record.get("output_path")
        output_path = excel_processor.write_excel(
            file_path, data, headers, file_path,
            header_row=header_row, title_column=title_column,
            update_rows=results,
            existing_output_path=existing_output
        )
        logger.info(f"[Excel] write_excel returned: {output_path}")

        excel_processor_status["output_path"] = output_path
        excel_processor_status["completed_indices"] = completed
        excel_processor_status["failed_indices"] = failed

        stopped = excel_processor_stop_event and excel_processor_stop_event.is_set()

        total_success = len(completed)
        total_failed = len(failed)
        stopped_count = total - len(completed) - len(failed)

        if stopped:
            ExcelProcessRecordDAO.update_stopped(record_id, output_path, total_success, total_failed + stopped_count)
        elif len(failed) > 0:
            ExcelProcessRecordDAO.update_partial_success(record_id, output_path, total_success, total_failed)
        else:
            ExcelProcessRecordDAO.update_success(record_id, output_path, total_success, total_failed)

    except Exception as e:
        import traceback
        logger.error(f"[Excel] Exception: {e}")
        logger.error(f"[Excel] Traceback: {traceback.format_exc()}")
        print(f"[Excel] EXCEPTION: {e}")
        print(traceback.format_exc())
        excel_processor_status["errors"].append({"row": 0, "error": str(e)})
        if record_id:
            ExcelProcessRecordDAO.update_error(record_id, str(e))

    excel_processor_status["running"] = False
    excel_processor_status["current_title"] = ""
    await broadcast_excel_processor_status()


@app.get("/api/scrape/file-state")
async def get_file_state():
    from scraper_17zwd import load_scraper_config
    config = load_scraper_config()
    last_input_file = config.get("last_input_file", "")
    from database import ScrapeCompletedOffsetDAO
    next_offset = ScrapeCompletedOffsetDAO.get_next_start_offset(last_input_file) if last_input_file else 0
    return {"file_state": config.get("file_state", {}), "last_input_file": last_input_file, "last_offset": next_offset}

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
        "headless": config.get("headless", True),
        "last_input_file": config.get("last_input_file", "")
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
async def reset_file_offset(file_path: str = Query(...)):
    from scraper_17zwd import load_scraper_config, save_scraper_config as save_config
    config = load_scraper_config()
    file_state = config.get("file_state", {})
    if file_path in file_state:
        del file_state[file_path]
        config["file_state"] = file_state
        save_config(config)
    from database import ScrapeCompletedOffsetDAO
    ScrapeCompletedOffsetDAO.clear_completed_offsets(file_path)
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
    """Select a parent folder that contains product subfolders."""
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    folder = filedialog.askdirectory(title="选择要扫描的商品目录")
    root.destroy()
    return folder

def select_file_gui():
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    file_path = filedialog.askopenfilename(filetypes=[("Text files", "*.txt"), ("JSONL files", "*.jsonl"), ("All files", "*.*")])
    root.destroy()
    return file_path


def select_image_gui():
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    file_path = filedialog.askopenfilename(
        filetypes=[("Image files", "*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp"), ("All files", "*.*")],
        title="选择尺码图"
    )
    root.destroy()
    return file_path


def select_save_file_gui():
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    file_path = filedialog.asksaveasfilename(
        title="保存任务文件",
        defaultextension=".txt",
        filetypes=[("Text files", "*.txt"), ("JSONL files", "*.jsonl"), ("All files", "*.*")]
    )
    root.destroy()
    return file_path


def select_info_json_gui():
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    file_path = filedialog.askopenfilename(
        title="选择 info.json",
        filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
    )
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
    """Select a parent folder and return child folders containing info.json."""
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
    
    folders = []
    try:
        for item in os.listdir(parent_folder):
            item_path = os.path.join(parent_folder, item)
            if os.path.isdir(item_path):
                info_json_path = os.path.join(item_path, "info.json")
                if os.path.exists(info_json_path):
                    folders.append(item_path)
    except Exception as e:
        print(f"商品数据入库失败: {e}")
        print(f"入库异常详情: {e}")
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


@app.get("/api/scrape/select-output-file")
async def select_output_file():
    import threading
    result = {}

    def run():
        result['file_path'] = select_save_file_gui()

    t = threading.Thread(target=run)
    t.start()
    t.join()
    return {"file_path": result.get('file_path', '')}


@app.get("/api/select-info-json")
async def select_info_json():
    import threading
    result = {}

    def run():
        result['file_path'] = select_info_json_gui()

    t = threading.Thread(target=run)
    t.start()
    t.join()
    return {"file_path": result.get('file_path', '')}


@app.get("/api/product-supplement/select-image")
async def select_size_chart_image():
    import threading
    result = {}

    def run():
        result['file_path'] = select_image_gui()

    t = threading.Thread(target=run)
    t.start()
    t.join()
    return {"file_path": result.get('file_path', '')}


task_queue_instance = None
upload_worker_thread = None
upload_worker_stop_event = None
concurrent_upload_worker = None


class UploadInterruptedError(Exception):
    """Raised when auto upload is forcibly stopped during an active task."""

def get_task_queue():
    global task_queue_instance
    if task_queue_instance is None:
        from task_queue import task_queue_manager
        task_queue_instance = task_queue_manager
    return task_queue_instance


def is_upload_worker_running() -> bool:
    return upload_worker_thread is not None and upload_worker_thread.is_alive()


def reconcile_task_queue_runtime_state(manager) -> bool:
    worker_running = is_upload_worker_running()
    if worker_running:
        return True

    all_tasks = manager.get_all_tasks()
    has_processing = any(task.get("status") == "processing" for task in all_tasks)
    if has_processing:
        db.execute(
            """
            UPDATE tasks
            SET status = 'pending',
                error = NULL,
                started_at = NULL,
                completed_at = NULL,
                reset_at = ?
            WHERE status = 'processing'
            """,
            (get_shanghai_time().isoformat(),),
        )
    return False

@app.get("/api/task-queue/status")
async def get_task_queue_status():
    manager = get_task_queue()
    worker_running = reconcile_task_queue_runtime_state(manager)
    status = manager.get_queue_status()
    status["worker_running"] = worker_running
    tasks = manager.get_all_tasks()
    priority = {'processing': 0, 'pending': 1, 'failed': 2}
    tasks = sorted(tasks, key=lambda item: (priority.get(item.get('status'), 9), item.get('created_at') or ''))
    return {
        "status": status,
        "tasks": tasks[:200]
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
    """Get processed tasks list."""
    manager = get_task_queue()
    processed = manager.get_processed_tasks()
    return {"tasks": processed}

@app.post("/api/task-queue/remove-task")
async def remove_task(task_id: str):
    """Remove task record by task_id."""
    manager = get_task_queue()
    success = manager.remove_task(task_id)
    return {"success": success, "task_id": task_id}

@app.post("/api/task-queue/prioritize-task")
async def prioritize_task(task_id: str):
    manager = get_task_queue()
    success = manager.prioritize_task(task_id)
    return {"success": success, "task_id": task_id}

@app.post("/api/task-queue/reset-processed-by-id")
async def reset_processed_by_id(task_id: str):
    """Reset processed record by task_id."""
    manager = get_task_queue()
    manager.reset_processed_record(task_id)
    return {"success": True, "task_id": task_id}

@app.post("/api/task-queue/repair-processed-task-ids")
async def repair_processed_task_ids():
    """根据文件夹、shop_name、sku 和 item_id 生成 task_id"""
    manager = get_task_queue()
    result = manager.repair_processed_task_ids()
    return {"success": True, **result}
@app.post("/api/task-queue/add-to-queue")
async def add_to_queue(folder_path: str, price_strategy_id: Optional[int] = None):
    """Manually add a product folder to the upload queue."""
    manager = get_task_queue()
    strategy_binding = _resolve_strategy_binding(price_strategy_id) if price_strategy_id else None
    print(f"[API] add folder to upload queue: {folder_path}")
    task_id = manager.add_task(folder_path, strategy_binding=strategy_binding)
    print(f"[API] add result: task_id={task_id}, success={task_id is not None}")
    return {"success": task_id is not None, "task_id": task_id}

def _build_failed_task_category(error: str) -> str:
    raw = (error or '').strip()
    if not raw:
        return '未知错误'

    first_line = next((line.strip() for line in raw.splitlines() if line.strip()), raw)
    return f"{first_line[:30]}..." if len(first_line) > 30 else first_line

@app.get("/api/task-queue/failed-tasks")
async def get_failed_tasks():
    """Get failed tasks list."""
    from database import ProcessedTaskDAO
    manager = get_task_queue()
    failed_tasks = manager.get_failed_tasks()
    normalized_tasks = []
    for task in failed_tasks:
        item = dict(task)
        item["category"] = _build_failed_task_category(item.get("error", ""))
        shop_name = item.get("shop_name", "")
        sku = item.get("sku", "")
        item["has_successful_sku"] = ProcessedTaskDAO.has_successful_sku(shop_name, sku) if shop_name and sku else False
        normalized_tasks.append(item)
    return {"success": True, "tasks": normalized_tasks}

@app.post("/api/task-queue/retry-failed")
async def retry_failed_task(task_id: str):
    """Retry a failed task."""
    manager = get_task_queue()
    success = manager.retry_failed_task(task_id)
    return {"success": success, "task_id": task_id}

@app.post("/api/task-queue/confirm-success")
async def confirm_manual_publish_success(task_id: str):
    """Confirm that a manually published task was successful."""
    manager = get_task_queue()
    task = manager.get_task(task_id)
    if not task:
        return {"success": False, "error": "任务不存在"}

    json_path = task.get("json_path", "")
    if json_path:
        from database import TitleCacheDAO
        TitleCacheDAO.delete_title(json_path)

    manager.mark_completed(task_id)
    return {"success": True, "task_id": task_id}

@app.post("/api/task-queue/update-failed-reason")
async def update_task_failed_reason(task_id: str, new_error: str):
    """Update failed reason for a task and all tasks with same shop+sku."""
    manager = get_task_queue()
    count = manager.update_failed_reason(task_id, new_error)
    return {"success": True, "task_id": task_id, "updated_count": count}

# ============================================================================
# Database APIs
# ============================================================================

@app.get("/api/database/stats")
async def get_database_stats():
    """Get database statistics."""
    from database import db, TaskDAO, ProcessedTaskDAO, ConfigDAO, UploadLogDAO, ScrapeLogDAO
    
    try:
        tasks_count = db.fetchone("SELECT COUNT(*) as count FROM tasks")
        processed_count = db.fetchone("SELECT COUNT(*) as count FROM processed_tasks")
        config_count = db.fetchone("SELECT COUNT(*) as count FROM config")
        upload_logs_count = db.fetchone("SELECT COUNT(*) as count FROM upload_logs")
        scrape_logs_count = db.fetchone("SELECT COUNT(*) as count FROM scrape_logs")
        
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
            "export_time": get_shanghai_time().isoformat(),
            "config": ConfigDAO.get_all(),
            "tasks": TaskDAO.get_all_tasks(),
            "processed_tasks": ProcessedTaskDAO.get_all()
        }
        
        backup_file = Path(__file__).parent / f"backup_{get_shanghai_time().strftime('%Y%m%d_%H%M%S')}.json"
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
    global upload_worker_thread, upload_worker_stop_event
    try:
        from config_manager import config_manager
        from product_uploader import ProductUploader
        from browser_client import DouyinBrowser
        from database import db

        manager = get_task_queue()

        def append_upload_log(message: str):
            message = str(message).rstrip()
            if not message:
                return
            upload_status["logs"].append({
                "time": time.strftime("%H:%M:%S"),
                "message": message,
            })
            upload_status["logs"] = upload_status["logs"][-200:]
            schedule_upload_status_broadcast()

        def should_stop_upload_for_doubao_error(error: str) -> bool:
            text = str(error or "").strip()
            if not text:
                return False
            keywords = [
                "豆包",
                "DoubanAPIError",
                "API 调用失败",
                "API返回空标题",
                "API Key",
                "模型未配置",
                "标题生成失败",
                "ark.cn-beijing.volces.com",
            ]
            return any(keyword in text for keyword in keywords)

        def _has_valid_fabric_entries(fabric_value) -> bool:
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

        def validate_product_required_fields(json_path: str):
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
            if not _has_valid_fabric_entries(fabric):
                dom_fabric = dom.get("fabric")
                if not _has_valid_fabric_entries(dom_fabric):
                    return False, "面料信息缺失，fabric 不存在或为空"

            return True, ""

        def restore_interrupted_task(task_id: str):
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
                (get_shanghai_time().isoformat(), task_id),
            )

        initial_auto_publish = config_manager.get("upload.auto_publish", config_manager.get("auto_publish", False))
        uploader = ProductUploader(debug_mode=("--debug" in sys.argv), auto_publish=initial_auto_publish)
        uploader.runtime_logger = append_upload_log

        browser = None
        browser_headless = None
        idle_since = None

        while upload_worker_stop_event is None or not upload_worker_stop_event.is_set():
            try:
                if not manager.is_auto_upload_enabled():
                    idle_since = None
                    time.sleep(1)
                    continue

                task = manager.get_next_task()
                if task is None:
                    if idle_since is None:
                        idle_since = time.time()
                        append_upload_log("当前没有待上传任务，继续轮询队列...")
                    idle_seconds = time.time() - idle_since
                    if idle_seconds >= AUTO_UPLOAD_IDLE_TIMEOUT_SECONDS:
                        timeout_minutes = AUTO_UPLOAD_IDLE_TIMEOUT_SECONDS // 60
                        append_upload_log(f"队列已连续{timeout_minutes} 分钟没有新任务，自动停止上传")
                        manager.set_auto_upload(False)
                        if browser is not None:
                            try:
                                asyncio.run(browser.__aexit__(None, None, None))
                            except Exception:
                                pass
                            browser = None
                            browser_headless = None
                        break
                    time.sleep(2)
                    continue

                idle_since = None
                folder_path = task["folder_path"]
                task_id = task["task_id"]
                append_upload_log(f"开始上传: {folder_path}")

                try:
                    if upload_worker_stop_event is not None and upload_worker_stop_event.is_set():
                        raise UploadInterruptedError("自动上传已停止，当前任务已中断")

                    json_path = os.path.join(folder_path, "info.json")
                    is_valid, validation_error = validate_product_required_fields(json_path)
                    if not is_valid:
                        manager.mark_failed(task_id, validation_error)
                        _persist_warning_record("upload", "upload_error", "upload_validation_failed", validation_error, {
                            "task_id": task_id,
                            "folder_path": folder_path,
                            "json_path": json_path,
                        })
                        append_upload_log(f"上传失败: {folder_path}, error: {validation_error}")
                        time.sleep(2)
                        continue

                    async def do_upload():
                        nonlocal browser
                        nonlocal browser_headless
                        from database import load_price_strategy_snapshot

                        current_stop_event = upload_worker_stop_event

                        def stop_requested() -> bool:
                            return current_stop_event is not None and current_stop_event.is_set()

                        async def force_interrupt_on_stop():
                            nonlocal browser
                            nonlocal browser_headless
                            if current_stop_event is None:
                                return
                            while not current_stop_event.is_set():
                                await asyncio.sleep(0.2)
                            append_upload_log("检测到停止自动上传，正在强制中断当前上传")
                            if browser is not None:
                                try:
                                    await browser.__aexit__(None, None, None)
                                except Exception as exc:
                                    append_upload_log(f"强制关闭浏览器时出错: {exc}")
                                finally:
                                    browser = None
                                    browser_headless = None

                        if stop_requested():
                            raise UploadInterruptedError("自动上传已停止，当前任务已中断")

                        current_cookie_str = config_manager.get("cookies", "") or ""
                        current_headless = config_manager.get("upload.headless", config_manager.get("upload_headless", False))
                        current_auto_publish = config_manager.get("upload.auto_publish", config_manager.get("auto_publish", False))
                        current_strategy = load_price_strategy_snapshot(task.get("price_strategy_snapshot"))
                        uploader.auto_publish = current_auto_publish
                        uploader.price_strategy = current_strategy
                        uploader.price_strategy_id = task.get("price_strategy_id")
                        uploader.price_strategy_name = task.get("price_strategy_name", "")

                        stop_monitor_task = asyncio.create_task(force_interrupt_on_stop())

                        try:
                            if stop_requested():
                                raise UploadInterruptedError("自动上传已停止，当前任务已中断")

                            if browser is not None and browser_headless is not None and browser_headless != current_headless:
                                append_upload_log(f"检测到无头配置变更，重建浏览器: {browser_headless} -> {current_headless}")
                                try:
                                    await browser.__aexit__(None, None, None)
                                except Exception:
                                    pass
                                browser = None
                                browser_headless = None

                            if browser is not None:
                                browser.logger = append_upload_log
                                try:
                                    await browser.page.evaluate("1")
                                except Exception as health_err:
                                    append_upload_log(f"浏览器健康检查失败: {health_err}")
                                    old_browser = browser
                                    browser = None
                                    browser_headless = None
                                    try:
                                        await asyncio.wait_for(old_browser.__aexit__(None, None, None), timeout=2.0)
                                    except Exception as close_err:
                                        append_upload_log(f"关闭旧浏览器异常: {close_err}")

                            if browser is None:
                                browser = DouyinBrowser(headless=current_headless, logger=append_upload_log)
                                await browser.__aenter__()
                                browser_headless = current_headless
                                append_upload_log(f"浏览器已启动，当前无头模式: {current_headless}")
                                await asyncio.sleep(3)
                                await browser.set_cookies(current_cookie_str)
                                append_upload_log("Cookie 已写入")
                                await asyncio.sleep(2)
                                append_upload_log("开始打开上传页面")
                                await browser.goto(uploader.upload_url)
                                await browser.wait_for_load_state()
                                page_wait_ms = config_manager.get("upload.page_load_wait_ms", 5000)
                                append_upload_log(f"等待页面加载完成 ({page_wait_ms}ms)")

                            try:
                                result = await uploader.upload_single_product(json_path, browser)
                            except Exception as exc:
                                if stop_requested():
                                    raise UploadInterruptedError("自动上传已停止，当前任务已中断") from exc
                                raise

                            if stop_requested():
                                raise UploadInterruptedError("自动上传已停止，当前任务已中断")

                            try:
                                browser = await handle_browser_after_upload_result(
                                    browser,
                                    result,
                                    auto_publish=current_auto_publish,
                                    headless=current_headless,
                                    cookie_str=current_cookie_str,
                                    log_prefix="[Upload Worker] ",
                                    recreate_after_close=False,
                                )
                                if browser is not None:
                                    browser.logger = append_upload_log
                                else:
                                    browser_headless = None
                            except Exception as exc:
                                append_upload_log(f"发布后浏览器处理失败: {exc}")
                            return result
                        finally:
                            stop_monitor_task.cancel()
                            try:
                                await stop_monitor_task
                            except asyncio.CancelledError:
                                pass

                    result = asyncio.run(do_upload())

                    if result.get("success"):
                        douyin_item_id = result.get("douyin_item_id", "")
                        douyin_url = result.get("douyin_url", "")
                        manager.mark_completed(task_id, douyin_item_id, douyin_url)
                        append_upload_log(f"已完成上传，准备处理下一个任务: {folder_path}")
                        if result.get("pending"):
                            append_upload_log(f"商品处于待手动发布状态: {folder_path}")
                            append_upload_log(f"已标记完成: {folder_path}")
                            if browser is not None:
                                try:
                                    asyncio.run(browser.__aexit__(None, None, None))
                                except Exception:
                                    pass
                                browser = None
                                browser_headless = None
                    else:
                        error_msg = result.get("error", "Unknown error")
                        manager.mark_failed(task_id, error_msg)
                        _persist_warning_record("upload", "upload_error", "upload_failed", error_msg, {
                            "task_id": task_id,
                            "folder_path": folder_path,
                            "json_path": json_path,
                        })
                        append_upload_log(f"上传失败: {folder_path}, error: {error_msg}")
                        if browser is not None:
                            try:
                                asyncio.run(browser.__aexit__(None, None, None))
                            except Exception:
                                pass
                            browser = None
                            browser_headless = None
                        if result.get("stop_worker") or should_stop_upload_for_doubao_error(error_msg):
                            append_upload_log(f"豆包 API 报错，已停止自动上传: {error_msg}")
                            manager.set_auto_upload(False)
                            break

                except UploadInterruptedError as exc:
                    restore_interrupted_task(task_id)
                    append_upload_log(str(exc))
                    if browser is not None:
                        try:
                            asyncio.run(browser.__aexit__(None, None, None))
                        except Exception:
                            pass
                        browser = None
                        browser_headless = None
                    task_info = manager.get_task(task_id)
                    if task_info and task_info.get("status") == "pending":
                        error_msg = str(exc)
                        manager.mark_failed(task_id, error_msg)
                        _persist_warning_record("upload", "upload_error", "upload_interrupted", error_msg, {
                            "task_id": task_id,
                            "folder_path": task_info.get("folder_path", ""),
                        })
                        append_upload_log(f"上传中断失败: {task_info.get('folder_path', task_id)}, error: {error_msg}")
                    break

                except Exception as exc:
                    error_msg = str(exc)
                    manager.mark_failed(task_id, error_msg)
                    _persist_warning_record("upload", "upload_error", "upload_exception", error_msg, {
                        "task_id": task_id,
                        "folder_path": folder_path,
                        "json_path": json_path if "json_path" in locals() else "",
                    })
                    append_upload_log(f"上传失败: {folder_path}, error: {exc}")
                    if browser is not None:
                        try:
                            asyncio.run(browser.__aexit__(None, None, None))
                        except Exception:
                            pass
                        browser = None
                        browser_headless = None
                    if should_stop_upload_for_doubao_error(error_msg):
                        append_upload_log(f"豆包 API 报错，已停止自动上传: {error_msg}")
                        manager.set_auto_upload(False)
                        break
                time.sleep(2)
            except Exception as loop_error:
                append_upload_log(f"Upload Worker 循环异常，已跳过当前错误并继续: {loop_error}")
                if browser is not None:
                    try:
                        asyncio.run(browser.__aexit__(None, None, None))
                    except Exception:
                        pass
                    browser = None
                    browser_headless = None
                time.sleep(2)
                continue

        if browser is not None:
            try:
                asyncio.run(browser.__aexit__(None, None, None))
            except Exception:
                pass

    except Exception as exc:
        upload_status["logs"].append({
            "time": time.strftime("%H:%M:%S"),
            "message": f"Upload Worker 异常: {exc}",
        })
    finally:
        upload_worker_thread = None
        upload_worker_stop_event = None

@app.post("/api/task-queue/start-worker")
async def start_upload_worker():
    global upload_worker_thread, upload_worker_stop_event

    manager = get_task_queue()
    manager.set_auto_upload(True)

    if upload_worker_thread is not None and upload_worker_thread.is_alive():
        return {"success": True, "message": "ok", "enabled": True}

    upload_worker_stop_event = threading.Event()
    upload_worker_thread = threading.Thread(target=run_upload_worker, daemon=True)
    upload_worker_thread.start()

    return {"success": True, "message": "ok", "enabled": True}

@app.post("/api/task-queue/stop-worker")
async def stop_upload_worker():
    global upload_worker_thread, upload_worker_stop_event

    manager = get_task_queue()
    manager.set_auto_upload(False)

    if upload_worker_stop_event:
        upload_worker_stop_event.set()

    return {"success": True, "message": "ok", "enabled": False}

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
    from database import ConfigDAO
    
    # read server host and port from database; fall back to code defaults only
    server_host = "0.0.0.0"
    server_port = 8000
    
    try:
        server_config = ConfigDAO.get("server", {}) or {}
        if isinstance(server_config, dict):
            server_host = server_config.get('host', server_host)
            server_port = server_config.get('port', server_port)
    except Exception as e:
        print("log")
    
    print("="*60)
    print(f"SERVER STARTING - {server_host}:{server_port}")
    print("="*60)
    uvicorn.run(app, host=server_host, port=server_port, access_log=False)
