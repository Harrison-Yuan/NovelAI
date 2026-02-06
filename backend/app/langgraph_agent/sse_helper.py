"""
SSE 事件推送辅助模块

多流结构化 SSE 架构：
- Plan Stream（计划流）：plan_generated, plan_approved
- Thought Stream（思考流）：subagent_start, subagent_end, internal_thought, sub:tool_*
- Content Stream（内容流）：content
- Control Stream（控制流）：session_end, error, cancelled, error_recovered
- Status Stream（状态流）：status, progress

特点：
1. 多流并发：5 种不同类型的事件流
2. 结构化数据：每个事件携带完整的结构化数据
3. 实时推送：使用后台任务并发模式，确保实时性
4. 可扩展性：易于添加新的事件类型
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
import json
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 双层 Agent SSE 事件类型 ====================

class MainAgentEvent:
    """主 Agent 事件（战略层）"""
    SESSION_START = "main:session_start"
    PLAN_GENERATED = "main:plan_generated"
    PLAN_APPROVED = "main:plan_approved"
    STEP_START = "main:step_start"
    STEP_COMPLETE = "main:step_complete"
    ALL_STEPS_DONE = "main:all_steps_done"
    FINAL_RESULT = "main:final_result"
    SESSION_END = "main:session_end"


class SubagentEvent:
    """Subagent 事件（战术层）"""
    START = "sub:start"
    THINKING = "sub:thinking"
    TOOL_START = "sub:tool_start"
    TOOL_RESULT = "sub:tool_result"
    ITERATION = "sub:iteration"
    RESULT = "sub:result"
    END = "sub:end"


class ContentEvent:
    """内容流事件"""
    CONTENT = "content"


# ==================== SSE 事件格式化函数 ====================

def sse_event(event_type: str, **kwargs) -> str:
    """
    生成 SSE 事件 - 只接受基本类型
    
    Args:
        event_type: 事件类型
        **kwargs: 事件数据字段
        
    Returns:
        格式化的 SSE 事件字符串（包含 event 行）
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
        # 🔥 关键修复：添加 event 行，统一 SSE 格式
        return f"event: {event_type}\ndata: {json.dumps(event_data, ensure_ascii=False)}\n\n"
    except Exception as e:
        logger.error(f"Failed to serialize SSE event: {e}")
        error_data = {
            "type": "error",
            "timestamp": datetime.now().isoformat(),
            "error": f"Serialization failed: {str(e)}"
        }
        # 错误事件也需要 event 行
        return f"event: error\ndata: {json.dumps(error_data)}\n\n"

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


# ==================== 主 Agent 事件推送（战略层）====================

async def push_main_step_start(
    step_index: int,
    step_name: str,
    total_steps: int
):
    """
    推送战略步骤开始事件
    
    Args:
        step_index: 当前步骤索引（从0开始）
        step_name: 步骤名称
        total_steps: 总步骤数
    """
    await push_sse_event(MainAgentEvent.STEP_START, {
        "step_index": step_index,
        "step_name": step_name,
        "total_steps": total_steps
    })


async def push_main_step_complete(
    step_index: int,
    step_name: str,
    result_summary: str,
    duration_ms: Optional[int] = None
):
    """
    推送战略步骤完成事件
    
    Args:
        step_index: 当前步骤索引
        step_name: 步骤名称
        result_summary: 结果摘要
        duration_ms: 执行耗时（毫秒）
    """
    data = {
        "step_index": step_index,
        "step_name": step_name,
        "result_summary": result_summary
    }
    if duration_ms is not None:
        data["duration_ms"] = duration_ms
    
    await push_sse_event(MainAgentEvent.STEP_COMPLETE, data)


async def push_main_all_steps_done(total_steps: int):
    """推送所有步骤完成事件"""
    await push_sse_event(MainAgentEvent.ALL_STEPS_DONE, {
        "total_steps": total_steps
    })


# ==================== Subagent 事件推送（战术层）====================

# 🔥 已废弃：此函数被下方的三流架构版本替代
# async def push_subagent_start(
#     subagent_name: str,
#     task_description: str
# ):
#     """
#     推送 Subagent 启动事件
#     
#     Args:
#         subagent_name: Subagent 名称（如 "LoreKeeper", "Ghostwriter"）
#         task_description: 任务描述
#     """
#     await push_sse_event(SubagentEvent.START, {
#         "subagent_name": subagent_name,
#         "task_description": task_description
#     })


async def push_subagent_thinking(content: str, is_delta: bool = True):
    """
    推送 Subagent 思考过程
    
    Args:
        content: 思考内容
        is_delta: 是否为增量（流式）
    """
    await push_sse_event(SubagentEvent.THINKING, {
        "content": content,
        "is_delta": is_delta
    })


async def push_subagent_tool_start(
    tool_name: str,
    args: Optional[Dict[str, Any]] = None
):
    """
    推送 Subagent 工具调用开始
    
    Args:
        tool_name: 工具名称
        args: 工具参数
    """
    display_name = TOOL_DISPLAY_NAMES.get(tool_name, tool_name)
    data = {
        "tool_name": tool_name,
        "tool_display_name": display_name
    }
    # 简化参数，避免过长
    if args:
        simplified_args = {}
        for k, v in args.items():
            if isinstance(v, str) and len(v) > 100:
                simplified_args[k] = v[:100] + "..."
            else:
                simplified_args[k] = v
        data["args"] = simplified_args
    
    await push_sse_event(SubagentEvent.TOOL_START, data)


async def push_subagent_tool_result(
    tool_name: str,
    success: bool,
    result_summary: Optional[str] = None,
    duration_ms: Optional[int] = None
):
    """
    推送 Subagent 工具调用结果
    
    Args:
        tool_name: 工具名称
        success: 是否成功
        result_summary: 结果摘要
        duration_ms: 执行耗时
    """
    data = {
        "tool_name": tool_name,
        "success": success
    }
    if result_summary:
        data["result_summary"] = result_summary[:200]  # 限制长度
    if duration_ms is not None:
        data["duration_ms"] = duration_ms
    
    await push_sse_event(SubagentEvent.TOOL_RESULT, data)


async def push_subagent_iteration(current: int, max_iterations: int):
    """
    推送 Subagent 迭代进度
    
    Args:
        current: 当前迭代次数
        max_iterations: 最大迭代次数
    """
    await push_sse_event(SubagentEvent.ITERATION, {
        "current": current,
        "max": max_iterations
    })


async def push_subagent_result(
    success: bool,
    output: Optional[str] = None,
    artifacts: Optional[List[str]] = None
):
    """
    推送 Subagent 执行结果
    
    Args:
        success: 是否成功
        output: 输出内容摘要
        artifacts: 生成的产物列表（如章节ID）
    """
    data = {"success": success}
    if output:
        data["output"] = output[:500]  # 限制长度
    if artifacts:
        data["artifacts"] = artifacts
    
    await push_sse_event(SubagentEvent.RESULT, data)


# 🔥 已废弃：此函数被下方的三流架构版本替代
# async def push_subagent_end(
#     success: bool,
#     duration_ms: Optional[int] = None
# ):
#     """
#     推送 Subagent 结束事件
#     
#     Args:
#         success: 是否成功
#         duration_ms: 总执行耗时
#     """
#     data = {"success": success}
#     if duration_ms is not None:
#         data["duration_ms"] = duration_ms
#     
#     await push_sse_event(SubagentEvent.END, data)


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
    logger.info(f"📋 [PLAN_STREAM] SSE队列状态: {_sse_queue is not None}")
    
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


# ==================== 🔥 新增：步骤结果 Markdown 推送 ====================

async def push_step_result_content(
    step_index: int,
    step_type: str,
    objective: str,
    result: Any,
    success: bool = True
):
    """
    🔥 推送步骤执行结果的 Markdown 内容
    
    让用户看到每个步骤的具体执行结果，而不仅仅是成功/失败状态。
    这样用户可以及时发现问题并纠正。
    
    Args:
        step_index: 步骤索引
        step_type: 步骤类型 (query/generation/editing/consistency)
        objective: 步骤目标
        result: 执行结果（dict/str/ToolResult）
        success: 是否成功
    """
    # 将结果转换为 Markdown 格式
    markdown_content = _format_result_to_markdown(step_type, objective, result, success)
    
    # 推送内容事件
    await push_sse_event("step_result_content", {
        "step_index": step_index,
        "step_type": step_type,
        "objective": objective,
        "success": success,
        "content": markdown_content,
        "content_type": "markdown"
    })
    
    logger.info(f"📄 [STEP_RESULT] 推送步骤 {step_index + 1} 结果 ({step_type}), 长度: {len(markdown_content)} 字符")


def _format_result_to_markdown(step_type: str, objective: str, result: Any, success: bool) -> str:
    """
    将执行结果格式化为 Markdown
    
    Args:
        step_type: 步骤类型
        objective: 步骤目标
        result: 执行结果
        success: 是否成功
        
    Returns:
        Markdown 格式的结果
    """
    lines = []
    
    # 标题
    status_emoji = "✅" if success else "❌"
    type_labels = {
        "query": "📚 查询结果",
        "generation": "✍️ 生成内容",
        "editing": "🛠️ 编辑结果",
        "consistency": "🔍 检查结果"
    }
    type_label = type_labels.get(step_type, f"📋 {step_type}")
    
    lines.append(f"### {status_emoji} {type_label}")
    lines.append(f"**目标**: {objective}")
    lines.append("")
    
    if not success:
        # 失败情况
        if isinstance(result, dict) and result.get("error"):
            lines.append(f"**错误**: {result.get('error')}")
        elif isinstance(result, str):
            lines.append(f"**错误**: {result}")
        else:
            lines.append("**错误**: 执行失败")
        return "\n".join(lines)
    
    # 成功情况 - 根据类型格式化
    if step_type == "query":
        lines.extend(_format_query_result(result))
    elif step_type == "generation":
        lines.extend(_format_generation_result(result))
    elif step_type == "editing":
        lines.extend(_format_editing_result(result))
    elif step_type == "consistency":
        lines.extend(_format_consistency_result(result))
    else:
        # 通用格式
        lines.extend(_format_generic_result(result))
    
    return "\n".join(lines)


def _format_query_result(result: Any) -> List[str]:
    """格式化查询结果"""
    lines = []
    
    if isinstance(result, dict):
        # 实体查询结果
        if "entities" in result:
            entities = result["entities"]
            lines.append(f"**找到 {len(entities)} 个实体**")
            lines.append("")
            for i, entity in enumerate(entities[:5], 1):
                name = entity.get("name", "未知")
                entity_type = entity.get("type", "")
                desc = entity.get("description", "")[:80]
                lines.append(f"{i}. **{name}** ({entity_type})")
                if desc:
                    lines.append(f"   > {desc}...")
            if len(entities) > 5:
                lines.append(f"   ... 还有 {len(entities) - 5} 个")
        
        # 关系查询结果
        elif "relationships" in result:
            rels = result["relationships"]
            lines.append(f"**找到 {len(rels)} 个关系**")
            lines.append("")
            for i, rel in enumerate(rels[:5], 1):
                source = rel.get("source", "?")
                target = rel.get("target", "?")
                rel_type = rel.get("type", "关联")
                lines.append(f"{i}. {source} —[{rel_type}]→ {target}")
            if len(rels) > 5:
                lines.append(f"   ... 还有 {len(rels) - 5} 个")
        
        # 事件查询结果
        elif "events" in result:
            events = result["events"]
            lines.append(f"**找到 {len(events)} 个事件**")
            lines.append("")
            for i, event in enumerate(events[:5], 1):
                summary = event.get("summary", "未知事件")[:60]
                participants = event.get("participants", [])
                lines.append(f"{i}. **{summary}**")
                if participants:
                    lines.append(f"   参与者: {', '.join(participants[:3])}")
            if len(events) > 5:
                lines.append(f"   ... 还有 {len(events) - 5} 个")
        
        # 章节内容
        elif "content" in result:
            content = result.get("content", "")
            title = result.get("title", "")
            if title:
                lines.append(f"**章节**: {title}")
            if content:
                preview = content[:500]
                lines.append("")
                lines.append("```")
                lines.append(preview)
                if len(content) > 500:
                    lines.append(f"... (共 {len(content)} 字)")
                lines.append("```")
        
        # L1 数据
        elif any(k in result for k in ["entities", "events", "relationships", "causality", "conflicts", "states"]):
            for key in ["entities", "events", "relationships"]:
                if key in result and result[key]:
                    lines.append(f"- **{key}**: {len(result[key])} 条")
        
        else:
            # 通用字典
            for key, value in list(result.items())[:5]:
                if isinstance(value, list):
                    lines.append(f"- **{key}**: {len(value)} 项")
                elif isinstance(value, str) and len(value) > 100:
                    lines.append(f"- **{key}**: {value[:100]}...")
                else:
                    lines.append(f"- **{key}**: {value}")
    
    elif isinstance(result, str):
        lines.append(result[:800])
        if len(result) > 800:
            lines.append(f"... (共 {len(result)} 字)")
    
    else:
        lines.append(f"结果: {str(result)[:500]}")
    
    return lines


def _format_generation_result(result: Any) -> List[str]:
    """格式化生成结果"""
    lines = []
    
    if isinstance(result, dict):
        content = result.get("content") or result.get("generated_content") or result.get("text", "")
        word_count = result.get("word_count", len(content) if content else 0)
        
        if content:
            lines.append(f"**生成内容** ({word_count} 字)")
            lines.append("")
            # 显示前 600 字符
            preview = content[:600]
            lines.append("---")
            lines.append(preview)
            if len(content) > 600:
                lines.append(f"\n... (剩余 {len(content) - 600} 字)")
            lines.append("---")
    
    elif isinstance(result, str):
        lines.append(f"**生成内容** ({len(result)} 字)")
        lines.append("")
        lines.append("---")
        lines.append(result[:600])
        if len(result) > 600:
            lines.append(f"\n... (剩余 {len(result) - 600} 字)")
        lines.append("---")
    
    return lines


def _format_editing_result(result: Any) -> List[str]:
    """格式化编辑结果"""
    lines = []
    
    if isinstance(result, dict):
        changes = result.get("changes", [])
        if changes:
            lines.append(f"**执行了 {len(changes)} 处修改**")
            lines.append("")
            for i, change in enumerate(changes[:5], 1):
                change_type = change.get("type", "修改")
                description = change.get("description", "")
                lines.append(f"{i}. [{change_type}] {description}")
        
        new_content = result.get("new_content") or result.get("content", "")
        if new_content:
            lines.append("")
            lines.append("**修改后内容预览**")
            lines.append("```")
            lines.append(new_content[:400])
            if len(new_content) > 400:
                lines.append(f"... (共 {len(new_content)} 字)")
            lines.append("```")
    
    return lines


def _format_consistency_result(result: Any) -> List[str]:
    """格式化一致性检查结果"""
    lines = []
    
    if isinstance(result, dict):
        issues = result.get("issues", [])
        passed = result.get("passed", len(issues) == 0)
        
        if passed:
            lines.append("**✅ 一致性检查通过**")
        else:
            lines.append(f"**⚠️ 发现 {len(issues)} 个问题**")
            lines.append("")
            for i, issue in enumerate(issues[:5], 1):
                issue_type = issue.get("type", "问题")
                description = issue.get("description", str(issue))
                severity = issue.get("severity", "warning")
                emoji = "🔴" if severity == "error" else "🟡"
                lines.append(f"{i}. {emoji} [{issue_type}] {description}")
    
    return lines


def _format_generic_result(result: Any) -> List[str]:
    """格式化通用结果"""
    lines = []
    
    if isinstance(result, dict):
        for key, value in list(result.items())[:8]:
            if isinstance(value, (list, dict)):
                lines.append(f"- **{key}**: {type(value).__name__}({len(value) if hasattr(value, '__len__') else '...'})")
            else:
                val_str = str(value)[:100]
                lines.append(f"- **{key}**: {val_str}")
    elif isinstance(result, str):
        lines.append(result[:500])
    else:
        lines.append(str(result)[:500])
    
    return lines


# ==================== 新增：任务级交互事件 ====================

async def push_task_progress(
    step_index: int,
    step: Dict[str, Any],
    total_steps: int
):
    """
    推送任务执行进度
    
    Args:
        step_index: 当前步骤索引
        step: 步骤信息
        total_steps: 总步骤数
    """
    await push_sse_event("task_progress", {
        "step_index": step_index,
        "step_id": step.get("step_id"),
        "description": step.get("description"),
        "type": step.get("type"),
        "total_steps": total_steps,
        "percentage": int(((step_index + 1) / total_steps) * 100) if total_steps > 0 else 0
    })
    logger.info(f"📊 [TASK_PROGRESS] 步骤 {step_index + 1}/{total_steps}: {step.get('description')}")


async def push_step_completed(
    step_index: int,
    step: Dict[str, Any],
    total_steps: int,
    awaits_user_confirm: bool = False,
    auto_resume_delay_ms: Optional[int] = None
):
    """
    🔥 推送步骤完成事件 (Time Slicing)
    
    用于通知前端当前步骤已完成，等待 Resume。
    
    Args:
        step_index: 完成的步骤索引
        step: 步骤信息
        total_steps: 总步骤数
        awaits_user_confirm: 是否需要用户确认才能继续
        auto_resume_delay_ms: 自动 Resume 延迟（毫秒），None 表示不自动 Resume
    """
    await push_sse_event("step_completed", {
        "step_index": step_index,
        "step_id": step.get("step_id"),
        "description": step.get("description"),
        "type": step.get("type"),
        "total_steps": total_steps,
        "percentage": int(((step_index + 1) / total_steps) * 100) if total_steps > 0 else 0,
        # 🔥 Time Slicing 控制字段
        "awaits_user_confirm": awaits_user_confirm,
        "auto_resume_delay_ms": auto_resume_delay_ms,
        "can_auto_resume": auto_resume_delay_ms is not None and not awaits_user_confirm
    })
    
    if awaits_user_confirm:
        logger.info(f"⏸️ [STEP_COMPLETED] 步骤 {step_index + 1}/{total_steps} 完成，等待用户确认")
    elif auto_resume_delay_ms:
        logger.info(f"✅ [STEP_COMPLETED] 步骤 {step_index + 1}/{total_steps} 完成，{auto_resume_delay_ms}ms 后自动 Resume")
    else:
        logger.info(f"✅ [STEP_COMPLETED] 步骤 {step_index + 1}/{total_steps} 完成，等待手动 Resume")


async def push_task_review_request(
    step_index: int,
    step: Dict[str, Any],
    result: Dict[str, Any],
    total_steps: int,
    completed_steps: int
):
    """
    推送任务审核请求（需要用户决策）
    
    Args:
        step_index: 步骤索引
        step: 步骤信息
        result: 执行结果
        total_steps: 总步骤数
        completed_steps: 已完成步骤数
    """
    # 构建结果摘要
    result_summary = ""
    if result.get("success"):
        result_data = result.get("result", "")
        if isinstance(result_data, str):
            result_summary = result_data[:500]  # 限制长度
        elif isinstance(result_data, dict):
            result_summary = str(result_data)[:500]
        else:
            result_summary = "执行成功"
    else:
        result_summary = result.get("error", "执行失败")
    
    await push_sse_event("task_review_request", {
        "step_index": step_index,
        "step": {
            "step_id": step.get("step_id"),
            "description": step.get("description"),
            "type": step.get("type"),
            "objective": step.get("objective")
        },
        "result": {
            "success": result.get("success", False),
            "summary": result_summary,
            "error": result.get("error")
        },
        "progress": {
            "completed": completed_steps,
            "total": total_steps,
            "percentage": int((completed_steps / total_steps) * 100) if total_steps > 0 else 0
        },
        "review_reason": step.get("review_reason", "需要用户确认"),
        "options": [
            {"id": "continue", "label": "继续执行"},
            {"id": "adjust", "label": "调整后继续"},
            {"id": "skip", "label": "跳过此步骤"},
            {"id": "terminate", "label": "终止执行"}
        ]
    })
    logger.info(f"⏸️ [TASK_REVIEW] 步骤 {step_index + 1} 需要用户审核")


async def push_result_review_request(
    total_steps: int,
    success_count: int,
    subagent_results: list,
    preview: str
):
    """
    🔥 推送结果审核请求（EXECUTION 完成后）
    
    Args:
        total_steps: 总步骤数
        success_count: 成功步骤数
        subagent_results: Subagent 结果列表
        preview: 预览内容 (Markdown)
    """
    # 提取结果摘要
    results_summary = []
    for i, result in enumerate(subagent_results, 1):
        step_type = result.get("type", "unknown")
        success = result.get("success", False)
        reasoning = result.get("reasoning", "")
        results_summary.append({
            "step": i,
            "type": step_type,
            "success": success,
            "summary": reasoning[:100] if reasoning else ("成功" if success else "失败")
        })
    
    await push_sse_event("result_review_request", {
        "phase": "review",
        "total_steps": total_steps,
        "success_count": success_count,
        "fail_count": total_steps - success_count,
        "results": results_summary,
        "preview": preview[:2000],  # 限制预览长度
        "options": [
            {"id": "approve", "label": "✅ 批准", "description": "应用所有变更"},
            {"id": "reject", "label": "❌ 拒绝", "description": "取消所有变更"},
            {"id": "modify", "label": "✏️ 修改", "description": "调整后应用"}
        ]
    })
    logger.info(f"⏸️ [RESULT_REVIEW] 执行完成，等待用户审核 ({success_count}/{total_steps} 成功)")


# ==================== 任务完成事件 ====================

async def push_task_complete(
    success: bool,
    summary: str,
    applied_changes: int = 0
):
    """
    🔥 推送任务完成事件
    
    Args:
        success: 是否成功
        summary: 完成摘要
        applied_changes: 应用的变更数量
    """
    await push_sse_event("task_complete", {
        "success": success,
        "summary": summary,
        "applied_changes": applied_changes
    })
    status_emoji = "✅" if success else "❌"
    logger.info(f"{status_emoji} [TASK_COMPLETE] {summary[:100]}")

