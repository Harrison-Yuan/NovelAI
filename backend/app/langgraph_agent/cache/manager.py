"""
Agent 中间状态持久化管理器

核心功能：
1. 细粒度持久化：每个节点/步骤的输出保存为独立 JSON
2. 索引清单：支持按步骤 ID、任务类型、关键词查询
3. 按需加载：仅加载相关中间状态
4. TTL 管理：分层动态过期策略

设计原则：
- 与 LangGraph SelectiveCheckpointer 互补（粗粒度 vs 细粒度）
- 与 SlidingWindowManager 独立（会话历史 vs Agent 内部状态）
"""

import json
import asyncio
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from filelock import FileLock

from app.langgraph_agent.cache.models import (
    SessionManifest, StepMetadata, StepOutput, TTLPresets, StepIds
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class IntermediateStateManager:
    """Agent 中间状态持久化管理器"""
    
    # 🔥 回退缓存根目录（当无法获取项目路径时使用）
    FALLBACK_CACHE_ROOT = Path.home() / ".novelai" / "cache" / "sessions"
    
    def __init__(self, session_id: str, project_path: str = None, work_id: str = None):
        """
        初始化管理器
        
        Args:
            session_id: 会话 ID
            project_path: 项目路径（可选，优先从 project_context 获取）
            work_id: 作品 ID（可选）
        """
        self.session_id = session_id
        self.work_id = work_id
        
        # 🔥 优先从 project_context 获取项目路径
        resolved_project_path = self._resolve_project_path(project_path)
        self.project_path = resolved_project_path
        
        # 🔥 确定缓存根目录
        if resolved_project_path:
            # 存储到项目目录下
            # 🔥 使用 StorageConfig 获取路径
            from app.services.summary.storage_config import StorageConfig
            cache_root = StorageConfig.get_cache_dir(Path(resolved_project_path)) / "sessions"
            logger.debug(f"📁 使用项目目录缓存: {cache_root}")
        else:
            # 回退到用户主目录
            cache_root = self.FALLBACK_CACHE_ROOT
            logger.debug(f"📁 使用回退目录缓存: {cache_root}")
        
        # 会话缓存目录
        self.session_dir = cache_root / session_id
        self.manifest_path = self.session_dir / "manifest.json"
        self.lock_path = self.session_dir / ".lock"
        
        # 确保目录存在
        self.session_dir.mkdir(parents=True, exist_ok=True)
        
        # 文件锁（用于并发安全）
        self._lock = FileLock(str(self.lock_path), timeout=10)
        
        # 内存缓存
        self._manifest_cache: Optional[SessionManifest] = None
        
        logger.debug(f"📁 IntermediateStateManager 初始化: session={session_id}, cache_dir={self.session_dir}")
    
    def _resolve_project_path(self, provided_path: str = None) -> Optional[str]:
        """解析项目路径，优先从 project_context 获取"""
        # 1. 优先使用提供的路径
        if provided_path:
            return provided_path
        
        # 2. 尝试从 project_context 获取
        try:
            from app.services.project.project_context import project_context
            project_path = project_context.get_project_path()
            if project_path:
                return str(project_path)
        except Exception as e:
            logger.debug(f"无法从 project_context 获取项目路径: {e}")
        
        return None
    
    # ==================== 核心保存/加载方法 ====================
    
    async def save_node_output(
        self,
        node_name: str,
        data: Dict[str, Any],
        summary: str = "",
        keywords: List[str] = None,
        ttl_seconds: int = TTLPresets.MEDIUM,
        metadata: Dict[str, Any] = None
    ) -> None:
        """
        保存 LangGraph 节点输出
        
        Args:
            node_name: 节点名称（如 'analyze_and_plan'）
            data: 节点输出数据
            summary: 输出摘要（用于索引）
            keywords: 关键词列表（用于语义匹配）
            ttl_seconds: TTL 秒数
            metadata: 额外元数据
        """
        step_id = f"node_{node_name}"
        await self._save_step(
            step_id=step_id,
            name=f"节点: {node_name}",
            data=data,
            summary=summary,
            keywords=keywords or [],
            ttl_seconds=ttl_seconds,
            metadata=metadata or {}
        )
    
    async def save_planner_step(
        self,
        step_number: int,
        step_name: str,
        data: Dict[str, Any],
        summary: str = "",
        keywords: List[str] = None,
        ttl_seconds: int = TTLPresets.MEDIUM,
        metadata: Dict[str, Any] = None
    ) -> None:
        """
        保存 Planner 子 Agent 步骤输出
        
        Args:
            step_number: 步骤编号（1-6）
            step_name: 步骤名称（如 'intent', 'context'）
            data: 步骤输出数据
            summary: 输出摘要
            keywords: 关键词列表
            ttl_seconds: TTL 秒数
            metadata: 额外元数据
        """
        step_id = f"planner_step_{step_number:02d}_{step_name}"
        await self._save_step(
            step_id=step_id,
            name=f"Planner 第{step_number}轮: {step_name}",
            data=data,
            summary=summary,
            keywords=keywords or [],
            ttl_seconds=ttl_seconds,
            metadata=metadata or {}
        )
    
    async def _save_step(
        self,
        step_id: str,
        name: str,
        data: Dict[str, Any],
        summary: str,
        keywords: List[str],
        ttl_seconds: int,
        metadata: Dict[str, Any]
    ) -> None:
        """内部：保存步骤数据"""
        now = datetime.now()
        file_name = f"{step_id}.json"
        file_path = self.session_dir / file_name
        
        # 计算过期时间
        expires_at = now + timedelta(seconds=ttl_seconds) if ttl_seconds > 0 else None
        
        # 创建步骤输出对象
        step_output = StepOutput(
            step_id=step_id,
            name=name,
            data=data,
            metadata=metadata,
            created_at=now
        )
        
        # 估算 token 数
        data_str = json.dumps(data, ensure_ascii=False)
        token_count = len(data_str) // 2  # 粗略估算
        
        # 创建步骤元数据
        step_meta = StepMetadata(
            step_id=step_id,
            name=name,
            file=file_name,
            summary=summary,
            keywords=keywords,
            token_count=token_count,
            created_at=now,
            expires_at=expires_at,
            ttl_seconds=ttl_seconds
        )
        
        # 使用文件锁保证并发安全
        with self._lock:
            # 保存步骤数据
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(step_output.model_dump(mode='json'), f, ensure_ascii=False, indent=2, default=str)
            
            # 更新索引清单
            manifest = self._load_manifest_sync()
            manifest.add_or_update_step(step_meta)
            manifest.current_step = step_id
            self._save_manifest_sync(manifest)
        
        logger.info(f"💾 保存中间状态: {step_id} ({token_count} tokens, TTL={ttl_seconds}s)")
    
    def load_step(self, step_id: str) -> Optional[Dict[str, Any]]:
        """
        加载指定步骤的数据
        
        Args:
            step_id: 步骤 ID
            
        Returns:
            步骤数据，如果不存在或已过期返回 None
        """
        manifest = self._load_manifest_sync()
        step_meta = manifest.get_step(step_id)
        
        if not step_meta:
            logger.debug(f"❌ 步骤不存在: {step_id}")
            return None
        
        # 检查是否过期
        if step_meta.expires_at and datetime.now() > step_meta.expires_at:
            logger.debug(f"⏰ 步骤已过期: {step_id}")
            return None
        
        # 读取步骤数据
        file_path = self.session_dir / step_meta.file
        if not file_path.exists():
            logger.warning(f"⚠️ 步骤文件不存在: {file_path}")
            return None
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                step_output = json.load(f)
            
            logger.debug(f"📖 加载中间状态: {step_id}")
            return step_output.get("data", {})
        except Exception as e:
            logger.error(f"❌ 加载步骤失败: {step_id}, error={e}")
            return None
    
    def load_steps(self, step_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        """
        批量加载多个步骤
        
        Args:
            step_ids: 步骤 ID 列表
            
        Returns:
            {step_id: data} 字典（跳过不存在或已过期的）
        """
        result = {}
        for step_id in step_ids:
            data = self.load_step(step_id)
            if data is not None:
                result[step_id] = data
        return result
    
    def load_by_prefix(self, prefix: str) -> Dict[str, Dict[str, Any]]:
        """
        按前缀加载步骤（如加载所有 planner_step_*）
        
        Args:
            prefix: 步骤 ID 前缀
            
        Returns:
            {step_id: data} 字典
        """
        manifest = self._load_manifest_sync()
        step_ids = [s.step_id for s in manifest.steps if s.step_id.startswith(prefix)]
        return self.load_steps(step_ids)
    
    # ==================== 索引清单操作 ====================
    
    def get_manifest(self) -> SessionManifest:
        """获取索引清单"""
        return self._load_manifest_sync()
    
    def is_step_valid(self, step_id: str) -> bool:
        """
        检查步骤缓存是否有效（存在且未过期）
        
        Args:
            step_id: 步骤 ID
            
        Returns:
            是否有效
        """
        manifest = self._load_manifest_sync()
        step_meta = manifest.get_step(step_id)
        
        if not step_meta:
            return False
        
        if step_meta.expires_at and datetime.now() > step_meta.expires_at:
            return False
        
        file_path = self.session_dir / step_meta.file
        return file_path.exists()
    
    def invalidate_step(self, step_id: str, reason: str = "manual") -> bool:
        """
        手动失效某步骤
        
        Args:
            step_id: 步骤 ID
            reason: 失效原因
            
        Returns:
            是否成功
        """
        with self._lock:
            manifest = self._load_manifest_sync()
            step_meta = manifest.get_step(step_id)
            
            if not step_meta:
                return False
            
            # 设置为已过期
            step_meta.expires_at = datetime.now() - timedelta(seconds=1)
            manifest.add_or_update_step(step_meta)
            self._save_manifest_sync(manifest)
            
            logger.info(f"🚫 手动失效步骤: {step_id}, reason={reason}")
            return True
    
    def update_status(self, status: str, task_type: str = None) -> None:
        """更新会话状态"""
        with self._lock:
            manifest = self._load_manifest_sync()
            manifest.status = status
            if task_type:
                manifest.task_type = task_type
            self._save_manifest_sync(manifest)
    
    # ==================== 清理操作 ====================
    
    def prune_expired(self) -> int:
        """
        清理过期缓存
        
        Returns:
            清理的步骤数量
        """
        now = datetime.now()
        pruned_count = 0
        
        with self._lock:
            manifest = self._load_manifest_sync()
            valid_steps = []
            
            for step in manifest.steps:
                if step.expires_at and now > step.expires_at:
                    # 删除过期文件
                    file_path = self.session_dir / step.file
                    if file_path.exists():
                        file_path.unlink()
                    pruned_count += 1
                    logger.debug(f"🗑️ 清理过期步骤: {step.step_id}")
                else:
                    valid_steps.append(step)
            
            if pruned_count > 0:
                manifest.steps = valid_steps
                self._save_manifest_sync(manifest)
                logger.info(f"🧹 清理完成: 删除 {pruned_count} 个过期步骤")
        
        return pruned_count
    
    def clear_all(self) -> int:
        """
        清空所有缓存
        
        Returns:
            清理的文件数量
        """
        count = 0
        with self._lock:
            for file in self.session_dir.glob("*.json"):
                if file.name != "manifest.json":
                    file.unlink()
                    count += 1
            
            # 重置 manifest
            manifest = SessionManifest(
                session_id=self.session_id,
                project_path=self.project_path,
                work_id=self.work_id
            )
            self._save_manifest_sync(manifest)
        
        logger.info(f"🗑️ 清空会话缓存: {count} 个文件")
        return count
    
    @classmethod
    def prune_all_expired(cls) -> int:
        """
        清理回退目录中所有会话的过期缓存
        
        注意：此方法只清理 ~/.novelai/cache/sessions/ 中的缓存，
        项目目录中的缓存由各项目自行管理。
        
        Returns:
            清理的总步骤数
        """
        total_pruned = 0
        
        if not cls.FALLBACK_CACHE_ROOT.exists():
            return 0
        
        for session_dir in cls.FALLBACK_CACHE_ROOT.iterdir():
            if session_dir.is_dir():
                try:
                    manager = cls(session_dir.name)
                    total_pruned += manager.prune_expired()
                except Exception as e:
                    logger.warning(f"⚠️ 清理会话失败: {session_dir.name}, error={e}")
        
        logger.info(f"🧹 全局清理完成: 共删除 {total_pruned} 个过期步骤")
        return total_pruned
    
    @classmethod
    def cleanup_old_sessions(cls, max_age_days: int = 7) -> int:
        """
        清理回退目录中超过指定天数的旧会话目录
        
        注意：此方法只清理 /.novelai/cache/sessions/ 中的旧会话，
        项目目录中的缓存由各项目自行管理。
        
        Args:
            max_age_days: 最大保留天数
            
        Returns:
            清理的会话数
        """
        import shutil
        
        if not cls.FALLBACK_CACHE_ROOT.exists():
            return 0
        
        cutoff = datetime.now() - timedelta(days=max_age_days)
        cleaned = 0
        
        for session_dir in cls.FALLBACK_CACHE_ROOT.iterdir():
            if not session_dir.is_dir():
                continue
            
            manifest_path = session_dir / "manifest.json"
            should_delete = False
            
            if manifest_path.exists():
                try:
                    with open(manifest_path, 'r', encoding='utf-8') as f:
                        manifest_data = json.load(f)
                    last_updated = datetime.fromisoformat(manifest_data.get("last_updated", "1970-01-01"))
                    if last_updated < cutoff:
                        should_delete = True
                except:
                    should_delete = True
            else:
                # 没有 manifest 文件，按目录修改时间判断
                dir_mtime = datetime.fromtimestamp(session_dir.stat().st_mtime)
                if dir_mtime < cutoff:
                    should_delete = True
            
            if should_delete:
                try:
                    shutil.rmtree(session_dir)
                    cleaned += 1
                    logger.debug(f"🗑️ 清理旧会话: {session_dir.name}")
                except Exception as e:
                    logger.warning(f"⚠️ 清理旧会话失败: {session_dir.name}, error={e}")
        
        if cleaned > 0:
            logger.info(f"🧹 清理旧会话完成: 删除 {cleaned} 个超过 {max_age_days} 天的会话")
        
        return cleaned
    
    # ==================== 内部方法 ====================
    
    def _load_manifest_sync(self) -> SessionManifest:
        """同步加载索引清单"""
        if self._manifest_cache:
            return self._manifest_cache
        
        if self.manifest_path.exists():
            try:
                with open(self.manifest_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self._manifest_cache = SessionManifest.model_validate(data)
            except Exception as e:
                logger.warning(f"⚠️ 加载 manifest 失败，创建新的: {e}")
                self._manifest_cache = self._create_new_manifest()
        else:
            self._manifest_cache = self._create_new_manifest()
        
        return self._manifest_cache
    
    def _save_manifest_sync(self, manifest: SessionManifest) -> None:
        """同步保存索引清单"""
        with open(self.manifest_path, 'w', encoding='utf-8') as f:
            json.dump(manifest.model_dump(mode='json'), f, ensure_ascii=False, indent=2, default=str)
        self._manifest_cache = manifest
    
    def _create_new_manifest(self) -> SessionManifest:
        """创建新的索引清单"""
        return SessionManifest(
            session_id=self.session_id,
            project_path=self.project_path,
            work_id=self.work_id
        )


# 全局管理器缓存
_managers: Dict[str, IntermediateStateManager] = {}


def get_intermediate_state_manager(
    session_id: str,
    project_path: str = None,
    work_id: str = None
) -> IntermediateStateManager:
    """
    获取中间状态管理器（单例模式，按 session_id）
    
    Args:
        session_id: 会话 ID
        project_path: 项目路径
        work_id: 作品 ID
        
    Returns:
        IntermediateStateManager 实例
    """
    global _managers
    
    if session_id not in _managers:
        _managers[session_id] = IntermediateStateManager(
            session_id=session_id,
            project_path=project_path,
            work_id=work_id
        )
    
    return _managers[session_id]


def clear_manager_cache(session_id: str = None) -> None:
    """
    清理管理器缓存
    
    Args:
        session_id: 如果指定，只清理该会话；否则清理全部
    """
    global _managers
    
    if session_id:
        _managers.pop(session_id, None)
    else:
        _managers.clear()
