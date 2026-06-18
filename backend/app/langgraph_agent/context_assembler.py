"""
上下文组装器 — System Prompt 的动态上下文段

将 agent_node 的 _build_system_prompt 中的上下文注入逻辑抽取为独立模块。
每个上下文段是一个可测试的纯函数，assembler 负责聚合。

2026 最佳实践：
- 单一职责：每个函数只取一种上下文
- 惰性加载：每个函数内部 import，不污染模块命名空间
- 降级容错：异常时返回空字符串，不中断 Prompt 构建
- 可组合：新增上下文段只需加一个函数 + 一行注册
"""

from typing import Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _build_chapter_context() -> str:
    """L0 项目上下文：章节总数 + 最新章节标题/字数"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters, get_chapter_metadata_fresh
        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        total = get_total_chapters(project_path)
        if total <= 0:
            return ""
        meta = get_chapter_metadata_fresh(project_path, total)
        title = meta.get("title") or f"第{total}章"
        wc = meta.get("word_count") or 0
        return (
            f"## 📚 当前作品\n"
            f"- 总章节数: {total}\n"
            f"- 最后一章: 第{total}章 「{title}」（{wc}字）\n"
        )
    except Exception as e:
        logger.warning(f"章节上下文获取失败: {e}")
        return ""


def _build_current_context_section(novel_context: dict) -> str:
    """L0 当前上下文：用户正在操作的章节/作品类型"""
    parts = []
    if novel_context.get("current_chapter"):
        parts.append(f"- 用户当前打开的章节: 第{novel_context['current_chapter']}章")
    if novel_context.get("novel_genre"):
        parts.append(f"- 作品类型: {novel_context['novel_genre']}")
    return "\n".join(parts) if parts else ""


def _build_session_context() -> str:
    """L1 会话记忆：最近几次会话的回顾"""
    try:
        from app.services.agent_memory.session_recorder import get_recent_session_context
        ctx = get_recent_session_context(n=3)
        return ctx if ctx else ""
    except Exception:
        return ""


def _build_memory_context(max_chars: int = 600) -> str:
    """L2 长期记忆：结构化 memory.md 摘要（写作偏好/进度/决策）"""
    try:
        from app.services.agent_memory.memory_store import get_memory_summary
        summary = get_memory_summary(max_chars=max_chars)
        if summary:
            return f"## 🧠 创作记忆（跨会话）\n{summary}\n"
    except Exception:
        pass
    return ""


def _build_character_state_context(max_chars: int = 2000) -> str:
    """L2 角色状态：滚动更新的角色档案（来自 .novelai/character_state.md）"""
    try:
        from app.services.project.project_context import project_context
        from app.services.character_state_service import CharacterStateService
        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        service = CharacterStateService(project_path)
        state = service.get_state()
        if state:
            truncated = state[:max_chars]
            return f"## 👤 角色当前状态\n{truncated}\n"
    except Exception:
        pass
    return ""


def assemble_context_sections(novel_context: Optional[dict] = None) -> str:
    """聚合所有上下文段，返回注入 System Prompt 的文本块

    分层：
    - L0 项目上下文: 章节总数 + 最新章节
    - L0 当前操作: 用户打开的章节 + 作品类型
    - L1 会话记忆: 最近 3 次会话回顾
    - L2 长期记忆: memory.md 结构化条目

    Args:
        novel_context: state["core"]["novel_context"] 或 {}

    Returns:
        由空行分隔的上下文段字符串
    """
    if novel_context is None:
        novel_context = {}

    sections = [
        _build_chapter_context(),
        _build_character_state_context(),
        _build_current_context_section(novel_context),
        _build_session_context(),
        _build_memory_context(),
    ]
    return "\n".join(s for s in sections if s)
