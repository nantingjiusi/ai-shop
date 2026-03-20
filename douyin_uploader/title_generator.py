import re
from typing import Any, Dict, List, Optional, Tuple
from config_manager import config_manager

try:
    from volcenginesdkarkruntime import Ark
    SDK_AVAILABLE = True
except ImportError:
    SDK_AVAILABLE = False


DEFAULT_PROMPT_TEMPLATE = """你是一个电商标题优化专家。请根据以下商品信息，为商品生成一个30字以内的吸引人的抖音商品标题。

要求：
1. 标题不超过30个字
2. 必须包含商品类型（如：{product_types}等）
3. 包含商品核心卖点（面料、款式、功能等）
4. 语言简洁有力，适合抖音风格
5. 不要出现品牌名、旗舰店等违规词
6. 直接输出标题，不要有任何解释

商品信息来源：
{source_text}

商品价格：{price}
可选尺码：{sizes}
商家补充要求：{shop_prompt}"""

DEFAULT_TITLE_SOURCE_CONFIGS = [
    {"id": "title", "label": "标题", "enabled": True, "path": "title"},
    {"id": "main_text", "label": "主图文字", "enabled": True, "path": "images.main[].text_cn"},
    {"id": "detail_text", "label": "详情图文字", "enabled": True, "path": "images.detail[].text_cn"},
    {"id": "attributes", "label": "属性", "enabled": True, "path": "dom.attributes[]"},
]


class DoubanAPIError(Exception):
    """豆包 API 调用异常。"""


class DoubanTitleGenerator:
    PRODUCT_TYPES = [
        '牛仔裤', '休闲裤', '运动裤', '工装裤', '阔腿裤', '铅笔裤', '直筒裤',
        '衬衫', 'T恤', 'POLO衫', '卫衣', '毛衣', '针织衫', '外套', '夹克',
        '羽绒服', '棉服', '大衣', '风衣', '西装', '马甲', '背心', '吊带',
        '连衣裙', '半身裙', '短裙', '长裙',
        '运动鞋', '皮鞋', '休闲鞋', '帆布鞋', '靴子', '凉鞋', '拖鞋',
        '运动服', '瑜伽服', '泳装', '内衣', '内裤', '袜子', '帽子', '围巾',
        '男装', '女装', '童装'
    ]

    def __init__(self):
        self.api_key = config_manager.get('douban.api_key', '')
        self.base_url = "https://ark.cn-beijing.volces.com/api/v3"
        self.model = config_manager.get('douban.model', '')
        self._ensure_default_prompt_template()
        self.client = None
        self._reload_runtime_config()

    def _ensure_default_prompt_template(self):
        if config_manager.get('douban.prompt_template') is None:
            config_manager.set('douban.prompt_template', DEFAULT_PROMPT_TEMPLATE)

    def _build_client(self):
        if SDK_AVAILABLE and self.api_key:
            self.client = Ark(
                base_url=self.base_url,
                api_key=self.api_key
            )
        else:
            self.client = None

    def _reload_runtime_config(self):
        latest_api_key = config_manager.get('douban.api_key', '') or ''
        latest_model = config_manager.get('douban.model', '') or ''
        if latest_api_key != self.api_key or latest_model != self.model or self.client is None:
            self.api_key = latest_api_key
            self.model = latest_model
            self._build_client()

    def get_runtime_config_summary(self) -> Dict[str, str]:
        self._reload_runtime_config()
        if not self.api_key:
            masked_key = ''
        elif len(self.api_key) <= 8:
            masked_key = self.api_key
        else:
            masked_key = f"{self.api_key[:6]}...{self.api_key[-4:]}"
        return {
            'api_key': masked_key,
            'model': self.model or '',
            'has_client': 'yes' if self.client else 'no'
        }

    def _detect_product_type(self, text: str) -> str:
        text = (text or '').lower()
        for ptype in self.PRODUCT_TYPES:
            if ptype in text:
                return ptype
        return ""

    def _ensure_product_type_in_title(self, title: str, source_texts: List[str]) -> str:
        if any(pt in title for pt in self.PRODUCT_TYPES):
            return title

        all_text = ' '.join(source_texts)
        detected_type = self._detect_product_type(all_text)
        if detected_type:
            return f"{detected_type} {title}"
        return title

    def _ensure_required_keywords(self, title: str, keywords: List[str]) -> str:
        if not keywords:
            return title
        prefix = []
        for kw in keywords:
            if kw and kw not in title and kw not in prefix:
                prefix.append(kw)
        if not prefix:
            return title
        return f"{' '.join(prefix)} {title}"

    def _dedupe_texts(self, texts: List[str]) -> List[str]:
        result = []
        seen = set()
        for text in texts:
            normalized = re.sub(r'\s+', ' ', (text or '').strip())
            if not normalized:
                continue
            key = normalized.lower()
            if key in seen:
                continue
            seen.add(key)
            result.append(normalized)
        return result

    def _normalize_extracted_value(self, value: Any) -> List[str]:
        if value is None:
            return []
        if isinstance(value, str):
            text = value.strip()
            return [text] if text else []
        if isinstance(value, (int, float, bool)):
            return [str(value)]
        if isinstance(value, dict):
            if 'key' in value and 'value' in value:
                key = str(value.get('key', '')).strip()
                val = str(value.get('value', '')).strip()
                if key and val:
                    return [f"{key}:{val}"]
                if key:
                    return [key]
                if val:
                    return [val]
                return []
            result = []
            for sub_value in value.values():
                result.extend(self._normalize_extracted_value(sub_value))
            return result
        if isinstance(value, list):
            result = []
            for item in value:
                result.extend(self._normalize_extracted_value(item))
            return result
        return []

    def _extract_by_path(self, data: Dict[str, Any], path: str) -> List[str]:
        if not path:
            return []

        current_items: List[Any] = [data]
        for raw_segment in [segment.strip() for segment in path.split('.') if segment.strip()]:
            is_array = raw_segment.endswith('[]')
            segment = raw_segment[:-2] if is_array else raw_segment
            next_items: List[Any] = []

            for item in current_items:
                if isinstance(item, dict):
                    value = item.get(segment)
                else:
                    value = None

                if value is None:
                    continue

                if is_array:
                    if isinstance(value, list):
                        next_items.extend(value)
                    else:
                        next_items.append(value)
                else:
                    next_items.append(value)

            current_items = next_items
            if not current_items:
                break

        result = []
        for item in current_items:
            result.extend(self._normalize_extracted_value(item))
        return self._dedupe_texts(result)

    def _normalize_title_source_configs(self, configs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        normalized = []
        source_map = {item['id']: item for item in DEFAULT_TITLE_SOURCE_CONFIGS}
        incoming = {str(item.get('id', '')).strip(): item for item in (configs or []) if isinstance(item, dict)}

        for default_item in DEFAULT_TITLE_SOURCE_CONFIGS:
            current = incoming.get(default_item['id'], {})
            normalized.append({
                'id': default_item['id'],
                'label': default_item['label'],
                'enabled': bool(current.get('enabled', default_item['enabled'])),
                'path': (current.get('path') or default_item['path']).strip()
            })

        for item_id, item in incoming.items():
            if item_id and item_id not in source_map:
                normalized.append({
                    'id': item_id,
                    'label': item.get('label') or item_id,
                    'enabled': bool(item.get('enabled', True)),
                    'path': (item.get('path') or '').strip()
                })

        return normalized

    def normalize_title_source_configs(self, configs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return self._normalize_title_source_configs(configs)

    def _get_shop_prompt_config(self, shop_name: str, shop_id: str = "") -> Tuple[str, List[str], str, List[Dict[str, Any]]]:
        global_extra_prompt = config_manager.get('douban.extra_prompt', '') or ''
        global_prompt_template = config_manager.get('douban.prompt_template', DEFAULT_PROMPT_TEMPLATE) or DEFAULT_PROMPT_TEMPLATE
        required_keywords = config_manager.get('douban.required_keywords', []) or []
        if config_manager.get('douban.require_menswear', False):
            required_keywords = ['男装'] + [k for k in required_keywords if k != '男装']

        title_prompt = ''
        title_source_configs = self._normalize_title_source_configs([])

        try:
            from shop_manager import shop_manager
            profile = shop_manager.match_profile_by_id(shop_id) or shop_manager.match_profile(shop_name)
            if isinstance(profile, dict) and profile:
                title_prompt = (profile.get('title_prompt') or profile.get('extra_prompt') or '').strip()
                shop_keywords = profile.get('required_keywords', []) or []
                if profile.get('require_menswear'):
                    shop_keywords = ['男装'] + [k for k in shop_keywords if k != '男装']
                for keyword in shop_keywords:
                    if keyword and keyword not in required_keywords:
                        required_keywords.append(keyword)

                profile_source_configs = profile.get('title_source_configs', []) or []
                if profile_source_configs:
                    title_source_configs = self._normalize_title_source_configs(profile_source_configs)
        except Exception:
            pass

        return global_extra_prompt.strip(), required_keywords, (title_prompt or '').strip(), title_source_configs

    def get_title_source_texts(self, product_info: Dict = None) -> List[str]:
        product_info = product_info or {}
        shop_name = product_info.get('shop_name', '')
        shop_id = product_info.get('shop_profile_id', '') or product_info.get('shop_id', '')
        _, _, _, title_source_configs = self._get_shop_prompt_config(shop_name, shop_id)

        collected = []
        for item in title_source_configs:
            if not item.get('enabled'):
                continue
            path = (item.get('path') or '').strip()
            if not path:
                continue
            collected.extend(self._extract_by_path(product_info, path))

        return self._dedupe_texts(collected)

    def extract_title_source_details(self, product_info: Dict, title_source_configs: List[Dict[str, Any]]) -> Dict[str, Any]:
        normalized_configs = self._normalize_title_source_configs(title_source_configs)
        items = []
        combined = []

        for item in normalized_configs:
            path = (item.get('path') or '').strip()
            enabled = bool(item.get('enabled'))
            values = self._extract_by_path(product_info, path) if enabled and path else []
            items.append({
                'id': item.get('id'),
                'label': item.get('label'),
                'enabled': enabled,
                'path': path,
                'values': values,
                'count': len(values)
            })
            combined.extend(values)

        return {
            'items': items,
            'combined': self._dedupe_texts(combined)
        }

    def generate_title(self, source_texts: List[str], product_info: Dict = None) -> str:
        self._reload_runtime_config()
        if not self.api_key:
            raise DoubanAPIError("豆包API Key未配置，请先在后台配置")

        if not self.model:
            raise DoubanAPIError("豆包模型未配置，请先在后台配置")

        cleaned_text = self._clean_source_texts(source_texts)
        if not cleaned_text.strip():
            raise DoubanAPIError("标题来源文本为空，无法生成标题")

        prompt = self._build_prompt(cleaned_text, product_info)
        title = self._call_api(prompt)

        if not title or not title.strip():
            raise DoubanAPIError("豆包API返回空标题，请检查API配置")

        final_title = self._ensure_product_type_in_title(title.strip(), source_texts)
        shop_name = (product_info or {}).get("shop_name", "")
        shop_id = (product_info or {}).get("shop_profile_id", "") or (product_info or {}).get("shop_id", "")
        _, required_keywords, _, _ = self._get_shop_prompt_config(shop_name, shop_id)
        final_title = self._ensure_required_keywords(final_title, required_keywords)
        return final_title

    def _clean_source_texts(self, source_texts: List[str]) -> str:
        cleaned_lines = []

        for text in source_texts or []:
            if not isinstance(text, str):
                continue
            current = re.sub(r'\s+', ' ', text).strip()
            if not current:
                continue
            if ':' in current:
                cleaned_lines.append(current)
                continue
            words = current.split()
            filtered_words = [word for word in words if len(word) > 1]
            cleaned_lines.append(' '.join(filtered_words[:20]) if filtered_words else current[:80])

        unique_lines = []
        seen = set()
        for line in cleaned_lines:
            key = line.lower()
            if key not in seen and len(line) > 1:
                seen.add(key)
                unique_lines.append(line)

        return '\n'.join(unique_lines[:20])

    def _format_prompt_template(self, template: str, context: Dict[str, str]) -> str:
        prompt = template or DEFAULT_PROMPT_TEMPLATE
        for key, value in context.items():
            prompt = prompt.replace(f"{{{key}}}", value or '无')
        return prompt

    def _build_prompt(self, cleaned_text: str, product_info: Dict = None) -> str:
        product_types_str = '、'.join(self.PRODUCT_TYPES[:20])
        product_info = product_info or {}
        price = str(product_info.get('price', '') or '未提供')
        sizes = product_info.get('sizes', []) or []
        sizes_text = ', '.join([str(item) for item in sizes if item]) or '未提供'

        shop_name = product_info.get('shop_name', '')
        shop_id = product_info.get('shop_profile_id', '') or product_info.get('shop_id', '')
        global_extra_prompt, _, shop_title_prompt, _ = self._get_shop_prompt_config(shop_name, shop_id)

        prompt_template = config_manager.get('douban.prompt_template', DEFAULT_PROMPT_TEMPLATE) or DEFAULT_PROMPT_TEMPLATE
        shop_prompt_parts = [part for part in [global_extra_prompt, shop_title_prompt] if part]
        return self._format_prompt_template(prompt_template, {
            'product_types': product_types_str,
            'source_text': cleaned_text,
            'price': price,
            'sizes': sizes_text,
            'shop_prompt': '；'.join(shop_prompt_parts) if shop_prompt_parts else '无'
        })

    def _call_api(self, prompt: str) -> Optional[str]:
        if not self.client:
            raise DoubanAPIError("SDK未安装或API Key未配置")

        try:
            response = self.client.responses.create(
                model=self.model,
                input=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_text",
                                "text": prompt
                            }
                        ]
                    }
                ]
            )
        except Exception as e:
            raise DoubanAPIError(f"API调用失败: {str(e)}")

        try:
            output_list = response.output
            for item in output_list:
                if hasattr(item, 'content') and item.content:
                    for content in item.content:
                        if hasattr(content, 'text') and content.text:
                            return content.text
            raise DoubanAPIError("API响应中未找到有效内容")
        except DoubanAPIError:
            raise
        except Exception as e:
            raise DoubanAPIError(f"解析响应失败: {str(e)}")


def get_ocr_texts_from_json(json_data: Dict) -> List[str]:
    generator = DoubanTitleGenerator()
    return generator.get_title_source_texts(json_data)


if __name__ == '__main__':
    import json

    generator = DoubanTitleGenerator()

    print(f"SDK可用: {SDK_AVAILABLE}")
    print(f"API Key: {generator.api_key[:10]}..." if generator.api_key else "未设置")
    print(f"Model: {generator.model}")

    json_path = r"E:\code\ai-shop\17zwd_output\1_item_161466605\info.json"

    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            product_data = json.load(f)

        source_texts = generator.get_title_source_texts(product_data)
        print(f"\n从 {json_path} 读取了 {len(source_texts)} 条标题来源文本")

        title = generator.generate_title(source_texts, product_data)
        print(f"\n生成的标题: {title}")
    except DoubanAPIError as e:
        print(f"\n错误: {e}")
    except Exception as e:
        print(f"\n未知错误: {e}")
