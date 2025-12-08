#!/usr/bin/env python3
"""
调试版本 - 查看 Qwen 模型的实际输出
"""
import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

import asyncio
from app.services.qwen_service import get_qwen_service
from app.services.knowledge_graph.scene_prompts import build_scene_split_prompt

async def debug_qwen():
    # 测试文本（罗峰章节的前500字）
    test_text = """天空湛蓝，就仿佛一块巨大的蓝色翡翠，盛夏的太阳仿佛一个大火球，高高悬挂在这块巨大翡翠之中，看太阳位置，估计也就下午三点左右。

宜安区第三高中。

"叮叮叮……"随着响亮的铃声响彻整个校园，顿时整个校园中响起一片喧哗声，各栋教学楼中便鱼贯涌出了大量的学生，三五成群说笑着朝校门口走去。

"罗峰师兄！罗峰师兄！"一道粗厚的声音响起。

"阿峰，有人喊你。"

在学生人群当中，和同学一道走着的拿着书籍的青年，穿着普通蓝色运动服，身高大概一米七五，显得比较精瘦。"""
    
    print("=" * 80)
    print("调试 Qwen 模型输出")
    print("=" * 80)
    
    # 构建 Prompt
    prompt = build_scene_split_prompt(test_text)
    print(f"\n📝 Prompt 长度: {len(prompt)} 字符")
    print(f"\n📝 Prompt 内容:\n{prompt[:500]}...\n")
    
    # 获取 Qwen 服务
    qwen_service = await get_qwen_service()
    
    # 生成响应
    print("🤖 调用 Qwen 模型...")
    try:
        response = await qwen_service.generate(
            prompt=prompt,
            temperature=0.3,
            max_new_tokens=2000
        )
        
        print("\n" + "=" * 80)
        print("✅ Qwen 原始响应:")
        print("=" * 80)
        print(response)
        print("=" * 80)
        print(f"\n响应长度: {len(response)} 字符")
        
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(debug_qwen())
