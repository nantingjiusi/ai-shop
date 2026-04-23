import re
from typing import Any, Dict, List, Optional, Tuple

from config_manager import config_manager
from text_washer import OcrQualityChecker

try:
    from volcenginesdkarkruntime import Ark
    SDK_AVAILABLE = True
except ImportError:
    SDK_AVAILABLE = False


DEFAULT_PROMPT_TEMPLATE = """你是一个电商标题优化专家。请根据以下商品信息，为商品生成一个 30 字以内的抖音商品标题。

要求：
1. 标题不超过 30 个字。
2. 必须包含商品类型，例如：{product_types}。
3. 需要体现商品核心卖点，例如面料、款式、功能。
4. 语言简洁直接，适合抖音商品标题风格。
5. 不要出现品牌名、旗舰店等违规词。
6. 只输出标题，不要附加解释。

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
        "牛仔裤", "休闲裤", "运动裤", "工装裤", "阔腿裤", "铅笔裤", "直筒裤",
        "衬衫", "T恤", "POLO衫", "卫衣", "毛衣", "针织衫", "外套", "夹克",
        "羽绒服", "棉服", "大衣", "风衣", "西装", "马甲", "背心", "吊带",
        "连衣裙", "半身裙", "短裤", "长裤",
        "运动鞋", "皮鞋", "休闲鞋", "帆布鞋", "靴子", "凉鞋", "拖鞋",
        "运动袜", "瑜伽裤", "泳装", "内衣", "内裤", "裤子", "帽子", "围巾",
        "男装", "女装", "童装",
    ]

    def __init__(self):
        self.api_key = config_manager.get("douban.api_key", "") or ""
        self.base_url = "https://ark.cn-beijing.volces.com/api/v3"
        self.model = config_manager.get("douban.model", "") or ""
        self.provider = config_manager.get("douban.provider", "douban") or "douban"
        self.openai_api_key = config_manager.get("douban.openai_api_key", "") or ""
        self.openai_base_url = config_manager.get("douban.openai_base_url", "https://api.deepseek.com") or ""
        self.openai_model = config_manager.get("douban.openai_model", "") or ""
        self.client = None
        self.openai_client = None
        self._ensure_default_prompt_template()
        self._reload_runtime_config()

    def _ensure_default_prompt_template(self):
        if config_manager.get("douban.prompt_template") is None:
            config_manager.set("douban.prompt_template", DEFAULT_PROMPT_TEMPLATE)

    def _build_client(self):
        if SDK_AVAILABLE and self.api_key:
            self.client = Ark(base_url=self.base_url, api_key=self.api_key)
        else:
            self.client = None

    def _build_openai_client(self):
        if self.openai_api_key and self.openai_base_url:
            try:
                from openai import OpenAI
                self.openai_client = OpenAI(
                    api_key=self.openai_api_key,
                    base_url=self.openai_base_url
                )
            except ImportError:
                self.openai_client = None
        else:
            self.openai_client = None

    def _reload_runtime_config(self):
        latest_api_key = config_manager.get("douban.api_key", "") or ""
        latest_model = config_manager.get("douban.model", "") or ""
        latest_provider = config_manager.get("douban.provider", "douban") or "douban"
        latest_openai_key = config_manager.get("douban.openai_api_key", "") or ""
        latest_openai_url = config_manager.get("douban.openai_base_url", "https://api.deepseek.com") or ""
        latest_openai_model = config_manager.get("douban.openai_model", "") or ""
        if latest_api_key != self.api_key or latest_model != self.model or \
           latest_provider != self.provider or \
           latest_openai_key != self.openai_api_key or \
           latest_openai_model != self.openai_model or \
           self.client is None:
            self.api_key = latest_api_key
            self.model = latest_model
            self.provider = latest_provider
            self.openai_api_key = latest_openai_key
            self.openai_base_url = latest_openai_url
            self.openai_model = latest_openai_model
            self._build_client()
            self._build_openai_client()

    def get_runtime_config_summary(self) -> Dict[str, str]:
        self._reload_runtime_config()
        if self.provider == "douban":
            if not self.api_key:
                masked_key = ""
            elif len(self.api_key) <= 8:
                masked_key = self.api_key
            else:
                masked_key = f"{self.api_key[:6]}...{self.api_key[-4:]}"
            model_display = self.model or ""
        else:
            if not self.openai_api_key:
                masked_key = ""
            elif len(self.openai_api_key) <= 8:
                masked_key = self.openai_api_key
            else:
                masked_key = f"{self.openai_api_key[:6]}...{self.openai_api_key[-4:]}"
            model_display = self.openai_model or ""
        return {
            "provider": self.provider,
            "api_key": masked_key,
            "model": model_display,
            "douban_model": self.model or "",
            "openai_model": self.openai_model or "",
            "base_url": self.openai_base_url if self.provider != "douban" else self.base_url,
            "has_client": "yes" if (self.client or self.openai_client) else "no",
        }

    def _detect_product_type(self, text: str) -> str:
        normalized = (text or "").lower()
        for product_type in self.PRODUCT_TYPES:
            if product_type.lower() in normalized:
                return product_type
        return ""

    def _ensure_product_type_in_title(self, title: str, source_texts: List[str]) -> str:
        if any(product_type in title for product_type in self.PRODUCT_TYPES):
            return title
        all_text = " ".join(source_texts)
        detected_type = self._detect_product_type(all_text)
        if detected_type:
            return f"{detected_type} {title}".strip()
        return title

    def _ensure_required_keywords(self, title: str, keywords: List[str]) -> str:
        if not keywords:
            return title
        missing = []
        for keyword in keywords:
            if keyword and keyword not in title and keyword not in missing:
                missing.append(keyword)
        if not missing:
            return title
        return f"{' '.join(missing)} {title}".strip()

    def _dedupe_texts(self, texts: List[str]) -> List[str]:
        result = []
        seen = set()
        for text in texts:
            normalized = re.sub(r"\s+", " ", (text or "").strip())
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
            if "key" in value and "value" in value:
                key = str(value.get("key", "")).strip()
                val = str(value.get("value", "")).strip()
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
        for raw_segment in [segment.strip() for segment in path.split(".") if segment.strip()]:
            is_array = raw_segment.endswith("[]")
            segment = raw_segment[:-2] if is_array else raw_segment
            next_items: List[Any] = []

            for item in current_items:
                value = item.get(segment) if isinstance(item, dict) else None
                if value is None:
                    continue
                if is_array and isinstance(value, list):
                    next_items.extend(value)
                elif is_array:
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
        source_map = {item["id"]: item for item in DEFAULT_TITLE_SOURCE_CONFIGS}
        incoming = {
            str(item.get("id", "")).strip(): item
            for item in (configs or [])
            if isinstance(item, dict)
        }

        for default_item in DEFAULT_TITLE_SOURCE_CONFIGS:
            current = incoming.get(default_item["id"], {})
            normalized.append({
                "id": default_item["id"],
                "label": default_item["label"],
                "enabled": bool(current.get("enabled", default_item["enabled"])),
                "path": (current.get("path") or default_item["path"]).strip(),
            })

        for item_id, item in incoming.items():
            if item_id and item_id not in source_map:
                normalized.append({
                    "id": item_id,
                    "label": item.get("label") or item_id,
                    "enabled": bool(item.get("enabled", True)),
                    "path": (item.get("path") or "").strip(),
                })

        return normalized

    def normalize_title_source_configs(self, configs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return self._normalize_title_source_configs(configs)

    def _get_shop_prompt_config(self, shop_name: str, shop_id: str = "") -> Tuple[str, List[str], str, List[Dict[str, Any]]]:
        global_extra_prompt = config_manager.get("douban.extra_prompt", "") or ""
        required_keywords = config_manager.get("douban.required_keywords", []) or []

        title_prompt = ""
        title_source_configs = self._normalize_title_source_configs([])

        try:
            from shop_manager import shop_manager

            profile = shop_manager.match_profile_by_id(shop_id) or shop_manager.match_profile(shop_name)
            if isinstance(profile, dict) and profile:
                title_prompt = (profile.get("title_prompt") or profile.get("extra_prompt") or "").strip()
                shop_keywords = profile.get("required_keywords", []) or []
                for keyword in shop_keywords:
                    if keyword and keyword not in required_keywords:
                        required_keywords.append(keyword)

                profile_source_configs = profile.get("title_source_configs", []) or []
                if profile_source_configs:
                    title_source_configs = self._normalize_title_source_configs(profile_source_configs)
        except Exception:
            pass

        return global_extra_prompt.strip(), required_keywords, title_prompt, title_source_configs

    def get_title_source_texts(self, product_info: Dict = None) -> List[str]:
        product_info = product_info or {}
        shop_name = product_info.get("shop_name", "")
        shop_id = product_info.get("shop_profile_id", "") or product_info.get("shop_id", "")
        _, _, _, title_source_configs = self._get_shop_prompt_config(shop_name, shop_id)

        collected = []
        for item in title_source_configs:
            if not item.get("enabled"):
                continue
            path = (item.get("path") or "").strip()
            if not path:
                continue
            collected.extend(self._extract_by_path(product_info, path))

        return self._dedupe_texts(collected)

    def extract_title_source_details(self, product_info: Dict, title_source_configs: List[Dict[str, Any]]) -> Dict[str, Any]:
        normalized_configs = self._normalize_title_source_configs(title_source_configs)
        items = []
        combined = []

        for item in normalized_configs:
            path = (item.get("path") or "").strip()
            enabled = bool(item.get("enabled"))
            values = self._extract_by_path(product_info, path) if enabled and path else []
            items.append({
                "id": item.get("id"),
                "label": item.get("label"),
                "enabled": enabled,
                "path": path,
                "values": values,
                "count": len(values),
            })
            combined.extend(values)

        return {"items": items, "combined": self._dedupe_texts(combined)}

    def _clean_source_texts(self, source_texts: List[str]) -> str:
        cleaned_lines = []
        for text in source_texts or []:
            if not isinstance(text, str):
                continue
            current = re.sub(r"\s+", " ", text).strip()
            if not current:
                continue
            if ":" in current:
                cleaned_lines.append(current)
                continue
            words = current.split()
            filtered_words = [word for word in words if len(word) > 1]
            cleaned_lines.append(" ".join(filtered_words[:20]) if filtered_words else current[:80])

        unique_lines = []
        seen = set()
        for line in cleaned_lines:
            key = line.lower()
            if key in seen or len(line) <= 1:
                continue
            seen.add(key)
            unique_lines.append(line)

        return "\n".join(unique_lines[:20])

    def _format_prompt_template(self, template: str, context: Dict[str, str]) -> str:
        prompt = template or DEFAULT_PROMPT_TEMPLATE
        for key, value in context.items():
            prompt = prompt.replace(f"{{{key}}}", value or "无")
        return prompt

    def _build_prompt(self, cleaned_text: str, product_info: Dict = None) -> str:
        product_info = product_info or {}
        product_types_str = "、".join(self.PRODUCT_TYPES[:20])
        price = str(product_info.get("price", "") or "未提供")
        sizes = product_info.get("sizes", []) or []
        sizes_text = ", ".join([str(item) for item in sizes if item]) or "未提供"

        shop_name = product_info.get("shop_name", "")
        shop_id = product_info.get("shop_profile_id", "") or product_info.get("shop_id", "")
        global_extra_prompt, _, shop_title_prompt, _ = self._get_shop_prompt_config(shop_name, shop_id)
        prompt_template = config_manager.get("douban.prompt_template", DEFAULT_PROMPT_TEMPLATE) or DEFAULT_PROMPT_TEMPLATE
        shop_prompt_parts = [item for item in [global_extra_prompt, shop_title_prompt] if item]

        return self._format_prompt_template(prompt_template, {
            "product_types": product_types_str,
            "source_text": cleaned_text,
            "price": price,
            "sizes": sizes_text,
            "shop_prompt": "；".join(shop_prompt_parts) if shop_prompt_parts else "无",
        })

    def _call_api(self, prompt: str) -> Optional[str]:
        if self.provider == "douban":
            return self._call_douban_api(prompt)
        else:
            return self._call_openai_compatible_api(prompt)

    def _call_douban_api(self, prompt: str) -> Optional[str]:
        if not self.client:
            raise DoubanAPIError("豆包 SDK 未安装或 API Key 未配置")

        try:
            response = self.client.responses.create(
                model=self.model,
                input=[{
                    "role": "user",
                    "content": [{"type": "input_text", "text": prompt}],
                }],
            )
        except Exception as exc:
            raise DoubanAPIError(f"豆包 API 调用失败: {exc}")

        try:
            for item in response.output:
                if hasattr(item, "content") and item.content:
                    for content in item.content:
                        if hasattr(content, "text") and content.text:
                            return content.text
            raise DoubanAPIError("豆包 API 响应中未找到有效内容")
        except DoubanAPIError:
            raise
        except Exception as exc:
            raise DoubanAPIError(f"解析豆包响应失败: {exc}")

    def _call_openai_compatible_api(self, prompt: str) -> Optional[str]:
        if not self.openai_client:
            raise DoubanAPIError("OpenAI 兼容客户端未配置，请检查 API Key 和 Base URL")
        if not self.openai_model:
            raise DoubanAPIError("OpenAI 兼容模型未配置，请先在后台配置")

        try:
            response = self.openai_client.chat.completions.create(
                model=self.openai_model,
                messages=[
                    {"role": "system", "content": "你是一个专业的抖音商品标题生成专家。"},
                    {"role": "user", "content": prompt},
                ],
            )
        except Exception as exc:
            raise DoubanAPIError(f"API 调用失败: {exc}")

        try:
            if response.choices and response.choices[0].message:
                return response.choices[0].message.content
            raise DoubanAPIError("API 响应中未找到有效内容")
        except DoubanAPIError:
            raise
        except Exception as exc:
            raise DoubanAPIError(f"解析响应失败: {exc}")

    def generate_title(self, source_texts: List[str], product_info: Dict = None) -> str:
        self._reload_runtime_config()
        if self.provider == "douban":
            if not self.api_key:
                raise DoubanAPIError("豆包 API Key 未配置，请先在后台配置")
        else:
            if not self.openai_api_key:
                raise DoubanAPIError("OpenAI 兼容 API Key 未配置，请先在后台配置")
        if not self.model:
            raise DoubanAPIError("模型未配置，请先在后台配置")

        cleaned_text = self._clean_source_texts(source_texts)
        if not cleaned_text.strip():
            raise DoubanAPIError("标题来源文本为空，无法生成标题")

        prompt = self._build_prompt(cleaned_text, product_info)
        title = self._call_api(prompt)
        if not title or not title.strip():
            raise DoubanAPIError("豆包 API 返回空标题，请检查 API 配置")

        final_title = self._ensure_product_type_in_title(title.strip(), source_texts)
        shop_name = (product_info or {}).get("shop_name", "")
        shop_id = (product_info or {}).get("shop_profile_id", "") or (product_info or {}).get("shop_id", "")
        _, required_keywords, _, _ = self._get_shop_prompt_config(shop_name, shop_id)
        final_title = self._ensure_required_keywords(final_title, required_keywords)
        return final_title

    def generate_title_with_wash_check(
        self,
        source_texts: List[str],
        product_info: Dict = None,
        quality_threshold: float = 0.3,
    ) -> str:
        self._reload_runtime_config()
        if self.provider == "douban":
            if not self.api_key:
                raise DoubanAPIError("豆包 API Key 未配置，请先在后台配置")
        else:
            if not self.openai_api_key:
                raise DoubanAPIError("OpenAI 兼容 API Key 未配置，请先在后台配置")
        if not self.model:
            raise DoubanAPIError("模型未配置，请先在后台配置")

        checker = OcrQualityChecker(min_chinese_ratio=quality_threshold)
        texts_to_check = [{"file": f"text_{i}", "original": t} for i, t in enumerate(source_texts)]
        quality_result = checker.check_batch(texts_to_check)

        if quality_result["is_qualified"]:
            cleaned_text = self._clean_source_texts([quality_result["combined_text"]])
        else:
            cleaned_text = self._clean_source_texts(source_texts)

        if not cleaned_text.strip():
            raise DoubanAPIError("标题来源文本为空，无法生成标题")

        prompt = self._build_prompt(cleaned_text, product_info)
        title = self._call_api(prompt)
        if not title or not title.strip():
            raise DoubanAPIError("豆包 API 返回空标题，请检查 API 配置")

        final_title = self._ensure_product_type_in_title(title.strip(), source_texts)
        shop_name = (product_info or {}).get("shop_name", "")
        shop_id = (product_info or {}).get("shop_profile_id", "") or (product_info or {}).get("shop_id", "")
        _, required_keywords, _, _ = self._get_shop_prompt_config(shop_name, shop_id)
        final_title = self._ensure_required_keywords(final_title, required_keywords)
        return final_title

    def generate_title_simple(
        self,
        source_text: str,
        price: str = "",
        sizes: List[str] = None,
        user_prompt: str = "",
    ) -> str:
        self._reload_runtime_config()
        if self.provider == "douban":
            if not self.api_key:
                raise DoubanAPIError("豆包 API Key 未配置，请先在后台配置")
            if not self.model:
                raise DoubanAPIError("豆包模型未配置，请先在后台配置")
        else:
            if not self.openai_api_key:
                raise DoubanAPIError("OpenAI 兼容 API Key 未配置，请先在后台配置")
            if not self.openai_model:
                raise DoubanAPIError("OpenAI 兼容模型未配置，请先在后台配置")

        if not source_text or not source_text.strip():
            raise DoubanAPIError("标题来源文本为空，无法生成标题")

        sizes = sizes or []
        sizes_text = ", ".join([str(s) for s in sizes if s]) or "未提供"

        prompt = f"""你是一个专业的抖音商品标题生成专家。请根据以下信息生成一个吸引眼球的商品标题。

商品信息来源：
{source_text}

商品价格：{price if price else '未提供'}
可选尺码：{sizes_text}
商家要求：{user_prompt if user_prompt else '无'}

要求：
1. 标题简洁有力，突出商品卖点
2. 符合抖音平台风格
3. 不要出现品牌名、旗舰店等违规词
4. 只输出标题，不要附加解释。"""

        title = self._call_api(prompt)
        if not title or not title.strip():
            raise DoubanAPIError("豆包 API 返回空标题，请检查 API 配置")

        return title.strip()


def get_ocr_texts_from_json(json_data: Dict) -> List[str]:
    generator = DoubanTitleGenerator()
    return generator.get_title_source_texts(json_data)
