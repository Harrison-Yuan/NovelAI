"""
测试章节正则表达式
"""
import re

# 测试文本
test_text = """《吞噬星空》全集

作者：我吃西红柿

第一篇|一夜觉醒：第一集深夜觉醒第一章罗峰

天空湛蓝，就仿佛一块巨大的蓝色翡翠，盛夏的太阳仿佛一个大火球...

第一篇|一夜觉醒：第一集深夜觉醒第二章武馆

宜安区第三高中。

第二篇|试炼：第二集考核第一章高考

高考来临了...
"""

# 测试正则
patterns = [
    # 复合章节格式
    r'^[ \t]*第[一二三四五六七八九十\d]+[篇卷集部][^\n]{0,100}?第[一二三四五六七八九十\d]+章[^\n]{0,50}$',
    # 标准章节格式
    r'^[ \t]*第[一二三四五六七八九十\d]+章[\s：:]*([^\n]*)',
]

print("=" * 80)
print("章节正则测试")
print("=" * 80)

for i, pattern in enumerate(patterns, 1):
    print(f"\n模式 {i}: {pattern}")
    print("-" * 80)
    
    matches = list(re.finditer(pattern, test_text, re.MULTILINE))
    print(f"找到 {len(matches)} 个匹配")
    
    for j, match in enumerate(matches, 1):
        raw_title = match.group(0).strip()
        title = ' '.join(raw_title.split())
        
        # 提取章节名
        chapter_match = re.search(r'第[一二三四五六七八九十\d]+章\s*(.+?)$', title)
        chapter_name = chapter_match.group(1).strip() if chapter_match else ""
        
        print(f"\n  匹配 {j}:")
        print(f"    原始: {raw_title}")
        print(f"    标题: {title}")
        print(f"    章名: {chapter_name}")

print("\n" + "=" * 80)
print("测试完成")
print("=" * 80)
