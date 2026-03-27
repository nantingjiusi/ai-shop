from typing import Optional
from fastapi import APIRouter, Query
from pydantic import BaseModel
from knowledge import knowledge_manager, knowledge_category_manager


router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


class NoteRequest(BaseModel):
    title: str = ""
    content: str = ""
    category: str = ""
    tags: str = ""
    is_pinned: bool = False


class CategoryRequest(BaseModel):
    name: str
    color: str = "#3b82f6"
    sort_order: int = 0


@router.get("/notes")
async def list_notes(
    category: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
):
    notes = knowledge_manager.list_notes(category=category, keyword=keyword)
    categories = knowledge_category_manager.list_categories()
    return {"success": True, "notes": notes, "categories": categories}


@router.get("/notes/{note_id}")
async def get_note(note_id: int):
    note = knowledge_manager.get_note(note_id)
    if not note:
        return {"success": False, "error": "Note not found"}
    return {"success": True, "note": note}


@router.post("/notes")
async def create_note(req: NoteRequest):
    data = req.model_dump()
    note = knowledge_manager.create_note(data)
    return {"success": True, "note": note}


@router.put("/notes/{note_id}")
async def update_note(note_id: int, req: NoteRequest):
    data = req.model_dump()
    note = knowledge_manager.update_note(note_id, data)
    if not note:
        return {"success": False, "error": "Note not found"}
    return {"success": True, "note": note}


@router.delete("/notes/{note_id}")
async def delete_note(note_id: int):
    knowledge_manager.delete_note(note_id)
    return {"success": True}


@router.post("/notes/{note_id}/pin")
async def toggle_pin(note_id: int):
    note = knowledge_manager.toggle_pin(note_id)
    if not note:
        return {"success": False, "error": "Note not found"}
    return {"success": True, "note": note}


@router.get("/notes/{note_id}/export")
async def export_note(note_id: int):
    result = knowledge_manager.export_note(note_id)
    if not result:
        return {"success": False, "error": "Note not found"}
    return {"success": True, **result}


@router.get("/categories")
async def list_categories():
    categories = knowledge_category_manager.list_categories()
    return {"success": True, "categories": categories}


@router.post("/categories")
async def create_category(req: CategoryRequest):
    data = req.model_dump()
    category = knowledge_category_manager.create_category(data)
    return {"success": True, "category": category}


@router.put("/categories/{category_id}")
async def update_category(category_id: int, req: CategoryRequest):
    data = req.model_dump()
    category = knowledge_category_manager.update_category(category_id, data)
    if not category:
        return {"success": False, "error": "Category not found"}
    return {"success": True, "category": category}


@router.delete("/categories/{category_id}")
async def delete_category(category_id: int):
    knowledge_category_manager.delete_category(category_id)
    return {"success": True}
