#!/usr/bin/env python3
"""
简单测试 Qwen 模型输出
"""
import sys
import os
import asyncio

sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

from app.services.qwen_service import get_qwen_service

async def test_qwen_output():
    """测试 Qwen 模型输出"""
    
    # 简单的测试文本
    test_text = """雨点像是冰冷的子弹，密集地砸在陈默的雨衣上。陈默是一个年轻的侦探，他正在追踪一个神秘的老人。老人在长安城的街道上游荡。"""
    
    # 简单的 Prompt
    prompt = f"""你是一个专业的小说场景分析助手。请将以下文本拆分为场景。

## 文本内容
{test_text}

## 输出要求
请以 JSON 格式输出：
{{
  "scenes": [
    {{
      "scene_id": 1,
      "summary": "场景摘要",
      "location": "地点",
      "main_characters": ["角色1"]
    }}
  ]
}}

请开始分析：
"""
    
    print("=" * 80)
    print("测试 Qwen 模型输出")
    print("=" * 80)
    print()
    
    print(f"📝 Prompt:\n{prompt}\n")
    print("-" * 80)
    
    # 获取 Qwen 服务
    qwen_service = await get_qwen_service()
    
    # 生成响应
    print("🤖 调用 Qwen 模型...")
    response = await qwen_service.generate(
        prompt=prompt,
        temperature=0.3,
        max_new_tokens=500
    )
    
    print()
    print("=" * 80)
    print("✅ Qwen 模型响应:")
    print("=" * 80)
    print(response)
    print("=" * 80)
    print()
    print(f"响应长度: {len(response)} 字符")

if __name__ == "__main__":
    asyncio.run(test_qwen_output())
