"""
修复tool_executor.py中的返回值
将旧字段名映射到新的状态结构
"""

import re
from pathlib import Path

def fix_tool_executor():
    file_path = Path("/Users/harrison/myDocument/novelai/backend/app/langgraph_agent/nodes/tool_executor.py")
    content = file_path.read_text(encoding='utf-8')
    
    # 在文件开头添加导入(如果还没有)
    if "from app.langgraph_agent.state import update_core" not in content:
        # 找到现有的state导入
        content = content.replace(
            "from app.langgraph_agent.state import AgentState",
            "from app.langgraph_agent.state import AgentState, update_core, update_runtime, increment_tool_calls"
        )
    
    # 替换返回语句中的字段名
    # "current_task_index" -> 使用update_core
    # "tool_results" -> "task_results"
    # "tasks" -> 保持
    # "should_continue" -> 移到runtime
    # "error" -> 保持在core
    
    # 简单的字段名替换
    content = content.replace('"tool_results":', '"task_results":')
    content = content.replace("'tool_results':", "'task_results':")
    
    file_path.write_text(content, encoding='utf-8')
    print(f"✅ 已更新: {file_path}")

if __name__ == "__main__":
    fix_tool_executor()
