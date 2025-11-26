"""
编码检测测试脚本
用于验证各种中文编码的检测和转换
"""
import asyncio
from novel_parser import NovelParser


async def test_encoding_detection():
    """测试编码检测功能"""
    
    # 测试文本
    test_text = """第一章 测试章节
    这是一个测试文本，包含中文字符。
    用于验证编码检测功能是否正常工作。
    """
    
    # 测试不同编码
    encodings_to_test = [
        'utf-8',
        'gbk',
        'gb2312',
        'big5',
    ]
    
    print("=" * 60)
    print("编码检测测试")
    print("=" * 60)
    
    for encoding in encodings_to_test:
        try:
            # 将文本编码为指定编码
            encoded = test_text.encode(encoding)
            print(f"\n测试编码: {encoding}")
            print(f"字节长度: {len(encoded)}")
            
            # 使用解析器检测并转换
            decoded = await NovelParser._detect_and_convert_encoding(encoded)
            
            # 验证结果
            if decoded == test_text:
                print(f"✅ 成功：正确检测并转换 {encoding}")
            else:
                print(f"❌ 失败：转换结果不匹配")
                print(f"期望: {test_text[:50]}...")
                print(f"实际: {decoded[:50]}...")
                
        except Exception as e:
            print(f"❌ 错误: {str(e)}")
    
    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_encoding_detection())
