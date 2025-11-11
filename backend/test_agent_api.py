#!/usr/bin/env python3
"""
测试 Agent API 接口
"""
import asyncio
import httpx
import json
from datetime import datetime

API_BASE = "http://localhost:8888"

async def test_chat_sse():
    """测试 SSE 流式聊天"""
    print("\n🧪 测试 SSE Chat 接口...")
    
    url = f"{API_BASE}/api/ws-agent/chat"
    
    payload = {
        "message": "帮我优化这段文字：夜深了，他走在街上。",
        "session_id": f"test_session_{datetime.now().timestamp()}",
        "context": {
            "work_id": "test_work_1",
            "current_chapter": 1,
            "selected_text": "夜深了，他走在街上。",
            "writing_style": "现代都市",
            "novel_genre": "都市言情"
        }
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer test_token"  # 需要替换为真实 token
    }
    
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            async with client.stream("POST", url, json=payload, headers=headers) as response:
                print(f"   Status: {response.status_code}")
                
                if response.status_code != 200:
                    print(f"   ❌ 错误: {await response.aread()}")
                    return
                
                print("   📡 接收 SSE 事件:\n")
                
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data = line[6:]  # 移除 "data: "
                        
                        try:
                            event = json.loads(data)
                            event_type = event.get("type")
                            
                            if event_type == "start":
                                print("   ▶️  开始")
                            
                            elif event_type == "chunk":
                                content = event.get("content", "")
                                print(f"   💬 {content}", end="", flush=True)
                            
                            elif event_type == "tool_call":
                                tool = event.get("tool")
                                status = event.get("status")
                                print(f"\n   🔧 工具调用: {tool} [{status}]")
                            
                            elif event_type == "edit":
                                operation = event.get("operation", {})
                                op_type = operation.get("type")
                                print(f"\n   ✏️  编辑操作: {op_type}")
                                if operation.get("old_text"):
                                    print(f"      - 原文: {operation['old_text'][:50]}...")
                                if operation.get("new_text"):
                                    print(f"      + 新文: {operation['new_text'][:50]}...")
                            
                            elif event_type == "status":
                                message = event.get("message", "")
                                print(f"\n   💭 {message}")
                            
                            elif event_type == "complete":
                                print("\n   ✅ 完成")
                                break
                            
                            elif event_type == "error":
                                error = event.get("error", "")
                                print(f"\n   ❌ 错误: {error}")
                                break
                        
                        except json.JSONDecodeError:
                            pass
                
                print("\n")
        
        except Exception as e:
            print(f"   ❌ 请求失败: {e}")


async def test_create_session():
    """测试创建会话"""
    print("\n🧪 测试创建会话...")
    
    url = f"{API_BASE}/api/ws-agent/sessions"
    headers = {
        "Authorization": "Bearer test_token"
    }
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, headers=headers)
            print(f"   Status: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                print(f"   ✅ 会话创建成功: {data.get('session_id')}")
                return data.get('session_id')
            else:
                print(f"   ❌ 错误: {response.text}")
        
        except Exception as e:
            print(f"   ❌ 请求失败: {e}")
    
    return None


async def main():
    print("=" * 60)
    print("🚀 Agent API 接口测试")
    print("=" * 60)
    
    # 测试创建会话
    session_id = await test_create_session()
    
    # 测试 SSE 聊天
    await test_chat_sse()
    
    print("\n" + "=" * 60)
    print("测试完成！")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())

