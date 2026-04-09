"""
记忆存储层 - 读写 {project_path}/.novelai/agent/memory.md

参考 ClaudeCode agentSummary.ts：
- 内存缓存 5 分钟（避免频繁读盘）
- 原子写入（先写 .tmp 再 rename）
- memory.md 采用三区块 Markdown 格式
"""

import asyncio
import time
from pathlib import Path
from typing import Optional

from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 内存缓存
_cache: dict[str, tuple[str, float]] = {}   # {project_path: (content, timestamp)}
CACHE_TTL_SECONDS = 300   # 5 分钟

# memory.md 模板
MEMORY_TEMPLATE = """\
# 创作记忆

> 本文件由 Agent 自动维护，记录跨会话的创作偏好和里程碑。请勿手动编辑。

## 写作偏好

（暂无记录）

## 进度里程碑

（暂无记录）

## 重要决策记录

（暂无记录）
"""


def _get_memory_path(project_path: Optional[Path] = None) -> Optional[Path]:
    """获取 memory.md 的绝对路径"""
    if project_path is None:
        p = project_context.get_project_path()
        if not p:
            return None
        project_path = Path(p)

    agent_dir = project_path / ".novelai" / "agent"
    agent_dir.mkdir(parents=True, exist_ok=True)
    return agent_dir / "memory.md"


def read_memory(project_path: Optional[Path] = None) -> str:
    """同步读取 memory.md（带内存缓存）

    Returns:
        memory.md 全文，文件不存在时返回模板空白内容
    """
    path = _get_memory_path(project_path)
    if path is None:
        return ""

    cache_key = str(path)
    now = time.monotonic()

    # 命中缓存
    if cache_key in _cache:
        content, ts = _cache[cache_key]
        if now - ts < CACHE_TTL_SECONDS:
            return content

    # 读磁盘
    try:
        if path.exists():
            content = path.read_text(encoding="utf-8")
        else:
            # 首次使用：写入模板
            path.write_text(MEMORY_TEMPLATE, encoding="utf-8")
            content = MEMORY_TEMPLATE
        _cache[cache_key] = (content, now)
        return content
    except Exception as e:
        logger.warning(f"⚠️ 读取 memory.md 失败: {e}")
        return ""


def write_memory(content: str, project_path: Optional[Path] = None) -> bool:
    """原子写入 memory.md，同时更新内存缓存

    Returns:
        True = 成功，False = 失败
    """
    path = _get_memory_path(project_path)
    if path is None:
        return False

    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.rename(path)

        # 更新缓存
        _cache[str(path)] = (content, time.monotonic())
        logger.debug(f"✅ memory.md 已更新 ({len(content)} 字符)")
        return True
    except Exception as e:
        logger.error(f"❌ 写入 memory.md 失败: {e}")
        return False


def invalidate_cache(project_path: Optional[Path] = None) -> None:
    """主动失效内存缓存（整合完成后调用）"""
    path = _get_memory_path(project_path)
    if path:
        _cache.pop(str(path), None)


def get_memory_summary(project_path: Optional[Path] = None, max_chars: int = 500) -> str:
    """获取 memory.md 摘要（Supervisor 注入用）

    只取「写作偏好」和「进度里程碑」两个区块的内容（不包含「重要决策」），
    并截断到 max_chars 字符。

    Returns:
        摘要文本，为空时返回 ""
    """
    content = read_memory(project_path)
    if not content or "（暂无记录）" in content:
        # 全部都是占位符，不注入
        sections = [s.strip() for s in content.split("（暂无记录）")]
        if all(not s.strip().replace("#", "").replace("\n", "").replace(">", "").replace(" ", "") for s in sections):
            return ""

    # 提取两个关键区块
    lines = content.split("\n")
    result_lines: list[str] = []
    in_section = False
    section_count = 0

    for line in lines:
        if line.startswith("## 写作偏好") or line.startswith("## 进度里程碑"):
            in_section = True
            section_count += 1
            result_lines.append(line)
        elif line.startswith("## ") and in_section:
            in_section = False
            if section_count >= 2:
                break
        elif in_section:
            if line.strip() and line.strip() != "（暂无记录）":
                result_lines.append(line)

    summary = "\n".join(result_lines).strip()
    if not summary or summary == "## 写作偏好\n## 进度里程碑":
        return ""

    # 截断
    if len(summary) > max_chars:
        summary = summary[:max_chars] + "\n...[记忆已截断]"

    return summary
