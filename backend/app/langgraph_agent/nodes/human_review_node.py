"""
Human Review Node - 人工审核节点

职责：
1. 收集所有 Subagent 执行结果
2. 生成 Diff View（变更预览）
3. 推送审核请求到前端
4. 等待用户审批
5. 处理用户反馈（approve/reject/modify）
"""

from typing import Dict, Any
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.sse_helper import push_status
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def generate_diff_view(
    high_level_plan: list,
    subagent_results: list
) -> str:
    """
    生成 Diff View（类似 Cursor 的变更预览）
    
    Args:
        high_level_plan: 高层计划
        subagent_results: Subagent 执行结果
        
    Returns:
        Markdown 格式的 Diff View
    """
    lines = [
        "## 📋 执行结果预览",
        "",
        f"共执行 {len(subagent_results)} 个步骤",
        ""
    ]
    
    for i, result in enumerate(subagent_results, 1):
        step_type = result.get("type", "unknown")
        success = result.get("success", False)
        reasoning = result.get("reasoning", "")
        error = result.get("error")
        
        # 步骤标题
        status_icon = "✅" if success else "❌"
        lines.append(f"### {status_icon} 步骤 {i}: {step_type.capitalize()}")
        lines.append("")
        
        # 推理过程
        if reasoning:
            lines.append(f"**执行过程**: {reasoning}")
            lines.append("")
        
        # 错误信息
        if error:
            lines.append(f"**❌ 错误**: {error}")
            lines.append("")
        
        # 结果摘要
        if success and result.get("result"):
            res = result["result"]
            if isinstance(res, dict):
                lines.append("**结果**:")
                for key, value in list(res.items())[:5]:  # 最多显示5个字段
                    lines.append(f"- {key}: {str(value)[:100]}")
            elif isinstance(res, str):
                lines.append(f"**结果**: {res[:200]}...")
            else:
                lines.append(f"**结果**: {str(res)[:200]}...")
            lines.append("")
        
        lines.append("---")
        lines.append("")
    
    # 添加操作提示
    lines.extend([
        "## 🎯 下一步操作",
        "",
        "请审核以上执行结果：",
        "- ✅ **批准**: 应用所有变更",
        "- ❌ **拒绝**: 取消所有变更",
        "- ✏️ **修改**: 调整部分结果后应用",
    ])
    
    return "\n".join(lines)


async def human_review_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Human Review Node - 人工审核节点
    
    🔥 三阶段模式：REVIEW 阶段
    
    流程：
    1. 切换到 REVIEW 模式
    2. 生成内容预览
    3. 推送审核请求
    4. 等待用户响应
    
    注意：这是一个中断节点，需要前端通过 API 提交审核结果
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("🔍 Human Review Node: 进入 REVIEW 阶段...")
    
    core = state["core"]
    
    high_level_plan = core.get("high_level_plan", [])
    subagent_results = core.get("subagent_results", [])
    review_status = core.get("review_status", "pending")
    
    # 检查是否已经审核过
    if review_status in ["approved", "rejected", "modified"]:
        logger.info(f"✅ 审核已完成: {review_status}")
        return state
    
    # 🔥 切换到 REVIEW 模式
    from app.langgraph_agent.mode_manager import ModeManager
    from app.langgraph_agent.state import WorkMode
    await ModeManager.transition_to(WorkMode.REVIEW, "创作完成，等待审核")
    
    # 生成内容预览（🔥 改名：不再叫 Diff View）
    preview = generate_diff_view(high_level_plan, subagent_results)
    
    logger.info("📖 生成内容预览")
    logger.debug(preview[:500] + "..." if len(preview) > 500 else preview)
    
    # 🔥 推送结果审核请求（包含详细信息）
    from app.langgraph_agent.sse_helper import push_result_review_request
    success_count = sum(1 for r in subagent_results if r.get("success"))
    await push_result_review_request(
        total_steps=len(subagent_results),
        success_count=success_count,
        subagent_results=subagent_results,
        preview=preview
    )
    
    # 推送状态更新
    await push_status("reviewing", "📖 创作完成，请审核结果")
    
    # 更新状态为等待审核
    updated_state = update_core(state,
        review_required=True,
        review_status="pending",
        plan_document=preview,
        awaiting_confirmation=True,
        confirmation_prompt="请审核创作结果：确认/拒绝/修改",
        mode="review",
        work_mode=WorkMode.REVIEW.value,  # 🔥 三阶段模式
        phase_summary="创作完成，请审核结果"  # 🔥 阶段摘要
    )
    
    logger.info("⏸️ 等待用户审核...")
    
    return updated_state
