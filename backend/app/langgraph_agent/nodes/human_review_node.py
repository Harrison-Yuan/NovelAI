"""
Human Review Node - 人工审核节点

职责：
1. 检测审核场景（细纲审核 / 正文审核）
2. 推送审核内容给用户
3. 读取用户输入判断意图（approve / modify）
4. 更新状态并路由

🔥 关键流程（细纲审核）：
- Supervisor 路由到 human_review AFTER Ghostwriter 完成细纲
- interrupt_before 使 graph 暂停 → SSE 流结束 → 用户看到细纲
- 用户发送下一条消息 → graph 从 checkpoint 恢复
- human_review_node 读取 user_input 判断意图
"""

from typing import Dict, Any
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.sse import push_status, push_stream, push_interrupt
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 用户意图检测 ====================

# 表示"确认/通过"的关键词
APPROVE_KEYWORDS = [
    "确认", "通过", "可以", "没问题", "ok", "OK", "好的", "同意",
    "继续", "开始写", "开始创作", "批准", "approve", "yes", "行",
    "就这样", "可以了", "挺好", "不错", "LGTM", "lgtm",
]

# 表示"拒绝/重来"的关键词
REJECT_KEYWORDS = [
    "拒绝", "重写", "重来", "不行", "不好", "太差", "reject", "no",
    "重新生成", "换一个",
]


def detect_review_intent(user_input: str) -> str:
    """
    通过用户输入判断审核意图
    
    Returns:
        "approve" - 用户确认通过
        "modify" - 用户有修改意见（包含具体的修改建议）
        "reject" - 用户要求重来
    """
    if not user_input or not user_input.strip():
        return "approve"  # 空输入默认通过
    
    text = user_input.strip().lower()
    
    # 检查拒绝关键词
    for keyword in REJECT_KEYWORDS:
        if keyword.lower() in text:
            return "reject"
    
    # 检查确认关键词
    for keyword in APPROVE_KEYWORDS:
        if keyword.lower() in text:
            return "approve"
    
    # 如果没匹配到关键词，视为修改意见
    # 用户输入了具体的修改建议
    return "modify"


# ==================== 审核节点 ====================

async def human_review_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Human Review Node - 人工审核节点
    
    🔥 流程：
    1. 检查是否是恢复（从 interrupt 恢复）
    2. 如果是首次进入：推送审核内容 → interrupt 暂停
    3. 如果是恢复：读取用户输入 → 判断意图 → 更新状态
    
    关键：interrupt_before=["human_review"] 意味着节点在首次调用时
    graph 已经暂停了。当恢复时，节点才真正执行。
    所以这里的逻辑是在恢复时处理用户输入。
    """
    logger.info("🔍 Human Review Node: 处理用户审核...")
    
    core = state["core"]
    runtime_state = state.get("runtime", {})
    
    review_status = core.get("review_status", "pending")
    
    # 如果已经审核过，直接通过
    if review_status in ["approved", "rejected"]:
        logger.info(f"✅ 审核已完成: {review_status}")
        return state
    
    # 🔥 读取用户在中断期间发送的新消息
    user_input = core.get("user_input", "")
    
    # 获取细纲内容
    outline = core.get("outline_scratchpad", "")
    outline_approved = core.get("outline_approved", False)
    
    # ==================== 细纲审核场景 ====================
    if outline and not outline_approved:
        logger.info(f"📋 细纲审核模式: 用户输入='{user_input[:50]}...'")
        
        # 判断用户意图
        intent = detect_review_intent(user_input)
        logger.info(f"🎯 审核意图: {intent}")
        
        if intent == "approve":
            # 用户确认通过
            await push_stream("Supervisor", "\n\n✅ **细纲已确认**，开始正文创作...\n\n")
            await push_status("Supervisor", "细纲已确认，准备写正文", phase="execution")
            
            updated_state = update_core(state,
                outline_approved=True,
                review_status="approved",
                awaiting_confirmation=False,
                mode="execution",
                # 🔥 清空 worker_instruction，让 Supervisor 重新决策
                worker_instruction="",
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision=None,
                current_subagent=None,
            )
            return updated_state
            
        elif intent == "reject":
            # 用户要求重来
            await push_stream("Supervisor", "\n\n🔄 **重新生成细纲**...\n\n")
            
            updated_state = update_core(state,
                outline_scratchpad="",
                outline_approved=False,
                review_status="rejected",
                awaiting_confirmation=False,
                mode="execution",
                worker_instruction="",
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision=None,
                current_subagent=None,
            )
            return updated_state
            
        else:
            # 用户有修改意见
            await push_stream("Supervisor", f"\n\n✏️ **收到修改意见**：{user_input}\n\n")
            await push_stream("Supervisor", "正在根据反馈调整细纲...\n\n")
            
            # 将用户的修改意见作为 consistency_feedback
            # Supervisor 看到后会让 Ghostwriter 根据反馈修改细纲
            updated_state = update_core(state,
                outline_approved=False,
                review_status="modified",
                consistency_feedback=user_input,
                awaiting_confirmation=False,
                mode="execution",
                # 🔥 把修改意见带给 Supervisor
                worker_instruction=f"用户对细纲有修改意见：{user_input}。请调度 Ghostwriter 根据用户意见修改细纲。",
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision=None,
                current_subagent=None,
            )
            return updated_state
    
    # ==================== 普通审核场景（非细纲） ====================
    # 自动批准
    logger.info("✅ 非细纲审核，自动批准")
    
    updated_state = update_core(state,
        review_required=False,
        review_status="approved",
        awaiting_confirmation=False,
        mode="applying"
    )
    
    return updated_state
