"""
测试状态管理重构后的功能
"""

import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

def test_state_creation():
    """测试状态创建"""
    print("=" * 60)
    print("测试1: 状态创建")
    print("=" * 60)
    
    try:
        from app.langgraph_agent.state import create_initial_state, NovelContext
        
        context = NovelContext(
            user_id="test123",
            work_id="work456"
        )
        
        state = create_initial_state(
            user_input="你好",
            user_id="test123",
            session_id="session789",
            context=context
        )
        
        print("✅ 状态创建成功")
        print(f"   Core字段: {list(state['core'].keys())}")
        print(f"   Runtime字段: {list(state['runtime'].keys())}")
        print(f"   Metrics字段: {list(state['metrics'].keys())}")
        print(f"   User ID: {state['core']['user_id']}")
        print(f"   Session ID: {state['core']['session_id']}")
        print(f"   Work ID: {state['core']['work_id']}")
        return True
    except Exception as e:
        print(f"❌ 状态创建失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_checkpointer():
    """测试Checkpointer"""
    print("\n" + "=" * 60)
    print("测试2: Checkpointer")
    print("=" * 60)
    
    try:
        from app.langgraph_agent.selective_checkpointer import SelectiveCheckpointer
        from app.langgraph_agent.state import create_initial_state, NovelContext
        
        checkpointer = SelectiveCheckpointer()
        print("✅ Checkpointer创建成功")
        
        # 创建测试状态
        context = NovelContext(user_id="test123", work_id="work456")
        state = create_initial_state(
            user_input="测试",
            user_id="test123",
            session_id="session789",
            context=context
        )
        
        # 测试保存
        config = {"configurable": {"thread_id": "test_thread"}}
        checkpoint = {"channel_values": state}
        checkpointer.put(config, checkpoint)
        print("✅ Checkpoint保存成功")
        
        # 测试恢复
        restored = checkpointer.get(config)
        if restored:
            print("✅ Checkpoint恢复成功")
            restored_state = restored["channel_values"]
            print(f"   恢复的User ID: {restored_state['core']['user_id']}")
        else:
            print("❌ Checkpoint恢复失败")
            return False
        
        return True
    except Exception as e:
        print(f"❌ Checkpointer测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_graph_creation():
    """测试Graph创建"""
    print("\n" + "=" * 60)
    print("测试3: Graph创建")
    print("=" * 60)
    
    try:
        from app.langgraph_agent.graph import create_agent_graph
        
        graph = create_agent_graph()
        print("✅ Graph创建成功")
        print(f"   Graph类型: {type(graph)}")
        return True
    except Exception as e:
        print(f"❌ Graph创建失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """运行所有测试"""
    print("\n🧪 开始测试状态管理重构\n")
    
    results = []
    results.append(("状态创建", test_state_creation()))
    results.append(("Checkpointer", test_checkpointer()))
    results.append(("Graph创建", test_graph_creation()))
    
    print("\n" + "=" * 60)
    print("测试总结")
    print("=" * 60)
    
    for name, passed in results:
        status = "✅ 通过" if passed else "❌ 失败"
        print(f"{name}: {status}")
    
    all_passed = all(r[1] for r in results)
    print("\n" + ("🎉 所有测试通过!" if all_passed else "⚠️ 部分测试失败"))
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
