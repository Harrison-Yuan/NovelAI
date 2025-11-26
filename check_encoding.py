#!/usr/bin/env python3
"""
文件编码检测工具
用于检查文件的真实编码并预览内容
"""

import sys
import chardet
from pathlib import Path

def check_file_encoding(file_path):
    """检查文件编码"""
    if not Path(file_path).exists():
        print(f"❌ 文件不存在: {file_path}")
        return
    
    # 读取文件
    with open(file_path, 'rb') as f:
        raw_data = f.read()
    
    # 检测编码
    detected = chardet.detect(raw_data)
    print(f"📄 文件: {file_path}")
    print(f"🔍 检测到编码: {detected.get('encoding', 'unknown')}")
    print(f"📊 置信度: {detected.get('confidence', 0):.2f}")
    print()
    
    # 尝试多种编码
    encodings = ['utf-8', 'gbk', 'gb2312', 'gb18030', 'big5', detected.get('encoding')]
    
    for encoding in encodings:
        if not encoding:
            continue
        try:
            content = raw_data.decode(encoding)
            preview = content[:200].replace('\n', '\\n')
            print(f"✅ {encoding:10} | {preview}")
        except Exception as e:
            print(f"❌ {encoding:10} | 解码失败: {str(e)[:50]}")
    
    print()

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("使用方法: python3 check_encoding.py <文件路径>")
        print("示例: python3 check_encoding.py test_novel.txt")
        sys.exit(1)
    
    file_path = sys.argv[1]
    check_file_encoding(file_path)
