#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""水洗标 API"""

import os
import uuid
from pathlib import Path
from typing import Optional, List, Dict, Any

import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from PIL import Image, ImageDraw, ImageFont

from database import WashLabelTemplateDAO

router = APIRouter(prefix="/api/wash-label", tags=["wash_label"])

ICON_DIR = Path(__file__).parent.parent.parent / "image"
OUTPUT_DIR = Path(__file__).parent.parent / "uploads" / "wash_labels"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FONT_PATHS = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/simsun.ttc",
]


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


def _draw_tumble_dry(img: Image.Image, x: int, y: int, size: int = 45):
    draw = ImageDraw.Draw(img)
    color = (50, 50, 50)
    s = size // 10
    draw.rectangle([x + 2*s, y + 2*s, x + 8*s, y + 8*s], outline=color, width=2)
    draw.ellipse([x + 3*s, y + 3*s, x + 7*s, y + 7*s], outline=color, width=2)


def _draw_iron_low(img: Image.Image, x: int, y: int, size: int = 45):
    draw = ImageDraw.Draw(img)
    color = (50, 50, 50)
    s = size // 10
    pts = [(x + 2*s, y + 8*s), (x + 8*s, y + 8*s), (x + 9*s, y + 2*s),
           (x + 6*s, y + 2*s), (x + 5*s, y + 5*s), (x + 2*s, y + 5*s)]
    draw.polygon(pts, outline=color, fill=(255, 255, 255))
    draw.ellipse([x + 3*s, y + 3*s, x + 4*s, y + 4*s], fill=color)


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


def _generate_image(data: Dict[str, Any]) -> Image.Image:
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

    return pil_img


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
    pil_img = _generate_image(data)
    filename = f"wash_label_{uuid.uuid4().hex[:8]}.png"
    filepath = OUTPUT_DIR / filename
    pil_img.save(str(filepath))
    return {"success": True, "path": f"/api/wash-label/images/{filename}"}


@router.get("/images/{filename}")
async def get_image(filename: str):
    filepath = OUTPUT_DIR / filename
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="图片不存在")
    return FileResponse(str(filepath))


@router.get("/icons/{icon_name}")
async def get_icon(icon_name: str):
    icon_path = ICON_DIR / f"{icon_name}.png"
    if not icon_path.exists():
        raise HTTPException(status_code=404, detail="图标不存在")
    return FileResponse(str(icon_path))
