"""动态上下文生成器（重构版）

数据来源：
- 文风   → WB style.json（唯一保留的 WB 读取）
- 伏笔/冲突/世界观/弧摘要 → NovelContextService（直读 L1/Ln）
"""

import asyncio
from typing import Optional
from pathlib import Path
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class DynamicContextGenerator:
    """动态上下文生成器（改用 NovelContextService，style 仍读 WB）"""

    def __init__(self, project_path: Optional[str] = None, work_id: Optional[str] = None):
        self.project_path = project_path
        self.work_id = work_id
        logger.debug(f"初始化 DynamicContextGenerator: project_path={project_path}")

    def _resolve_path(self) -> Optional[Path]:
        path = self.project_path
        if not path:
            try:
                from app.services.project.project_context import project_context
                path = project_context.get_project_path()
            except Exception:
                pass
        return Path(path) if path else None

    def _get_ctx_service(self):
        p = self._resolve_path()
        if not p:
            return None
        from app.services.summary.novel_context_service import NovelContextService
        return NovelContextService(p)

    # ==================== 各模块生成 ====================

    async def generate_style_context(self) -> str:
        """文风上下文（仍读 WB style.json）"""
        ctx = self._get_ctx_service()
        if not ctx:
            return ""
        style = ctx.get_style()
        if not style:
            return ""
        parts = ["## 文风要求"]
        if style.get("pov"):
            parts.append(f"- 人称：{style['pov']}")
        if style.get("perspective"):
            parts.append(f"- 视角：{style['perspective']}")
        if style.get("tone"):
            parts.append(f"- 基调：{style['tone']}")
        if style.get("pace"):
            parts.append(f"- 节奏：{style['pace']}")
        if style.get("focus"):
            parts.append(f"- 侧重：{', '.join(style['focus'])}")
        return "\n".join(parts)

    async def generate_work_summary(self) -> str:
        """作品摘要（从 Ln 弧摘要聚合）"""
        ctx = self._get_ctx_service()
        if not ctx:
            return ""
        parts = ["## 作品信息"]
        arcs = await ctx.get_arc_summaries(limit=3)
        if arcs:
            parts.append("\n## 最近剧情弧")
            for arc in arcs:
                parts.append(f"- 第{arc.chapter_start}-{arc.chapter_end}章：{arc.summary[:80]}")
        return "\n".join(parts)

    async def generate_recent_chapters_context(self, n: int = 3) -> str:
        """最近章节摘要（直读 L1）"""
        ctx = self._get_ctx_service()
        if not ctx:
            return ""
        chapters = await ctx.get_recent_chapters(n=n)
        if not chapters:
            return ""
        parts = ["## 最近剧情"]
        for ch in chapters:
            parts.append(f"**第{ch.order}章《{ch.title}》**：{ch.summary[:100]}")
        return "\n".join(parts)

    async def generate_active_characters_context(self) -> str:
        """世界观概念（从 L1 直读，替代旧 WB entities）"""
        ctx = self._get_ctx_service()
        if not ctx:
            return ""
        concepts = await ctx.get_world_concepts(limit=10)
        if not concepts:
            return ""
        parts = ["## 世界观设定"]
        for c in concepts[:5]:
            parts.append(f"- **{c.get('name','')}**：{str(c.get('description',''))[:40]}")
        return "\n".join(parts)

    async def generate_hooks_context(self) -> str:
        """活跃伏笔（L1 直读，替代旧 WB foreshadowing）"""
        ctx = self._get_ctx_service()
        if not ctx:
            return ""
        hooks = await ctx.get_active_hooks()
        if not hooks:
            return ""
        parts = ["## 活跃伏笔"]
        for h in hooks[:5]:
            parts.append(f"- {h.desc}（第{h.planted_at_chapter}章埋）")
        return "\n".join(parts)

    async def generate_conflicts_context(self) -> str:
        """活跃冲突（L1 直读，替代旧 WB conflicts）"""
        ctx = self._get_ctx_service()
        if not ctx:
            return ""
        conflicts = await ctx.get_active_conflicts()
        if not conflicts:
            return ""
        parts = ["## 活跃冲突"]
        for c in conflicts[:3]:
            parties = " vs ".join(c.participants[:2]) if c.participants else "未知"
            parts.append(f"- **{parties}**：{c.desc}（{c.type}）")
        return "\n".join(parts)

    async def generate_full_context(self) -> str:
        """生成完整的项目上下文（~800 tokens）

        🔥 升级：使用 asyncio.gather 并发执行 4 个独立子生成器，
        耗时 = max(T1, T2, T3, T4) 而非顺序 T1+T2+T3+T4。
        """
        results = await asyncio.gather(
            self.generate_style_context(),
            self.generate_work_summary(),
            self.generate_hooks_context(),
            self.generate_conflicts_context(),
            return_exceptions=True,
        )

        parts = []
        for i, r in enumerate(results):
            if isinstance(r, Exception):
                logger.warning(f"⚠️ generate_full_context 子生成器[{i}] 失败: {r}")
            elif isinstance(r, str) and r.strip():
                parts.append(r)

        full_context = "\n\n".join(parts)
        # 精确 token 估算（中文友好）
        try:
            from app.langgraph_agent.smart_context_loader import estimate_tokens
            token_count = estimate_tokens(full_context)
        except Exception:
            token_count = len(full_context) // 2  # 降级
        logger.info(f"📊 生成上下文: {len(full_context)} 字符, ~{token_count} tokens")
        return full_context
