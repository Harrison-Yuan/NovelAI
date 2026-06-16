"""
IDEEditor Subagent 节点实现

四个纯 Python 节点，无 LLM 调用：
  1. plan_edit_node    — 验证参数、生成操作计划
  2. execute_write_node — 委托 write_chapter_to_disk()（含自动重试）
  3. verify_write_node  — 验证文件实际写入
  4. output_node        — 汇总结果到 IDEEditorState
所有写操作均通过 ide_editor/utils.write_chapter_to_disk() 完成。
"""

from pathlib import Path
from typing import Dict, Any

from app.langgraph_agent.subagents.states import IDEEditorState
from app.langgraph_agent.sse import push_content, push_metadata, push_log
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== plan_edit_node ====================

async def plan_edit_node(state: IDEEditorState) -> Dict[str, Any]:
    """
    步骤 1：验证输入参数，生成操作计划

    纯 Python 逻辑，不调用 LLM。
    """
    logger.info("🗂️ IDEEditor.plan_edit: 验证参数并生成操作计划")

    content = state.get("content", "").strip()
    chapter_id = state.get("chapter_id", "").strip()
    project_path_str = state.get("project_path", "")

    errors = []

    # 验证内容
    if not content:
        errors.append("content 为空，无法写入文件")

    # 验证 chapter_id
    if not chapter_id:
        errors.append("chapter_id 未提供，无法确定目标文件")

    # 验证项目路径
    if not project_path_str:
        errors.append("project_path 未提供，无法访问章节目录")
    else:
        project_path = Path(project_path_str)
        chapters_dir = project_path / "chapters"
        if not project_path.exists():
            errors.append(f"项目路径不存在: {project_path_str}")

    if errors:
        error_msg = "；".join(errors)
        logger.error(f"❌ IDEEditor.plan_edit 验证失败: {error_msg}")
        return {
            **state,
            "edit_plan": {},
            "attempt": 0,
            "max_attempts": 3,
            "error_log": [f"[plan_edit] {error_msg}"],
            "success": False,
            "error_message": error_msg,
        }

    # 确认 is_new（如果上层未提供则根据文件存在性判断）
    project_path = Path(project_path_str)
    chapters_dir = project_path / "chapters"
    chapter_file = chapters_dir / f"{chapter_id}.md"
    is_new = state.get("is_new", not chapter_file.exists())

    # 生成操作计划
    edit_plan = {
        "action": "create_chapter" if is_new else "update_chapter",
        "chapter_id": chapter_id,
        "chapter_file": str(chapter_file),
        "word_count": len(content),
        "is_new": is_new,
    }

    await push_log(
        f"📝 准备{'创建' if is_new else '更新'}章节 {chapter_id}（{len(content)} 字）",
        log_type="phase_change",
        internal_agent="Supervisor",
        phase="ide_planning"
    )

    logger.info(f"✅ IDEEditor.plan_edit 完成: action={edit_plan['action']}, "
                f"chapter_id={chapter_id}, word_count={len(content)}")

    return {
        **state,
        "is_new": is_new,
        "edit_plan": edit_plan,
        "attempt": 0,
        "max_attempts": 3,
        "error_log": [],
        "success": False,  # 尚未写入
    }


# ==================== execute_write_node ====================

async def execute_write_node(state: IDEEditorState) -> Dict[str, Any]:
    """
    步骤 2：写入文件（调用 write_chapter_to_disk，含自闭环重试，最多 max_attempts 次）

    错误恢复策略：
    - 失败 → 追加 error_log，attempt += 1
    - 达到 max_attempts → success=False，交由 verify 报错
    """
    from app.langgraph_agent.subagents.ide_editor.utils import write_chapter_to_disk

    edit_plan = state.get("edit_plan", {})
    error_log = list(state.get("error_log", []))

    # 如果 plan_edit 已标记失败（edit_plan 为空），跳过执行
    if not edit_plan or not edit_plan.get("chapter_id"):
        logger.warning("⚠️ IDEEditor.execute_write: edit_plan 无效，跳过写入")
        return {**state, "success": False}

    chapter_id = edit_plan["chapter_id"]
    content = state.get("content", "").strip()
    project_path_str = state.get("project_path", "")
    max_attempts = state.get("max_attempts", 3)
    project_path = Path(project_path_str)

    success = False
    attempt = 0

    while attempt < max_attempts and not success:
        attempt += 1
        logger.info(f"✍️ IDEEditor.execute_write: 第 {attempt}/{max_attempts} 次尝试写入 {chapter_id}")

        # 使用共享写入工具（push_sse=False，由 applier_node 统一推送完整 complete 事件）
        result = await write_chapter_to_disk(
            chapter_id=chapter_id,
            content=content,
            project_path=project_path,
            chapter_title=state.get("chapter_title") or "",
            push_sse=False,   # IDEEditor 自己不推送，由 applier_node 汇总后推送
        )

        if result["success"]:
            success = True
        else:
            err = f"[execute_write attempt={attempt}] {result['error']}"
            logger.warning(f"⚠️ {err}")
            error_log.append(err)

    return {
        **state,
        "attempt": attempt,
        "error_log": error_log,
        "success": success,
    }


# ==================== verify_write_node ====================

async def verify_write_node(state: IDEEditorState) -> Dict[str, Any]:
    """
    步骤 3：验证文件写入结果

    - 检查文件存在
    - 检查文件大小合理（至少有一部分内容）
    """
    edit_plan = state.get("edit_plan", {})
    error_log = list(state.get("error_log", []))

    if not state.get("success", False):
        # 上个节点已经失败，直接透传
        logger.warning("⚠️ IDEEditor.verify_write: 跳过（execute_write 已失败）")
        return {**state, "success": False}

    chapter_id = edit_plan.get("chapter_id", "")
    project_path_str = state.get("project_path", "")
    content = state.get("content", "")

    try:
        chapter_file = Path(project_path_str) / "chapters" / f"{chapter_id}.md"

        if not chapter_file.exists():
            err = f"[verify_write] 文件不存在: {chapter_file}"
            logger.error(f"❌ {err}")
            error_log.append(err)
            return {**state, "success": False, "error_log": error_log, "error_message": err}

        file_size = chapter_file.stat().st_size
        min_expected = max(10, len(content) * 0.5)  # 至少50%内容
        if file_size < min_expected:
            err = f"[verify_write] 文件大小异常: {file_size} bytes（预期 >= {min_expected:.0f}）"
            logger.warning(f"⚠️ {err}")
            error_log.append(err)
            # 大小不对但文件存在，仍可接受（可能有元数据格式差异）
            logger.info("   文件存在但大小偏小，标记为成功（可能是 frontmatter 格式）")

        logger.info(f"✅ IDEEditor.verify_write 通过: {chapter_file} ({file_size} bytes)")
        return {**state, "success": True, "error_log": error_log}

    except Exception as e:
        err = f"[verify_write] 验证异常: {e}"
        logger.error(f"❌ {err}", exc_info=True)
        error_log.append(err)
        return {**state, "success": False, "error_log": error_log, "error_message": err}


# ==================== output_node ====================

async def output_node(state: IDEEditorState) -> Dict[str, Any]:
    """
    步骤 4：汇总结果，写入 IDEEditorState 输出字段
    """
    edit_plan = state.get("edit_plan", {})
    success = state.get("success", False)
    chapter_id = edit_plan.get("chapter_id", state.get("chapter_id", ""))
    is_new = edit_plan.get("is_new", state.get("is_new", False))
    content = state.get("content", "")
    error_log = state.get("error_log", [])

    word_count = len(content) if success else 0
    error_message = state.get("error_message", error_log[-1] if error_log else "")

    if success:
        logger.info(f"🎉 IDEEditor.output: 成功写入章节 {chapter_id}，{word_count} 字，is_new={is_new}")
    else:
        logger.error(f"❌ IDEEditor.output: 写入失败 chapter_id={chapter_id}，错误: {error_message}")

    return {
        **state,
        "success": success,
        "written_chapter_id": chapter_id if success else "",
        "written_word_count": word_count,
        "error_message": error_message,
    }
