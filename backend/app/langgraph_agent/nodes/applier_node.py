"""
Applier/Responder Node - 应用与响应节点

职责：
1. 根据审核结果决定是否应用变更
2. 将变更写入编辑器（如创建章节、更新内容等）
3. 生成最终响应消息
4. 推送完成状态
"""

from typing import Dict, Any, List
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.sse_helper import push_status
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def generate_editor_updates(
    subagent_results: List[Dict[str, Any]],
    review_status: str,
    review_feedback: str = None
) -> List[Dict[str, Any]]:
    """
    生成编辑器更新操作列表
    
    Args:
        subagent_results: Subagent 执行结果
        review_status: 审核状态
        review_feedback: 用户反馈
        
    Returns:
        编辑器操作列表
    """
    if review_status == "rejected":
        logger.info("❌ 用户拒绝，不应用任何变更")
        return []
    
    updates = []
    
    for result in subagent_results:
        if not result.get("success"):
            continue  # 跳过失败的步骤
        
        step_type = result.get("type")
        step_result = result.get("result")
        
        # 根据步骤类型生成相应的编辑器操作
        if step_type == "generation":
            # 生成类型：创建或更新内容
            if isinstance(step_result, dict):
                if "chapter_id" in step_result:
                    updates.append({
                        "action": "create_chapter" if step_result.get("is_new") else "update_chapter",
                        "chapter_id": step_result["chapter_id"],
                        "content": step_result.get("content", ""),
                        "metadata": step_result.get("metadata", {})
                    })
        
        elif step_type == "editing":
            # 编辑类型：修改现有内容
            if isinstance(step_result, dict):
                updates.append({
                    "action": "edit_content",
                    "target_id": step_result.get("target_id"),
                    "changes": step_result.get("changes", [])
                })
        
        # query 和 consistency 类型通常不需要编辑器操作
    
    logger.info(f"📝 生成 {len(updates)} 个编辑器操作")
    return updates


def generate_final_response(
    subagent_results: List[Dict[str, Any]],
    review_status: str,
    editor_updates: List[Dict[str, Any]]
) -> str:
    """
    生成最终响应消息
    
    Args:
        subagent_results: Subagent 执行结果
        review_status: 审核状态
        editor_updates: 编辑器更新
        
    Returns:
        响应消息
    """
    if review_status == "rejected":
        return "已取消所有操作。"
    
    # 统计成功步骤
    success_count = sum(1 for r in subagent_results if r.get("success"))
    total_count = len(subagent_results)
    
    lines = [f"✅ 已完成 {success_count}/{total_count} 个步骤"]
    
    # 添加编辑器操作摘要
    if editor_updates:
        lines.append(f"\n📝 应用了 {len(editor_updates)} 个变更：")
        for update in editor_updates[:5]:  # 最多显示5个
            action = update.get("action", "unknown")
            lines.append(f"- {action}")
    
    # 添加失败步骤
    failed_results = [r for r in subagent_results if not r.get("success")]
    if failed_results:
        lines.append(f"\n⚠️ {len(failed_results)} 个步骤失败：")
        for r in failed_results[:3]:  # 最多显示3个
            lines.append(f"- {r.get('error', 'Unknown error')}")
    
    return "\n".join(lines)


async def applier_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Applier/Responder Node - 应用与响应节点
    
    流程：
    1. 检查审核状态
    2. 生成编辑器更新操作
    3. 执行编辑器操作（TODO: 调用编辑器 API）
    4. 生成最终响应
    5. 更新状态为完成
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("📤 Applier Node: 开始应用变更...")
    
    core = state["core"]
    
    subagent_results = core.get("subagent_results", [])
    review_status = core.get("review_status", "pending")
    review_feedback = core.get("review_feedback")
    
    # 推送状态
    await push_status("applying", "正在应用变更...")
    
    # 生成编辑器更新
    editor_updates = generate_editor_updates(
        subagent_results,
        review_status,
        review_feedback
    )
    
    # TODO: 执行编辑器操作
    # 这里需要调用实际的编辑器 API
    # for update in editor_updates:
    #     await execute_editor_update(update, runtime)
    
    # 生成最终响应
    final_response = generate_final_response(
        subagent_results,
        review_status,
        editor_updates
    )
    
    logger.info(f"✅ 最终响应: {final_response}")
    
    # 推送完成状态
    await push_status("completed", final_response)
    
    # 更新状态
    updated_state = update_core(state,
        final_output=final_response,
        status="completed",
        mode="completed"
    )
    
    logger.info("🎉 Applier Node 完成")
    
    return updated_state
