"""临时演示：jobs 任务队列手动验证（验证后删除）

在应用启动时注册 3 个 demo handler 并自动提交演示任务，
供前端 JobsDialog 观察任务生命周期（进度/失败/取消）。
"""
import asyncio

from app.services.background_tasks import BackgroundTask, task_manager


async def _progress_demo(task: BackgroundTask, payload: dict):
    """演示任务：逐步推进进度（可取消）"""
    steps = payload.get("steps", 20)
    for i in range(steps):
        if task.is_cancelled():
            return {"cancelled": True}
        await asyncio.sleep(0.2)
        await task_manager.update_progress(
            task.task_id,
            int((i + 1) / steps * 100),
            f"正在分析章节 {i + 1}/{steps}...",
        )
    return {"ok": True, "tag": payload.get("tag")}


async def _fail_demo(task: BackgroundTask, payload: dict):
    """演示任务：失败"""
    await asyncio.sleep(0.8)
    await task_manager.update_progress(task.task_id, 40, "处理中...")
    await asyncio.sleep(0.8)
    raise RuntimeError("模拟失败：章节一致性检查超时")


async def _long_demo(task: BackgroundTask, payload: dict):
    """演示任务：长任务（供前端测试取消）"""
    for i in range(10000):
        if task.is_cancelled():
            return {"cancelled": True}
        await asyncio.sleep(0.5)
        await task_manager.update_progress(
            task.task_id,
            min(i // 10, 99),
            f"全篇扫描运行中 {i}s...",
        )


def register_demo_jobs() -> None:
    """注册 demo 任务类型（启动时调用）"""
    task_manager.register_job_handler("demo.progress", _progress_demo)
    task_manager.register_job_handler("demo.fail", _fail_demo)
    task_manager.register_job_handler("demo.long", _long_demo)


def submit_demo_jobs() -> None:
    """自动提交 3 个演示任务（挂在 user 1 下）"""
    asyncio.create_task(task_manager.submit_job(
        "demo.progress", {"steps": 20, "tag": "demo"},
        1, task_name="章节一致性检查（示例）",
    ))
    asyncio.create_task(task_manager.submit_job(
        "demo.fail", {},
        1, task_name="批量改写（示例·失败）",
    ))
    asyncio.create_task(task_manager.submit_job(
        "demo.long", {},
        1, task_name="全篇扫描（示例·可取消）",
    ))
