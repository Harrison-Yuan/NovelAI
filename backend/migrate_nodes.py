"""
节点状态访问迁移脚本
自动更新所有节点以使用新的分层状态结构
"""

import re
from pathlib import Path

# 状态字段映射规则
CORE_FIELDS = [
    "user_id", "session_id", "work_id", "user_input", "final_output",
    "tasks", "current_task_index", "task_results", "reasoning_chain",
    "conversation_history", "novel_context", "iteration", "max_iterations",
    "status", "error"
]

RUNTIME_FIELDS = [
    "current_thought", "current_tool", "output_buffer", "intent",
    "should_continue", "needs_replan", "replan_reason", "needs_clarification"
]

METRICS_FIELDS = [
    "total_duration_ms", "llm_call_count", "tool_call_count",
    "error_count", "retry_count", "success_rate"
]

def migrate_node_file(file_path: Path):
    """迁移单个节点文件"""
    print(f"迁移文件: {file_path}")
    
    content = file_path.read_text(encoding='utf-8')
    original_content = content
    
    # 1. 添加导入
    if "from app.langgraph_agent.state import update_core" not in content:
        # 在state导入后添加辅助函数导入
        content = content.replace(
            "from app.langgraph_agent.state import AgentState",
            "from app.langgraph_agent.state import AgentState, update_core, update_runtime, update_metrics, increment_llm_calls, increment_tool_calls"
        )
    
    # 2. 在节点函数开头添加状态解构
    # 查找节点函数定义
    node_func_pattern = r'(async def \w+_node\(state: AgentState\).*?:.*?\n)(    """.*?""".*?\n)?'
    
    def add_state_destructuring(match):
        func_def = match.group(1)
        docstring = match.group(2) or ""
        
        # 检查是否已经有状态解构
        if "core = state[\"core\"]" in docstring:
            return match.group(0)
        
        state_destructuring = '''    
    # 使用新的状态结构
    core = state["core"]
    runtime = state["runtime"]
    metrics = state["metrics"]
    
'''
        return func_def + docstring + state_destructuring
    
    content = re.sub(node_func_pattern, add_state_destructuring, content)
    
    # 3. 替换状态字段访问
    # state.get("field") -> core.get("field") 或 runtime.get("field")
    for field in CORE_FIELDS:
        # state.get("field", default)
        content = re.sub(
            rf'state\.get\("{field}"([^)]*)\)',
            rf'core.get("{field}"\1)',
            content
        )
        # state["field"]
        content = re.sub(
            rf'state\["{field}"\]',
            rf'core["{field}"]',
            content
        )
    
    for field in RUNTIME_FIELDS:
        content = re.sub(
            rf'state\.get\("{field}"([^)]*)\)',
            rf'runtime.get("{field}"\1)',
            content
        )
        content = re.sub(
            rf'state\["{field}"\]',
            rf'runtime["{field}"]',
            content
        )
    
    for field in METRICS_FIELDS:
        content = re.sub(
            rf'state\.get\("{field}"([^)]*)\)',
            rf'metrics.get("{field}"\1)',
            content
        )
        content = re.sub(
            rf'state\["{field}"\]',
            rf'metrics["{field}"]',
            content
        )
    
    # 4. 替换返回语句 - 使用辅助函数
    # 查找 return { ... } 模式
    # 这个比较复杂,需要手动处理
    
    # 保存文件
    if content != original_content:
        file_path.write_text(content, encoding='utf-8')
        print(f"✅ 已更新: {file_path}")
        return True
    else:
        print(f"⏭️  无需更新: {file_path}")
        return False

def main():
    """主函数"""
    nodes_dir = Path("/Users/harrison/myDocument/novelai/backend/app/langgraph_agent/nodes")
    
    # 需要迁移的节点文件
    node_files = [
        "understand_context.py",
        "execute_tools.py",
        "validate_and_review.py",
        "stream_output.py",
        "reflect_and_improve.py"
    ]
    
    updated_count = 0
    for filename in node_files:
        file_path = nodes_dir / filename
        if file_path.exists():
            if migrate_node_file(file_path):
                updated_count += 1
        else:
            print(f"⚠️  文件不存在: {file_path}")
    
    print(f"\n完成! 更新了 {updated_count}/{len(node_files)} 个文件")

if __name__ == "__main__":
    main()
