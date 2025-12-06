"""
manage_tasks工具 - Cursor风格的todo_write (数据库版本)
任务管理和进度跟踪
"""

from typing import List, Optional
from sqlalchemy.orm import Session
from datetime import datetime
import uuid
import json

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import User
from app.models.task_list import TaskList
from app.core.logging_config import get_logger
from app.streaming.websocket_manager import connection_manager

logger = get_logger(__name__)


@tool(
    name="manage_tasks",
    description="""管理任务列表 - Cursor风格的todo_write

**核心功能**:
- 创建和管理结构化任务列表
- 跟踪任务进度
- 组织复杂任务
- 展示彻底性
- 数据库持久化存储

**Cursor理念**:
- 类似Cursor的todo_write工具
- 帮助规划和跟踪复杂任务
- 防止遗漏重要步骤
- 提升用户体验

**何时使用**:
✅ 复杂的多步骤任务(3+步骤)
✅ 需要仔细规划的任务
✅ 用户明确请求任务列表
✅ 收到新指令后捕获需求
✅ 完成任务后标记进度
❌ 单一、直接的任务
❌ 琐碎任务(<3步)
❌ 纯粹的对话/信息请求

**任务格式**:
- `[ ]` 未完成
- `[x]` 已完成
- `[/]` 进行中

**参数说明**:
- tasks: 任务列表,每个任务是一个字符串
- merge: 是否合并到现有任务(默认False)
  - True: 合并到现有任务
  - False: 替换所有现有任务

**示例**:
```
# 示例1: 创建新任务列表
{
  "tasks": [
    "[ ] 设计世界观",
    "[ ] 创建主要角色",
    "[ ] 规划主线情节"
  ],
  "merge": false
}

# 示例2: 更新任务进度
{
  "tasks": [
    "[x] 设计世界观",
    "[/] 创建主要角色",
    "[ ] 规划主线情节"
  ],
  "merge": false
}
```

**注意事项**:
- 除首次创建外,不要告诉用户你正在更新任务
- 保持任务简洁但描述性强
- 一次只标记一个任务为进行中[/]
- 完成后立即标记为已完成[x]
- 不要在任务中包括: linting, testing, searching
""",
    category="utility",
    parameters=[
        {
            "name": "tasks",
            "type": "array",
            "description": "任务列表,每个任务是一个字符串,格式: '[ ] 任务描述' 或 '[x] 任务描述' 或 '[/] 任务描述'",
            "required": True
        },
        {
            "name": "merge",
            "type": "boolean",
            "description": "是否合并到现有任务(默认False,即替换)",
            "required": False
        }
    ]
)
async def manage_tasks_tool(
    tasks: List[str],
    merge: bool = False,
    session_id: Optional[str] = None,
    work_id: Optional[str] = None,
    user: User = None,
    db: Session = None,
    **kwargs
) -> ToolResult:
    """管理任务列表工具 - Cursor风格 (数据库版本)"""
    try:
        if not session_id:
            return ToolResult(
                success=False,
                error="缺少session_id"
            )
        
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        logger.info(f"📋 管理任务: session_id={session_id}, tasks={len(tasks)}, merge={merge}")
        
        # 查找现有任务列表
        task_list = db.query(TaskList).filter(
            TaskList.session_id == session_id,
            TaskList.user_id == user.id,
            TaskList.is_active == True
        ).first()
        
        # 合并或替换任务
        if merge and task_list:
            # 合并: 添加新任务到现有任务
            existing_tasks = task_list.tasks
            task_list.tasks = existing_tasks + tasks
            logger.info(f"合并任务: {len(existing_tasks)} + {len(tasks)} = {len(task_list.tasks)}")
        else:
            # 替换或创建新任务列表
            if task_list:
                # 替换现有任务
                task_list.tasks = tasks
                logger.info(f"替换任务: {len(tasks)}个新任务")
            else:
                # 创建新任务列表
                task_list = TaskList(
                    id=str(uuid.uuid4()),
                    session_id=session_id,
                    user_id=user.id,
                    work_id=work_id,
                    tasks=tasks,
                    is_active=True
                )
                db.add(task_list)
                logger.info(f"创建新任务列表: {len(tasks)}个任务")
        
        # 统计任务状态
        total = len(task_list.tasks)
        completed = sum(1 for t in task_list.tasks if t.strip().startswith("[x]"))
        in_progress = sum(1 for t in task_list.tasks if t.strip().startswith("[/]"))
        pending = sum(1 for t in task_list.tasks if t.strip().startswith("[ ]"))
        
        # 更新统计字段
        task_list.total = total
        task_list.completed = completed
        task_list.in_progress = in_progress
        task_list.pending = pending
        task_list.updated_at = datetime.now()
        
        # 提交到数据库
        db.commit()
        db.refresh(task_list)
        
        # 🆕 推送到WebSocket
        if session_id:
            await broadcast_task_update(session_id, task_list)
        
        # 构建返回消息
        message_lines = [
            "📋 **任务列表**",
            f"总计: {total} | 已完成: {completed} | 进行中: {in_progress} | 待办: {pending}",
            "",
            "---",
            ""
        ]
        
        # 添加任务列表
        for i, task in enumerate(task_list.tasks, 1):
            message_lines.append(f"{i}. {task}")
        
        message = "\n".join(message_lines)
        
        logger.info(f"✅ 任务管理成功: {total}个任务, {completed}个已完成")
        
        return ToolResult(
            success=True,
            data=task_list.to_dict(),
            message=message
        )
        
    except Exception as e:
        logger.error(f"❌ 任务管理失败: {e}", exc_info=True)
        if db:
            db.rollback()
        return ToolResult(
            success=False,
            error=f"任务管理失败: {str(e)}"
        )


def get_tasks(session_id: str, user_id: str, db: Session) -> Optional[TaskList]:
    """获取指定session的任务列表"""
    return db.query(TaskList).filter(
        TaskList.session_id == session_id,
        TaskList.user_id == user_id,
        TaskList.is_active == True
    ).first()


def clear_tasks(session_id: str, user_id: str, db: Session):
    """清除指定session的任务列表"""
    task_list = get_tasks(session_id, user_id, db)
    if task_list:
        task_list.is_active = False
        db.commit()
        logger.info(f"清除任务列表: session_id={session_id}")


async def broadcast_task_update(session_id: str, task_list: TaskList):
    """广播任务更新到WebSocket,兼容前端TaskList组件格式"""
    try:
        # 转换为前端TaskList格式
        frontend_tasks = []
        for i, task_str in enumerate(task_list.tasks):
            # 解析任务状态
            task_str = task_str.strip()
            if task_str.startswith('[x]'):
                status = 'completed'
                description = task_str[3:].strip()
            elif task_str.startswith('[/]'):
                status = 'running'
                description = task_str[3:].strip()
            elif task_str.startswith('[ ]'):
                status = 'pending'
                description = task_str[3:].strip()
            else:
                status = 'pending'
                description = task_str
            
            frontend_tasks.append({
                'id': f"{task_list.id}_{i}",
                'description': description,
                'status': status
            })
        
        # 构建WebSocket消息
        message = {
            "type": "task_update",
            "data": {
                "session_id": session_id,
                "tasks": frontend_tasks,
                "progress": {
                    "total": task_list.total,
                    "completed": task_list.completed,
                    "in_progress": task_list.in_progress,
                    "pending": task_list.pending,
                    "percentage": round(task_list.completed / task_list.total * 100, 1) if task_list.total > 0 else 0
                }
            },
            "timestamp": datetime.now().isoformat()
        }
        
        # 发送到WebSocket
        await connection_manager.broadcast(
            message=json.dumps(message),
            session_id=session_id
        )
        
        logger.info(f"✅ 任务更新已推送到WebSocket: session_id={session_id}, tasks={len(frontend_tasks)}")
        
    except Exception as e:
        logger.error(f"❌ WebSocket推送失败: {e}", exc_info=True)
