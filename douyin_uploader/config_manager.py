import json
import os
from pathlib import Path

CONFIG_FILE = Path(__file__).parent / "config.json"

class ConfigManager:
    def __init__(self):
        self.config = self._load_config()
    
    def _load_config(self):
        if not CONFIG_FILE.exists():
            return {}
        try:
            with open(CONFIG_FILE, 'rb') as f:
                raw = f.read()
            if raw.startswith(b"\xef\xbb\xbf"):
                raw = raw[3:]
                with open(CONFIG_FILE, 'wb') as f:
                    f.write(raw)
            text = raw.decode('utf-8')
            return json.loads(text)
        except Exception:
            return {}
    
    def save_config(self, config=None):
        if config:
            self.config = config
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)
    
    def get(self, key, default=None):
        keys = key.split('.')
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
        keys = key.split('.')
        config = self.config
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        config[keys[-1]] = value
        self.save_config()
    
    def get_price_strategy(self):
        strategy = self.get('price_strategy', {})
        return {
            'percentage': strategy.get('percentage', 0),
            'fixed': strategy.get('fixed', 0),
            'min_profit': strategy.get('min_profit', 0)
        }
    
    def calculate_price(self, original_price):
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



