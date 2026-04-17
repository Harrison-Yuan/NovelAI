"""
PreFlight — Ghostwriter 动笔前强制预检

执行三级检查（BLOCK / WARN / AUTO），确保关键上下文齐备后再放行写作。
对标 Claude Code 的"先读文件再写代码"。
"""

from __future__ import annotations

import re
from typing import List, Dict, Any, Optional, TYPE_CHECKING

from app.langgraph_agent.subagents.writing_spec import (
    WritingSpec, PreflightResult, PREFLIGHT_RULES,
)
from app.core.logging_config import get_logger

if TYPE_CHECKING:
    from app.langgraph_agent.state import AgentState

logger = get_logger(__name__)


# ==================== 满足度检查 ====================

def _is_satisfied(need: str, state: "AgentState") -> bool:
    """判断某项上下文是否已满足"""
    core = state.get("core", {})

    if need == "chapter_outline_approved":
        return bool(core.get("outline_approved", False))

    if need == "latest_chapter_tail":
        # 检查 lore_scratchpad 中是否已含有尾部内容（context_prefiller 注入后在此）
        lore = core.get("lore_scratchpad", "") or ""
        if "前文衔接" in lore or "章节尾部" in lore or "tail" in lore.lower():
            return True
        # 也接受已存在较长 lore（说明预填充已完成）
        return len(lore.strip()) > 200

    if need == "world_bible_characters":
        lore = core.get("lore_scratchpad", "") or ""
        return "角色档案" in lore or "World Bible" in lore or len(lore.strip()) > 100

    if need == "novel_outline":
        architect = core.get("architect_scratchpad", "") or ""
        return bool(architect.strip())

    if need == "draft_scratchpad":
        return bool((core.get("draft_scratchpad", "") or "").strip())

    if need == "world_settings":
        lore = core.get("lore_scratchpad", "") or ""
        return "文风" in lore or "伏笔" in lore or len(lore.strip()) > 100

    if need == "prev_chapters_l1":
        lore = core.get("lore_scratchpad", "") or ""
        return "前文摘要" in lore or "章节摘要" in lore or len(lore.strip()) > 100

    return True  # 默认满足（宽松处理）


# ==================== 角色精确过滤 ====================

def filter_lore_for_spec(lore_text: str, locked_chars: List[str]) -> str:
    """
    精确提取指定角色的档案段落，避免全量注入稀释上下文。
    未锁定角色则返回全量（不截断）。
    对标 Claude Code 的"读指定文件而非全目录"。
    """
    if not locked_chars or not lore_text:
        return lore_text

    filtered = []
    # 先保留全局设定部分（### 角色档案之前的内容）
    global_section = ""
    header_match = re.search(r'^(.*?)(?=\n### )', lore_text, re.DOTALL)
    if header_match:
        global_section = header_match.group(1)

    for char in locked_chars:
        pattern = rf'(### {re.escape(char)}.*?)(?=\n### |\Z)'
        match = re.search(pattern, lore_text, re.DOTALL)
        if match:
            filtered.append(match.group(1).strip())
        else:
            logger.debug(f"  角色「{char}」在 lore 中未找到档案，将使用全量")
            return lore_text  # 找不到则回退全量

    if filtered:
        result = global_section.strip() + "\n\n" + "\n\n".join(filtered) if global_section else "\n\n".join(filtered)
        logger.info(
            f"🎯 精确角色注入：{len(locked_chars)} 个角色，"
            f"{len(result)} / {len(lore_text)} 字符（节省 {100 - int(len(result) / max(len(lore_text), 1) * 100)}%）"
        )
        return result

    return lore_text  # 回退全量


# ==================== 主函数 ====================

async def preflight_check(
    spec: WritingSpec,
    state: "AgentState",
    chapter_meta: Optional[Dict[str, Any]] = None,
    core: Optional[Dict[str, Any]] = None,
) -> PreflightResult:
    """
    Ghostwriter 动笔前的强制预检。

    三级策略：
    - AUTO: 静默预取，失败忽略
    - WARN: 尝试补充，失败记警告（继续）
    - BLOCK: 尝试补充，失败则阻断（报错给 Supervisor）
    """
    from app.langgraph_agent.subagents.context_prefiller import prefill_context
    from app.langgraph_agent.state import update_core

    content_type = spec.content_type
    rules = PREFLIGHT_RULES.get(content_type, {})
    warnings: List[str] = []
    auto_fetched: List[str] = []

    _chapter_meta = chapter_meta or (
        {"chapter_id": spec.chapter_id, "chapter_order": spec.chapter_order}
    )
    _core = core or state.get("core", {})

    logger.info(f"🛫 PreFlight 开始（{content_type}）: {spec.chapter_id}")

    # --- AUTO 项：静默预取 ---
    auto_needs = [n for n in rules.get("AUTO", []) if not _is_satisfied(n, state)]
    if auto_needs:
        try:
            await prefill_context(
                context_needs=auto_needs,
                chapter_meta=_chapter_meta,
                core=_core,
            )
            auto_fetched = auto_needs
            logger.info(f"  🟢 AUTO 预取完成: {auto_needs}")
        except Exception as e:
            logger.debug(f"  AUTO 预取失败（忽略）: {e}")

    # --- WARN 项：尝试补充，失败继续 ---
    for need in rules.get("WARN", []):
        if not _is_satisfied(need, state):
            try:
                result = await prefill_context(
                    context_needs=[need],
                    chapter_meta=_chapter_meta,
                    core=_core,
                )
                if result.get("success_count", 0) > 0:
                    logger.info(f"  🟡 WARN 补充成功: {need}")
                else:
                    warnings.append(f"{need}（补充失败）")
                    logger.warning(f"  🟡 WARN 补充失败，继续: {need}")
            except Exception as e:
                warnings.append(f"{need}（异常: {str(e)[:50]}）")
                logger.warning(f"  WARN 异常（继续）: {need}: {e}")

    # --- BLOCK 项：必须满足，否则阻断 ---
    for need in rules.get("BLOCK", []):
        if _is_satisfied(need, state):
            logger.info(f"  ✅ BLOCK 已满足: {need}")
            continue

        logger.info(f"  🔴 BLOCK 缺失，尝试自动补充: {need}")
        try:
            result = await prefill_context(
                context_needs=[need],
                chapter_meta=_chapter_meta,
                core=_core,
            )
            # 重新检查
            if not _is_satisfied(need, state) and result.get("success_count", 0) == 0:
                raise RuntimeError(f"补充后仍不满足: {need}")
            logger.info(f"  ✅ BLOCK 补充成功: {need}")
        except Exception as e:
            logger.error(f"  ❌ BLOCK 阻断: {need} — {e}")
            return PreflightResult(
                passed=False,
                block_reason=f"缺少必要上下文「{need}」：{str(e)[:100]}",
                recoverable=True,   # Supervisor 可以选择跳过（降级处理）
                warnings=warnings,
                auto_fetched=auto_fetched,
            )

    logger.info(
        f"✅ PreFlight 通过（{content_type}）"
        + (f"，{len(warnings)} 个警告" if warnings else "")
    )
    return PreflightResult(
        passed=True,
        warnings=warnings,
        auto_fetched=auto_fetched,
    )
