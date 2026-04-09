#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""水洗标 API"""

import json
import os
import uuid
from pathlib import Path
from typing import Optional, List, Dict, Any

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from PIL import Image, ImageDraw, ImageFont

from database import WashLabelTemplateDAO, WashLabelCacheDAO, WashLabelStrategyDAO, _format_fabric_text

router = APIRouter(prefix="/api/wash-label", tags=["wash_label"])

ICON_DIR = Path(__file__).parent.parent.parent / "image"

FONT_PATHS = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
]


def _get_output_dir() -> Path:
    strategy = WashLabelStrategyDAO.get_strategy()
    output_dir = strategy.get("output_dir", "uploads/wash_labels")
    base = Path(__file__).parent.parent
    result = base / output_dir
    result.mkdir(parents=True, exist_ok=True)
    return result


def _get_font(size: int = 12):
    for p in FONT_PATHS:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _load_icon(name: str) -> Optional[Image.Image]:
    icon_path = ICON_DIR / f"{name}.png"
    if icon_path.exists():
        return Image.open(icon_path).convert('RGBA')
    return None


def _paste_icon(img: Image.Image, icon_name: str, x: int, y: int, size: int = 50):
    icon = _load_icon(icon_name)
    if not icon:
        return
    icon_resized = icon.resize((size, size), Image.Resampling.LANCZOS)
    arr = np.array(icon_resized)
    mask = (arr[:, :, 0] > 250) & (arr[:, :, 1] > 250) & (arr[:, :, 2] > 250)
    arr[mask, 3] = 0
    icon_resized = Image.fromarray(arr)
    img.paste(icon_resized, (x, y), icon_resized.split()[3])


def _draw_wash_30(img: Image.Image, x: int, y: int, size: int = 45):
    _paste_icon(img, "wash_30", x, y, size)


def _draw_no_bleach(img: Image.Image, x: int, y: int, size: int = 45):
    _paste_icon(img, "no_bleach", x, y, size)


def _draw_line_dry(img: Image.Image, x: int, y: int, size: int = 45):
    draw = ImageDraw.Draw(img)
    color = (50, 50, 50)
    s = size // 10
    draw.rectangle([x + 2*s, y + 2*s, x + 8*s, y + 8*s], outline=color, width=2)
    draw.line([x + 5*s, y + 3*s, x + 5*s, y + 7*s], fill=color, width=2)


def _draw_no_dry_clean(img: Image.Image, x: int, y: int, size: int = 45):
    _paste_icon(img, "no_dry_clean", x, y, size)


def _draw_text(draw: ImageDraw.Draw, font_path: str, text: str, x: int, y: int, size: int = 14) -> int:
    try:
        font = ImageFont.truetype(font_path, size)
    except Exception:
        font = ImageFont.load_default()
    draw.text((x, y), text, font=font, fill=(40, 40, 40))
    bbox = draw.textbbox((x, y), text, font=font)
    return y + (bbox[3] - bbox[1]) + 3


def _generate_image(data: Dict[str, Any], output_dir: Optional[Path] = None) -> tuple[Image.Image, Path]:
    width = int(data.get('width', 450))
    height = int(data.get('height', 600))
    bg_color = (248, 248, 248)

    pil_img = Image.new('RGB', (width, height), bg_color)
    draw = ImageDraw.Draw(pil_img)

    font_path = None
    for p in FONT_PATHS:
        if os.path.exists(p):
            font_path = p
            break

    y_offset = 25

    title = data.get("title", "水洗标")
    y_offset = _draw_text(draw, font_path, title, 25, y_offset, size=22)
    y_offset += 15

    if data.get("product_name"):
        y_offset = _draw_text(draw, font_path, f"品名：{data['product_name']}", 25, y_offset, size=13)
        y_offset += 8

    y_offset += 8
    draw.line([(20, y_offset), (width - 20, y_offset)], fill=(180, 180, 180), width=1)
    y_offset += 10

    icon_size = 45
    gap = 8
    x_start = 15
    y_offset += 3

    if data.get("wash_30", True):
        _draw_wash_30(pil_img, x_start, y_offset, icon_size)
        x_start += icon_size + gap
    if data.get("no_bleach", True):
        _draw_no_bleach(pil_img, x_start, y_offset, icon_size)
        x_start += icon_size + gap
    if data.get("line_dry", True):
        _draw_line_dry(pil_img, x_start, y_offset, icon_size)
        x_start += icon_size + gap
    if data.get("no_dry_clean", True):
        _draw_no_dry_clean(pil_img, x_start, y_offset, icon_size)

    y_offset += icon_size + 5
    y_offset += 8
    draw.line([(20, y_offset), (width - 20, y_offset)], fill=(180, 180, 180), width=1)
    y_offset += 8

    material_items = []
    if data.get("fabric"):
        material_items.append(("面料", data["fabric"]))
    if data.get("lining"):
        material_items.append(("里料", data["lining"]))
    if data.get("color"):
        material_items.append(("颜色", data["color"]))

    for label, value in material_items:
        line = f"{label}：{value}"
        y_offset = _draw_text(draw, font_path, line, 25, y_offset, size=13)
        y_offset += 3

    if y_offset < height - 80:
        y_offset += 15
        draw.line([(20, y_offset), (width - 20, y_offset)], fill=(180, 180, 180), width=1)
        y_offset += 12

    if data.get("size"):
        y_offset = _draw_text(draw, font_path, f"尺码：{data['size']}", 25, y_offset, size=13)
        y_offset += 3
    if data.get("standard"):
        y_offset = _draw_text(draw, font_path, f"执行标准：{data['standard']}", 25, y_offset, size=12)
        y_offset += 3
    if data.get("safety_level"):
        y_offset = _draw_text(draw, font_path, f"安全类别：{data['safety_level']}", 25, y_offset, size=12)
        y_offset += 3
    if data.get("wash_instruction"):
        y_offset = _draw_text(draw, font_path, f"洗涤说明：{data['wash_instruction']}", 25, y_offset, size=12)
        y_offset += 3
    if data.get("brand"):
        y_offset = _draw_text(draw, font_path, f"品牌：{data['brand']}", 25, y_offset, size=12)
        y_offset += 2
    if data.get("manufacturer"):
        y_offset = _draw_text(draw, font_path, f"经销商：{data['manufacturer']}", 25, y_offset, size=11)
        y_offset += 2
    if data.get("address"):
        y_offset = _draw_text(draw, font_path, f"地址：{data['address']}", 25, y_offset, size=11)

    draw.rectangle([5, 5, width - 6, height - 6], outline=(200, 200, 200), width=1)
    draw.rectangle([10, 10, width - 11, height - 11], outline=(220, 220, 220), width=1)

    out_dir = output_dir or _get_output_dir()
    filename = f"wash_label_{uuid.uuid4().hex[:8]}.png"
    filepath = out_dir / filename
    pil_img.save(str(filepath))

    return pil_img, filepath


def _match_template_by_strategy(title: str) -> tuple[Optional[Dict[str, Any]], str]:
    strategy = WashLabelStrategyDAO.get_strategy()
    strategy_chain = strategy.get("strategy_chain", [])
    if strategy_chain is None:
        strategy_chain = []

    if not strategy_chain:
        return None, f"策略链为空 (title={title})"

    for i, item in enumerate(strategy_chain):
        item_type = item.get("type", "")
        if item_type == "keyword":
            keywords = item.get("keywords", [])
            template_id = item.get("template_id")
            matched_kw = None
            for kw in keywords:
                if kw in title:
                    matched_kw = kw
                    break
            if matched_kw:
                tpl = WashLabelTemplateDAO.get_by_id(template_id)
                if tpl:
                    return tpl, f"匹配成功: keyword='{matched_kw}', template_id={template_id}"
                else:
                    return None, f"关键词'{matched_kw}'匹配到但模板ID={template_id}不存在"
            else:
                continue
        elif item_type == "fallback":
            template_id = item.get("template_id")
            tpl = WashLabelTemplateDAO.get_by_id(template_id)
            if tpl:
                return tpl, f"匹配成功: fallback, template_id={template_id}"
            else:
                return None, f"fallback匹配到但模板ID={template_id}不存在"

    return None, f"所有策略均未匹配 (title={title})"


def _generate_for_info_json(info_json_path: str) -> Optional[tuple[str, str]]:
    import logging
    logger = logging.getLogger(__name__)

    if not os.path.exists(info_json_path):
        logger.warning(f"[水洗标] 文件不存在: {info_json_path}")
        return None

    try:
        with open(info_json_path, "r", encoding="utf-8") as f:
            info_data = json.load(f)
    except Exception as e:
        logger.warning(f"[水洗标] 读取JSON失败 {info_json_path}: {e}")
        return None

    dom = info_data.get("dom", {})
    fabric_list = dom.get("fabric", [])
    title = info_data.get("title", "") or info_json_path

    template, match_reason = _match_template_by_strategy(title)
    if not template:
        logger.info(f"[水洗标] 未匹配到模板: {match_reason}, info_path={info_json_path}")
        return None

    fabric_text = _format_fabric_text(fabric_list)

    cached = WashLabelCacheDAO.get_by_key(template["id"], fabric_text)
    if cached:
        logger.info(f"[水洗标] 命中缓存: template_id={template['id']}, fabric={fabric_text}, path={cached['image_path']}")
        return cached["image_path"], f"{match_reason}, 命中缓存"

    output_dir = _get_output_dir()
    fabric_str = fabric_text if fabric_text else template.get("fabric", "")

    gen_data = {
        "width": template.get("width", 450),
        "height": template.get("height", 600),
        "title": template.get("title", ""),
        "product_name": template.get("product_name", ""),
        "fabric": fabric_str,
        "lining": template.get("lining", ""),
        "color": template.get("color", ""),
        "size": template.get("size", ""),
        "standard": template.get("standard", ""),
        "safety_level": template.get("safety_level", ""),
        "wash_instruction": template.get("wash_instruction", ""),
        "brand": template.get("brand", ""),
        "manufacturer": template.get("manufacturer", ""),
        "address": template.get("address", ""),
        "wash_30": template.get("wash_30", True),
        "no_bleach": template.get("no_bleach", True),
        "line_dry": template.get("line_dry", True),
        "no_dry_clean": template.get("no_dry_clean", True),
    }

    _, filepath = _generate_image(gen_data, output_dir)
    image_path = str(filepath)

    WashLabelCacheDAO.create(template["id"], fabric_text, image_path)
    logger.info(f"[水洗标] 新生成图片: template_id={template['id']}, fabric={fabric_text}, path={image_path}")

    info_data["wash_label_image"] = image_path
    try:
        with open(info_json_path, "w", encoding="utf-8") as f:
            json.dump(info_data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    return image_path, f"{match_reason}, 新生成图片"


def generate_wash_label_for_folder(folder_path: str, scrape_url: str = "") -> bool:
    """Generate wash label for a scraped folder. Returns True if successful, False otherwise.

    On failure, records a scrape_warning with the URL for retry.
    """
    import logging
    logger = logging.getLogger(__name__)

    info_json_path = os.path.join(folder_path, "info.json")
    if not os.path.exists(info_json_path):
        logger.warning(f"[水洗标] 文件不存在: {info_json_path}")
        _record_wash_label_warning(scrape_url, f"文件不存在: {info_json_path}", info_json_path)
        return False

    try:
        with open(info_json_path, "r", encoding="utf-8") as f:
            info_data = json.load(f)
    except Exception as e:
        logger.warning(f"[水洗标] 读取JSON失败 {info_json_path}: {e}")
        _record_wash_label_warning(scrape_url, f"读取JSON失败: {e}", info_json_path)
        return False

    title = info_data.get("title", "") or info_json_path
    template, match_reason = _match_template_by_strategy(title)
    if not template:
        logger.info(f"[水洗标] 未匹配到模板: {match_reason}, info_path={info_json_path}")
        _record_wash_label_warning(scrape_url, f"未匹配到模板: {match_reason}", info_json_path)
        return False

    dom = info_data.get("dom", {})
    fabric_list = dom.get("fabric", [])
    fabric_text = _format_fabric_text(fabric_list)

    cached = WashLabelCacheDAO.get_by_key(template["id"], fabric_text)
    if cached:
        logger.info(f"[水洗标] 命中缓存: template_id={template['id']}, fabric={fabric_text}, path={cached['image_path']}")
        info_data["wash_label_image"] = cached["image_path"]
        try:
            with open(info_json_path, "w", encoding="utf-8") as f:
                json.dump(info_data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return True

    output_dir = _get_output_dir()
    fabric_str = fabric_text if fabric_text else template.get("fabric", "")

    gen_data = {
        "width": template.get("width", 450),
        "height": template.get("height", 600),
        "title": template.get("title", ""),
        "product_name": template.get("product_name", ""),
        "fabric": fabric_str,
        "lining": template.get("lining", ""),
        "color": template.get("color", ""),
        "size": template.get("size", ""),
        "standard": template.get("standard", ""),
        "safety_level": template.get("safety_level", ""),
        "wash_instruction": template.get("wash_instruction", ""),
        "brand": template.get("brand", ""),
        "manufacturer": template.get("manufacturer", ""),
        "address": template.get("address", ""),
        "wash_30": template.get("wash_30", True),
        "no_bleach": template.get("no_bleach", True),
        "line_dry": template.get("line_dry", True),
        "no_dry_clean": template.get("no_dry_clean", True),
    }

    try:
        _, filepath = _generate_image(gen_data, output_dir)
        image_path = str(filepath)
    except Exception as e:
        logger.warning(f"[水洗标] 生成图片失败: {e}")
        _record_wash_label_warning(scrape_url, f"生成图片失败: {e}", info_json_path)
        return False

    WashLabelCacheDAO.create(template["id"], fabric_text, image_path)
    logger.info(f"[水洗标] 新生成图片: template_id={template['id']}, fabric={fabric_text}, path={image_path}")

    info_data["wash_label_image"] = image_path
    try:
        with open(info_json_path, "w", encoding="utf-8") as f:
            json.dump(info_data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    return True


def _record_wash_label_warning(scrape_url: str, reason: str, json_path: str):
    """Record wash label failure to scrape_warnings table for retry."""
    try:
        from database import ScrapeWarningDAO
        title = ""
        try:
            if json_path and os.path.exists(json_path):
                with open(json_path, "r", encoding="utf-8") as f:
                    info = json.load(f)
                    title = info.get("title", "")
        except Exception:
            pass
        ScrapeWarningDAO.add(
            source="scrape",
            category="wash_label",
            code="WASH_LABEL_FAILED",
            message=f"水洗标生成失败: {reason}",
            url=scrape_url,
            json_path=json_path,
            title=title,
        )
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"[水洗标] 已记录告警: url={scrape_url}, reason={reason}")
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"[水洗标] 记录告警失败: {e}")


class WashLabelTemplateRequest(BaseModel):
    name: str
    width: int = 450
    height: int = 600
    title: str = ""
    product_name: str = ""
    fabric: str = ""
    lining: str = ""
    color: str = ""
    size: str = ""
    standard: str = ""
    safety_level: str = ""
    wash_instruction: str = ""
    brand: str = ""
    manufacturer: str = ""
    address: str = ""
    wash_30: bool = True
    no_bleach: bool = True
    line_dry: bool = True
    no_dry_clean: bool = True


class WashLabelGenerateRequest(BaseModel):
    width: int = 450
    height: int = 600
    title: str = ""
    product_name: str = ""
    fabric: str = ""
    lining: str = ""
    color: str = ""
    size: str = ""
    standard: str = ""
    safety_level: str = ""
    wash_instruction: str = ""
    brand: str = ""
    manufacturer: str = ""
    address: str = ""
    wash_30: bool = True
    no_bleach: bool = True
    line_dry: bool = True
    no_dry_clean: bool = True


class WashLabelGenerateWithFabricRequest(BaseModel):
    template_id: int
    fabric_list: List[Dict[str, Any]] = []
    product_name: str = ""
    size: str = ""


class StrategyRequest(BaseModel):
    output_dir: str = "uploads/wash_labels"
    strategy_chain: List[Dict[str, Any]] = []


@router.get("/templates")
async def list_templates():
    templates = WashLabelTemplateDAO.list_all()
    return {"success": True, "templates": templates}


@router.post("/templates")
async def create_template(req: WashLabelTemplateRequest):
    existing = WashLabelTemplateDAO.get_by_name(req.name)
    if existing:
        raise HTTPException(status_code=400, detail=f"模板名称「{req.name}」已存在")
    data = req.model_dump()
    template = WashLabelTemplateDAO.create(data)
    return {"success": True, "template": template}


@router.put("/templates/{template_id}")
async def update_template(template_id: int, req: WashLabelTemplateRequest):
    existing = WashLabelTemplateDAO.get_by_id(template_id)
    if not existing:
        raise HTTPException(status_code=404, detail="模板不存在")
    data = req.model_dump()
    template = WashLabelTemplateDAO.update(template_id, data)
    return {"success": True, "template": template}


@router.delete("/templates/{template_id}")
async def delete_template(template_id: int):
    existing = WashLabelTemplateDAO.get_by_id(template_id)
    if not existing:
        raise HTTPException(status_code=404, detail="模板不存在")
    WashLabelTemplateDAO.delete(template_id)
    return {"success": True}


@router.post("/generate")
async def generate_label(req: WashLabelGenerateRequest):
    data = req.model_dump()
    _, filepath = _generate_image(data)
    return {"success": True, "path": f"/api/wash-label/images/{filepath.name}"}


@router.post("/generate-with-fabric")
async def generate_with_fabric(req: WashLabelGenerateWithFabricRequest):
    template = WashLabelTemplateDAO.get_by_id(req.template_id)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")

    fabric_text = _format_fabric_text(req.fabric_list)

    cached = WashLabelCacheDAO.get_by_key(req.template_id, fabric_text)
    if cached:
        return {"success": True, "path": cached["image_path"], "cached": True}

    output_dir = _get_output_dir()
    gen_data = {
        "width": template.get("width", 450),
        "height": template.get("height", 600),
        "title": template.get("title", ""),
        "product_name": req.product_name or template.get("product_name", ""),
        "fabric": fabric_text if fabric_text else template.get("fabric", ""),
        "lining": template.get("lining", ""),
        "color": template.get("color", ""),
        "size": req.size or template.get("size", ""),
        "standard": template.get("standard", ""),
        "safety_level": template.get("safety_level", ""),
        "wash_instruction": template.get("wash_instruction", ""),
        "brand": template.get("brand", ""),
        "manufacturer": template.get("manufacturer", ""),
        "address": template.get("address", ""),
        "wash_30": template.get("wash_30", True),
        "no_bleach": template.get("no_bleach", True),
        "line_dry": template.get("line_dry", True),
        "no_dry_clean": template.get("no_dry_clean", True),
    }

    _, filepath = _generate_image(gen_data, output_dir)
    image_path = str(filepath)

    WashLabelCacheDAO.create(req.template_id, fabric_text, image_path)

    return {"success": True, "path": image_path, "cached": False}


@router.get("/strategy")
async def get_strategy():
    strategy = WashLabelStrategyDAO.get_strategy()
    return {"success": True, "strategy": strategy}


@router.put("/strategy")
async def update_strategy(req: StrategyRequest):
    import logging
    logger = logging.getLogger(__name__)
    strategy_data = req.model_dump()
    logger.info(f"[水洗标] 保存策略: {strategy_data}")
    saved = WashLabelStrategyDAO.save_strategy(
        output_dir=strategy_data.get("output_dir", "uploads/wash_labels"),
        strategy_chain=strategy_data.get("strategy_chain", [])
    )
    logger.info(f"[水洗标] 保存后读取验证: {saved}")
    return {"success": True, "strategy": saved}


@router.get("/cache")
async def list_cache():
    items = WashLabelCacheDAO.list_all()
    return {"success": True, "cache": items}


@router.delete("/cache/{cache_id}")
async def delete_cache(cache_id: int):
    WashLabelCacheDAO.delete(cache_id)
    return {"success": True}


@router.delete("/cache")
async def clear_cache():
    items = WashLabelCacheDAO.list_all()
    deleted_files = 0
    deleted_db = 0
    for item in items:
        image_path = item.get("image_path", "")
        if image_path and os.path.exists(image_path):
            try:
                os.remove(image_path)
                deleted_files += 1
            except Exception:
                pass
    WashLabelCacheDAO.clear()
    return {"success": True, "deleted_files": deleted_files}


@router.post("/batch-regenerate")
async def batch_regenerate(request: dict):
    """Batch regenerate wash labels for all info.json files in a directory.

    Scans all subdirectories for info.json, generates wash label, and updates the file.
    Returns count of success/failure.
    """
    import logging
    logger = logging.getLogger(__name__)

    base_dir = request.get("base_dir", "")
    if not base_dir or not os.path.isdir(base_dir):
        return {"success": False, "message": "目录不存在或未指定"}

    success_count = 0
    fail_count = 0
    skipped_count = 0
    results = []

    for entry in os.scandir(base_dir):
        if not entry.is_dir():
            continue
        info_json_path = os.path.join(entry.path, "info.json")
        if not os.path.exists(info_json_path):
            skipped_count += 1
            continue

        try:
            folder_path = entry.path
            result = generate_wash_label_for_folder(folder_path, "")
            if result:
                success_count += 1
                results.append({"folder": folder_path, "status": "success"})
            else:
                fail_count += 1
                results.append({"folder": folder_path, "status": "failed"})
        except Exception as e:
            fail_count += 1
            results.append({"folder": folder_path, "status": "error", "message": str(e)})
            logger.warning(f"[批量生成] 失败 {folder_path}: {e}")

    return {
        "success": True,
        "success_count": success_count,
        "fail_count": fail_count,
        "skipped_count": skipped_count,
        "total": success_count + fail_count,
        "results": results
    }


@router.get("/images/{filename}")
async def get_image(filename: str):
    output_dir = _get_output_dir()
    filepath = output_dir / filename
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="图片不存在")
    return FileResponse(str(filepath))


@router.get("/icons/{icon_name}")
async def get_icon(icon_name: str):
    icon_path = ICON_DIR / f"{icon_name}.png"
    if not icon_path.exists():
        raise HTTPException(status_code=404, detail="图标不存在")
    return FileResponse(str(icon_path))


@router.post("/select-output-dir")
async def select_output_dir():
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    folder = filedialog.askdirectory(title="选择水洗标输出目录")
    root.destroy()
    if folder:
        return {"success": True, "path": folder}
    return {"success": False, "path": ""}
