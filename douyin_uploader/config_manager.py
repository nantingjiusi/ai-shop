import json
import os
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
            if '.' not in key:
                nested_config[key] = value
                continue

            current = nested_config
            parts = key.split('.')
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
        """获取配置，优先读取数据库，再从内存嵌套配置中兜底。"""
        keys = key.split('.')

        value = ConfigDAO.get(key)
        if value is not None:
            return value

        value = self.config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default
            if value is None:
                return default
        return value

    def set(self, key, value):
        """设置配置，并同步写入数据库。"""
        keys = key.split('.')

        config = self.config
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        config[keys[-1]] = value

        ConfigDAO.set(key, value)

    def get_price_strategy(self):
        """获取价格策略。"""
        strategy = self.get('price_strategy', {})
        return {
            'percentage': strategy.get('percentage', 0),
            'fixed': strategy.get('fixed', 0),
            'min_profit': strategy.get('min_profit', 0)
        }

    def calculate_price(self, original_price):
        """根据价格策略计算售价。"""
        strategy = self.get_price_strategy()
        percentage = strategy['percentage']
        fixed = strategy['fixed']
        min_profit = strategy['min_profit']

        original = float(original_price)
        new_price = original * (1 + percentage / 100) + fixed

        if min_profit > 0 and new_price - original < min_profit:
            new_price = original + min_profit

        return round(new_price, 2)

config_manager = ConfigManager()
