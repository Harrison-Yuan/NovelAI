"""
Applier/Responder Node - 应用与响应节点

🔥 修复后职责：
1. 根据审核结果决定是否应用变更
2. 将变更写入文件（调用 ChapterWriter）
3. 生成最终响应消息
4. 推送完成状态
"""

from pathlib import Path
from typing import Dict, Any, List
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.sse import push_status, push_complete
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def generate_editor_updates(
    state: AgentState,
    review_status: str,
    review_feedback: str = None
) -> List[Dict[str, Any]]:
    """
    生成编辑器更新操作列表
    
    🔥 修复：直接从 scratchpad 读取内容，而不是依赖 subagent_results
    
    Args:
        state: 完整的 Agent 状态
        review_status: 审核状态
        review_feedback: 用户反馈
        
    Returns:
        编辑器操作列表
    """
    if review_status == "rejected":
        logger.info("❌ 用户拒绝，不应用任何变更")
        return []
    
    core = state["core"]
    runtime_state = state.get("runtime", {})
    updates = []
    
    # 🔥 优先级：polisher_scratchpad > draft_scratchpad
    # 如果有润色稿，使用润色稿；否则使用草稿
    content = core.get("polisher_scratchpad", "").strip()
    source = "polisher"
    
    if not content:
        content = core.get("draft_scratchpad", "").strip()
        source = "draft"
    
    if content:
        # 🔥 从 runtime 或 subagent_results 中提取 chapter_id
        chapter_id = None
        chapter_meta = runtime_state.get("chapter_meta")
        
        if chapter_meta and isinstance(chapter_meta, dict):
            chapter_id = chapter_meta.get("chapter_id")
            logger.info(f"📖 从 runtime.chapter_meta 提取 chapter_id: {chapter_id}")
        
        # 降级：从 subagent_results 中查找
        if not chapter_id:
            subagent_results = core.get("subagent_results", [])
            for result in reversed(subagent_results):
                if result.get("success") and result.get("type") in ["generation", "outline"]:
                    step_result = result.get("result")
                    if isinstance(step_result, dict):
                        chapter_id = step_result.get("chapter_id")
                        if chapter_id:
                            logger.info(f"📖 从 subagent_results 提取 chapter_id: {chapter_id}")
                            break
        
        if chapter_id:
            updates.append({
                "action": "update_chapter",
                "chapter_id": chapter_id,
                "content": content,
                "source": source,
                "word_count": len(content)
            })
            logger.info(f"📝 准备写入章节: {chapter_id} ({len(content)} 字，来源: {source})")
        else:
            logger.warning(f"⚠️ 有内容 ({len(content)} 字) 但无法提取 chapter_id，无法写入文件")
    else:
        logger.info("ℹ️ 没有需要写入的内容 (draft_scratchpad 和 polisher_scratchpad 都为空)")
    
    logger.info(f"📝 生成 {len(updates)} 个编辑器操作")
    return updates


async def execute_editor_update(
    update: Dict[str, Any],
    project_path: Path
) -> bool:
    """
    🔥 执行编辑器更新操作
    
    Args:
        update: 更新操作
        project_path: 项目路径
        
    Returns:
        是否成功
    """
    action = update.get("action")
    
    try:
        if action == "update_chapter":
            chapter_id = update.get("chapter_id")
            content = update.get("content", "")
            
            if not chapter_id or not content:
                logger.warning(f"⚠️ update_chapter 缺少 chapter_id 或 content")
                return False
            
            # 调用 ChapterWriter 写入文件
            from app.novel_tools.data.chapter_writer import ChapterWriter
            
            chapters_dir = project_path / "chapters"
            writer = ChapterWriter()
            
            success = writer.update_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                content=content,
                mode="replace"
            )
            
            if success:
                logger.info(f"💾 章节已更新: {chapter_id}")
            else:
                logger.error(f"❌ 章节更新失败: {chapter_id}")
            
            return success
        
        elif action == "create_chapter":
            # TODO: 实现创建章节
            logger.info(f"📝 创建章节: {update.get('chapter_id')}")
            return True
        
        elif action == "edit_content":
            # TODO: 实现内容编辑
            logger.info(f"✏️ 编辑内容: {update.get('target_id')}")
            return True
        
        else:
            logger.warning(f"⚠️ 未知操作类型: {action}")
            return False
            
    except Exception as e:
        logger.error(f"❌ 执行编辑器操作失败: {e}", exc_info=True)
        return False


def generate_final_response(
    subagent_results: List[Dict[str, Any]],
    review_status: str,
    editor_updates: List[Dict[str, Any]],
    applied_count: int = 0,
    failed_updates: List[Dict[str, Any]] = None
) -> str:
    """
    生成最终响应消息
    
    Args:
        subagent_results: Subagent 执行结果
        review_status: 审核状态
        editor_updates: 编辑器更新
        applied_count: 成功应用的变更数量
        failed_updates: 失败的更新列表
        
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
    if applied_count > 0:
        lines.append(f"\n💾 成功应用了 {applied_count} 个变更")
    
    # 🔥 如果有失败的更新，明确告知用户
    if failed_updates:
        lines.append(f"\n❌ {len(failed_updates)} 个变更应用失败：")
        for update in failed_updates[:3]:  # 最多显示3个
            reason = update.get('reason', 'Unknown error')
            chapter_id = update.get('chapter_id', '')
            if chapter_id:
                lines.append(f"- 章节 {chapter_id}: {reason}")
            else:
                lines.append(f"- {reason}")
    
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
    
    🔥 修复后流程：
    1. 检查审核状态
    2. 生成编辑器更新操作
    3. 执行编辑器操作（调用 ChapterWriter）
    4. 生成最终响应
    5. 推送 task_complete 事件
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态
    """
    logger.info("📤 Applier Node: 开始应用变更...")
    
    core = state["core"]
    
    subagent_results = core.get("subagent_results", [])
    review_status = core.get("review_status", "approved")  # 默认批准
    review_feedback = core.get("review_feedback")
    work_id = core.get("work_id")
    
    # 推送状态
    await push_status("Supervisor", "正在应用变更...", phase="applying")
    
    # 🔥 生成编辑器更新（传入完整 state）
    editor_updates = generate_editor_updates(
        state,
        review_status,
        review_feedback
    )
    
    # 🔥 执行编辑器操作
    applied_count = 0
    failed_updates = []
    if editor_updates:
        # 🔥 使用 project_context 获取项目路径
        try:
            from app.services.project.project_context import project_context
            
            if not project_context.is_project_open():
                error_msg = "项目未打开，无法应用变更"
                logger.warning(f"⚠️ {error_msg}")
                failed_updates = [{"action": "all", "reason": error_msg}]
            else:
                project_path = project_context.get_project_path()
                logger.info(f"📂 项目路径: {project_path}")
                
                for update in editor_updates:
                    success = await execute_editor_update(update, project_path)
                    if success:
                        applied_count += 1
                    else:
                        failed_updates.append({
                            "action": update.get("action"),
                            "chapter_id": update.get("chapter_id"),
                            "reason": "写入失败"
                        })
                        
                logger.info(f"✅ 成功应用 {applied_count}/{len(editor_updates)} 个变更")
        except Exception as e:
            error_msg = f"应用变更失败: {str(e)}"
            logger.error(f"❌ {error_msg}", exc_info=True)
            failed_updates = [{"action": "all", "reason": error_msg}]
    
    # 生成最终响应
    final_response = generate_final_response(
        subagent_results,
        review_status,
        editor_updates,
        applied_count,
        failed_updates
    )
    
    logger.info(f"✅ 最终响应: {final_response}")
    
    # 🔥 推送 task_complete 事件
    await push_complete(
        agent="Supervisor",
        content=final_response[:200],
        success=True,
        summary=final_response[:200]
    )
    
    # 推送完成状态
    await push_status("Supervisor", final_response, phase="completed")
    
    # 更新状态
    updated_state = update_core(state,
        final_output=final_response,
        status="completed",
        mode="completed",
        applied_updates=applied_count
    )
    
    logger.info(f"🎉 Applier Node 完成，应用了 {applied_count} 个变更")
    
    return updated_state
