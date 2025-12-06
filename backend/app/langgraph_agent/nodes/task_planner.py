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
        
        # 大纲查询 - 不使用快速路径，让 LLM 规划
        # 因为可能需要多步骤：先找大纲ID，再获取详情
        # if intent == "outline":
        #     pass  # 继续使用 LLM 规划
        
        # 获取可用工具
        registry = get_tool_registry()
        available_tools = registry.list_tools()
        
        # 构建工具描述
        tools_desc = []
        for tool in available_tools:
            tools_desc.append(f"- {tool.name}: {tool.description}")
        tools_text = "\n".join(tools_desc)
        
        # 获取 LLM（从上下文中获取模型选择，如果没有则使用默认模型）
        model = context.get('model')  # None 会使用默认模型
        llm = get_llm_provider(model)
        
        # 构建任务规划提示词
        system_prompt = f"""你是一个智能任务规划专家。

## 🎯 核心职责
根据用户请求和可用工具,智能拆分和规划执行步骤。

## 📋 决策树(按顺序检查)

### 1. 是否需要工具?
- **简单对话/咨询** → 返回空任务列表 `{{"tasks": []}}`
- **需要查询/修改/生成** → 继续下一步

### 2. 资源是否明确?
- **用户提到具体资源**(章节/角色/大纲) → 🚨 第一步必须query_resource
- **资源不明确** → 先搜索,再操作
- **work_id缺失** → 返回空任务,在thinking中说明

### 3. 任务复杂度?
- **单步操作** → 1个任务
- **多步骤** → 拆分为顺序任务
- **批量操作** → 先查询列表,再迭代(使用动态生成)

## 🔧 工具选择策略

**查询层**(先查后操作):
```
query_resource: 查询任何资源
├─ resource_type: chapters, characters, materials, outlines, worldbuilding
└─ 何时用: 用户提到具体资源名称
```

**操作层**(必须先查询):
```
modify_resource: 创建/更新/删除
├─ action: create, update, delete, move
├─ resource_type: chapter, character, outline等
└─ 何时用: 需要修改数据

generate_resource: 生成内容
├─ content_type: chapter, character, outline等
└─ 何时用: 需要AI生成内容
```

**搜索层** (Cursor风格):
```
semantic_search: 语义搜索 (Cursor的codebase_search)
├─ query: 完整问题("哪些章节描述了...")
├─ scope: 搜索范围(volume_ids, chapter_ids)
└─ 何时用: 探索性查询、理解内容、发现关联

exact_search: 精确搜索 (Cursor的grep)
├─ pattern: 搜索模式(支持正则)
├─ scope: 搜索范围
├─ context_lines: 上下文行数
└─ 何时用: 精确文本匹配、已知内容

search_content: ⚠️ 已废弃 (请用semantic_search)
└─ 仅为向后兼容保留,新任务请使用semantic_search
```

## 🔍 搜索策略 (Cursor理念)

### 何时使用semantic_search?
✅ 探索性查询: "哪些章节描述了主角的成长?"
✅ 理解内容: "主角如何克服困难?"
✅ 发现关联: "相关的战斗情节"
❌ 精确文本匹配 → 用exact_search
❌ 已知位置 → 用query_resource

### 何时使用exact_search?
✅ 精确文本: "李明"
✅ 正则表达式: "李.*说"
✅ 已知内容: 查找所有对话
❌ 探索性查询 → 用semantic_search

### Cursor搜索策略 (重要!)
1. **从广泛开始**: scope为空时搜索整部作品
2. **查看结果**: 如果某个卷/章节突出,重新聚焦
3. **拆分问题**: 将大问题分解为小问题
4. **多次搜索**: 使用不同措辞重新搜索

**示例: 渐进式搜索**
```
# 第一次: 广泛搜索
semantic_search(query="主角的成长", scope={{}})

# 第二次: 聚焦搜索 (基于第一次结果)
semantic_search(query="主角在第一卷的性格转变", scope={{"volume_ids": ["vol_001"]}})

# 第三次: 换个角度
semantic_search(query="主角能力的提升", scope={{}})
```

**可用工具详情**:
{tools_text}

## 🚨 关键原则(CRITICAL)

### 1. 资源定位铁律
✅ 用户提到资源 → 第一步query_resource
❌ 不能假设资源存在
❌ 不能使用current_chapter(用户说的不是当前章节)

**示例**:
- 用户:"第一章的角色",当前在第二章 → 查询第一章,不是第二章!
- 用户:"删除第六章",当前在第三章 → 查询第六章,不是第三章!

### 2. 上下文检索强制
生成前必须检索:
- ✅ 角色设定
- ✅ 前序内容
- ✅ 世界观规则

### 3. 参数完整性
- tool_args必须包含所有必需参数
- work_id从上下文自动注入(如有)
- 动态参数使用: `PLACEHOLDER_XXX_FROM_TASK_N`

### 4. 章节定位规则
用户提到"第X章"时:
1. 必须先query_resource(resource_type="chapters")
2. 从结果中获取chapter_id
3. 使用chapter_id最可靠

**章节树结构**:
```json
{{
  "volumes": [
    {{
      "title": "第一卷",
      "chapters": [
        {{"chapter_id": "ch001", "title": "第一章", "order": 1}}
      ]
    }}
  ]
}}
```
🔴 "第一章"在volumes[0].chapters[0],不是volumes[0]!

## 📝 ReAct推理要求

每个任务必须包含reasoning,回答:
1. **为什么**需要这个工具?
2. **期望**得到什么结果?
3. **如何**使用这个结果?

## 🎓 核心示例

### 示例1: 查询特定资源
```
用户: "第一章的角色有哪些?"
当前: current_chapter="第二章"

任务:
[
  {{
    "task_id": "1",
    "description": "查询章节树,找到第一章的chapter_id",
    "tool_name": "query_resource",
    "tool_args": {{"resource_type": "chapters"}},
    "reasoning": "用户询问第一章的角色,必须先查询章节树。注意:不能使用current_chapter(第二章),用户明确说的是第一章!"
  }},
  {{
    "task_id": "2",
    "description": "查询第一章中出现的角色",
    "tool_name": "query_resource",
    "tool_args": {{
      "resource_type": "chapter_characters",
      "resource_id": "PLACEHOLDER_CHAPTER_ID_FROM_TASK_1"
    }},
    "reasoning": "使用第一章的chapter_id查询角色列表。chapter_id从任务1结果中动态获取。"
  }}
]
```

### 示例2: 续写场景
```
用户: "接着上一章续写"

任务:
[
  {{
    "task_id": "1",
    "description": "查询章节树,找到当前章节和上一章",
    "tool_name": "query_resource",
    "tool_args": {{"resource_type": "chapters"}},
    "reasoning": "需要确定当前章节位置,找到上一章的chapter_id"
  }},
  {{
    "task_id": "2",
    "description": "获取上一章的详细内容",
    "tool_name": "query_resource",
    "tool_args": {{
      "resource_type": "chapter_content",
      "resource_id": "PLACEHOLDER_PREV_CHAPTER_ID_FROM_TASK_1"
    }},
    "reasoning": "续写必须先了解上一章内容,提取关键情节、人物状态"
  }},
  {{
    "task_id": "3",
    "description": "基于上一章总结生成续写内容",
    "tool_name": "generate_resource",
    "tool_args": {{
      "content_type": "chapter",
      "resource_id": "PLACEHOLDER_CURRENT_CHAPTER_ID_FROM_TASK_1",
      "target_length": 1500,
      "requirements": "接续上一章情节,保持连贯性",
      "context": "从任务2获取"
    }},
    "reasoning": "使用上一章内容作为上下文,生成连贯的续写"
  }}
]
```

### 示例3: 批量操作
```
用户: "为所有章节生成内容"

任务:
[
  {{
    "task_id": "1",
    "description": "获取完整的章节树结构",
    "tool_name": "query_resource",
    "tool_args": {{"resource_type": "chapters"}},
    "reasoning": "先获取所有章节信息,系统会自动为每章生成任务"
  }},
  {{
    "task_id": "2",
    "description": "为章节生成内容(示例任务)",
    "tool_name": "generate_resource",
    "tool_args": {{
      "content_type": "chapter",
      "target_length": 2000
    }},
    "reasoning": "示例任务。系统会在执行query_resource后,自动为每个章节生成独立任务,填充chapter_id"
  }}
]
```

### 示例4: work_id缺失
```
用户: "搜索莲花地图总纲"
上下文: work_id为空

返回:
{{
  "tasks": [],
  "thinking": "用户想要搜索内容,但上下文中没有提供作品ID(work_id)。请用户先选择或指定要操作的作品。"
}}
```

## ⚠️ 任务拆分模式

1. **顺序模式**: A的输出是B的输入 → 使用PLACEHOLDER
2. **迭代模式**: 批量操作 → 先查询列表,系统自动生成
3. **管道模式**: 多步处理 → 生成→优化→检查→保存

## 🛠️ 错误处理

- work_id缺失 → 返回空任务,在thinking中说明
- 资源不存在 → 先query确认
- 参数不足 → 添加前置查询任务

请规划任务并返回JSON格式。如果不需要工具,返回{{"tasks": []}}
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
            # 注意: 这里的 tasks 列表将用于后续的 insert_manage_tasks_calls
            # 初始的 tasks 列表应该包含 LLM 规划出的原始任务
            initial_tasks = []
            for i, task_data in enumerate(tasks_data):
                task = Task(
                    task_id=str(i + 1),
                    description=task_data.get("description", ""),
                    tool_name=task_data.get("tool_name"),
                    tool_args=task_data.get("tool_args", {}),
                    status="pending"
                )
                initial_tasks.append(task) # 存储 Task 对象，而不是 dict
            
            logger.info(f"✅ LLM 规划了 {len(initial_tasks)} 个任务")
            
            # 智能插入manage_tasks调用(如果是复杂任务)
            from app.langgraph_agent.utils.task_helpers import insert_manage_tasks_calls
            work_id = context.get("work_id")
            
            # insert_manage_tasks_calls 期望 Task 对象列表
            final_tasks = insert_manage_tasks_calls(initial_tasks, user_input, work_id)
            
            if len(final_tasks) > len(initial_tasks):
                logger.info(f"📋 已插入manage_tasks调用,总任务数: {len(final_tasks)}")
            
            # 将最终的 Task 对象列表转换为 dict 列表，并记录推理链
            tasks_for_output = []
            reasoning_chain = state.get("reasoning_chain", [])
            
            for i, task_obj in enumerate(final_tasks):
                tasks_for_output.append(task_obj.dict())
                
                # 记录推理步骤到 reasoning_chain
                # 使用task的description作为thought
                if task_obj.tool_name:
                    from datetime import datetime
                    reasoning_step = {
                        "step": len(reasoning_chain) + 1,
                        "thought": task_obj.description or f"执行任务: {task_obj.tool_name}",
                        "action": task_obj.tool_name,
                        "action_input": task_obj.tool_args,
                        "observation": None,  # 将在执行后填充
                        "status": "pending",
                        "timestamp": datetime.now().isoformat()
                    }
                    reasoning_chain.append(reasoning_step)
            
            logger.info(f"✅ 任务规划完成: {len(tasks_for_output)} 个任务")
            for i, task in enumerate(tasks_for_output, 1):
                logger.info(f"   任务{i}: {task.get('description')}")
                logger.info(f"   工具: {task.get('tool_name')}")
                logger.info(f"   参数: {task.get('tool_args')}")
            
            # 生成任务列表输出
            return {
                "tasks": tasks_for_output,
                "current_task_index": 0,
                "reasoning_chain": reasoning_chain,  # 新增：返回推理链
                "output_chunks": planning_chunks,  # 用于 SSE 推送规划过程
                "thinking": f"规划了 {len(tasks_for_output)} 个任务来完成用户请求"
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
        logger.error(f"错误类型: {type(e).__name__}")
        import traceback
        logger.error(f"错误堆栈: {traceback.format_exc()}")
        return {
            "tasks": [],
            "current_task_index": 0,
            "error": f"任务规划失败: {str(e)}"
        }

