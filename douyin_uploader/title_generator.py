import os
from typing import List, Dict, Optional
from config_manager import config_manager

try:
    from volcenginesdkarkruntime import Ark
    SDK_AVAILABLE = True
except ImportError:
    SDK_AVAILABLE = False

class DoubanAPIError(Exception):
    """豆包API调用异常"""
    pass

class DoubanTitleGenerator:
    PRODUCT_TYPES = [
        '牛仔裤', '休闲裤', '运动裤', '工装裤', '阔腿裤', '铅笔裤', '直筒裤',
        '衬衫', 'T恤', 'POLO衫', '卫衣', '毛衣', '针织衫', '外套', '夹克',
        '羽绒服', '棉服', '大衣', '风衣', '西装', '马甲', '背心', '吊带',
        '连衣裙', '半身裙', '短裙', '长裙',
        '运动鞋', '皮鞋', '休闲鞋', '帆布鞋', '靴子', '凉鞋', '拖鞋',
        '运动服', '瑜伽服', '泳装', '内衣', '内裤', '袜子', '帽子', '围巾',
        '男装', '女装', '童装', '男装', '女装'
    ]
    
    def __init__(self):
        self.api_key = config_manager.get('douban.api_key', '')
        self.base_url = "https://ark.cn-beijing.volces.com/api/v3"
        self.model = config_manager.get('douban.model', '')
        
        if SDK_AVAILABLE and self.api_key:
            self.client = Ark(
                base_url=self.base_url,
                api_key=self.api_key
            )
        else:
            self.client = None
    
    def _detect_product_type(self, text: str) -> str:
        text = text.lower()
        for ptype in self.PRODUCT_TYPES:
            if ptype in text:
                return ptype
        return ""
    
    def _ensure_product_type_in_title(self, title: str, ocr_texts: List[str]) -> str:
        title_contains_type = any(pt in title for pt in self.PRODUCT_TYPES)
        
        if title_contains_type:
            return title
        
        all_text = ' '.join(ocr_texts) if isinstance(ocr_texts[0], str) else ' '.join([t.get('text_cn', '') for t in ocr_texts])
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
    
    def generate_title(self, ocr_texts: List[str], product_info: Dict = None) -> str:
        if not self.api_key:
            raise DoubanAPIError("豆包API Key未配置，请先在后台配置")
        
        if not self.model:
            raise DoubanAPIError("豆包模型未配置，请先在后台配置")
        
        cleaned_text = self._clean_ocr_texts(ocr_texts)
        
        if not cleaned_text.strip():
            raise DoubanAPIError("OCR识别文本为空，无法生成标题")
        
        prompt = self._build_prompt(cleaned_text, product_info)
        
        title = self._call_api(prompt)
        
        if not title or not title.strip():
            raise DoubanAPIError("豆包API返回空标题，请检查API配置")
        
        final_title = self._ensure_product_type_in_title(title.strip(), ocr_texts)
        shop_name = (product_info or {}).get("shop_name", "")
        shop_id = (product_info or {}).get("shop_profile_id", "") or (product_info or {}).get("shop_id", "")
        extra_prompt, required_keywords = self._get_shop_prompt_config(shop_name, shop_id)
        final_title = self._ensure_required_keywords(final_title, required_keywords)
        
        return final_title
    
    def _clean_ocr_texts(self, ocr_texts: List[str]) -> str:
        cleaned_lines = []
        
        for text_data in ocr_texts:
            if isinstance(text_data, dict):
                text = text_data.get('text_cn', '')
            elif isinstance(text_data, str):
                text = text_data
            else:
                continue
            
            if not text:
                continue
            
            text = text.strip()
            
            words = text.split()
            filtered_words = [w for w in words if len(w) > 1]
            if filtered_words:
                cleaned_lines.append(' '.join(filtered_words[:20]))
        
        unique_lines = []
        seen = set()
        for line in cleaned_lines:
            line_lower = line.lower()
            if line_lower not in seen and len(line_lower) > 3:
                seen.add(line_lower)
                unique_lines.append(line)
        
        return '\n'.join(unique_lines[:15])
    
    def _build_prompt(self, cleaned_text: str, product_info: Dict = None) -> str:
        product_types_str = '、'.join(self.PRODUCT_TYPES[:20])
        prompt = f"""你是一个电商标题优化专家。请根据以下商品图片OCR识别的文字信息，为商品生成一个30字以内的吸引人的抖音商品标题。

要求：
1. 标题不超过30个字
2. 必须包含商品类型（如：{product_types_str}等）
3. 包含商品核心卖点（面料、款式、功能等）
4. 语言简洁有力，适合抖音风格
5. 不要出现品牌名、旗舰店等违规词
6. 直接输出标题，不要有任何解释

商品图片OCR文字：
{cleaned_text}"""
        
        if product_info:
            price = product_info.get('price', '')
            if price:
                prompt += f"\n商品价格: ¥{price}"
            
            sizes = product_info.get('sizes', [])
            if sizes:
                prompt += f"\n可选尺码: {', '.join(sizes)}"

            shop_name = product_info.get('shop_name', '')
            shop_id = product_info.get('shop_profile_id', '') or product_info.get('shop_id', '')
            extra_prompt, _ = self._get_shop_prompt_config(shop_name, shop_id)
            if extra_prompt:
                prompt += f"\n补充要求: {extra_prompt}"
        
        return prompt

    def _get_shop_prompt_config(self, shop_name: str, shop_id: str = "") -> tuple:
        extra_prompt = config_manager.get('douban.extra_prompt', '') or ''
        required_keywords = config_manager.get('douban.required_keywords', []) or []
        if config_manager.get('douban.require_menswear', False):
            required_keywords = ['男装'] + [k for k in required_keywords if k != '男装']
        try:
            from shop_manager import shop_manager
            profile = shop_manager.match_profile_by_id(shop_id) or shop_manager.match_profile(shop_name)
            if isinstance(profile, dict) and profile:
                if profile.get('extra_prompt'):
                    extra_prompt = f"{extra_prompt} {profile.get('extra_prompt')}".strip()
                shop_keywords = profile.get('required_keywords', []) or []
                if profile.get('require_menswear'):
                    shop_keywords = ['男装'] + [k for k in shop_keywords if k != '男装']
                if shop_keywords:
                    for k in shop_keywords:
                        if k and k not in required_keywords:
                            required_keywords.append(k)
        except Exception:
            pass
        return extra_prompt.strip(), required_keywords
    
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
    all_texts = []
    
    images = json_data.get('images', {})
    
    main_images = images.get('main', [])
    for img in main_images:
        if isinstance(img, dict) and img.get('text_cn'):
            all_texts.append(img['text_cn'])
    
    detail_images = images.get('detail', [])
    for img in detail_images:
        if isinstance(img, dict) and img.get('text_cn'):
            all_texts.append(img['text_cn'])
    
    return all_texts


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
        
        ocr_texts = get_ocr_texts_from_json(product_data)
        
        print(f"\n从 {json_path} 读取了 {len(ocr_texts)} 条OCR文本")
        
        product_info = {
            "price": product_data.get('price', ''),
            "sizes": product_data.get('sizes', [])
        }
        
        title = generator.generate_title(ocr_texts, product_info)
        print(f"\n生成的标题: {title}")
        
    except DoubanAPIError as e:
        print(f"\n❌ 错误: {e}")
    except Exception as e:
        print(f"\n❌ 未知错误: {e}")
