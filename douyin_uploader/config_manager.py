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
        """从数据库加载配置"""
        self.config = ConfigDAO.get_all()
    
    def save_config(self, config=None):
        """保存配置到数据库"""
        if config:
            for key, value in config.items():
                ConfigDAO.set(key, value)
            self.config = config
    
    def get(self, key, default=None):
        """获取配置值（支持点号分隔的嵌套键）"""
        # 首先尝试从数据库获取
        keys = key.split('.')
        
        # 尝试直接获取完整键名
        value = ConfigDAO.get(key)
        if value is not None:
            return value
        
        # 尝试获取嵌套值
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
        """设置配置值（支持点号分隔的嵌套键）"""
        keys = key.split('.')
        
        # 更新内存中的配置
        config = self.config
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        config[keys[-1]] = value
        
        # 保存到数据库
        ConfigDAO.set(key, value)
    
    def get_price_strategy(self):
        """获取价格策略"""
        strategy = self.get('price_strategy', {})
        return {
            'percentage': strategy.get('percentage', 0),
            'fixed': strategy.get('fixed', 0),
            'min_profit': strategy.get('min_profit', 0)
        }
    
    def calculate_price(self, original_price):
        """根据策略计算价格"""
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
