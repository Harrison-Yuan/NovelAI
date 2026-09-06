"""
Artifact 模块 - 创作计划产物

存储路径: .novelai/tasks/{session_id}/{artifact_id}.json
"""

import json
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Literal
from pathlib import Path
from datetime import datetime
from uuid import uuid4

from app.core.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class CreationPlanArtifact:
    """创作计划产物"""
    
    # 基础信息
    artifact_id: str = field(default_factory=lambda: str(uuid4())[:8])
    artifact_type: str = "creation_plan"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    
    # 计划信息
    chapter_order: Optional[int] = None
    main_plot: str = ""  # 主线剧情
    
    # 上下文（Planner 查询获得）
    characters: List[str] = field(default_factory=list)
    character_states: Dict[str, str] = field(default_factory=dict)
    active_hooks: List[str] = field(default_factory=list)  # 活跃伏笔
    hooks_to_resolve: List[str] = field(default_factory=list)  # 要回收的伏笔
    
    # 冲突检测
    potential_conflicts: List[str] = field(default_factory=list)
    conflict_resolutions: List[str] = field(default_factory=list)
    
    # 结构规划
    scene_outline: List[str] = field(default_factory=list)  # 场景大纲
    chapter_ending: str = ""  # 章节结尾方向
    estimated_words: int = 2000
    
    # 任务拆解
    tasks: List[Dict] = field(default_factory=list)
    
    # 状态
    status: Literal["pending", "approved", "rejected", "modified"] = "pending"
    user_feedback: str = ""
    approved_at: Optional[str] = None
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> "CreationPlanArtifact":
        """从字典创建"""
        return cls(**data)
    
    def to_markdown(self) -> str:
        """转换为 Markdown 格式（用于展示）"""
        lines = [
            f"# 📋 第{self.chapter_order}章 创作计划",
            "",
            f"**创建时间**: {self.created_at}",
            f"**状态**: {self._status_display()}",
            "",
            "## 主线剧情",
            self.main_plot,
            "",
        ]
        
        if self.characters:
            lines.extend([
                "## 涉及角色",
                ", ".join(self.characters),
                "",
            ])
        
        if self.potential_conflicts:
            lines.extend([
                "## ⚠️ 潜在冲突",
                *[f"- {c}" for c in self.potential_conflicts],
                "",
            ])
        
        if self.hooks_to_resolve:
            lines.extend([
                "## 🎣 将回收的伏笔",
                *[f"- {h}" for h in self.hooks_to_resolve],
                "",
            ])
        
        if self.scene_outline:
            lines.extend([
                "## 场景大纲",
                *[f"{i+1}. {s}" for i, s in enumerate(self.scene_outline)],
                "",
            ])
        
        lines.extend([
            "## 预估",
            f"- 目标字数: {self.estimated_words}",
            f"- 章节结尾: {self.chapter_ending}",
        ])
        
        return "\n".join(lines)
    
    def _status_display(self) -> str:
        """状态中文显示"""
        status_map = {
            "pending": "⏳ 待审批",
            "approved": "✅ 已批准",
            "rejected": "❌ 已拒绝",
            "modified": "✏️ 已修改",
        }
        return status_map.get(self.status, self.status)


class ArtifactStore:
    """Artifact 存储管理"""
    
    def __init__(self, project_path: Optional[Path] = None):
        # 未显式传入时取「本次运行所属的作品」，而不是"界面上开着哪本书"
        if project_path is None:
            from app.langgraph_agent.run_context import current_project_path
            project_path = current_project_path()
        self.project_path = project_path
    
    def _get_tasks_dir(self, session_id: str) -> Path:
        """获取任务目录"""
        # 🔥 使用 StorageConfig 获取路径
        from app.services.summary.storage_config import StorageConfig
        tasks_dir = StorageConfig.get_tasks_dir(self.project_path) / session_id
        tasks_dir.mkdir(parents=True, exist_ok=True)
        return tasks_dir
    
    def save(self, artifact: CreationPlanArtifact, session_id: str) -> str:
        """保存 Artifact"""
        tasks_dir = self._get_tasks_dir(session_id)
        file_path = tasks_dir / f"{artifact.artifact_id}.json"
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(artifact.to_dict(), f, ensure_ascii=False, indent=2)
        
        # 同时保存 Markdown 版本（便于查看）
        md_path = tasks_dir / f"{artifact.artifact_id}.md"
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(artifact.to_markdown())
        
        logger.info(f"💾 Artifact 已保存: {file_path}")
        return str(file_path)
    
    def load(self, artifact_id: str, session_id: str) -> Optional[CreationPlanArtifact]:
        """加载 Artifact"""
        tasks_dir = self._get_tasks_dir(session_id)
        file_path = tasks_dir / f"{artifact_id}.json"
        
        if not file_path.exists():
            logger.warning(f"⚠️ Artifact 不存在: {file_path}")
            return None
        
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        return CreationPlanArtifact.from_dict(data)
    
    def update_status(
        self, 
        artifact_id: str, 
        session_id: str, 
        status: str, 
        feedback: str = ""
    ) -> bool:
        """更新 Artifact 状态"""
        artifact = self.load(artifact_id, session_id)
        if not artifact:
            return False
        
        artifact.status = status
        artifact.user_feedback = feedback
        
        if status == "approved":
            artifact.approved_at = datetime.now().isoformat()
        
        self.save(artifact, session_id)
        logger.info(f"📝 Artifact 状态更新: {artifact_id} -> {status}")
        return True
    
    def get_pending(self, session_id: str) -> Optional[CreationPlanArtifact]:
        """获取待审批的 Artifact"""
        tasks_dir = self._get_tasks_dir(session_id)
        
        for file_path in tasks_dir.glob("*.json"):
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if data.get("status") == "pending":
                return CreationPlanArtifact.from_dict(data)
        
        return None
    
    def list_artifacts(self, session_id: str) -> List[Dict]:
        """列出会话的所有 Artifact"""
        tasks_dir = self._get_tasks_dir(session_id)
        artifacts = []
        
        for file_path in sorted(tasks_dir.glob("*.json")):
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            artifacts.append({
                "artifact_id": data["artifact_id"],
                "artifact_type": data["artifact_type"],
                "status": data["status"],
                "created_at": data["created_at"],
                "chapter_order": data.get("chapter_order"),
                "main_plot": data.get("main_plot", "")[:50] + "..."
            })
        
        return artifacts
