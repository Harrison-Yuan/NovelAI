"""
Human Review Node - 人工审核节点

职责：
1. 检测审核场景（细纲审核 / 正文审核）
2. 推送审核内容给用户
3. 使用 interrupt() 暂停等待用户输入
4. 读取用户反馈判断意图（approve / modify / reject）
5. 更新状态并路由

🔥 Tier 2 升级：使用 interrupt() + Command(resume=) 模式
- 不再依赖 interrupt_before=["human_review"]
- 节点内主动调用 interrupt() 暂停
- 恢复时 Command(resume=user_input) 自动传给 interrupt() 返回值
- 无需 aupdate_state 手动注入 user_input
"""

from typing import Dict, Any
from langgraph.types import interrupt

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.sse import push_content, push_interrupt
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
    return "modify"


# ==================== 审核节点 ====================

async def human_review_node(
    state: AgentState,
) -> Dict[str, Any]:
    """
    Human Review Node - 人工审核节点
    
    🔥 Tier 2 升级：使用 interrupt() 主动暂停
    
    流程：
    1. 检查是否需要审核（有细纲 + 未批准）
    2. 推送细纲内容给用户
    3. 调用 interrupt() 暂停 → SSE 流结束 → 用户看到细纲
    4. 用户发送消息 → Command(resume=user_input) → interrupt() 返回用户输入
    5. 判断意图 → 更新状态
    """
    logger.info("🔍 Human Review Node: 处理用户审核...")
    
    core = state["core"]
    
    review_status = core.get("review_status", "pending")
    outline_approved = core.get("outline_approved", False)
    
    # 🔥 如果已经审核过，直接通过（检查 review_status 或 outline_approved）
    if review_status in ["approved", "rejected"] or outline_approved:
        logger.info(f"✅ 审核已完成: review_status={review_status}, outline_approved={outline_approved}")
        return state
    
    # 获取细纲内容
    outline = core.get("outline_scratchpad", "")
    
    # ==================== 细纲审核场景 ====================
    if outline and not outline_approved:
        logger.info(f"📋 细纲审核模式: outline={len(outline)} 字符")
        
        # 🔥 更新进度元数据：标记等待细纲审核
        state = update_core(state,
            current_phase="awaiting_outline_review",
            awaiting_input=True,
            progress_percent=min(core.get("progress_percent", 0), 95),
            phase_intent="等待用户审核细纲",
        )
        
        # 🔥 只推送审核提示，不重复推送细纲内容（output_node 已经推送过了）
        await push_content("\n⏸️ **等待您审核细纲** —— 请回复：\n")
        await push_content("- `确认` / `好的` → 继续写正文\n")
        await push_content("- `重写` / `重新生成` → 重新生成细纲\n")
        await push_content("- 其他内容 → 视为修改意见，根据反馈调整细纲\n\n")
        
        # 🔥 主动中断，等待用户反馈
        # Command(resume=user_input) 会让 interrupt() 返回 user_input
        user_feedback = interrupt({
            "type": "outline_review",
            "outline_length": len(outline),
            "message": "请审核细纲后回复",
        })
        
        # 恢复后 — user_feedback 就是用户发送的消息
        logger.info(f"📋 细纲审核恢复: 用户反馈='{str(user_feedback)[:50]}...'")
        
        # 🔥 更新进度元数据：恢复执行
        state = update_core(state,
            awaiting_input=False,
        )
        
        # 兼容处理：user_feedback 可能是 str 或 dict
        if isinstance(user_feedback, dict):
            user_input = user_feedback.get("user_input", str(user_feedback))
        else:
            user_input = str(user_feedback) if user_feedback else ""
        
        # 判断用户意图
        intent = detect_review_intent(user_input)
        logger.info(f"🎯 审核意图: {intent}")
        
        # 🔥 根本解决：审核节点是"静默的状态机"
        # 不推送任何消息，只更新状态，让后续节点自然执行
        # 用户会直接看到执行结果，而不是看到"已确认"、"正在处理"等冗余消息
        
        if intent == "approve":
            logger.info("✅ 细纲已确认，静默更新状态")
            
            # 🔥 关键修复：给 Supervisor 明确的指令，避免重复生成细纲
            # 从原始用户输入中提取章节信息
            original_input = core.get("user_input", "")
            chapter_hint = ""
            import re
            chapter_match = re.search(r'(\d{1,4})章', original_input)
            if chapter_match:
                chapter_num = chapter_match.group(1)
                chapter_hint = f"第{chapter_num}章"
            
            updated_state = update_core(state,
                outline_approved=True,
                review_status="approved",
                awaiting_confirmation=False,
                mode="execution",
                worker_instruction=f"细纲已通过用户审核。现在请按照 outline_scratchpad 中的细纲，扩写{chapter_hint}正文内容。要求：严格按照细纲的情节发展，补充细节、对话和场景描写，目标字数3000字左右。",
                current_phase="generating_draft",
                phase_intent="按照已审核细纲写正文",
                # 🔥 标记：从审核恢复，后续节点应静默执行
                resume_from_review=True,
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision=None,
                current_subagent=None,
            )
            return updated_state
            
        elif intent == "reject":
            logger.info("🔄 用户拒绝细纲，静默更新状态")
            
            updated_state = update_core(state,
                outline_scratchpad="",
                outline_approved=False,
                review_status="rejected",
                awaiting_confirmation=False,
                mode="execution",
                worker_instruction="",
                current_phase="generating_outline",
                phase_intent="重新生成细纲",
                # 🔥 标记：从审核恢复
                resume_from_review=True,
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision=None,
                current_subagent=None,
            )
            return updated_state
            
        else:
            # 用户有修改意见
            logger.info(f"✏️ 用户提出修改意见，静默更新状态")
            
            updated_state = update_core(state,
                outline_approved=False,
                review_status="modified",
                consistency_feedback=user_input,
                awaiting_confirmation=False,
                mode="execution",
                worker_instruction=f"用户对细纲有修改意见：{user_input}。请调度 Ghostwriter 根据用户意见修改细纲。",
                current_phase="generating_outline",
                phase_intent="根据用户反馈修改细纲",
                # 🔥 标记：从审核恢复
                resume_from_review=True,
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
