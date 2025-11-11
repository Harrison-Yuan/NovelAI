"""
任务规划节点
根据意图规划具体的执行任务
"""

from typing import Dict, Any, List
from app.langgraph_agent.state import AgentState, Task
from app.tools.registry import get_tool_registry
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def plan_tasks_node(state: AgentState) -> Dict[str, Any]:
    """
    任务规划节点
    
    根据用户意图规划需要执行的任务：
    - 如果是简单对话，不需要工具
    - 如果是编辑/生成/分析，规划具体的工具调用
    - 如果是复杂任务，分解为多个子任务
    
    Args:
        state: 当前状态
        
    Returns:
        更新后的状态
    """
    logger.info("📋 开始规划任务...")
    
    intent = state.get("intent", "chat")
    user_input = state.get("user_input", "")
    context = state.get("context", {})
    
    try:
        # 简单对话，不需要工具
        if intent == "chat":
            logger.info("💬 识别为简单对话，直接响应")
            return {
                "tasks": [],
                "current_task_index": 0,
                "output_chunks": ["💬 这是一个简单对话，无需使用工具"],
                "thinking": "用户只是想聊天，不需要调用工具"
            }
        
        # 获取可用工具
        registry = get_tool_registry()
        available_tools = registry.list_tools()
        
        # 构建工具描述
        tools_desc = []
        for tool in available_tools:
            tools_desc.append(f"- {tool.name}: {tool.description}")
        tools_text = "\n".join(tools_desc)
        
        # 获取 LLM
        llm = get_llm_provider()
        
        # 构建任务规划提示词
        system_prompt = f"""你是一个任务规划助手。根据用户请求和可用工具，规划执行步骤。

可用工具:
{tools_text}

请规划任务并返回 JSON 格式：
{{
  "tasks": [
    {{
      "task_id": "1",
      "description": "任务描述",
      "tool_name": "工具名称",
      "tool_args": {{"参数名": "参数值"}}
    }}
  ]
}}

如果不需要工具，返回空数组 {{"tasks": []}}
"""
        
        user_prompt = f"""用户请求: {user_input}

意图类型: {intent}

上下文:
- 作品ID: {context.get('work_id', '未指定')}
- 当前章节: {context.get('current_chapter', '未指定')}
- 选中文本: {context.get('selected_text', '无')[:100] if context.get('selected_text') else '无'}

请规划任务:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        # 调用 LLM
        response = await llm.chat(messages, temperature=0.5, max_tokens=500)
        
        # 解析响应
        import json
        try:
            result = json.loads(response.content.strip())
            tasks_data = result.get("tasks", [])
            
            # 转换为 Task 对象
            tasks = []
            for i, task_data in enumerate(tasks_data):
                task = Task(
                    task_id=str(i + 1),
                    description=task_data.get("description", ""),
                    tool_name=task_data.get("tool_name"),
                    tool_args=task_data.get("tool_args", {}),
                    status="pending"
                )
                tasks.append(task.dict())
            
            logger.info(f"✅ 任务规划完成: {len(tasks)} 个任务")
            
            # 生成任务列表输出
            task_list_text = []
            for i, task in enumerate(tasks):
                desc = task.get("description", "")
                tool = task.get("tool_name", "")
                task_list_text.append(f"{i+1}. {desc} (工具: {tool})")
            
            output_chunks = [
                f"📋 正在规划任务...",
                f"\n✅ 已规划 {len(tasks)} 个任务:"
            ]
            if task_list_text:
                output_chunks.append("\n" + "\n".join(task_list_text))
            
            return {
                "tasks": tasks,
                "current_task_index": 0,
                "output_chunks": output_chunks,
                "thinking": f"规划了 {len(tasks)} 个任务来完成用户请求"
            }
            
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse task planning response: {e}")
            # 如果解析失败，返回空任务列表（将直接响应）
            return {
                "tasks": [],
                "current_task_index": 0
            }
        
    except Exception as e:
        logger.error(f"❌ 任务规划失败: {e}")
        return {
            "tasks": [],
            "current_task_index": 0,
            "error": f"任务规划失败: {str(e)}"
        }

