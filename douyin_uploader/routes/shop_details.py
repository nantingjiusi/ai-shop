from typing import Dict, Any, Optional
from fastapi import APIRouter
from pydantic import BaseModel
from shop_details import shop_details_manager, shop_contacts_manager


router = APIRouter(prefix="/api", tags=["shop_details"])


class ShopDetailsRequest(BaseModel):
    salesperson: Optional[str] = ""
    min_order: Optional[str] = ""
    shipping_type: Optional[str] = ""
    payment_type: Optional[str] = ""
    rating: Optional[int] = 0
    last_contact_at: Optional[str] = ""
    contract_start: Optional[str] = ""
    contract_end: Optional[str] = ""
    logo_image: Optional[str] = ""
    remarks: Optional[str] = ""


class ShopContactRequest(BaseModel):
    shop_id: str
    contact_type: str
    contact_value: Optional[str] = ""
    contact_image: Optional[str] = ""
    contact_name: Optional[str] = ""
    contact_position: Optional[str] = ""
    is_primary: Optional[bool] = False
    is_valid: Optional[bool] = True


@router.get("/shop-details/{shop_id}")
async def get_shop_details(shop_id: str):
    details = shop_details_manager.get_details(shop_id)
    return {"success": True, "data": details}


@router.put("/shop-details/{shop_id}")
async def save_shop_details(shop_id: str, req: ShopDetailsRequest):
    data = req.model_dump()
    result = shop_details_manager.save_details(shop_id, data)
    return {"success": True, "data": result}


@router.get("/shop-contacts/{shop_id}")
async def list_shop_contacts(shop_id: str):
    contacts = shop_contacts_manager.list_contacts(shop_id)
    summary = shop_contacts_manager.get_contact_summary(shop_id)
    return {"success": True, "contacts": contacts, "summary": summary}


@router.post("/shop-contacts")
async def create_shop_contact(req: ShopContactRequest):
    data = req.model_dump()
    contact = shop_contacts_manager.create_contact(data)
    return {"success": True, "contact": contact}


@router.put("/shop-contacts/{contact_id}")
async def update_shop_contact(contact_id: int, req: ShopContactRequest):
    data = req.model_dump()
    contact = shop_contacts_manager.update_contact(contact_id, data)
    return {"success": True, "contact": contact}


@router.delete("/shop-contacts/{contact_id}")
async def delete_shop_contact(contact_id: int):
    shop_contacts_manager.delete_contact(contact_id)
    return {"success": True}


@router.get("/shop-contacts/{shop_id}/summary")
async def get_contact_summary(shop_id: str):
    summary = shop_contacts_manager.get_contact_summary(shop_id)
    return {"success": True, "summary": summary}
