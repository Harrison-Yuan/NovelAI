"""
Applier/Responder Node - 应用与响应节点

🔥 重构后职责（类比 Cursor 的 apply_changes 组件）：
  - 不再直接调用 ChapterWriter（文件写入已由 sub_ide_editor_node 完成）
  - 只读取 ide_editor_scratchpad 中的写入结果
  - 构建最终响应消息
  - 推送 task_complete SSE 事件（携带 chapter_written 元数据）

流程: IDEEditor子图 → applier_node (SSE推送并汇总)
"""

from typing import Dict, Any, List
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.sse import push_status, push_complete
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def generate_final_response(
    subagent_results: List[Dict[str, Any]],
    review_status: str,
    ide_result: Dict[str, Any] = None,
) -> str:
    """
    生成最终响应消息

    Args:
        subagent_results: Subagent 执行结果
        review_status: 审核状态
        ide_result: IDEEditor 子图结果（来自 ide_editor_scratchpad）
    """
    if review_status == "rejected":
        return "已取消所有操作。"

    success_count = sum(1 for r in subagent_results if r.get("success"))
    total_count = len(subagent_results)
    lines = [f"✅ 已完成 {success_count}/{total_count} 个步骤"]

    if ide_result:
        if ide_result.get("success"):
            chapter_id = ide_result.get("chapter_id", "")
            word_count = ide_result.get("word_count", 0)
            is_new = ide_result.get("is_new", False)
            op = "新建" if is_new else "更新"
            lines.append(f"\n💾已{op}章节 {chapter_id}（{word_count} 字）")
        else:
            err = ide_result.get("error", "未知错误")
            lines.append(f"\n❌ 章节写入失败：{err}")

    return "\n".join(lines)


async def applier_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Applier/Responder Node - 应用与响应节点（纯 SSE 推送）

    🔥 重构后流程：
    1. 读取 ide_editor_scratchpad（文件写入已由 sub_ide_editor_node 完成）
    2. 构建最终响应消息
    3. 推送 task_complete SSE 事件（携带 chapter_written 元数据）
    4. 更新状态

    Args:
        state: 当前状态
        runtime: 运行时上下文

    Returns:
        更新后的状态
    """
    logger.info("📤 Applier Node: 读取写入结果并推送 SSE...")

    core = state["core"]
    subagent_results = core.get("subagent_results", [])
    review_status = core.get("review_status", "approved")

    # 推送状态
    await push_status("Supervisor", "正在汇总结果...", phase="applying")

    # 🔥 读取 IDEEditor 写入结果
    ide_result: Dict[str, Any] = core.get("ide_editor_scratchpad", {}) or {}
    chapter_written_meta = None

    if ide_result.get("success"):
        chapter_id = ide_result.get("chapter_id", "")
        is_new = ide_result.get("is_new", False)
        word_count = ide_result.get("word_count", 0)
        if chapter_id:
            chapter_written_meta = {
                "chapter_id": chapter_id,
                "is_new": is_new,
                "word_count": word_count,
            }
            logger.info(
                f"🔥 根据 ide_editor_scratchpad: chapter_id={chapter_id}, "
                f"is_new={is_new}, {word_count}字"
            )
    elif ide_result:
        logger.warning(
            f"⚠️ ide_editor_scratchpad 表明写入失败: {ide_result.get('error', '')}"
        )

    # 生成最终响应
    final_response = generate_final_response(
        subagent_results=subagent_results,
        review_status=review_status,
        ide_result=ide_result,
    )
    logger.info(f"✅ 最终响应: {final_response}")

    # 🔥 推送 task_complete 事件（携带章节写入信息以便前端刷新）
    await push_complete(
        agent="Supervisor",
        content=final_response[:200],
        success=True,
        summary=final_response[:200],
        chapter_written=chapter_written_meta,
    )

    return update_core(
        state,
        final_output=final_response,
        mode="completed",
        status="completed",
    )
