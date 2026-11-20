"""jobs 真实业务 handler 注册中心

任务类型在此集中注册（唯一注册点），agent 通过 submit_job 工具触发。
同时安装「任务完成 → 环境通知」联动：completed/failed 时向项目 notices
追加一条，agent 下一轮在「📌 外部环境变化」区块可见。

当前任务类型：
- chapter_audit：章节盘点（遍历统计章节数/空章节/超短章节，报告落盘）
"""
from __future__ import annotations

import asyncio
import json
from typing import Dict, Any, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

_installed = False


# ═══════════════════════════════════════════════════════════════
# 任务类型：chapter_audit（章节盘点）
# ═══════════════════════════════════════════════════════════════

async def _chapter_audit(task, payload: Dict[str, Any]) -> Dict[str, Any]:
    """遍历章节统计：总数/空章节/超短章节/读取错误，报告落盘

    payload 可选：{"min_words": 200} 覆盖"超短"阈值。
    """
    from app.services.background_tasks import task_manager
    from app.services.project.project_context import project_context

    proj = project_context.get_project_path()
    if not proj:
        raise RuntimeError("未打开任何作品项目")

    chapters_dir = proj / "chapters"
    if not chapters_dir.exists():
        raise RuntimeError("章节目录不存在")

    min_words = int(payload.get("min_words", 200))
    # 这里刻意直接走磁盘而不是 ChapterIndex：盘点 job 的职责就是报出盘上的原始状态，
    # 连"名字像章节但认不出编号"的文件也要被数到（索引会静默跳过它，那正是本 job 该发现的）
    files = sorted(chapters_dir.glob("chapter_*.md"))
    total = len(files)
    if total == 0:
        await task_manager.update_progress(task.task_id, 100, "章节目录为空，无章节可盘点")
        return {"total": 0, "empty": [], "short": [], "errors": []}

    stats: Dict[str, Any] = {
        "total": total,
        "min_words": min_words,
        "empty": [],
        "short": [],
        "errors": [],
        "total_words": 0,
    }
    for i, f in enumerate(files):
        if task.is_cancelled():
            return {"cancelled": True, **stats}
        try:
            content = f.read_text(encoding="utf-8")
            wc = len(content.strip())
            stats["total_words"] += wc
            if wc == 0:
                stats["empty"].append(f.name)
            elif wc < min_words:
                stats["short"].append(f.name)
        except Exception as e:  # noqa: BLE001
            stats["errors"].append(f"{f.name}: {e}")
        await task_manager.update_progress(
            task.task_id, int((i + 1) / total * 100), f"盘点中 {i + 1}/{total}"
        )
        if (i % 5) == 0:
            await asyncio.sleep(0)  # 让出事件循环

    # 报告落盘（权限/只读等失败不影响任务结果，仅记录）
    report: Optional[str] = None
    try:
        report_path = proj / ".novelai" / "agent" / "jobs" / f"chapter_audit_{task.task_id}.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
        report = report_path.relative_to(proj).as_posix()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"章节盘点报告落盘失败（不影响任务结果）: {e}")

    msg = f"盘点完成：共 {total} 章"
    if report:
        msg += f"（报告: {report}）"
    await task_manager.update_progress(task.task_id, 100, msg)
    return {"report": report, **stats}


# ═══════════════════════════════════════════════════════════════
# 任务完成 → 环境通知联动
# ═══════════════════════════════════════════════════════════════

async def _on_job_status(data: Dict[str, Any]) -> None:
    """jobs/status 监听：终态（completed/failed）追加项目通知"""
    status = data.get("status")
    if status not in ("completed", "failed"):
        return
    from app.services.project.project_context import project_context
    proj = project_context.get_project_path()
    if not proj:
        return
    from app.langgraph_agent.notices import append_notice
    name = data.get("task_name") or data.get("job_type") or ""
    summary = (
        f"后台任务「{name}」已完成（进度 {data.get('progress', 0)}%）"
        if status == "completed"
        else f"后台任务「{name}」失败：{data.get('error', '')}"
    )
    append_notice(
        proj,
        op="job_" + status,
        relpath=f"jobs/{data.get('task_id', '')}",
        summary=summary[:200],
    )


# ═══════════════════════════════════════════════════════════════
# 注册入口（应用启动时调用一次）
# ═══════════════════════════════════════════════════════════════

def register_job_handlers() -> None:
    """注册全部业务任务类型 + 安装通知联动（幂等）"""
    global _installed

    from app.services.background_tasks import task_manager

    task_manager.register_job_handler("chapter_audit", _chapter_audit)
    logger.info("📋 已注册业务任务类型: chapter_audit")

    if not _installed:
        _installed = True
        from app.events.bus import get_event_bus
        from app.services.background_tasks import EVENT_JOB_STATUS
        get_event_bus().on(EVENT_JOB_STATUS, _on_job_status)
        logger.info("🔔 已安装任务完成通知联动（jobs/status → notices）")
