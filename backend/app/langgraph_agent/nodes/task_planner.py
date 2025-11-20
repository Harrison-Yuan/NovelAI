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

**重要规则**：
1. tool_args 必须包含所有必需参数
2. work_id 会自动注入，不需要在 tool_args 中指定
3. 从用户输入中提取参数值

**示例 1 - 创建单个卷**：
用户: "创建第二卷"
返回: {{
  "tasks": [{{
    "task_id": "1",
    "description": "创建第二卷",
    "tool_name": "create_volume",
    "tool_args": {{"title": "第二卷"}},
    "reasoning": "用户明确要求创建第二卷，使用 create_volume 工具可以直接创建"
  }}]
}}

**示例 2 - 创建章节**：
用户: "在第一卷下创建第一章"
返回: {{
  "tasks": [{{
    "task_id": "1",
    "description": "创建第一章",
    "tool_name": "create_chapter",
    "tool_args": {{"volume_id": 1, "title": "第一章"}},
    "reasoning": "用户指定了卷（第一卷，volume_id=1）和章节标题，使用 create_chapter 创建单个章节"
  }}]
}}

**示例 3 - 批量创建（重要）**：
用户: "按照大纲生成5个卷，每个卷5个章节"
返回: {{
  "tasks": [{{
    "task_id": "1",
    "description": "批量创建5个卷和章节",
    "tool_name": "create_volumes_and_chapters",
    "tool_args": {{
      "volumes": [
        {{
          "title": "第一卷：开端",
          "chapters": [
            {{"title": "第一章"}},
            {{"title": "第二章"}},
            {{"title": "第三章"}},
            {{"title": "第四章"}},
            {{"title": "第五章"}}
          ]
        }},
        {{
          "title": "第二卷：发展",
          "chapters": [
            {{"title": "第一章"}},
            {{"title": "第二章"}},
            {{"title": "第三章"}},
            {{"title": "第四章"}},
            {{"title": "第五章"}}
          ]
        }}
      ],
      "preview_mode": false
    }}
  }}]
}}

**关键要求**：
- 如果用户要求"生成多个卷和章节"或"按照大纲生成"，使用 create_volumes_and_chapters 工具
- 如果只创建单个卷或章节，使用 create_volume 或 create_chapter 工具
- 不要只返回文本描述，必须生成实际的工具调用任务
- preview_mode 默认设为 false，直接创建
- **重要**：在创建卷和章节之前，应该先使用 get_chapter_tree 工具查看现有的章节结构，避免重复创建

**示例 4 - 先查看再创建**：
用户: "按照大纲生成卷和章节"
返回: {{
  "tasks": [
    {{
      "task_id": "1",
      "description": "查看当前章节树结构",
      "tool_name": "get_chapter_tree",
      "tool_args": {{}},
      "reasoning": "需要先查看现有的章节结构，避免重复创建，并确定从哪个卷号开始"
    }},
    {{
      "task_id": "2",
      "description": "批量创建卷和章节",
      "tool_name": "create_volumes_and_chapters",
      "tool_args": {{
        "volumes": [...],
        "preview_mode": false
      }},
      "reasoning": "用户要求批量生成，使用 create_volumes_and_chapters 可以一次性创建多个卷和章节"
    }}
  ]
}}

**示例 5 - 批量删除（重要：优先使用标题）**：
用户: "删除第1卷和第2卷"
返回: {{
  "tasks": [
    {{
      "task_id": "1",
      "description": "查看当前章节树，确认要删除的卷",
      "tool_name": "get_chapter_tree",
      "tool_args": {{}}
    }},
    {{
      "task_id": "2",
      "description": "删除第1卷和第2卷",
      "tool_name": "delete_volumes_and_chapters",
      "tool_args": {{
        "volume_titles": ["第1卷", "第2卷"]
      }}
    }}
  ]
}}

**删除操作的关键规则**：
1. ✅ **优先使用 volume_titles 和 chapter_titles**（支持模糊匹配）
2. ❌ **不要使用 volume_ids 和 chapter_ids**（除非你从 get_chapter_tree 结果中获得了确切的 ID）
3. 原因：卷/章节的 ID 不等于顺序号，"第3卷"的 ID 可能是 17 而不是 3

**ReAct 推理要求（重要）**：
每个任务必须包含 `reasoning` 字段，解释：
1. **为什么**需要这个工具？
2. **期望**得到什么结果？
3. **如何**使用这个结果？

示例：
{{
  "task_id": "1",
  "description": "查看章节树",
  "tool_name": "get_chapter_tree",
  "tool_args": {{}},
  "reasoning": "需要先查看所有卷的信息，因为用户说的'第三卷'可能不是 ID=3，需要通过标题来确认真实的卷 ID"
}}

请规划任务并返回 JSON 格式。如果不需要工具，返回 {{"tasks": []}}
"""
        
        user_prompt = f"""用户请求: {user_input}

意图类型: {intent}

上下文:
- 作品ID: {context.get('work_id', '未指定')}
- 当前章节: {context.get('current_chapter', '未指定')}

请规划任务（必须包含所有必需参数）:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        # 使用流式调用（增加 max_tokens 以支持复杂任务规划）
        # DeepSeek Chat (deepseek-chat) 的最大输出限制是 8000 tokens
        import json
        import re
        
        planning_chunks = []
        async for chunk in llm.stream_chat(messages, temperature=0.5, max_tokens=8000):
            planning_chunks.append(chunk)
        
        # 解析完整响应
        full_response = "".join(planning_chunks)
        
        logger.debug(f"LLM 响应长度: {len(full_response)}, 前200字符: {full_response[:200]}")
        
        try:
            # 尝试提取 JSON（可能被包裹在 markdown 代码块中）
            content = full_response.strip()
            
            # 移除可能的 markdown 代码块标记
            if content.startswith("```"):
                content = re.sub(r'^```(?:json)?\s*', '', content)
                content = re.sub(r'\s*```$', '', content)
            
            # 尝试修复不完整的 JSON（如果被截断）
            if not content.endswith('}') and not content.endswith(']'):
                logger.warning("JSON 可能被截断，尝试修复...")
                # 找到最后一个完整的对象
                last_complete = content.rfind('}')
                if last_complete > 0:
                    # 截取到最后一个完整对象
                    content = content[:last_complete + 1]
                    # 补充缺失的结束符
                    if content.count('[') > content.count(']'):
                        content += ']'
                    if content.count('{') > content.count('}'):
                        content += '}'
                    logger.debug(f"修复后的 JSON: {content[-200:]}")
            
            result = json.loads(content)
            tasks_data = result.get("tasks", [])
            
            # 转换为 Task 对象，并记录推理链
            tasks = []
            reasoning_chain = state.get("reasoning_chain", [])
            
            for i, task_data in enumerate(tasks_data):
                task = Task(
                    task_id=str(i + 1),
                    description=task_data.get("description", ""),
                    tool_name=task_data.get("tool_name"),
                    tool_args=task_data.get("tool_args", {}),
                    status="pending"
                )
                tasks.append(task.dict())
                
                # 记录推理步骤到 reasoning_chain
                reasoning = task_data.get("reasoning", "")
                if reasoning or task.tool_name:
                    from datetime import datetime
                    reasoning_step = {
                        "step": len(reasoning_chain) + 1,
                        "thought": reasoning or f"执行任务: {task.description}",
                        "action": task.tool_name,
                        "action_input": task.tool_args,
                        "observation": None,  # 将在执行后填充
                        "status": "pending",
                        "timestamp": datetime.now().isoformat()
                    }
                    reasoning_chain.append(reasoning_step)
            
            logger.info(f"✅ 任务规划完成: {len(tasks)} 个任务")
            for i, task in enumerate(tasks, 1):
                logger.info(f"   任务{i}: {task.get('description')}")
                logger.info(f"   工具: {task.get('tool_name')}")
                logger.info(f"   参数: {task.get('tool_args')}")
            
            # 生成任务列表输出
            return {
                "tasks": tasks,
                "current_task_index": 0,
                "reasoning_chain": reasoning_chain,  # 新增：返回推理链
                "output_chunks": planning_chunks,  # 用于 SSE 推送规划过程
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

