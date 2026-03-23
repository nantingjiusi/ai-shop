import json
from pathlib import Path

from database import ConfigDAO

CONFIG_FILE = Path(__file__).parent / "config.json"


class ConfigManager:
    def __init__(self):
        self.config = {}
        self._load_config()

    def _load_config(self):
        """从数据库加载配置。"""
        raw_config = ConfigDAO.get_all()
        nested_config = {}

        for key, value in raw_config.items():
            if "." not in key:
                nested_config[key] = value
                continue

            current = nested_config
            parts = key.split(".")
            for part in parts[:-1]:
                if part not in current or not isinstance(current[part], dict):
                    current[part] = {}
                current = current[part]
            current[parts[-1]] = value

        self.config = nested_config

    def save_config(self, config=None):
        """保存配置到数据库。"""
        if config:
            for key, value in config.items():
                ConfigDAO.set(key, value)
            self.config = config

    def get(self, key, default=None):
        """优先从数据库读取配置，再从内存兜底。"""
        value = ConfigDAO.get(key)
        if value is not None:
            return value

        current = self.config
        for part in key.split("."):
            if not isinstance(current, dict):
                return default
            current = current.get(part)
            if current is None:
                return default
        return current

    def set(self, key, value):
        """设置配置并同步写入数据库。"""
        current = self.config
        parts = key.split(".")
        for part in parts[:-1]:
            if part not in current or not isinstance(current[part], dict):
                current[part] = {}
            current = current[part]
        current[parts[-1]] = value
        ConfigDAO.set(key, value)

    def get_price_strategy(self):
        """兼容旧的单一定价策略配置。"""
        strategy = self.get("price_strategy", {})
        return {
            "percentage": strategy.get("percentage", 0),
            "fixed": strategy.get("fixed", 0),
            "min_profit": strategy.get("min_profit", 0),
        }

    def normalize_price_strategy(self, strategy=None):
        """统一定价策略字段。"""
        raw = strategy or self.get_price_strategy()
        return {
            "id": raw.get("id"),
            "name": raw.get("name", ""),
            "percentage": float(raw.get("percentage", 0) or 0),
            "fixed_fee": float(raw.get("fixed_fee", raw.get("fixed", 0)) or 0),
            "min_profit": float(raw.get("min_profit", 0) or 0),
        }

    def calculate_price(self, original_price, strategy=None):
        """根据定价策略计算售价。"""
        normalized = self.normalize_price_strategy(strategy)
        original = float(original_price or 0)
        new_price = original * (1 + normalized["percentage"] / 100) + normalized["fixed_fee"]

        if normalized["min_profit"] > 0 and new_price - original < normalized["min_profit"]:
            new_price = original + normalized["min_profit"]

        return round(new_price, 2)


config_manager = ConfigManager()
