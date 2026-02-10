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
    
    🔥 自动批准模式（无 interrupt）
    
    流程：
    1. 生成内容预览
    2. 推送审核信息（仅供查看）
    3. 自动批准（review_status = "approved"）
    4. 继续执行到 applier
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("🔍 Human Review Node: 自动批准模式...")
    
    core = state["core"]
    
    high_level_plan = core.get("high_level_plan", [])
    subagent_results = core.get("subagent_results", [])
    review_status = core.get("review_status", "pending")
    
    # 检查是否已经审核过
    if review_status in ["approved", "rejected", "modified"]:
        logger.info(f"✅ 审核已完成: {review_status}")
        return state
    
    # 生成内容预览
    preview = generate_diff_view(high_level_plan, subagent_results)
    
    logger.info("📖 生成内容预览")
    logger.debug(preview[:500] + "..." if len(preview) > 500 else preview)
    
    # 🔥 推送结果审核信息（仅供查看，不需要用户操作）
    from app.langgraph_agent.sse_helper import push_result_review_request
    success_count = sum(1 for r in subagent_results if r.get("success"))
    await push_result_review_request(
        total_steps=len(subagent_results),
        success_count=success_count,
        subagent_results=subagent_results,
        preview=preview
    )
    
    # 推送状态更新
    await push_status("reviewing", "📖 创作完成，自动批准中...")
    
    # 🔥 自动批准
    logger.info("✅ 自动批准，继续执行到 applier")
    
    # 更新状态为已批准
    updated_state = update_core(state,
        review_required=False,
        review_status="approved",  # 🔥 自动批准
        plan_document=preview,
        awaiting_confirmation=False,
        mode="applying"
    )
    
    return updated_state
