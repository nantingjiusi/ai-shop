from typing import Dict, List, Any, Optional
from database import ShopDetailDAO, ShopContactDAO


class ShopDetailsManager:
    """Business logic for shop details."""

    @staticmethod
    def get_details(shop_id: str) -> Optional[Dict[str, Any]]:
        """Get shop details by shop_id."""
        return ShopDetailDAO.get(shop_id)

    @staticmethod
    def save_details(shop_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Save shop details (upsert)."""
        return ShopDetailDAO.upsert(shop_id, data)

    @staticmethod
    def delete_details(shop_id: str) -> bool:
        """Delete shop details."""
        ShopContactDAO.delete_by_shop(shop_id)
        ShopDetailDAO.delete(shop_id)
        return True


class ShopContactsManager:
    """Business logic for shop contacts."""

    @staticmethod
    def list_contacts(shop_id: str) -> List[Dict[str, Any]]:
        """List all contacts for a shop."""
        return ShopContactDAO.list_by_shop(shop_id)

    @staticmethod
    def get_contact(contact_id: int) -> Optional[Dict[str, Any]]:
        """Get a single contact."""
        return ShopContactDAO.get(contact_id)

    @staticmethod
    def create_contact(data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new contact."""
        return ShopContactDAO.create(data)

    @staticmethod
    def update_contact(contact_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update an existing contact."""
        return ShopContactDAO.update(contact_id, data)

    @staticmethod
    def delete_contact(contact_id: int) -> bool:
        """Delete a contact."""
        return ShopContactDAO.delete(contact_id)

    @staticmethod
    def count_by_type(shop_id: str) -> Dict[str, int]:
        """Get contact count grouped by type."""
        return ShopContactDAO.count_by_type(shop_id)

    @staticmethod
    def get_contact_summary(shop_id: str) -> Dict[str, Any]:
        """Get contact summary with counts by type."""
        counts = ShopContactDAO.count_by_type(shop_id)
        contact_type_map = {
            'mobile': '📱',
            'phone': '📞',
            'qq': '💬',
            'qq_group': '👥',
            'wechat_id': '微',
            'wechat_qr': '二维码',
            'email': '📧',
            'address': '📍',
            'business_address': '🏢',
            'other': '📌',
        }
        return {
            'total': sum(counts.values()),
            'by_type': {k: {'count': v, 'icon': contact_type_map.get(k, '📌')} for k, v in counts.items()},
        }


shop_details_manager = ShopDetailsManager()
shop_contacts_manager = ShopContactsManager()
