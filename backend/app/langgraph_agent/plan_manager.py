"""
计划管理服务

负责计划文档的持久化：
- 保存计划到 .novelai/tasks/ 目录
- 读取历史计划
- 计划状态管理
"""

from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime
import json

from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class PlanManager:
    """计划管理器 - 负责计划文档的持久化"""
    
    PLANS_DIR = ".novelai/tasks"
    
    def __init__(self, project_path: Optional[Path] = None):
        """
        初始化计划管理器
        
        Args:
            project_path: 项目路径，不提供则使用当前打开的项目
        """
        if project_path:
            self.project_path = Path(project_path)
        else:
            self.project_path = project_context.get_project_path()
    
    def _get_plans_dir(self) -> Optional[Path]:
        """获取计划目录"""
        if not self.project_path:
            return None
        plans_dir = self.project_path / self.PLANS_DIR
        plans_dir.mkdir(parents=True, exist_ok=True)
        return plans_dir
    
    def save_plan(
        self, 
        session_id: str, 
        plan_document: str,
        tasks: list = None,
        metadata: Dict[str, Any] = None
    ) -> Optional[str]:
        """
        保存计划文档
        
        Args:
            session_id: 会话ID
            plan_document: Markdown 格式的计划文档
            tasks: 任务列表
            metadata: 额外元数据
            
        Returns:
            保存的文件路径，失败返回 None
        """
        plans_dir = self._get_plans_dir()
        if not plans_dir:
            logger.warning("项目未打开，无法保存计划")
            return None
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"plan_{session_id}_{timestamp}.md"
        filepath = plans_dir / filename
        
        try:
            # 构建完整内容
            content = f"""---
session_id: {session_id}
created_at: {datetime.now().isoformat()}
status: pending
---

{plan_document}
"""
            
            # 保存 Markdown 文件
            filepath.write_text(content, encoding="utf-8")
            logger.info(f"📝 计划已保存: {filepath}")
            
            # 同时保存 JSON 元数据（便于程序读取）
            meta_filepath = plans_dir / f"plan_{session_id}_{timestamp}.json"
            meta_data = {
                "session_id": session_id,
                "created_at": datetime.now().isoformat(),
                "status": "pending",
                "plan_file": str(filepath),
                "tasks": tasks or [],
                **(metadata or {})
            }
            meta_filepath.write_text(json.dumps(meta_data, ensure_ascii=False, indent=2), encoding="utf-8")
            
            return str(filepath)
            
        except Exception as e:
            logger.error(f"保存计划失败: {e}")
            return None
    
    def update_plan_status(self, session_id: str, status: str) -> bool:
        """
        更新计划状态
        
        Args:
            session_id: 会话ID
            status: 新状态 (pending/approved/rejected/completed)
            
        Returns:
            是否成功
        """
        plans_dir = self._get_plans_dir()
        if not plans_dir:
            return False
        
        # 查找最新的计划文件
        pattern = f"plan_{session_id}_*.json"
        files = sorted(plans_dir.glob(pattern), reverse=True)
        
        if not files:
            logger.warning(f"找不到会话 {session_id} 的计划")
            return False
        
        try:
            latest = files[0]
            data = json.loads(latest.read_text(encoding="utf-8"))
            data["status"] = status
            data["updated_at"] = datetime.now().isoformat()
            latest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            logger.info(f"📝 计划状态更新: {session_id} -> {status}")
            return True
        except Exception as e:
            logger.error(f"更新计划状态失败: {e}")
            return False
    
    def update_task_progress(
        self, 
        session_id: str, 
        task_index: int, 
        status: str,
        result: Any = None,
        error: str = None
    ) -> bool:
        """
        更新任务进度
        
        Args:
            session_id: 会话ID
            task_index: 任务索引
            status: 任务状态 (pending/in_progress/completed/failed)
            result: 执行结果摘要
            error: 错误信息
            
        Returns:
            是否成功
        """
        plans_dir = self._get_plans_dir()
        if not plans_dir:
            return False
        
        # 查找最新的计划文件
        pattern = f"plan_{session_id}_*.json"
        files = sorted(plans_dir.glob(pattern), reverse=True)
        
        if not files:
            return False
        
        try:
            from typing import Any
            latest = files[0]
            data = json.loads(latest.read_text(encoding="utf-8"))
            
            # 更新任务状态
            tasks = data.get("tasks", [])
            if 0 <= task_index < len(tasks):
                tasks[task_index]["status"] = status
                if result is not None:
                    tasks[task_index]["result_summary"] = str(result)[:200]
                if error:
                    tasks[task_index]["error"] = error
                
                data["tasks"] = tasks
                data["updated_at"] = datetime.now().isoformat()
                
                # 检查是否所有任务都完成
                completed_count = sum(1 for t in tasks if t.get("status") == "completed")
                failed_count = sum(1 for t in tasks if t.get("status") == "failed")
                if completed_count + failed_count == len(tasks):
                    data["status"] = "completed" if failed_count == 0 else "partially_completed"
                
                latest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                logger.debug(f"📝 任务进度更新: {session_id} task[{task_index}] -> {status}")
                return True
            
            return False
        except Exception as e:
            logger.error(f"更新任务进度失败: {e}")
            return False
    
    def get_pending_plan(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        获取待确认的计划
        
        Args:
            session_id: 会话ID
            
        Returns:
            计划数据，不存在返回 None
        """
        plans_dir = self._get_plans_dir()
        if not plans_dir:
            return None
        
        pattern = f"plan_{session_id}_*.json"
        files = sorted(plans_dir.glob(pattern), reverse=True)
        
        for f in files:
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if data.get("status") == "pending":
                    # 读取对应的 Markdown 文件
                    plan_file = Path(data.get("plan_file", ""))
                    if plan_file.exists():
                        data["plan_document"] = plan_file.read_text(encoding="utf-8")
                    return data
            except Exception:
                continue
        
        return None


# 全局实例
_plan_manager: Optional[PlanManager] = None


def get_plan_manager() -> PlanManager:
    """获取计划管理器单例"""
    global _plan_manager
    if _plan_manager is None:
        _plan_manager = PlanManager()
    return _plan_manager
