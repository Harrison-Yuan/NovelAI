"""
分析和规划节点（完整版）

整合功能:
1. 意图分析 (原 analyze_intent) - 保留完整规则
2. 需求分析 (新增) - 新功能
3. 任务规划 (原 plan_tasks) - 保留完整提示词
"""

from typing import Dict, Any, List, Optional
import json
import re
from pathlib import Path
from app.langgraph_agent.state import AgentState, Task
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.langgraph_agent.sse_helper import push_status, push_thinking_step, push_planning
from app.langgraph_agent.task_inference import _infer_task_type

logger = get_logger(__name__)


async def load_memory_bank_context(
    task_type: Optional[str] = None,
    work_id: Optional[str] = None,
    session_id: Optional[str] = None
) -> str:
    """加载 memory-bank 上下文（使用 ContextEngine）
    
    Args:
        task_type: 任务类型（如 'chapter_writing', 'character_query'）
        work_id: 作品ID
        session_id: 会话ID
    
    Returns:
        str: 组合后的上下文文本
    """
    try:
        from app.langgraph_agent.context_engine import get_context_engine
        
        context_engine = get_context_engine()
        context = context_engine.load_context(
            task_type=task_type,
            work_id=work_id,
            session_id=session_id,
            layers=['core', 'domain']
        )
        
        if context:
            logger.info(f"📚 上下文加载成功: size={len(context)} bytes")
        else:
            logger.warning("⚠️ 上下文为空")
        
        return context or ""
    
    except Exception as e:
        logger.error(f"❌ 上下文加载失败: {e}")
        return ""


# ==================== 工作流路由 ====================

# 关键词映射表
WORKFLOW_KEYWORDS = {
    "generation": ["续写", "生成", "写一段", "帮我写", "继续写", "创作内容", "写下去"],
    "polishing": ["润色", "优化", "改写", "美化", "修饰", "提升语言", "润色一下"],
    "creation": ["新建小说", "新建作品", "开始创作", "新故事", "创建项目", "新开小说"],
    "consistency": ["检测", "分析矛盾", "逻辑问题", "一致性", "校验", "有没有bug", "检查矛盾"],
    "query": ["查询", "有哪些", "是什么", "第几章", "告诉我", "介绍", "什么关系", "谁是"],
    "editing": ["修改", "删除", "移动", "重命名", "更新", "改一下", "把这段"],
}


def route_to_workflow(user_input: str) -> str:
    """根据用户输入路由到对应工作流
    
    Args:
        user_input: 用户输入文本
        
    Returns:
        工作流类型: generation/polishing/creation/consistency/query/editing
    """
    user_input_lower = user_input.lower()
    
    # 按优先级匹配（creation > generation > polishing > consistency > editing > query）
    priority_order = ["creation", "generation", "polishing", "consistency", "editing", "query"]
    
    for workflow_type in priority_order:
        keywords = WORKFLOW_KEYWORDS.get(workflow_type, [])
        for kw in keywords:
            if kw in user_input_lower:
                logger.info(f"🎯 工作流路由: '{kw}' → {workflow_type}")
                return workflow_type
    
    # 默认返回查询
    logger.info(f"🎯 工作流路由: 默认 → query")
    return "query"


# ==================== 工具按需加载 ====================

# 工作流类型到工具分类的映射
# 每个工作流只加载相关的工具分类，减少 Token 消耗
WORKFLOW_TO_TOOL_CATEGORIES = {
    "query": ["图查询层", "章节查询层", "语义搜索层", "世界观设定层"],
    "generation": ["本地化章节层", "图查询层", "章节查询层"],
    "polishing": ["本地化章节层", "章节查询层"],
    "creation": ["本地化章节层", "编辑器 API 层"],
    "editing": ["本地化章节层", "编辑器 API 层"],
    "consistency": ["图查询层", "章节查询层"],
}

# 核心工具（始终包含，确保基本功能可用）
CORE_TOOLS = ["get_chapter_tree", "get_chapter_content"]


def get_relevant_tools(workflow_type: str) -> list:
    """根据工作流类型获取相关工具
    
    Args:
        workflow_type: 工作流类型
        
    Returns:
        相关工具列表
    """
    from app.tools.registry import get_tool_registry
    
    registry = get_tool_registry()
    all_tools = registry.list_tools()
    
    # 获取该工作流需要的工具分类
    categories = WORKFLOW_TO_TOOL_CATEGORIES.get(workflow_type, [])
    
    if not categories:
        # 未知工作流，返回所有工具
        logger.warning(f"⚠️ 未知工作流类型 '{workflow_type}'，加载所有工具")
        return all_tools
    
    relevant_tools = []
    core_tool_names = set(CORE_TOOLS)
    
    for tool in all_tools:
        tool_name = tool.name if hasattr(tool, 'name') else str(tool)
        tool_category = tool.category if hasattr(tool, 'category') else 'general'
        
        # 核心工具始终包含
        if tool_name in core_tool_names:
            relevant_tools.append(tool)
            continue
        
        # 检查工具分类是否在需要的分类中
        if tool_category in categories:
            relevant_tools.append(tool)
    
    tool_names = [t.name if hasattr(t, 'name') else str(t) for t in relevant_tools]
    logger.info(f"📋 工作流 '{workflow_type}' 加载 {len(relevant_tools)} 个工具: {tool_names}")
    
    return relevant_tools


def load_workflow(workflow_type: str) -> str:
    """加载指定工作流文档
    
    Args:
        workflow_type: 工作流类型
        
    Returns:
        工作流文档内容
    """
    try:
        current_file = Path(__file__)
        backend_root = current_file.parent.parent.parent.parent
        workflow_path = backend_root / 'memory-bank' / 'workflows' / f'@{workflow_type}.md'
        
        if workflow_path.exists():
            with open(workflow_path, 'r', encoding='utf-8') as f:
                content = f.read()
                logger.info(f"📋 加载工作流: @{workflow_type}.md")
                return content
        else:
            logger.warning(f"⚠️ 工作流文件不存在: {workflow_path}")
            return ""
            
    except Exception as e:
        logger.error(f"❌ 加载工作流失败: {e}")
        return ""


async def load_workflow_context(user_input: str) -> tuple[str, str]:
    """根据用户输入加载对应工作流上下文
    
    Args:
        user_input: 用户输入
        
    Returns:
        (workflow_type, workflow_content)
    """
    workflow_type = route_to_workflow(user_input)
    workflow_content = load_workflow(workflow_type)
    
    return workflow_type, workflow_content


def _detect_artifact_feedback(user_input: str) -> str:
    """
    检测用户输入是否是对 Artifact 的反馈
    
    Returns:
        "approve" - 用户同意/批准
        "reject" - 用户拒绝/取消
        "modify" - 用户有修改建议
        "new" - 这是新的请求
    """
    user_input_lower = user_input.lower().strip()
    
    # 批准关键词
    approve_keywords = [
        "好", "行", "可以", "对", "没问题", "ok", "yes", "确认", "同意",
        "开始", "执行", "go", "批准", "通过", "就这样", "按这个来",
        "嗯", "是的", "好的", "可以的", "没意见", "同意执行"
    ]
    
    # 拒绝关键词
    reject_keywords = [
        "不", "不行", "取消", "算了", "不要", "no", "cancel", "拒绝",
        "停止", "放弃", "不用了", "别", "不需要", "不做了"
    ]
    
    # 检查是否是简短的批准/拒绝
    if len(user_input_lower) <= 10:
        for kw in approve_keywords:
            if user_input_lower in kw or kw in user_input_lower:
                return "approve"
        
        for kw in reject_keywords:
            if user_input_lower in kw or kw in user_input_lower:
                return "reject"
    
    # 如果是较长的输入，视为修改建议
    if len(user_input) > 10:
        # 检查是否明确拒绝
        for kw in reject_keywords:
            if user_input_lower.startswith(kw):
                return "reject"
        
        # 检查是否明确批准
        for kw in approve_keywords:
            if user_input_lower == kw:
                return "approve"
        
        # 其他较长输入视为修改建议
        return "modify"
    
    # 默认视为新请求（不处理 Artifact）
    return "new"


def _generate_plan_document_from_tasks(
    user_input: str,
    tasks: List,
    understanding: Dict[str, Any],
    strategy: Dict[str, Any]
) -> str:
    """
    从任务列表生成 Markdown 格式的计划文档
    
    Args:
        user_input: 用户输入
        tasks: 任务列表
        understanding: 理解分析结果
        strategy: 策略分析结果
        
    Returns:
        Markdown 格式的计划文档
    """
    user_goal = understanding.get("user_goal", user_input)
    approach = strategy.get("approach", "按顺序执行任务")
    
    lines = [
        "## 📋 执行计划",
        "",
        f"### 任务目标",
        f"{user_goal}",
        "",
        f"### 执行策略",
        f"{approach}",
        "",
        "### 执行步骤",
    ]
    
    for i, task in enumerate(tasks, 1):
        task_dict = task.dict() if hasattr(task, 'dict') else task
        description = task_dict.get("description", "")
        tool_name = task_dict.get("tool_name", "")
        lines.append(f"{i}. [ ] {description}")
        if tool_name:
            lines.append(f"   - 工具: `{tool_name}`")
    
    lines.extend([
        "",
        "### 预估时间",
        f"约 {len(tasks) * 30} 秒 - {len(tasks)} 分钟",
        "",
        "---",
        "👉 回复「确认」开始执行，或提出修改意见。"
    ])
    
    return "\n".join(lines)


class AnalysisAndPlanning:
    """分析和规划处理器"""
    
    @staticmethod
    async def unified_analyze_and_plan(
        user_input: str,
        context: Dict[str, Any],
        available_tools: List[str],
        conversation_history: List[Dict[str, Any]] = None,
        session_id: str = None  # 🔥 添加 session_id 参数
    ) -> Dict[str, Any]:
        """
        统一的端到端分析和规划（方案B）
        
        🔥 混合策略（与 Antigravity 对齐）:
        - 复杂任务: 使用 Planner Subagent，生成 Artifact 等待审批
        - 简单任务: 使用当前快速规划逻辑
        
        Args:
            user_input: 用户输入
            context: 上下文信息
            available_tools: 可用工具列表
            
        Returns:
            {
                "understanding": {...},
                "strategy": {...},
                "tasks": [任务列表],
                "reasoning": "完整推理过程",
                # 🔥 新增：如果是 Planning Mode
                "pending_artifact": artifact_id,  # 待审批的 Artifact
                "mode": "planning" | "fast"
            }
        """
        logger.info("🎯 端到端分析和规划...")
        
        # 推送分析状态
        await push_status("analyzing", "正在分析用户意图和需求...")
        
        try:
            # 🔥 导入复杂度评估（移除了 ArtifactStore 检查，现在由 analyze_and_plan_node 处理）
            from app.langgraph_agent.subagents import assess_complexity, PlannerSubagent
            
            # 🔥 混合策略 - 判断复杂度
            complexity = assess_complexity(user_input, context)
            logger.info(f"📊 任务复杂度评估: {complexity}")
            logger.info(f"🔍 [DEBUG] session_id={session_id}, complexity={complexity}, should_plan={complexity == 'complex' and bool(session_id)}")
            
            # 🔥 Planning Mode：复杂任务使用 Planner Subagent
            if complexity == "complex" and session_id:
                logger.info("🧠 进入 Planning Mode...")
                logger.info(f"🔍 [DEBUG] 即将创建 PlannerSubagent, project_path 将从 project_context 获取")
                await push_status("planning", "复杂任务，启动深度规划...")
                
                planner = PlannerSubagent()
                artifact = await planner.create_plan(user_input, context, session_id)
                
                # 返回带 Artifact 的结果（等待用户审批）
                return {
                    "understanding": {
                        "user_goal": artifact.main_plot,
                        "intent_category": "内容生成",
                        "key_requirements": artifact.scene_outline,
                        "constraints": artifact.potential_conflicts
                    },
                    "strategy": {
                        "approach": f"Planning Mode: 第{artifact.chapter_order}章创作计划",
                        "required_tools": [t["tool_name"] for t in artifact.tasks],
                        "execution_order": "顺序",
                        "reasoning": f"复杂任务，需要用户审批创作计划"
                    },
                    "tasks": artifact.tasks,  # 🔥 返回任务列表（用于生成计划文档）
                    "reasoning": "已生成创作计划，等待用户审批",
                    # 🔥 新增字段
                    "mode": "planning",
                    "pending_artifact": artifact.artifact_id,
                    "artifact": artifact.to_dict()  # 完整 Artifact 数据
                }
            
            # 🔥 Fast Mode：简单/中等任务使用原有逻辑
            logger.info(f"⚡ 进入 Fast Mode (complexity={complexity})...")
            
            model = context.get('model')
            llm = get_llm_provider(model)
            
            # 🔥 使用新的 ContextEngine 加载上下文
            # 提取任务类型（简单推断）
            task_type = _infer_task_type(user_input)
            work_id = context.get('work_id')
            
            memory_bank_context = await load_memory_bank_context(
                task_type=task_type,
                work_id=work_id
            )
            
            # 🔥 加载对应工作流
            workflow_type, workflow_content = await load_workflow_context(user_input)
            logger.info(f"📋 当前工作流: {workflow_type}")
            
            # 🔥 Dynamic Context Discovery: 使用工具索引代替完整描述
            from app.novel_tools.agent.discovery_tools import get_tool_index
            from app.novel_tools.agent.memorybank_tools import get_memory_bank_index
            
            tool_index = get_tool_index()
            memory_bank_index = get_memory_bank_index()
            
            # 🔥 仅在工作流需要时加载相关工具的完整描述
            workflow_tools_desc = []
            workflow_categories = WORKFLOW_TO_TOOL_CATEGORIES.get(workflow_type, [])
            
            for tool in available_tools:
                if hasattr(tool, 'name') and hasattr(tool, 'description'):
                    tool_category = tool.category if hasattr(tool, 'category') else 'general'
                    # 只加载当前工作流需要的工具完整描述
                    if tool_category in workflow_categories or tool.name in CORE_TOOLS:
                        tool_info = f"### {tool.name}\n"
                        tool_info += f"**描述**: {tool.description}\n"
                        
                        if hasattr(tool, 'args_schema') and tool.args_schema:
                            tool_info += "**参数**:\n"
                            schema = tool.args_schema
                            if hasattr(schema, 'schema'):
                                properties = schema.schema().get('properties', {})
                                required = schema.schema().get('required', [])
                                
                                for param_name, param_info in properties.items():
                                    is_required = param_name in required
                                    param_type = param_info.get('type', 'any')
                                    param_desc = param_info.get('description', '无描述')
                                    required_mark = " (必需)" if is_required else " (可选)"
                                    tool_info += f"  - `{param_name}` ({param_type}){required_mark}: {param_desc}\n"
                        
                        workflow_tools_desc.append(tool_info)
            
            tools_text = "\n".join(workflow_tools_desc) if workflow_tools_desc else "(无相关工具)"

            # 🔥 加载 memory-bank 上下文
            memory_bank_context = await load_memory_bank_context()
            
            # 🔥 优化结构：动态上下文发现
            # - 只提供索引，不注入完整内容
            # - Agent 可按需使用 search_memory_bank / get_tool_description 获取详情
            system_prompt = f"""你是一个智能任务规划助手。你需要理解用户需求并规划具体的执行任务。

# ═══════════════════════════════════════════════════════════
# Part 1: 动态上下文索引（需要更多细节时使用对应工具）
# ═══════════════════════════════════════════════════════════

## 📚 知识库索引（使用 search_memory_bank 或 read_memory_bank 获取详情）

{memory_bank_index}

---

## 🛠️ 工具索引（使用 get_tool_description 获取详情）

{tool_index}

---

## 🎯 当前工作流相关工具（{workflow_type}）

{tools_text}

---

## 📤 输出格式

**重要：请严格按以下格式输出，先思考再规划！**

首先，用 `<thinking>` 标签输出你的思考过程（自然语言，会展示给用户）：
- 理解用户的核心需求
- 分析需要哪些工具
- 思考执行策略

然后，用 `<plan>` 标签输出 JSON 格式的规划结果：

```
<thinking>
我理解用户想要查询关于XXX的信息。
首先需要使用搜索工具查找相关章节...
然后获取具体内容进行分析...
</thinking>

<plan>
{{
  "understanding": {{
    "user_goal": "用户的核心目标",
    "intent_category": "信息获取/内容生成/结构管理",
    "key_requirements": ["需求1", "需求2"],
    "constraints": ["约束1", "约束2"]
  }},
  "strategy": {{
    "approach": "执行策略的简要描述",
    "required_tools": ["tool1", "tool2"],
    "execution_order": "顺序/并行",
    "reasoning": "为什么选择这个策略"
  }},
  "tasks": [
    {{
      "description": "任务描述",
      "tool_name": "工具名称",
      "tool_args": {{
        "参数名": "参数值"
      }},
      "dependencies": []
    }}
  ],
  "reasoning": "完整的推理过程"
}}
</plan>
```

**注意**：
- 必须先输出 `<thinking>` 再输出 `<plan>`
- thinking 中用自然语言描述思考过程
- 如果任务参数依赖前置任务结果，使用 `PLACEHOLDER_参数名_FROM_TASK_N` 格式
- 如果需要了解某个工具的详细用法，先使用 get_tool_description
- 如果需要查看项目规则，使用 search_memory_bank

## 🔑 工具返回值说明 (extractable_values)

每个工具执行后会返回 `extractable_values`，用于任务间传递数据：

| 工具 | 可提取字段 |
|------|----------|
| `query_graph(type=entities)` | ENTITY_NAMES, CHAPTER_ID |
| `query_graph(type=events)` | EVENT_IDS, CHAPTER_IDS, PARTICIPANT_NAMES |
| `query_graph(type=semantic)` | CHAPTER_IDS, CHAPTER_ORDERS |
| `query_graph(type=auto)` | ENTITY_NAMES, CHAPTER_IDS |
| `get_chapter(mode=detail)` | CHAPTER_ID, CHAPTER_ORDER |
| `get_chapter(mode=tree)` | TOTAL_CHAPTERS, LAST_CHAPTER_ORDER |

## 🎯 可用工具列表（只有以下 9 个工具）

### 统一查询工具
| 工具 | 参数 | 说明 |
|-----|------|------|
| `query_graph` | query_type, name | 图查询。query_type: entities/events/relationships/conflicts/l1/semantic/auto |
| `get_chapter` | mode, chapter_order | 获取章节。mode: detail/content/tail/tree |
| `edit_chapter` | action, chapter_id, content | 编辑章节。action: create/update/delete/move/generate |

### 上下文工具
| 工具 | 参数 | 说明 |
|-----|------|------|
| `search_context` | source, action, query | 上下文搜索。source: memory_bank/history/tool_output |
| `discover_tools` | action, tool_name | 工具发现。action: describe/list |
| `get_writing_context` | mode, current_chapter | 写作上下文。mode: all/continuation/worldbible |

### 独立工具
| 工具 | 说明 |
|-----|------|
| `web_search` | 网络搜索 |
| `code_interpreter` | 代码执行 |
| `check_consistency` | 一致性检查 |

## ⚠️ 已废弃工具（不要使用）
以下工具已合并，**不再可用**：
- ❌ `query_entities` → 用 `query_graph(query_type='entities', name='...')`
- ❌ `query_events` → 用 `query_graph(query_type='events', name='...')`
- ❌ `query_relationships` → 用 `query_graph(query_type='relationships', name='...')`
- ❌ `search_chapters_semantic` → 用 `query_graph(query_type='semantic', name='...')`
- ❌ `get_chapter_detail` → 用 `get_chapter(mode='detail', chapter_order=N)`
- ❌ `get_chapter_tree` → 用 `get_chapter(mode='tree')`
- ❌ `get_continuation_context` → 用 `get_writing_context(mode='continuation')`
- ❌ `get_world_bible_context` → 用 `get_writing_context(mode='worldbible')`

# ═══════════════════════════════════════════════════════════
# Part 2: 当前工作流指南
# ═══════════════════════════════════════════════════════════

## 📋 工作流: {workflow_type}

{workflow_content}
"""
            
            # 📚 获取章节数量信息（扫描文件系统，与 get_chapter_tree 保持一致）
            chapter_count = "未知"
            if context.get('work_id'):
                try:
                    from app.services.project.project_context import project_context
                    if project_context.is_project_open():
                        chapters_dir = project_context.get_chapters_dir()
                        if chapters_dir and chapters_dir.exists():
                            # 扫描所有 chapter_*.md 文件
                            chapter_files = list(chapters_dir.glob("chapter_*.md"))
                            chapter_count = len(chapter_files)
                        else:
                            chapter_count = 0
                except Exception as e:
                    logger.warning(f"无法获取章节数量: {e}")
            
            # 🔥 构建最近会话历史（帮助理解上下文，如用户回复"对"时需要知道之前问的是什么）
            history_text = ""
            if conversation_history:
                recent_history = conversation_history[-6:]  # 最近3轮对话
                for msg in recent_history:
                    role = "用户" if msg.get("role") == "user" else "助手"
                    content = msg.get("content", "")[:150]  # 限制长度
                    history_text += f"  - {role}: {content}\n"
            
            user_prompt = f"""用户请求: {user_input}

最近对话历史（帮助理解上下文）:
{history_text if history_text else "  (无历史)"}

当前上下文:
- 作品ID: {context.get('work_id', '无')}
- 用户ID: {context.get('user_id', '无')}
- 📚 当前小说共 {chapter_count} 章
- 当前章节: {context.get('current_chapter', '无')}
- 选中文本: {context.get('selected_text', '无')[:100] if context.get('selected_text') else '无'}

🚨 **关键**：如果用户输入很短（如"对"、"好"、"是的"），请结合对话历史理解用户真正的意图！

请按照三个阶段进行分析，然后输出JSON格式的规划结果。"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            # 推送规划状态
            await push_status("planning", "正在规划任务...")
            
            # 🔥 推送思考步骤开始
            await push_thinking_step("fast_planning", "🧠 分析与规划", "running", 
                f"正在分析: {user_input[:50]}...")
            
            # 🔥 P0: 流式获取规划结果，只推送 <thinking> 标签内容
            full_response = ""
            thinking_start_idx = -1  # <thinking> 标签结束位置
            pushed_length = 0        # 已推送的长度
            thinking_ended = False
            PUSH_THRESHOLD = 40
            
            async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=8192, session_id=session_id):
                full_response += chunk
                
                # 如果 thinking 已结束，不再处理
                if thinking_ended:
                    continue
                
                # 🔥 检测 <thinking> 开始位置
                if thinking_start_idx < 0:
                    if "<thinking>" in full_response:
                        thinking_start_idx = full_response.find("<thinking>") + len("<thinking>")
                        logger.info(f"🧠 [STREAM] 检测到 <thinking>，起始位置: {thinking_start_idx}")
                    continue
                
                # 🔥 提取 thinking 内容（从 start_idx 到当前）
                thinking_content = full_response[thinking_start_idx:]
                
                # 检测 </thinking> 结束
                if "</thinking>" in thinking_content:
                    thinking_ended = True
                    end_idx = thinking_content.find("</thinking>")
                    thinking_content = thinking_content[:end_idx]
                    # 推送剩余未推送的内容
                    remaining = thinking_content[pushed_length:]
                    if remaining.strip():
                        logger.info(f"🧠 [STREAM] 结束，推送剩余 {len(remaining)} 字符")
                        await push_thinking_step(
                            step_id="fast_planning",
                            step_name="🧠 分析与规划",
                            status="running",
                            delta=remaining
                        )
                    continue
                
                # 🔥 计算待推送的增量（只推送新内容）
                new_content = thinking_content[pushed_length:]
                if len(new_content) >= PUSH_THRESHOLD:
                    logger.debug(f"🧠 [STREAM] 推送 {len(new_content)} 字符")
                    await push_thinking_step(
                        step_id="fast_planning",
                        step_name="🧠 分析与规划",
                        status="running",
                        delta=new_content
                    )
                    pushed_length = len(thinking_content)  # 更新已推送长度
            
            # 🔥 推送剩余内容
            if thinking_start_idx >= 0 and not thinking_ended:
                thinking_content = full_response[thinking_start_idx:]
                remaining = thinking_content[pushed_length:]
                if remaining.strip():
                    await push_thinking_step(
                        step_id="fast_planning",
                        step_name="🧠 分析与规划",
                        status="running",
                        delta=remaining
                    )
            
            # 🔥 调试：如果没找到 thinking 标签
            if thinking_start_idx < 0:
                logger.warning(f"⚠️ [STREAM] LLM 未输出 <thinking> 标签！响应前300字符: {full_response[:300]}")
            
            # 🔥 从 <plan> 标签中提取 JSON
            content = full_response.strip()
            
            # 尝试提取 <plan> 标签内容
            plan_match = re.search(r'<plan>\s*([\s\S]*?)\s*</plan>', content)
            if plan_match:
                content = plan_match.group(1).strip()
                logger.info("✅ 成功从 <plan> 标签提取 JSON")
            else:
                # 后备：移除 thinking 标签
                logger.warning("⚠️ 未找到 <plan> 标签，尝试直接提取 JSON")
                content = re.sub(r'<thinking>[\s\S]*?</thinking>', '', content).strip()
            
            # 移除markdown代码块
            if content.startswith("```"):
                content = re.sub(r'^```(?:json)?\s*', '', content)
                content = re.sub(r'\s*```$', '', content)
            
            logger.debug(f"准备解析的内容: {content[:500]}...")  # 只打印前500字符
            
            # 检查内容是否为空
            if not content or content.isspace():
                logger.error(f"LLM返回了空内容")
                logger.error(f"完整响应: '{full_response}'")
                raise ValueError("LLM返回了空内容，无法解析为JSON")
            
            try:
                result = json.loads(content)
            except json.JSONDecodeError as e:
                logger.error(f"JSON解析失败: {e}")
                logger.error(f"LLM返回的完整内容: {full_response}")
                logger.error(f"处理后的内容: {content}")
                
                # 尝试提取JSON（可能LLM在JSON前后有额外文本）
                json_match = re.search(r'\{[\s\S]*\}', content)
                if json_match:
                    try:
                        result = json.loads(json_match.group())
                        logger.info("成功从文本中提取JSON")
                    except Exception as extract_error:
                        logger.error(f"提取JSON也失败: {extract_error}")
                        raise ValueError(f"无法解析LLM响应为JSON: {e}")
                else:
                    raise ValueError(f"LLM响应中找不到JSON格式: {e}")
            
            # 验证必需字段
            if "understanding" not in result or "strategy" not in result or "tasks" not in result:
                logger.error(f"响应缺少必需字段。实际字段: {list(result.keys())}")
                raise ValueError(f"响应缺少必需字段: {list(result.keys())}")
            
            logger.info(f"✅ 端到端规划完成")
            logger.info(f"   目标: {result['understanding'].get('user_goal')}")
            logger.info(f"   策略: {result['strategy'].get('approach')}")
            logger.info(f"   任务数: {len(result.get('tasks', []))}")
            
            # 🔥 推送规划完成（Antigravity 风格：不显示摘要，工具列表已体现规划）
            user_goal = result['understanding'].get('user_goal', user_input[:50])
            strategy = result['strategy'].get('approach', '默认策略')
            task_count = len(result.get('tasks', []))
            logger.info(f"📋 规划摘要: 目标={user_goal[:40]}... 策略={strategy[:30]}... 任务数={task_count}")
            
            # 🔥 只标记思考步骤完成（保留流式内容，不额外显示摘要）
            await push_thinking_step("fast_planning", "🧠 分析与规划", "completed")
            
            
            return result
            
        except Exception as e:
            logger.error(f"端到端规划失败: {e}")
            # 返回默认结构
            return {
                "understanding": {
                    "user_goal": user_input,
                    "intent_category": "未知",
                    "key_requirements": [user_input],
                    "constraints": []
                },
                "strategy": {
                    "approach": "默认策略",
                    "required_tools": [],
                    "execution_order": "顺序",
                    "reasoning": f"规划失败: {str(e)}"
                },
                "tasks": [],
                "reasoning": f"规划失败: {str(e)}",
                "error": str(e)
            }
    
    @staticmethod
    async def analyze_intent(user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        分析用户意图（保留完整规则）
        
        ⚠️ DEPRECATED: 建议使用 unified_analyze_and_plan()
        
        Returns:
            intent: 意图类型
            confidence: 置信度
            reasoning: 判断理由
        """
        logger.info("🔍 分析用户意图...")
        
        try:
            model = context.get('model')
            llm = get_llm_provider(model)
            
            # ✅ 保留原版的完整规则
            system_prompt = """你是一个智能意图分析助手。分析用户的请求并识别其意图类型。

可能的意图类型：
1. chat - 简单对话/咨询，不需要工具
2. query - 查询结构化信息（"有哪些人物"、"有哪些地点"、"人物关系"、"事件列表"、"第X章讲了什么"）
3. outline - 查询大纲相关（"大纲"、"总纲"、"章节规划"、"列出大纲"、"查看大纲"）
4. search - 搜索/查找特定内容（"搜索xxx"、"找到包含xxx的章节"）
5. create - 创建新的卷或章节（"创建卷"、"新建章节"、"添加卷"）
6. edit - 编辑现有文本（修改、删除、替换）
7. generate - 生成内容（"帮我写"、"生成对话"、"续写"等）
8. analyze - 分析内容（"分析节奏"、"分析一致性"等）
9. complex - 复杂任务，需要多个步骤

**重要规则**：
- 如果用户询问"有哪些xxx"、"xxx是什么"、"xxx的信息" → 必须是 query
- 如果用户询问"XXX介绍一下"、"介绍一下XXX"、"XXX是谁" → 必须是 query（查询角色信息）
- 如果用户询问"第X章讲了什么"、"第X章的内容" → 必须是 query
- 如果用户提到"大纲"、"总纲"、"章节规划" → 必须是 outline
- 如果用户说"搜索xxx"、"找到包含xxx的章节" → 才是 search
- 如果用户说"帮我写"、"生成内容"、"续写" → 才是 generate
- 如果用户说"创建卷"、"新建卷"、"添加卷" → 必须是 create

**chat vs query 的区别**：
- chat: 只有纯粹的闲聊、打招呼（"你好"、"谢谢"）
- query: 任何关于小说内容的询问（人物、地点、事件、关系、章节摘要）

**query vs search 的区别**：
- query: 查询结构化信息（人物、地点、事件、关系、章节摘要）
- search: 搜索特定文本内容（"搜索包含'战斗'的章节"）

请分析用户输入并返回：
- intent: 意图类型
- confidence: 置信度 (0-1)
- reasoning: 判断理由

只返回 JSON 格式，例如：
{"intent": "query", "confidence": 0.95, "reasoning": "用户想要查询第一章的人物信息"}
"""
            
            user_prompt = f"""用户输入: {user_input}

当前上下文:
- 作品ID: {context.get('work_id', '无')}
- 当前章节: {context.get('current_chapter', '无')}
- 选中文本: {context.get('selected_text', '无')[:100] if context.get('selected_text') else '无'}

请分析意图:"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            chunks = []
            full_response = ""
            
            # 🔥 内部分析，不推送原始 JSON 给用户
            async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=8192, session_id=None):
                chunks.append(chunk)
                full_response += chunk
                # 不推送给用户（内部 JSON 格式）
            
            try:
                result = json.loads(full_response.strip())
                intent = result.get("intent", "chat")
                confidence = result.get("confidence", 0.5)
                reasoning = result.get("reasoning", "")
            except json.JSONDecodeError:
                logger.warning("Failed to parse intent analysis response, using defaults")
                intent = "chat"
                confidence = 0.5
                reasoning = "默认为对话模式"
            
            logger.info(f"✅ 意图分析完成: {intent} (confidence: {confidence})")
            
            return {
                "intent": intent,
                "confidence": confidence,
                "reasoning": reasoning,
                "chunks": chunks
            }
        
        except Exception as e:
            logger.error(f"❌ 意图分析失败: {e}")
            return {
                "intent": "chat",
                "confidence": 0.3,
                "reasoning": f"意图分析失败: {str(e)}",
                "chunks": []
            }
    
    @staticmethod
    async def analyze_requirements(
        user_input: str, 
        intent: str, 
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        需求分析（新增功能）
        
        分析用户真正想要什么:
        1. 显式需求（用户明确说的）
        2. 隐式需求（用户没说但需要的）
        3. 成功标准（如何判断完成）
        4. 约束条件（限制和要求）
        
        Returns:
            requirements: 需求列表
            success_criteria: 成功标准
            constraints: 约束条件
        """
        logger.info("📋 分析需求...")
        
        try:
            model = context.get('model')
            llm = get_llm_provider(model)
            
            system_prompt = """你是一个需求分析专家。分析用户请求，识别显式和隐式需求。

分析内容:
1. **显式需求**: 用户明确说的
2. **隐式需求**: 用户没说但需要的（如上下文、前置条件）
3. **成功标准**: 如何判断任务完成
4. **约束条件**: 限制和要求

返回 JSON 格式：
{
  "explicit_requirements": ["显式需求1", "显式需求2"],
  "implicit_requirements": ["隐式需求1", "隐式需求2"],
  "success_criteria": ["成功标准1", "成功标准2"],
  "constraints": ["约束1", "约束2"],
  "reasoning": "分析理由"
}
"""
            
            user_prompt = f"""用户请求: {user_input}
意图类型: {intent}

上下文:
- 作品ID: {context.get('work_id', '无')}
- 当前章节: {context.get('current_chapter', '无')}

请分析需求:"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            chunks = []
            full_response = ""
            
            # 🔥 内部分析，不推送原始 JSON 给用户
            async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=8192, session_id=None):
                chunks.append(chunk)
                full_response += chunk
                # 不推送给用户（内部 JSON 格式）
            
            try:
                # 提取 JSON（可能被包裹在 markdown 代码块中）
                content = full_response.strip()
                
                # 移除可能的 markdown 代码块标记
                if content.startswith("```"):
                    content = re.sub(r'^```(?:json)?\s*', '', content)
                    content = re.sub(r'\s*```$', '', content)
                
                result = json.loads(content)
                logger.info(f"✅ 需求分析完成")
                return {
                    "explicit_requirements": result.get("explicit_requirements", []),
                    "implicit_requirements": result.get("implicit_requirements", []),
                    "success_criteria": result.get("success_criteria", []),
                    "constraints": result.get("constraints", []),
                    "reasoning": result.get("reasoning", ""),
                    "chunks": chunks
                }
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse requirements analysis: {e}")
                logger.debug(f"原始响应: {full_response[:200]}")
                return {
                    "explicit_requirements": [user_input],
                    "implicit_requirements": [],
                    "success_criteria": ["完成用户请求"],
                    "constraints": [],
                    "reasoning": "解析失败，使用默认值",
                    "chunks": chunks
                }
        
        except Exception as e:
            logger.error(f"需求分析失败: {e}")
            return {
                "explicit_requirements": [user_input],
                "implicit_requirements": [],
                "success_criteria": [],
                "constraints": [],
                "reasoning": f"分析失败: {str(e)}",
                "chunks": []
            }
    
    @staticmethod
    def _build_planning_prompt(tools_text: str) -> str:
        """
        构建任务规划提示词（保留原版完整内容）
        
        这是从原 task_planner.py 保留的完整提示词
        """
        return f"""你是一个任务规划助手，负责将用户的请求分解为具体的执行任务。

## 核心职责

1. **理解用户意图**：准确理解用户想要做什么
2. **规划任务序列**：将复杂请求分解为多个可执行的任务
3. **选择合适工具**：为每个任务选择最合适的工具
4. **确保任务连贯**：任务之间要有逻辑关系，后续任务可以使用前面任务的结果

## 可用工具详情
{tools_text}

## 任务规划原则

### 1. 任务分解
- 将复杂请求拆分为简单、独立的步骤
- 每个任务只做一件事
- 任务之间有清晰的依赖关系

### 2. 工具选择
- 根据任务需求选择最合适的工具
- 优先使用专用工具而不是通用工具
- 确保工具参数完整且正确

### 3. 参数设计
- 所有必需参数都要提供
- 参数值要具体，不要使用占位符
- 如果需要从前置任务获取参数，明确说明依赖关系

## 📋 决策树(按顺序检查)

### 1. 是否需要工具?
- **简单对话/咨询** → 返回空任务列表 `{{"tasks": []}}`
- **需要查询/修改/生成** → 继续下一步

### 2. 资源是否明确?
- **用户提到具体资源**(章节/角色/大纲) → 🚨 第一步必须get_resource_list
- **资源不明确** → 先搜索,再操作
- **work_id缺失** → 返回空任务,在thinking中说明

### 3. 任务复杂度?
- **单步操作** → 1个任务
- **多步骤** → 拆分为顺序任务
- **批量操作** → 先查询列表,再迭代(使用动态生成)

## 🔧 工具选择策略

**本地化章节层**（本地文件操作）:
```
get_chapter_tree
├─ 参数: 无
└─ 返回: 章节ID、标题、顺序、字数

get_chapter_content
├─ 参数: chapter_id 或 chapter_order
└─ 返回: 章节标题、内容、字数

create_chapter
├─ 参数: title（必需）、content（可选）
└─ 返回: chapter_id

update_chapter_content
├─ 参数: chapter_id、content、mode（replace/append）
└─ 返回: 更新后的字数

delete_chapter
├─ 参数: chapter_id
└─ 返回: 删除结果

move_chapter
├─ 参数: chapter_id、new_order
└─ 返回: 新的 chapter_id

generate_chapter_content
├─ 参数: chapter_id、content_type（full/dialogue/description）
│         target_word_count、requirements、context
└─ 返回: 生成的字数
```

**通用层**（MySQL 基础数据）:
```
get_resource_list: 获取资源列表
├─ resource_type: chapters, characters, materials, outlines, worldbuilding
├─ 何时用: 获取章节列表、角色列表、大纲等
└─ ❌ 不返回: 章节详细内容、关系、事件、矛盾

modify_resource: 创建/更新/删除
├─ action: create, update, delete, move
├─ resource_type: chapter, character, outline等
└─ 何时用: 需要修改数据

generate_resource: 生成内容
├─ content_type: chapter, character, outline等
└─ 何时用: 需要AI生成内容
```

## 🎯 图查询层 (KuzuDB) - 结构化数据

**数据来源**: KuzuDB 图数据库
**特点**: 精确查询、关系网络、时间序列

**使用场景**:
✅ 查询关系网络（谁认识谁、谁在哪里、谁拥有什么）

**可用工具**:
```
query_relationships: 查询人物关系
├─ person_name: 人物名称
├─ relationship_type: 关系类型
└─ 何时用: 查询关系网络、社交图谱、人物联系（跨章节）
```

## 🚨 关键原则(CRITICAL)

### 1. 资源定位铁律
✅ 用户提到资源 → 第一步get_resource_list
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
1. 必须先get_resource_list(resource_type="chapters")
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

## 🎓 核心示例

### 示例1: 查询章节详细信息（推荐使用 get_chapter_detail）⭐ 重要

```
用户: "第一章讲了什么?"

任务类型: 查询类
真实意图: 了解第一章的详细信息（内容摘要、人物、事件、关系）

✅ 最佳做法（使用 get_chapter_detail）:
  - 一次调用获取所有信息
  - 支持按章节顺序（chapter_order）或 ID（chapter_id）查询
  - 自动从 L1 索引获取数据

任务（推荐）:
[
  {{
    "task_id": "1",
    "description": "获取第一章的详细信息",
    "tool_name": "get_chapter_detail",
    "tool_args": {{
      "chapter_order": 1,
      "include_content": true,
      "include_entities": true,
      "include_events": true,
      "include_relations": true
    }},
    "dependencies": [],
    "reasoning": "使用 get_chapter_detail 一站式获取章节所有信息"
  }}
]

⚠️ 注意:
- 用户说"第一章" → chapter_order=1
- 用户说"第二章" → chapter_order=2
- 用户说"第三章" → chapter_order=3
- 必须提取数字并设置 chapter_order 参数！
```

### 示例1b: 查询章节内容（传统方式，仅在需要搜索时使用）

```
用户: "搜索包含'战斗'的章节"

任务类型: 搜索类
真实意图: 使用语义搜索查找相关内容

⚠️ 常见错误: 直接使用 query_chapter_content 查询"第一章"
❌ 错误原因: 
  1. 没有明确第一章的 chapter_id
  2. 语义搜索可能返回错误的章节

✅ 正确做法（仅用于搜索场景）: 
  1. 先 get_chapter_tree 获取章节列表，定位章节 ID
  2. 使用 chapter_id 进行语义搜索

任务（传统拆分，仅用于搜索）:
[
  {{
    "task_id": "1",
    "description": "获取作品章节树结构",
    "tool_name": "get_chapter_tree",
    "tool_args": {{}},
    "dependencies": [],
    "reasoning": "需要先获取章节列表"
  }},
  {{
    "task_id": "2",
    "description": "搜索包含'战斗'的章节",
    "tool_name": "query_chapter_content",
    "tool_args": {{
      "query": "战斗场景",
      "top_k": 5
    }},
    "dependencies": [0],
    "reasoning": "使用 FAISS 语义搜索查询相关内容"
  }}
]
```

### 示例2: 生成新章节（上下文收集 + 生成模式）

```
用户: "帮我写最新章节"

任务类型: 生成类
关键: 必须先收集足够的上下文信息

任务:
[
  {{
    "task_id": "1",
    "description": "查询章节树，确定最新章节位置",
    "tool_name": "get_resource_list",
    "tool_args": {{"resource_type": "chapters", "work_id": "WORK_ID"}},
    "reasoning": "首先需要知道当前写到第几章"
  }},
  {{
    "task_id": "2",
    "description": "查询作品大纲",
    "tool_name": "get_resource_list",
    "tool_args": {{"resource_type": "outline_detail", "resource_id": "OUTLINE_ID"}},
    "reasoning": "了解作品的整体规划和方向"
  }},
  {{
    "task_id": "3",
    "description": "查询主要人物信息",
    "tool_name": "query_entities",
    "tool_args": {{"work_id": "WORK_ID", "entity_type": "Person", "limit": 10}},
    "reasoning": "了解作品中的主要人物"
  }},
  {{
    "task_id": "4",
    "description": "基于以上信息生成新章节",
    "tool_name": "generate_resource",
    "tool_args": {{
      "content_type": "chapter",
      "work_id": "WORK_ID",
      "target_length": 2000
    }},
    "reasoning": "收集了足够的上下文信息后生成"
  }}
]
```

## ⚠️ 任务拆分模式

1. **顺序模式**: A的输出是B的输入 → 使用PLACEHOLDER
2. **迭代模式**: 批量操作 → 先查询列表,系统自动生成
3. **管道模式**: 多步处理 → 生成→优化→检查→保存

## 🛠️ 错误处理

- work_id缺失 → 返回空任务,在thinking中说明
- 资源不存在 → 先query确认
- 参数不足 → 添加前置查询任务

## 输出格式

返回 JSON 格式：
```json
{{
  "tasks": [
    {{
      "description": "任务描述",
      "tool_name": "工具名称",
      "tool_args": {{"参数名": "参数值"}},
      "dependencies": [],
      "reasoning": "为什么需要这个任务"
    }}
  ],
  "reasoning": "整体规划思路"
}}
```

如果不需要工具，返回 `{{"tasks": []}}`

请规划任务并返回JSON格式。
"""
    
    @staticmethod
    async def plan_tasks(
        user_input: str,
        intent: str,
        requirements: Dict[str, Any],
        context: Dict[str, Any],
        state: AgentState
    ) -> Dict[str, Any]:
        """
        任务规划（保留完整提示词）
        
        基于意图和需求规划具体任务
        """
        logger.info("📋 规划任务...")
        
        try:
            # 获取工具描述
            from app.tools.registry import get_tool_registry
            registry = get_tool_registry()
            tools = registry.list_tools()
            
            tools_text = "# 可用工具\n\n"
            for tool in tools:
                tools_text += f"## {tool.name}\n{tool.description}\n\n"
            
            model = context.get('model')
            llm = get_llm_provider(model)
            
            # ✅ 使用完整的提示词
            system_prompt = AnalysisAndPlanning._build_planning_prompt(tools_text)
            
            # 获取已完成的任务
            existing_tasks = state.get("tasks", [])
            completed_tasks = [t for t in existing_tasks if t.get("status") == "completed"]
            
            completed_info = ""
            if completed_tasks:
                completed_info = "\n\n## ✅ 已完成的任务\n\n"
                completed_info += "以下任务已经完成，**请不要重新规划这些任务**：\n\n"
                for i, task in enumerate(completed_tasks, 1):
                    completed_info += f"{i}. {task.get('description')}\n"
                    completed_info += f"   - 工具: {task.get('tool_name')}\n"
                    if task.get('result'):
                        result_preview = str(task.get('result'))[:100]
                        completed_info += f"   - 结果: {result_preview}...\n"
                completed_info += "\n**请只规划剩余未完成的任务。**\n"
            
            user_prompt = f"""用户请求: {user_input}

意图类型: {intent}

需求分析:
- 显式需求: {', '.join(requirements.get('explicit_requirements', []))}
- 隐式需求: {', '.join(requirements.get('implicit_requirements', []))}
- 成功标准: {', '.join(requirements.get('success_criteria', []))}

上下文:
- 作品ID: {context.get('work_id', '未指定')}
- 当前章节: {context.get('current_chapter', '未指定')}
{completed_info}
请规划任务（必须包含所有必需参数）:"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            # 🔥 添加 prompt size 日志以定位 token 消耗
            total_chars = len(system_prompt) + len(user_prompt)
            logger.info(f"📊 任务规划 Prompt 大小:")
            logger.info(f"   - system_prompt: {len(system_prompt)} 字符 (~{len(system_prompt)//4} tokens)")
            logger.info(f"   - user_prompt: {len(user_prompt)} 字符 (~{len(user_prompt)//4} tokens)")
            logger.info(f"   - 总计: {total_chars} 字符 (~{total_chars//4} tokens)")
            
            chunks = []
            full_response = ""
            
            # 🔥 内部分析，不推送原始 JSON 给用户
            async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=8192, session_id=None):
                chunks.append(chunk)
                full_response += chunk
                # 不推送给用户（内部 JSON 格式）
            
            logger.debug(f"LLM 原始响应长度: {len(full_response)}")
            
            try:
                # 提取 JSON（可能被包裹在 markdown 代码块中）
                content = full_response.strip()
                
                # 移除可能的 markdown 代码块标记
                if content.startswith("```"):
                    content = re.sub(r'^```(?:json)?\s*', '', content)
                    content = re.sub(r'\s*```$', '', content)
                
                # 尝试修复不完整的 JSON（如果被截断）
                if not content.endswith('}') and not content.endswith(']'):
                    logger.warning("JSON 可能被截断，尝试修复...")
                    last_complete = content.rfind('}')
                    if last_complete > 0:
                        content = content[:last_complete + 1]
                        if content.count('[') > content.count(']'):
                            content += ']'
                        if content.count('{') > content.count('}'):
                            content += '}'
                
                result = json.loads(content)
                tasks_data = result.get("tasks", [])
                
                logger.debug(f"原始任务数量: {len(tasks_data)}")
                
                # 转换为 Task 对象
                tasks = []
                reasoning_chain = state.get("reasoning_chain", [])
                
                for i, task_data in enumerate(tasks_data):
                    task = Task(
                        task_id=str(i + 1),
                        description=task_data.get("description", ""),
                        tool_name=task_data.get("tool_name", ""),
                        tool_args=task_data.get("tool_args", {}),
                        status="pending",
                        dependencies=task_data.get("dependencies", [])
                    )
                    tasks.append(task)
                    
                    # 记录推理步骤
                    if task.tool_name:
                        from datetime import datetime
                        reasoning_step = {
                            "step": len(reasoning_chain) + 1,
                            "thought": task.description or f"执行任务: {task.tool_name}",
                            "action": task.tool_name,
                            "action_input": task.tool_args,
                            "observation": None,
                            "status": "pending",
                            "timestamp": datetime.now().isoformat()
                        }
                        reasoning_chain.append(reasoning_step)
                
                logger.info(f"✅ 规划了 {len(tasks)} 个任务")
                for i, task in enumerate(tasks, 1):
                    logger.info(f"  {i}. {task.description} (工具: {task.tool_name})")
                
                # 推送规划结果
                await push_planning(tasks=tasks, reasoning=result.get("reasoning"))
                
                # 合并已完成的任务
                if completed_tasks:
                    logger.info(f"📌 保留 {len(completed_tasks)} 个已完成的任务")
                    final_tasks = completed_tasks + [t.dict() for t in tasks]
                    next_index = len(completed_tasks)
                else:
                    final_tasks = [t.dict() for t in tasks]
                    next_index = 0
                
                return {
                    "tasks": final_tasks,
                    "current_task_index": next_index,
                    "reasoning_chain": reasoning_chain,
                    "planning_reasoning": result.get("reasoning", ""),
                    "chunks": chunks
                }
            
            except json.JSONDecodeError as e:
                logger.error(f"JSON 解析失败: {e}")
                logger.error(f"原始响应: {full_response}")
                return {
                    "tasks": [],
                    "current_task_index": 0,
                    "reasoning_chain": state.get("reasoning_chain", []),
                    "planning_reasoning": "规划失败",
                    "chunks": chunks,
                    "error": f"JSON解析失败: {str(e)}"
                }
        
        except Exception as e:
            logger.error(f"任务规划失败: {e}")
            return {
                "tasks": [],
                "current_task_index": 0,
                "reasoning_chain": state.get("reasoning_chain", []),
                "planning_reasoning": f"规划失败: {str(e)}",
                "chunks": [],
                "error": str(e)
            }


async def analyze_and_plan_node(state: AgentState) -> Dict[str, Any]:
    """
    分析和规划节点（端到端版本）
    
    使用统一的LLM调用完成意图分析、需求分析和任务规划
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🎯 开始端到端分析和规划...")
    
    # 使用新的状态结构
    core = state["core"]
    runtime = state["runtime"]
    metrics = state["metrics"]
    
    processor = AnalysisAndPlanning()
    user_input = core.get("user_input", "")
    context = core.get("novel_context") or {}  # 使用or确保不是None
    
    # 🔥 新增：检测用户是否在确认已有计划
    awaiting_confirmation = core.get("awaiting_confirmation", False)
    if awaiting_confirmation:
        confirm_keywords = ["确认", "好", "开始", "执行", "继续", "是", "yes", "ok", "好的"]
        is_confirm = any(kw in user_input.lower() for kw in confirm_keywords)
        
        if is_confirm:
            logger.info("✅ 用户确认执行计划")
            # 更新状态：批准计划，清除等待确认
            from app.langgraph_agent.state import update_core
            updated_state = update_core(state,
                mode="execution",
                plan_approved=True,
                awaiting_confirmation=False,
                confirmation_prompt=None
            )
            return updated_state
        else:
            # 用户有修改意见，保持等待状态但记录意见
            logger.info(f"📝 用户反馈修改意见: {user_input}")
            # 这里可以让 LLM 处理修改意见，暂时简单处理
    
    try:
        # 🔥 工具按需加载优化：先识别工作流类型，再加载相关工具
        workflow_type = route_to_workflow(user_input)
        available_tools = get_relevant_tools(workflow_type)
        
        # 🔥 从 context_data 获取会话历史（新架构）
        context_data = core.get("context_data") or {}
        recent_messages = context_data.get("recent_messages", [])
        logger.info(f"🔍 [DEBUG] 会话历史: {len(recent_messages)} 条")
        
        # 使用统一的端到端规划
        session_id = core.get("session_id", "default")
        result = await processor.unified_analyze_and_plan(
            user_input=user_input,
            context=context,
            available_tools=available_tools,
            conversation_history=recent_messages,
            session_id=session_id  # 🔥 传递 session_id
        )
        
        # 提取结果
        understanding = result.get("understanding", {})
        strategy = result.get("strategy", {})
        tasks_data = result.get("tasks", [])
        result_mode = result.get("mode", "fast")  # planning / fast / execute_approved
        
        # 转换任务格式
        tasks = []
        reasoning_chain = core.get("reasoning_chain", [])
        
        # 🔥 虚假工具名黑名单（LLM 可能生成的非工具名称）
        INVALID_TOOL_NAMES = {
            "", "无", "无需工具调用", "无需工具", "直接回复", "无（直接回复）",
            "none", "null", "N/A", "不需要工具"
        }
        
        for i, task_data in enumerate(tasks_data):
            tool_name = task_data.get("tool_name", "")
            
            # 🔥 过滤虚假工具名
            if tool_name in INVALID_TOOL_NAMES or not tool_name.strip():
                logger.warning(f"⚠️ 跳过无效工具名任务: tool_name='{tool_name}'")
                continue
            
            task = Task(
                task_id=str(i + 1),
                description=task_data.get("description", ""),
                tool_name=tool_name,
                tool_args=task_data.get("tool_args", {}),
                status="pending"
            )
            tasks.append(task)
            
            # 记录推理步骤
            if task.tool_name:
                from datetime import datetime
                reasoning_step = {
                    "step": len(reasoning_chain) + 1,
                    "thought": task.description or f"执行任务: {task.tool_name}",
                    "action": task.tool_name,
                    "action_input": task.tool_args,
                    "observation": None,
                    "status": "pending",
                    "timestamp": datetime.now().isoformat()
                }
                reasoning_chain.append(reasoning_step)
        
        logger.info(f"✅ 端到端规划完成")
        logger.info(f"   目标: {understanding.get('user_goal')}")
        logger.info(f"   策略: {strategy.get('approach')}")
        logger.info(f"   任务数: {len(tasks)}")
        logger.info(f"   规划模式: {result_mode}")
        
        # 推送规划结果
        await push_planning({
            "tasks": [t.dict() for t in tasks],
            "strategy": strategy.get("approach", ""),
            "reasoning": result.get("reasoning", "")
        })
        
        # 返回更新后的状态
        from app.langgraph_agent.state import update_core, update_runtime, increment_llm_calls
        
        # 🔥 判断是否需要等待用户确认（Planning Mode）
        is_planning_mode = result_mode == "planning" or result.get("pending_artifact")
        
        if is_planning_mode and len(tasks) > 0:
            # 🔥 复杂任务：生成计划文档，等待用户确认
            plan_doc = _generate_plan_document_from_tasks(
                user_input=user_input,
                tasks=tasks,
                understanding=understanding,
                strategy=strategy
            )
            
            logger.info("📋 进入 Planning Mode，等待用户确认")
            
            # 🔥 保存计划到文件系统
            from app.langgraph_agent.plan_manager import get_plan_manager
            plan_manager = get_plan_manager()
            session_id = core.get("session_id", "default")
            saved_path = plan_manager.save_plan(
                session_id=session_id,
                plan_document=plan_doc,
                tasks=[t.dict() for t in tasks],
                metadata={
                    "user_input": user_input,
                    "understanding": understanding,
                    "strategy": strategy
                }
            )
            if saved_path:
                logger.info(f"📁 计划已保存到: {saved_path}")
            
            # 更新core状态（设置等待确认）
            updated_state = update_core(state,
                tasks=[t.dict() for t in tasks],
                current_task_index=0,
                reasoning_chain=reasoning_chain,
                mode="planning",
                plan_document=plan_doc,
                plan_approved=False,
                awaiting_confirmation=True,
                confirmation_prompt="请审阅执行计划，回复「确认」开始执行，或提出修改意见。"
            )
        else:
            # 简单任务或已批准：直接执行
            logger.info("🚀 快速模式，直接执行任务")
            
            # 更新core状态
            updated_state = update_core(state,
                tasks=[t.dict() for t in tasks],
                current_task_index=0,
                reasoning_chain=reasoning_chain,
                mode="execution",
                plan_approved=True,
                awaiting_confirmation=False
            )
        
        # 更新runtime状态
        updated_state = update_runtime(updated_state,
            intent=understanding.get("intent_category", "unknown"),
            current_thought=f"目标: {understanding.get('user_goal')}, 规划了 {len(tasks)} 个任务"
        )
        
        # 更新metrics
        updated_state = increment_llm_calls(updated_state)
        
        return updated_state
    
    except Exception as e:
        logger.error(f"❌ 端到端规划失败: {e}")
        import traceback
        traceback.print_exc()
        
        # 返回错误状态
        from app.langgraph_agent.state import update_core, update_runtime
        
        updated_state = update_core(state,
            tasks=[],
            current_task_index=0,
            status="failed",
            error=f"端到端规划失败: {str(e)}"
        )
        
        updated_state = update_runtime(updated_state,
            intent="chat"
        )
        
        return updated_state
