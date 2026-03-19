from typing import Dict, List, Any, Optional
import uuid
from config_manager import config_manager


class ShopManager:
    def _normalize_profiles(self, profiles: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        if not profiles:
            return {}
        # 兼容旧结构：key 为 shop_name
        normalized = {}
        changed = False
        for key, val in profiles.items():
            if not isinstance(val, dict):
                continue
            shop_id = val.get("shop_id")
            shop_name = val.get("shop_name") or key
            if not shop_id:
                shop_id = str(uuid.uuid4())
                changed = True
            item = {
                "shop_id": shop_id,
                "shop_name": shop_name,
                "extra_prompt": val.get("extra_prompt", ""),
                "title_prompt": val.get("title_prompt", val.get("extra_prompt", "")),
                "require_menswear": bool(val.get("require_menswear", False)),
                "required_keywords": val.get("required_keywords", []) or [],
                "attributes": val.get("attributes", []) or [],
                "remove_attribute_keys": val.get("remove_attribute_keys", []) or [],
                "attribute_key_mappings": val.get("attribute_key_mappings", []) or [],
                "title_source_configs": val.get("title_source_configs", []) or []
            }
            normalized[shop_id] = item
            if key != shop_id:
                changed = True
        if changed:
            self.save_profiles(normalized)
        return normalized

    def get_profiles(self) -> Dict[str, Dict[str, Any]]:
        raw = config_manager.get("shop_profiles", {}) or {}
        return self._normalize_profiles(raw)

    def save_profiles(self, profiles: Dict[str, Dict[str, Any]]) -> None:
        config_manager.set("shop_profiles", profiles)

    def upsert_profile(self, shop_name: str, data: Dict[str, Any], shop_id: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        profiles = self.get_profiles()
        if shop_id and shop_id in profiles:
            pid = shop_id
        else:
            pid = shop_id or str(uuid.uuid4())
        profiles[pid] = {
            "shop_id": pid,
            "shop_name": shop_name,
            "extra_prompt": data.get("extra_prompt", ""),
            "title_prompt": data.get("title_prompt", data.get("extra_prompt", "")),
            "require_menswear": bool(data.get("require_menswear", False)),
            "required_keywords": data.get("required_keywords", []) or [],
            "attributes": data.get("attributes", []) or [],
            "remove_attribute_keys": data.get("remove_attribute_keys", []) or [],
            "attribute_key_mappings": data.get("attribute_key_mappings", []) or [],
            "title_source_configs": data.get("title_source_configs", []) or []
        }
        self.save_profiles(profiles)
        return profiles

    def delete_profile(self, shop_id: str) -> Dict[str, Dict[str, Any]]:
        profiles = self.get_profiles()
        if shop_id in profiles:
            del profiles[shop_id]
            self.save_profiles(profiles)
        return profiles

    def match_profile(self, shop_name: str) -> Dict[str, Any]:
        profiles = self.get_profiles()
        if not shop_name:
            return {}
        for _, p in profiles.items():
            if p.get("shop_name") == shop_name:
                return p
        return {}

    def match_profile_by_id(self, shop_id: str) -> Dict[str, Any]:
        profiles = self.get_profiles()
        if not shop_id:
            return {}
        return profiles.get(shop_id, {}) or {}


shop_manager = ShopManager()
