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
    
    流程：
    1. 检查是否需要审核
    2. 生成 Diff View
    3. 推送审核请求
    4. 等待用户响应（通过状态持久化实现断点续传）
    5. 处理用户反馈
    
    注意：这是一个中断节点，需要前端通过 API 提交审核结果
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("🔍 Human Review Node: 开始审核...")
    
    core = state["core"]
    
    high_level_plan = core.get("high_level_plan", [])
    subagent_results = core.get("subagent_results", [])
    review_status = core.get("review_status", "pending")
    
    # 检查是否已经审核过
    if review_status in ["approved", "rejected", "modified"]:
        logger.info(f"✅ 审核已完成: {review_status}")
        return state  # 无需更新，直接返回
    
    # 生成 Diff View
    diff_view = generate_diff_view(high_level_plan, subagent_results)
    
    logger.info("📄 生成 Diff View:")
    logger.info(diff_view[:500] + "..." if len(diff_view) > 500 else diff_view)
    
    # 推送审核请求
    await push_status("reviewing", "等待人工审核...")
    
    # TODO: 推送 Diff View 到前端
    # 这里需要一个新的 SSE 事件类型，比如 "diff_view"
    # await push_diff_view(diff_view)
    
    # 更新状态为等待审核
    updated_state = update_core(state,
        review_required=True,
        review_status="pending",
        plan_document=diff_view,  # 复用这个字段存储 Diff View
        awaiting_confirmation=True,
        confirmation_prompt="请审核执行结果并选择操作：批准/拒绝/修改"
    )
    
    logger.info("⏸️  等待用户审核...")
    
    # 返回状态（LangGraph 会持久化状态）
    # 用户审批后，通过 API 更新 review_status，然后继续执行
    return updated_state
