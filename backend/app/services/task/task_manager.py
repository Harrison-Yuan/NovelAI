"""
任务管理器

负责管理Agent执行任务的规划记录，支持：
- 创建任务规划
- 更新执行步骤
- 追加执行日志
- 查询任务历史
"""

import re
import uuid
from pathlib import Path
from typing import Optional, Dict, List, Any
from datetime import datetime
from dataclasses import dataclass, field, asdict
from enum import Enum

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class TaskStatus(str, Enum):
    """任务状态"""
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Task:
    """任务数据结构"""
    task_id: str
    status: TaskStatus
    user_request: str
    plan: str
    created_at: str
    completed_at: Optional[str] = None
    summary: Optional[str] = None
    steps: List[Dict[str, Any]] = field(default_factory=list)
    logs: List[Dict[str, str]] = field(default_factory=list)
    
    def to_markdown(self) -> str:
        """转换为Markdown格式"""
        # Frontmatter
        frontmatter = f"""---
task_id: {self.task_id}
status: {self.status.value}
created_at: {self.created_at}
completed_at: {self.completed_at or 'null'}
user_request: "{self.user_request[:100]}..."
---

"""
        
        # 任务规划
        content = f"# 任务规划\n\n{self.plan}\n\n"
        
        # 执行步骤
        if self.steps:
            content += "## 执行步骤\n\n"
            for step in self.steps:
                checkbox = "[x]" if step.get("completed") else "[ ]"
                content += f"- {checkbox} {step.get('description', '')}\n"
            content += "\n"
        
        # 执行日志
        if self.logs:
            content += "## 执行日志\n\n"
            for log in self.logs:
                content += f"### {log.get('timestamp', '')}\n"
                content += f"{log.get('content', '')}\n\n"
        
        # 总结
        if self.summary:
            content += f"## 总结\n\n{self.summary}\n"
        
        return frontmatter + content
    
    @classmethod
    def from_markdown(cls, content: str, task_id: str) -> 'Task':
        """从Markdown解析任务"""
        # 解析frontmatter
        frontmatter_match = re.search(r'^---\n(.*?)\n---', content, re.DOTALL)
        
        if not frontmatter_match:
            raise ValueError("无效的任务文件格式：缺少frontmatter")
        
        frontmatter_text = frontmatter_match.group(1)
        
        # 解析frontmatter字段
        def extract_field(name: str, text: str) -> str:
            match = re.search(rf'^{name}:\s*(.+)$', text, re.MULTILINE)
            return match.group(1).strip().strip('"') if match else ""
        
        status_str = extract_field("status", frontmatter_text)
        status = TaskStatus(status_str) if status_str else TaskStatus.ACTIVE
        
        created_at = extract_field("created_at", frontmatter_text)
        completed_at = extract_field("completed_at", frontmatter_text)
        if completed_at == "null":
            completed_at = None
        
        user_request = extract_field("user_request", frontmatter_text)
        
        # 解析正文
        body = content[frontmatter_match.end():].strip()
        
        # 提取规划（# 任务规划 到下一个 ## 之间的内容）
        plan_match = re.search(r'# 任务规划\n\n(.*?)(?=\n## |\Z)', body, re.DOTALL)
        plan = plan_match.group(1).strip() if plan_match else ""
        
        # 提取步骤
        steps = []
        steps_match = re.search(r'## 执行步骤\n\n(.*?)(?=\n## |\Z)', body, re.DOTALL)
        if steps_match:
            for line in steps_match.group(1).strip().split('\n'):
                if line.startswith('- ['):
                    completed = line.startswith('- [x]')
                    desc = line[6:].strip()
                    steps.append({"description": desc, "completed": completed})
        
        # 提取日志
        logs = []
        logs_match = re.search(r'## 执行日志\n\n(.*?)(?=\n## |\Z)', body, re.DOTALL)
        if logs_match:
            log_entries = re.findall(r'### (.+?)\n(.*?)(?=\n### |\Z)', logs_match.group(1), re.DOTALL)
            for timestamp, log_content in log_entries:
                logs.append({"timestamp": timestamp.strip(), "content": log_content.strip()})
        
        # 提取总结
        summary_match = re.search(r'## 总结\n\n(.*)$', body, re.DOTALL)
        summary = summary_match.group(1).strip() if summary_match else None
        
        return cls(
            task_id=task_id,
            status=status,
            user_request=user_request,
            plan=plan,
            created_at=created_at,
            completed_at=completed_at,
            summary=summary,
            steps=steps,
            logs=logs
        )


class TaskManager:
    """任务管理器"""
    
    def __init__(self, project_path: Path):
        self.project_path = Path(project_path)
        self.tasks_dir = StorageConfig.get_tasks_dir(self.project_path)
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
    
    def _generate_task_id(self) -> str:
        """生成任务ID"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        short_uuid = uuid.uuid4().hex[:6]
        return f"task_{timestamp}_{short_uuid}"
    
    def _get_task_file(self, task_id: str) -> Path:
        """获取任务文件路径"""
        return self.tasks_dir / f"{task_id}.md"
    
    def _save_task(self, task: Task) -> None:
        """保存任务到文件"""
        file_path = self._get_task_file(task.task_id)
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(task.to_markdown())
        logger.info(f"💾 任务已保存: {task.task_id}")
    
    def create_task(self, user_request: str, plan: str) -> Task:
        """
        创建新任务
        
        Args:
            user_request: 用户原始请求
            plan: Agent生成的规划
            
        Returns:
            创建的任务对象
        """
        task_id = self._generate_task_id()
        
        task = Task(
            task_id=task_id,
            status=TaskStatus.ACTIVE,
            user_request=user_request,
            plan=plan,
            created_at=datetime.now().isoformat()
        )
        
        self._save_task(task)
        logger.info(f"📋 创建任务: {task_id}")
        
        return task
    
    def get_task(self, task_id: str) -> Optional[Task]:
        """获取任务"""
        file_path = self._get_task_file(task_id)
        
        if not file_path.exists():
            return None
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            return Task.from_markdown(content, task_id)
        except Exception as e:
            logger.error(f"❌ 读取任务失败: {task_id}, {e}")
            return None
    
    def update_step(self, task_id: str, step_description: str, completed: bool = False) -> Optional[Task]:
        """
        添加或更新执行步骤
        
        Args:
            task_id: 任务ID
            step_description: 步骤描述
            completed: 是否已完成
            
        Returns:
            更新后的任务对象
        """
        task = self.get_task(task_id)
        if not task:
            return None
        
        # 查找是否已存在该步骤
        for step in task.steps:
            if step["description"] == step_description:
                step["completed"] = completed
                self._save_task(task)
                return task
        
        # 添加新步骤
        task.steps.append({
            "description": step_description,
            "completed": completed
        })
        
        self._save_task(task)
        return task
    
    def append_log(self, task_id: str, log_content: str) -> Optional[Task]:
        """
        追加执行日志
        
        Args:
            task_id: 任务ID
            log_content: 日志内容
            
        Returns:
            更新后的任务对象
        """
        task = self.get_task(task_id)
        if not task:
            return None
        
        task.logs.append({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "content": log_content
        })
        
        self._save_task(task)
        return task
    
    def complete_task(self, task_id: str, summary: str) -> Optional[Task]:
        """
        完成任务
        
        Args:
            task_id: 任务ID
            summary: 任务总结
            
        Returns:
            更新后的任务对象
        """
        task = self.get_task(task_id)
        if not task:
            return None
        
        task.status = TaskStatus.COMPLETED
        task.completed_at = datetime.now().isoformat()
        task.summary = summary
        
        # 标记所有步骤为完成
        for step in task.steps:
            step["completed"] = True
        
        self._save_task(task)
        logger.info(f"✅ 任务已完成: {task_id}")
        
        return task
    
    def fail_task(self, task_id: str, error: str) -> Optional[Task]:
        """
        标记任务失败
        
        Args:
            task_id: 任务ID
            error: 错误信息
            
        Returns:
            更新后的任务对象
        """
        task = self.get_task(task_id)
        if not task:
            return None
        
        task.status = TaskStatus.FAILED
        task.completed_at = datetime.now().isoformat()
        task.summary = f"❌ 任务失败: {error}"
        
        self._save_task(task)
        logger.warning(f"❌ 任务失败: {task_id}, {error}")
        
        return task
    
    def list_tasks(self, status: Optional[TaskStatus] = None, limit: int = 50) -> List[Task]:
        """
        列出任务
        
        Args:
            status: 可选的状态过滤
            limit: 返回数量限制
            
        Returns:
            任务列表
        """
        tasks = []
        
        for file_path in sorted(self.tasks_dir.glob("task_*.md"), reverse=True):
            if len(tasks) >= limit:
                break
            
            task_id = file_path.stem
            task = self.get_task(task_id)
            
            if task:
                if status is None or task.status == status:
                    tasks.append(task)
        
        return tasks
    
    def get_active_task(self) -> Optional[Task]:
        """获取当前活跃的任务"""
        active_tasks = self.list_tasks(status=TaskStatus.ACTIVE, limit=1)
        return active_tasks[0] if active_tasks else None
