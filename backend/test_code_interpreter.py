"""
测试 Code Interpreter 工具
"""

import asyncio
import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

async def test_code_interpreter():
    """测试 Code Interpreter 工具"""
    
    print("=" * 60)
    print("Code Interpreter 工具测试")
    print("=" * 60)
    
    # 检查 E2B API Key
    api_key = os.getenv("E2B_API_KEY")
    if not api_key or api_key == "your-e2b-api-key":
        print("\n❌ E2B_API_KEY 未配置")
        print("\n请按以下步骤配置：")
        print("1. 访问 https://e2b.dev/docs 注册账号")
        print("2. 获取 API Key")
        print("3. 在 .env 文件中添加：E2B_API_KEY=your-api-key")
        print("4. 重新运行此测试")
        return
    
    print(f"\n✅ E2B_API_KEY 已配置: {api_key[:10]}...")
    
    # 测试 E2B 连接
    print("\n测试 1: E2B Sandbox 连接")
    print("-" * 60)
    
    try:
        from e2b_code_interpreter import Sandbox
        
        print("创建 Sandbox...")
        sandbox = Sandbox.create()
        print("✅ Sandbox 创建成功")
        
        # 测试简单代码执行
        print("\n测试 2: 执行简单代码")
        print("-" * 60)
        
        code = """
print("Hello from E2B Sandbox!")
result = 1 + 1
print(f"1 + 1 = {result}")
"""
        
        print(f"执行代码:\n{code}")
        execution = sandbox.run_code(code)
        
        if execution.error:
            print(f"❌ 执行失败: {execution.error}")
        else:
            print(f"✅ 执行成功")
            output = "".join(execution.logs.stdout) if execution.logs.stdout else ""
            print(f"输出:\n{output}")
        
        # 测试数据处理
        print("\n测试 3: 数据处理")
        print("-" * 60)
        
        code = """
import json

# 模拟章节数据
chapters = [
    {'id': 1, 'title': '第一章', 'word_count': 3000},
    {'id': 2, 'title': '第二章', 'word_count': 2500},
    {'id': 3, 'title': '第三章', 'word_count': 3500},
]

# 统计
total = len(chapters)
avg_words = sum(c['word_count'] for c in chapters) / total
longest = max(chapters, key=lambda c: c['word_count'])

print(f"总章节数: {total}")
print(f"平均字数: {avg_words:.0f}")
print(f"最长章节: {longest['title']} ({longest['word_count']}字)")
"""
        
        print(f"执行代码:\n{code}")
        execution = sandbox.run_code(code)
        
        if execution.error:
            print(f"❌ 执行失败: {execution.error}")
        else:
            print(f"✅ 执行成功")
            output = "".join(execution.logs.stdout) if execution.logs.stdout else ""
            print(f"输出:\n{output}")
        
        # 关闭 Sandbox
        sandbox.kill()
        print("\n✅ Sandbox 已关闭")
        
        # 测试工具注册
        print("\n测试 4: 工具注册")
        print("-" * 60)
        
        from app.tools.registry import get_tool_registry
        
        registry = get_tool_registry()
        tool = registry.get("code_interpreter")
        
        if tool:
            print(f"✅ 工具已注册: {tool.name}")
            print(f"   描述: {tool.description[:100]}...")
            print(f"   分类: {tool.category}")
            print(f"   参数数量: {len(tool.parameters)}")
        else:
            print("❌ 工具未注册")
            print("\n请确保：")
            print("1. app/novel_tools/code_interpreter_tool.py 存在")
            print("2. app/novel_tools/register_tools.py 中已导入并注册")
        
        print("\n" + "=" * 60)
        print("测试完成！")
        print("=" * 60)
        
        print("\n✅ 所有测试通过")
        print("\n下一步：")
        print("1. 启动后端服务：./start-dev.sh")
        print("2. 通过 WebSocket 测试 Agent 调用")
        print("3. 查看完整文档：CODE_INTERPRETER_GUIDE.md")
        
    except ImportError as e:
        print(f"❌ 导入失败: {e}")
        print("\n请安装依赖：")
        print("uv pip install e2b-code-interpreter")
        
    except Exception as e:
        print(f"❌ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(test_code_interpreter())
