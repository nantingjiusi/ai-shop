import sys
sys.path.insert(0, '.')

import json
from title_generator import DoubanTitleGenerator, DoubanAPIError

def test_douban_api():
    print("=" * 50)
    print("测试豆包API...")
    print("=" * 50)
    
    generator = DoubanTitleGenerator()
    
    print(f"\nSDK状态: {'✅ 已安装' if generator.client else '❌ 未安装'}")
    print(f"API Key: {generator.api_key[:10]}..." if generator.api_key else "  - API Key: 未设置")
    print(f"Model: {generator.model or '未设置'}")
    
    if not generator.client:
        print("\n❌ 错误: SDK未安装或API Key未配置")
        print("请运行: pip install volcengine-python-sdk")
        return False
    
    if not generator.model:
        print("\n❌ 错误: 请先在config.json中配置模型 (douban.model)")
        return False
    
    json_path = r"E:\code\ai-shop\17zwd_output\1_item_161466605\info.json"
    
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            product_data = json.load(f)
    except Exception as e:
        print(f"\n❌ 错误: 无法读取JSON文件: {e}")
        return False
    
    from title_generator import get_ocr_texts_from_json
    ocr_texts = get_ocr_texts_from_json(product_data)
    
    print(f"\n从 {json_path} 读取了 {len(ocr_texts)} 条OCR文本")
    
    if not ocr_texts:
        print("\n❌ 错误: 该商品没有OCR文本")
        return False
    
    print("\n前5条OCR文本:")
    for i, text in enumerate(ocr_texts[:5], 1):
        print(f"  {i}. {text[:50]}...")
    
    product_info = {
        "price": product_data.get('price', ''),
        "sizes": product_data.get('sizes', [])
    }
    
    print(f"\n商品信息:")
    print(f"  - 价格: ¥{product_info['price']}")
    print(f"  - 尺码: {', '.join(product_info['sizes'])}")
    
    print("\n正在调用豆包API生成标题...")
    
    try:
        title = generator.generate_title(ocr_texts, product_info)
        
        print("\n" + "=" * 50)
        print("✅ API调用成功!")
        print("=" * 50)
        print(f"\n生成的标题: {title}")
        print(f"标题长度: {len(title)} 字")
        
        return True
        
    except DoubanAPIError as e:
        print("\n" + "=" * 50)
        print("❌ API调用失败!")
        print("=" * 50)
        print(f"\n错误信息: {e}")
        return False
    except Exception as e:
        print("\n" + "=" * 50)
        print("❌ 未知错误!")
        print("=" * 50)
        print(f"\n错误信息: {e}")
        return False

if __name__ == "__main__":
    success = test_douban_api()
    sys.exit(0 if success else 1)
