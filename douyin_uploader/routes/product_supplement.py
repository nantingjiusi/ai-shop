import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from database import ProcessedTaskDAO, SizeChartSupplementDAO

router = APIRouter(prefix="/api/product-supplement", tags=["product-supplement"])


class AddSizeChartRequest(BaseModel):
    size_chart_path: str
    task_ids: List[str]


@router.get("/failed-tasks")
async def get_failed_tasks_for_supplement():
    from main import get_task_queue

    manager = get_task_queue()
    failed_tasks = manager.get_failed_tasks()
    supplemented_ids = SizeChartSupplementDAO.get_supplemented_task_ids()

    normalized_tasks = []
    for task in failed_tasks:
        item = dict(task)
        error = item.get("error", "")
        first_line = (error or "").strip().split("\n")[0] if error else "未知错误"
        item["category"] = first_line[:50] if len(first_line) > 50 else first_line

        shop_name = item.get("shop_name", "")
        sku = item.get("sku", "")
        item["has_successful_sku"] = ProcessedTaskDAO.has_successful_sku(shop_name, sku) if shop_name and sku else False
        item["is_supplemented"] = item["task_id"] in supplemented_ids

        json_path = item.get("json_path", "")
        if not json_path:
            folder_path = item.get("folder_path", "")
            if folder_path:
                json_path = os.path.join(folder_path, "info.json")
        detail_images = []
        if json_path and os.path.exists(json_path):
            try:
                with open(json_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                images = data.get("images", {}) if isinstance(data.get("images"), dict) else {}
                detail = images.get("detail", []) if isinstance(images.get("detail"), list) else []
                for img in detail:
                    if isinstance(img, dict) and img.get("path"):
                        detail_images.append(img.get("path"))
                    elif isinstance(img, str):
                        detail_images.append(img)
            except Exception:
                pass

        item["detail_images"] = detail_images
        item["detail_count"] = len(detail_images)
        normalized_tasks.append(item)

    return {"success": True, "tasks": normalized_tasks}


@router.post("/add-size-chart")
async def add_size_chart(request: AddSizeChartRequest):
    from main import get_task_queue

    if not request.size_chart_path:
        raise HTTPException(status_code=400, detail="size_chart_path is required")
    if not request.task_ids:
        raise HTTPException(status_code=400, detail="task_ids is required")

    size_chart_path = Path(request.size_chart_path).resolve()
    if not size_chart_path.exists():
        raise HTTPException(status_code=404, detail="尺码图文件不存在")

    size_chart_str = str(size_chart_path)

    manager = get_task_queue()
    results = []
    updated_count = 0

    for task_id in request.task_ids:
        task = manager.get_task(task_id)
        if not task:
            results.append({
                "task_id": task_id,
                "success": False,
                "error": "任务不存在"
            })
            continue

        json_path = task.get("json_path", "")
        if not json_path:
            folder_path = task.get("folder_path", "")
            if folder_path:
                json_path = os.path.join(folder_path, "info.json")

        if not json_path or not os.path.exists(json_path):
            results.append({
                "task_id": task_id,
                "json_path": json_path,
                "success": False,
                "error": "JSON文件不存在"
            })
            continue

        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            if "images" not in data:
                data["images"] = {}
            if not isinstance(data["images"], dict):
                data["images"] = {"detail": []}

            if "detail" not in data["images"]:
                data["images"]["detail"] = []
            if not isinstance(data["images"]["detail"], list):
                data["images"]["detail"] = []

            new_detail_item = {"path": size_chart_str}
            data["images"]["detail"].insert(0, new_detail_item)

            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            SizeChartSupplementDAO.add_supplement(task_id, json_path, size_chart_str)

            results.append({
                "task_id": task_id,
                "json_path": json_path,
                "success": True
            })
            updated_count += 1

        except Exception as e:
            results.append({
                "task_id": task_id,
                "json_path": json_path,
                "success": False,
                "error": str(e)
            })

    return {
        "success": True,
        "updated_count": updated_count,
        "results": results
    }
