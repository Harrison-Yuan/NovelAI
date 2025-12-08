#!/usr/bin/env python3
"""
第一阶段测试：场景拆分
"""
import sys
import os
import asyncio

sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

from app.services.qwen_service import get_qwen_service
from app.services.knowledge_graph.scene_prompts import build_scene_split_prompt
from app.services.knowledge_graph.scene_models import SceneSplitResult
import json
import re

async def test_scene_split():
    """测试场景拆分"""
    
    # 测试文本
    test_text = """雨点像是冰冷的子弹，密集地砸在陈默的雨衣上，发出沉闷的噼啪声。路灯在浓密的水幕中晕染开一圈圈昏黄的光斑，勉强照亮着脚下泥泞的小路。前方，那个佝偻、行为诡异的老人身影，在暴雨中显得如此不真实，仿佛随时会溶化在这片滂沱之中。

"……坐标确认偏移，能量读数异常……重复，异常……"老人嘶哑的声音穿透雨幕，断断续续，带着一种机械般的冰冷重复感，"警告……这里是坟墓……"

"坟墓？"陈默的心脏猛地一缩。他加快了脚步，雨水溅起的水花打湿了裤腿。老人突然停下，转过身来。

陈默看清了老人的脸——那是一张苍老而扭曲的脸，眼神空洞，嘴角挂着诡异的笑容。"""
    
    print("=" * 80)
    print("第一阶段测试：场景拆分")
    print("=" * 80)
    print()
    
    # 构建 Prompt
    prompt = build_scene_split_prompt(test_text)
    print(f"📝 Prompt 长度: {len(prompt)} 字符")
    print()
    
    # 获取 Qwen 服务
    qwen_service = await get_qwen_service()
    
    # 生成响应
    print("🤖 调用 Qwen 模型进行场景拆分...")
    response = await qwen_service.generate(
        prompt=prompt,
        temperature=0.3,
        max_new_tokens=2000
    )
    
    print()
    print("=" * 80)
    print("✅ Qwen 原始响应:")
    print("=" * 80)
    print(response)
    print("=" * 80)
    print()
    
    # 解析 JSON
    print("📝 解析 JSON...")
    
    # 提取 JSON 代码块
    match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', response, re.DOTALL)
    if match:
        json_content = match.group(1).strip()
        print(f"✅ 提取到 JSON 内容:")
        print(json_content)
        print()
        
        try:
            result_dict = json.loads(json_content)
            print("✅ JSON 解析成功!")
            print(f"场景数量: {len(result_dict.get('scenes', []))}")
            print()
            
            # 验证 Pydantic 模型
            print("📝 验证 Pydantic 模型...")
            validated_result = SceneSplitResult(**result_dict)
            print(f"✅ Pydantic 验证成功!")
            print()
            
            # 显示场景详情
            print("📊 场景详情:")
            print("=" * 80)
            for scene in validated_result.scenes:
                print(f"场景 {scene.scene_id}:")
                print(f"  摘要: {scene.summary}")
                print(f"  地点: {scene.location}")
                print(f"  时间: {scene.time_period}")
                print(f"  角色: {', '.join(scene.main_characters)}")
                print(f"  内容长度: {len(scene.content)} 字符")
                print()
            
            print("=" * 80)
            print("✅ 第一阶段测试成功！")
            print("=" * 80)
            
        except Exception as e:
            print(f"❌ JSON 解析失败: {e}")
            import traceback
            traceback.print_exc()
    else:
        print("❌ 未找到 JSON 代码块")
        print(f"响应内容: {response}")

if __name__ == "__main__":
    asyncio.run(test_scene_split())
