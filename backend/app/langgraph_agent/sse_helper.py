"""
SSE 事件推送辅助模块

基于 Cursor 的"流式结构化"思想
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
import json
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== SSE 事件格式化函数 ====================

def sse_event(event_type: str, **kwargs) -> str:
    """
    生成 SSE 事件 - 只接受基本类型
    
    Args:
        event_type: 事件类型
        **kwargs: 事件数据字段
        
    Returns:
        格式化的 SSE 事件字符串
    """
    event_data = {
        "type": event_type,
        "timestamp": datetime.now().isoformat()
    }
    
    # 只添加可序列化的字段
    for key, value in kwargs.items():
        if value is None:
            continue
        # 只接受基本类型和简单容器
        if isinstance(value, (str, int, float, bool)):
            event_data[key] = value
        elif isinstance(value, (list, dict)):
            # 尝试序列化，失败则跳过
            try:
                json.dumps(value)
                event_data[key] = value
            except (TypeError, ValueError) as e:
                logger.warning(f"Skipping non-serializable field {key}: {e}")
                continue
        else:
            # 其他类型转为字符串
            event_data[key] = str(value)
    
    try:
        return f"data: {json.dumps(event_data, ensure_ascii=False)}\n\n"
    except Exception as e:
        logger.error(f"Failed to serialize SSE event: {e}")
        error_data = {
            "type": "error",
            "timestamp": datetime.now().isoformat(),
            "error": f"Serialization failed: {str(e)}"
        }
        return f"data: {json.dumps(error_data)}\n\n"

# ==================== 工具显示名称映射 ====================

TOOL_DISPLAY_NAMES = {
    # 通用层
    "get_resource_list": "获取资源列表",
    "modify_resource": "修改资源",
    "generate_resource": "生成内容",
    
    # 图查询层
    "query_entities": "查询实体信息",
    "query_relationships": "查询关系网络",
    "query_events": "查询事件",
    "query_graph_conflicts": "查询矛盾",
    
    # 章节查询层
    "query_chapter_content": "查询章节内容",
    "query_conflicts": "查询矛盾信息",
    
    # 参数解析层
    "get_chapter_id_by_order": "解析章节引用",
    "get_entity_id_by_name": "解析实体名称",
    "get_current_work_context": "获取作品上下文",
    
    # 辅助层
    "web_search": "网络搜索",
    "code_interpreter": "代码解释器",
}


# ==================== 阶段显示名称映射 ====================

PHASE_DISPLAY_NAMES = {
    "analyzing": "正在分析您的请求",
    "planning": "正在规划任务",
    "executing": "正在执行工具",
    "reviewing": "正在审查结果",
    "generating": "正在生成回答",
}


# ==================== 结果摘要生成 ====================

def get_result_summary(result: Any) -> str:
    """
    生成工具结果的用户友好摘要
    
    Args:
        result: 工具执行结果
        
    Returns:
        摘要字符串
    """
    if not hasattr(result, 'success'):
        return "完成"
    
    if not result.success:
        error = result.error or "未知错误"
        return f"失败：{error[:50]}"  # 限制错误长度
    
    # 根据数据类型生成摘要
    data = result.data
    
    if data is None:
        return "完成"
    
    if isinstance(data, list):
        count = len(data)
        if count == 0:
            return "未找到结果"
        elif count == 1:
            return "找到 1 个结果"
        else:
            return f"找到 {count} 个结果"
    
    if isinstance(data, dict):
        # 🔥 优先检查特定的数据结构
        
        # 实体查询结果
        if "entities" in data:
            entities = data["entities"]
            count = len(entities) if isinstance(entities, list) else 0
            summary = f"找到 {count} 个实体"
            
            # 添加图数据信息
            if "graph_data" in data:
                graph = data["graph_data"]
                relations_count = len(graph.get("relations", []))
                events_count = len(graph.get("events", []))
                if relations_count > 0 or events_count > 0:
                    summary += f"（{relations_count} 个关系，{events_count} 个事件）"
            
            return summary
        
        # 关系查询结果
        if "relationships" in data or "relations" in data:
            rels = data.get("relationships") or data.get("relations", [])
            count = len(rels) if isinstance(rels, list) else 0
            return f"找到 {count} 个关系"
        
        # 事件查询结果
        if "events" in data:
            events = data["events"]
            count = len(events) if isinstance(events, list) else 0
            return f"找到 {count} 个事件"
        
        # 章节查询结果
        if "chapters" in data or "results" in data:
            items = data.get("chapters") or data.get("results", [])
            count = len(items) if isinstance(items, list) else 0
            return f"找到 {count} 个章节"
        
        # 通用计数字段
        if "count" in data:
            return f"找到 {data['count']} 个结果"
        elif "total" in data:
            return f"共 {data['total']} 项"
        elif "chapter_id" in data:
            return f"章节：{data['chapter_id']}"
        elif "entity_id" in data:
            return f"实体：{data['entity_id']}"
        else:
            return "获取成功"
    
    if isinstance(data, str):
        # 限制字符串长度
        if len(data) > 50:
            return f"{data[:50]}..."
        return data
    
    return "完成"


# ==================== SSE 事件格式化 ====================

def format_sse_event(event_type: str, data: Dict[str, Any]) -> str:
    """
    格式化 SSE 事件
    
    Args:
        event_type: 事件类型（status, thought, tool_start, tool_result, content）
        data: 事件数据
        
    Returns:
        SSE 格式的字符串
    """
    try:
        event_data = {
            "type": event_type,
            "timestamp": datetime.now().isoformat(),
            **data
        }
        
        # 序列化为 JSON
        json_str = json.dumps(event_data, ensure_ascii=False)
        
        # 格式化为 SSE
        return f"event: {event_type}\ndata: {json_str}\n\n"
    
    except Exception as e:
        logger.error(f"Failed to format SSE event: {e}")
        # 返回错误事件
        error_data = {
            "type": "error",
            "timestamp": datetime.now().isoformat(),
            "error": f"Event formatting failed: {str(e)}"
        }
        return f"event: error\ndata: {json.dumps(error_data)}\n\n"


# ==================== SSE 推送辅助函数 ====================

# 全局队列（用于存储待推送的事件）
_sse_queue = None


def set_sse_queue(queue):
    """设置 SSE 事件队列"""
    global _sse_queue
    _sse_queue = queue


async def push_sse_event(event_type: str, data: Dict[str, Any]):
    """
    推送 SSE 事件到队列
    
    Args:
        event_type: 事件类型
        data: 事件数据
    """
    global _sse_queue
    
    if _sse_queue is None:
        logger.warning("SSE queue not initialized, skipping event push")
        return
    
    try:
        event_str = format_sse_event(event_type, data)
        await _sse_queue.put(event_str)
        # 移除冗长的debug日志，前端可以看到流式输出
    except Exception as e:
        logger.error(f"Failed to push SSE event: {e}")


# ==================== 便捷推送函数 ====================

async def push_status(phase: str, message: Optional[str] = None):
    """推送状态事件"""
    await push_sse_event("status", {
        "phase": phase,
        "message": message or PHASE_DISPLAY_NAMES.get(phase, phase)
    })


# 🔥 push_thought 已废弃，统一使用 push_thinking_step
# 对于流式思考，使用 push_thinking_step 的 delta 参数


async def push_planning(tasks: list, reasoning: Optional[str] = None):
    """
    推送任务规划事件
    
    Args:
        tasks: 任务列表（Task 对象列表）
        reasoning: LLM 的推理过程（可选）
    """
    tasks_data = []
    for task in tasks:
        if isinstance(task, str):
            # 如果是字符串，跳过或创建简单格式
            continue
        elif isinstance(task, dict):
            # 字典格式
            task_dict = {
                "id": task.get("task_id") or task.get("id", "unknown"),
                "description": task.get("description", ""),
                "tool_name": task.get("tool_name", ""),
                "status": task.get("status", "pending"),
                "depends_on": task.get("dependencies", [])
            }
        else:
            # Task对象
            task_dict = {
                "id": getattr(task, "task_id", "unknown"),
                "description": getattr(task, "description", ""),
                "tool_name": getattr(task, "tool_name", ""),
                "status": getattr(task, "status", "pending"),
                "depends_on": getattr(task, "dependencies", [])
            }
        tasks_data.append(task_dict)
    
    data = {"tasks": tasks_data}
    if reasoning:
        data["reasoning"] = reasoning
    
    await push_sse_event("planning", data)


async def push_tool_start(tool_call_id: str, tool_name: str, args: Dict[str, Any]):
    """推送工具开始事件"""
    await push_sse_event("tool_start", {
        "tool_call_id": tool_call_id,
        "tool_name": tool_name,
        "tool_display": TOOL_DISPLAY_NAMES.get(tool_name, tool_name),
        "args": args
    })


async def push_tool_result(
    tool_call_id: str,
    status: str,
    result_summary: str,
    duration_ms: Optional[int] = None
):
    """推送工具结果事件"""
    data = {
        "tool_call_id": tool_call_id,
        "status": status,
        "result_summary": result_summary
    }
    
    if duration_ms is not None:
        data["duration_ms"] = duration_ms
    
    await push_sse_event("tool_result", data)


async def push_content(delta: str, index: Optional[int] = None):
    """推送内容事件"""
    data = {"delta": delta}
    if index is not None:
        data["index"] = index
    
    await push_sse_event("content", data)


# ==================== 增强状态推送函数 ====================

async def push_thinking_step(
    step_id: str,
    step_name: str,
    status: str = "running",
    detail: Optional[str] = None,
    delta: Optional[str] = None
):
    """
    推送思考步骤事件（统一 API）
    
    Args:
        step_id: 步骤ID（如 "round_1", "streaming_thought"）
        step_name: 步骤名称（如 "📖 理解意图"）
        status: 状态（running / completed / failed）
        detail: 完整详细信息（用于步骤完成时的阶段性结果）
        delta: 流式增量内容（用于流式思考）
    """
    data = {
        "step_id": step_id,
        "step_name": step_name,
        "status": status
    }
    if detail:
        data["detail"] = detail
    if delta:
        data["delta"] = delta
    
    await push_sse_event("thinking_step", data)


async def push_progress(
    current: int,
    total: int,
    message: Optional[str] = None,
    phase: Optional[str] = None
):
    """
    推送进度更新事件
    
    Args:
        current: 当前步骤
        total: 总步骤数
        message: 进度说明（可选）
        phase: 当前阶段（可选）
    """
    percentage = int((current / total) * 100) if total > 0 else 0
    data = {
        "current": current,
        "total": total,
        "percentage": percentage
    }
    if message:
        data["message"] = message
    if phase:
        data["phase"] = phase
    
    await push_sse_event("progress", data)


async def push_task_block(
    block_id: str,
    title: str,
    status: str,
    mode: Optional[str] = None
):
    """
    推送任务块状态（Antigravity 风格）
    
    Args:
        block_id: 任务块ID（如 "planning_block", "execution_block"）
        title: 任务块标题
        status: 状态（running / completed / failed）
        mode: 模式（planning / execution / verification）
    """
    data = {
        "block_id": block_id,
        "title": title,
        "status": status
    }
    if mode:
        data["mode"] = mode
    
    await push_sse_event("task_block", data)


async def push_stage_summary(summary: str):
    """
    推送阶段性思考结果
    
    让用户感受到 Agent 正在思考，展示当前理解和判断
    
    Args:
        summary: 当前阶段的思考总结（自然语言）
    """
    await push_sse_event("stage_summary", {
        "summary": summary
    })


async def push_task_card(
    title: str,
    summary: str,
    files_edited: Optional[List[str]] = None
):
    """
    推送任务卡片
    
    Args:
        title: 任务标题
        summary: 任务摘要
        files_edited: 修改的文件列表
    """
    data = {
        "title": title,
        "summary": summary
    }
    if files_edited:
        data["files_edited"] = files_edited
    
    await push_sse_event("task_card", data)


async def push_mode_change(
    mode: str,
    reason: Optional[str] = None
):
    """
    推送模式切换事件
    
    Args:
        mode: 新模式（planning / execution / verification）
        reason: 切换原因（可选）
    """
    data = {"mode": mode}
    if reason:
        data["reason"] = reason
    
    await push_sse_event("mode_change", data)


async def push_task_boundary(
    task_name: str,
    task_status: str,
    task_summary: Optional[str] = None,
    mode: Optional[str] = None
):
    """
    推送任务边界事件
    
    Args:
        task_name: 任务名称
        task_status: 当前状态（下一步要做什么）
        task_summary: 已完成内容摘要（可选）
        mode: 工作模式（可选）
    """
    data = {
        "task_name": task_name,
        "task_status": task_status
    }
    if task_summary:
        data["task_summary"] = task_summary
    if mode:
        data["mode"] = mode
    
    await push_sse_event("task_boundary", data)


# ==================== 执行块推送（顺序独立展示）====================

# 全局块ID计数器（每个会话独立）
_block_counters: Dict[str, int] = {}


def get_next_block_id(session_id: str = "default") -> str:
    """
    获取下一个执行块ID
    
    Args:
        session_id: 会话ID
        
    Returns:
        唯一的块ID
    """
    global _block_counters
    if session_id not in _block_counters:
        _block_counters[session_id] = 0
    _block_counters[session_id] += 1
    return f"block_{session_id}_{_block_counters[session_id]}"


def reset_block_counter(session_id: str = "default"):
    """重置会话的块计数器"""
    global _block_counters
    _block_counters[session_id] = 0


async def push_execution_block(
    block_id: str,
    block_type: str,
    title: str,
    status: str = "running",
    content: Optional[str] = None,
    delta: Optional[str] = None,
    tool_name: Optional[str] = None,
    tool_args: Optional[Dict[str, Any]] = None,
    tool_result: Optional[Dict[str, Any]] = None
):
    """
    推送执行块事件（顺序独立展示）
    
    每个执行步骤都是独立块，永不聚合。
    
    Args:
        block_id: 块ID（新块用 get_next_block_id()，更新用同一ID）
        block_type: 块类型（thinking / tool_call / output）
        title: 块标题
        status: 状态（running / completed / failed）
        content: 完整内容（替换）
        delta: 增量内容（追加）
        tool_name: 工具名称（tool_call 类型）
        tool_args: 工具参数（tool_call 类型）
        tool_result: 工具结果（tool_call 完成时）
    """
    data = {
        "block_id": block_id,
        "block_type": block_type,  # 🔥 改用 block_type 避免覆盖事件类型
        "title": title,
        "status": status
    }
    
    if content is not None:
        data["content"] = content
    if delta is not None:
        data["delta"] = delta
    if tool_name:
        data["tool_name"] = tool_name
    if tool_args:
        data["tool_args"] = tool_args
    if tool_result:
        data["tool_result"] = tool_result
    
    logger.info(f"📦 [EXECUTION_BLOCK] block_id={block_id}, type={block_type}, status={status}")
    await push_sse_event("execution_block", data)


# ==================== 三流架构专用事件 ====================

async def push_plan_generated(
    plan: List[Dict[str, Any]], 
    reasoning: Optional[str] = None
):
    """
    推送计划生成事件（Plan Stream - 触发前端等待用户确认）
    
    这是三流架构的核心事件之一，用于实现 interrupt 机制。
    
    Args:
        plan: 高层计划列表，每个步骤包含 step_id, description, type, objective
        reasoning: 规划推理过程（可选）
    """
    event_data = {
        "plan": plan,
        "reasoning": reasoning,
        "requires_approval": True,  # 🔥 关键标记，前端据此暂停
        "total_steps": len(plan)
    }
    
    logger.info(f"📋 [PLAN_STREAM] 准备推送计划事件：{len(plan)} 个步骤")
    logger.info(f"📋 [PLAN_STREAM] 事件数据: {event_data}")
    
    await push_sse_event("plan_generated", event_data)
    
    logger.info(f"📋 [PLAN_STREAM] ✅ 计划事件已推送到SSE队列，等待用户确认")


async def push_plan_approved(
    approved: bool, 
    modified_plan: Optional[List[Dict[str, Any]]] = None
):
    """
    推送计划批准结果事件（Plan Stream）
    
    Args:
        approved: 是否批准
        modified_plan: 修改后的计划（如果用户修改了）
    """
    await push_sse_event("plan_approved", {
        "approved": approved,
        "modified_plan": modified_plan,
        "modified": modified_plan is not None
    })
    logger.info(f"✅ [PLAN_STREAM] 计划{'批准' if approved else '拒绝'}，{'已修改' if modified_plan else '未修改'}")


async def push_subagent_start(
    subagent_type: str, 
    objective: str, 
    step_id: str
):
    """
    推送 Subagent 启动事件（Thought Stream）
    
    Args:
        subagent_type: Subagent 类型（architect/lore_keeper/ghostwriter/polisher）
        objective: 目标描述
        step_id: 步骤ID
    """
    # Subagent 类型的 emoji 映射
    type_emoji = {
        "architect": "🏗️",
        "lore_keeper": "📚",
        "ghostwriter": "✍️",
        "polisher": "✨"
    }
    
    await push_sse_event("subagent_start", {
        "subagent_type": subagent_type,
        "subagent_display": type_emoji.get(subagent_type, "🤖") + " " + subagent_type.replace("_", " ").title(),
        "objective": objective,
        "step_id": step_id
    })
    logger.info(f"🚀 [THOUGHT_STREAM] 启动 {subagent_type}: {objective[:50]}")


async def push_subagent_end(
    subagent_type: str, 
    success: bool, 
    summary: str
):
    """
    推送 Subagent 完成事件（Thought Stream）
    
    Args:
        subagent_type: Subagent 类型
        success: 是否成功
        summary: 执行摘要
    """
    await push_sse_event("subagent_end", {
        "subagent_type": subagent_type,
        "success": success,
        "summary": summary
    })
    status_emoji = "✅" if success else "❌"
    logger.info(f"{status_emoji} [THOUGHT_STREAM] {subagent_type} 完成: {summary[:50]}")


async def push_internal_thought(
    subagent_type: str, 
    thought_type: str, 
    content: str,
    delta: Optional[str] = None
):
    """
    推送 Subagent 内部思考过程（Thought Stream）
    
    用于展示 Subagent 内部的推理步骤，如 Ghostwriter 的 Draft/Critic/Refine。
    
    Args:
        subagent_type: Subagent 类型
        thought_type: 思考类型（draft/critic/refine/thinking/analyzing 等）
        content: 完整思考内容（用于完成时）
        delta: 流式增量内容（用于实时推送）
    """
    data = {
        "subagent": subagent_type,
        "thought_type": thought_type,
    }
    
    if content:
        data["content"] = content
    if delta:
        data["delta"] = delta
    
    await push_sse_event("internal_thought", data)
    
    if delta:
        # 流式思考，不打印完整日志
        logger.debug(f"💭 [THOUGHT_STREAM] {subagent_type}.{thought_type}: streaming...")
    else:
        logger.info(f"💭 [THOUGHT_STREAM] {subagent_type}.{thought_type}: {content[:50] if content else 'N/A'}")


async def push_subagent_progress(
    subagent_type: str,
    current_step: int,
    total_steps: int,
    step_description: str
):
    """
    推送 Subagent 内部进度（Thought Stream）
    
    用于有多步骤内部流程的 Subagent（如 Ghostwriter 的循环）
    
    Args:
        subagent_type: Subagent 类型
        current_step: 当前步骤
        total_steps: 总步骤数
        step_description: 步骤描述
    """
    percentage = int((current_step / total_steps) * 100) if total_steps > 0 else 0
    
    await push_sse_event("subagent_progress", {
        "subagent": subagent_type,
        "current": current_step,
        "total": total_steps,
        "percentage": percentage,
        "description": step_description
    })
    logger.info(f"📊 [THOUGHT_STREAM] {subagent_type} 进度: {current_step}/{total_steps} ({percentage}%)")
