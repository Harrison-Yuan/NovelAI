"""动态上下文生成器

从 World Bible 读取数据，生成精简上下文供 Agent 使用。
"""

from typing import Optional, Dict, Any
from pathlib import Path
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class DynamicContextGenerator:
    """动态上下文生成器（基于 World Bible）
    
    职责：
    - 从 World Bible 读取精简上下文
    - 生成文风、状态、伏笔、人物等信息
    - 控制 token 消耗（目标 ~800 tokens）
    """
    
    def __init__(self, project_path: Optional[str] = None, work_id: Optional[str] = None):
        """初始化
        
        Args:
            project_path: 项目路径（优先使用）
            work_id: 作品ID（向后兼容）
        """
        self.project_path = project_path
        self.work_id = work_id
        self._world_bible = None
        
        logger.debug(f"初始化 DynamicContextGenerator: project_path={project_path}, work_id={work_id}")
    
    def _load_world_bible(self):
        """懒加载 World Bible"""
        if self._world_bible is not None:
            return self._world_bible
        
        try:
            from app.services.world_bible import WorldBibleStore
            from app.services.project.project_context import project_context
            
            # 确定项目路径
            path = self.project_path
            if not path:
                path = project_context.get_project_path()
            
            if not path:
                logger.warning("无法确定项目路径，无法加载 World Bible")
                return None
            
            store = WorldBibleStore(str(path))
            self._world_bible = store.load()
            
            if self._world_bible:
                logger.info(f"✅ World Bible 加载成功: {path}")
            else:
                logger.warning(f"⚠️ World Bible 不存在: {path}")
            
            return self._world_bible
        
        except Exception as e:
            logger.error(f"❌ 加载 World Bible 失败: {e}")
            return None
    
    async def generate_work_summary(self) -> str:
        """生成作品摘要上下文
        
        Returns:
            作品摘要文本
        """
        wb = self._load_world_bible()
        if not wb:
            return ""
        
        parts = []
        
        # 作品信息
        parts.append(f"## 作品信息")
        parts.append(f"- 作品：{wb.meta.project_id}")
        parts.append(f"- 进度：第 {wb.meta.latest_chapter} 章")
        
        # 世界观概述
        if wb.world.concepts:
            parts.append(f"\n## 世界观")
            for concept in wb.world.concepts[:5]:
                desc = concept.description[:50] if concept.description else ""
                parts.append(f"- **{concept.name}**：{desc}...")
        
        return "\n".join(parts)
    
    async def generate_recent_chapters_context(self, n: int = 3) -> str:
        """生成最近剧情上下文
        
        Args:
            n: 最近剧情弧数量
            
        Returns:
            最近剧情摘要
        """
        wb = self._load_world_bible()
        if not wb:
            return ""
        
        parts = [f"## 最近剧情"]
        
        # 从 timeline.arcs 获取最近剧情弧
        recent_arcs = wb.timeline.arcs[-n:] if wb.timeline.arcs else []
        
        for arc in recent_arcs:
            parts.append(f"### {arc.name}")
            if arc.summary:
                parts.append(f"{arc.summary[:100]}...")
            if arc.key_events:
                parts.append(f"关键事件：{', '.join(arc.key_events[:3])}")
        
        # 全书概要
        if wb.timeline.book_summary:
            parts.append(f"\n## 全书概要")
            parts.append(wb.timeline.book_summary[:200] + "...")
        
        return "\n".join(parts)
    
    async def generate_active_characters_context(self) -> str:
        """生成活跃角色上下文
        
        Returns:
            活跃角色列表
        """
        wb = self._load_world_bible()
        if not wb:
            return ""
        
        parts = [f"## 主要人物"]
        
        # 按出现次数排序
        sorted_entities = sorted(
            wb.entities.items, 
            key=lambda e: e.appearances, 
            reverse=True
        )[:10]
        
        for entity in sorted_entities:
            desc = f"- **{entity.name}**"
            if entity.type != "Person":
                desc += f"（{entity.type}）"
            if entity.description:
                desc += f"：{entity.description[:40]}..."
            parts.append(desc)
        
        return "\n".join(parts)
    
    async def generate_style_context(self) -> str:
        """生成文风上下文
        
        Returns:
            文风描述
        """
        wb = self._load_world_bible()
        if not wb:
            return ""
        
        parts = [f"## 文风要求"]
        
        style = wb.style.features
        parts.append(f"- 人称：{style.pov}")
        parts.append(f"- 视角：{style.perspective}")
        parts.append(f"- 基调：{style.tone}")
        parts.append(f"- 节奏：{style.pace}")
        
        if style.focus:
            parts.append(f"- 侧重：{', '.join(style.focus)}")
        
        return "\n".join(parts)
    
    async def generate_hooks_context(self) -> str:
        """生成伏笔上下文
        
        Returns:
            活跃伏笔列表
        """
        wb = self._load_world_bible()
        if not wb:
            return ""
        
        # 筛选活跃伏笔
        active_hooks = [h for h in wb.hooks.hooks if h.status == "Active"][:5]
        
        if not active_hooks:
            return ""
        
        parts = [f"## 活跃伏笔"]
        
        for hook in active_hooks:
            parts.append(f"- {hook.desc}（第{hook.planted_at_chapter}章埋下）")
        
        return "\n".join(parts)
    
    async def generate_conflicts_context(self) -> str:
        """生成冲突上下文
        
        Returns:
            活跃冲突列表
        """
        wb = self._load_world_bible()
        if not wb:
            return ""
        
        # 筛选进行中的冲突
        active_conflicts = [c for c in wb.hooks.conflicts if c.status == "Active"][:3]
        
        if not active_conflicts:
            return ""
        
        parts = [f"## 活跃冲突"]
        
        for conflict in active_conflicts:
            parties = " vs ".join(conflict.participants)
            parts.append(f"- **{parties}**：{conflict.desc}（{conflict.type}）")
        
        return "\n".join(parts)
    
    async def generate_full_context(self) -> str:
        """生成完整的项目上下文（精简版 ~800 tokens）
        
        Returns:
            完整上下文文本
        """
        parts = []
        
        # 1. 文风（必须）
        style = await self.generate_style_context()
        if style:
            parts.append(style)
        
        # 2. 作品摘要
        summary = await self.generate_work_summary()
        if summary:
            parts.append(summary)
        
        # 3. 主要人物
        characters = await self.generate_active_characters_context()
        if characters:
            parts.append(characters)
        
        # 4. 活跃伏笔
        hooks = await self.generate_hooks_context()
        if hooks:
            parts.append(hooks)
        
        # 5. 活跃冲突
        conflicts = await self.generate_conflicts_context()
        if conflicts:
            parts.append(conflicts)
        
        # 6. 最近剧情（如果还有空间）
        # recent = await self.generate_recent_chapters_context()
        # if recent:
        #     parts.append(recent)
        
        full_context = "\n\n".join(parts)
        
        logger.info(f"📊 生成上下文: {len(full_context)} 字符, ~{len(full_context) // 4} tokens")
        
        return full_context
