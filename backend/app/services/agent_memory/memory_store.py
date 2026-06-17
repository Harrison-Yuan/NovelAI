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


def get_memory_summary(
    max_chars: int = 600,
    project_path: Optional[Path] = None,
) -> str:
    """获取结构化记忆摘要（System Prompt 注入用）

    从三个结构化 section 读取最近条目，保证时间排序和去重。
    """
    categories = ["writing_style", "milestone", "decision"]
    category_labels = {"writing_style": "写作偏好", "milestone": "进度", "decision": "决策"}

    lines = []
    total = 0

    for cat in categories:
        entries = list_memory_entries(cat, project_path)
        if not entries:
            continue
        entries.sort(key=lambda e: e["timestamp"], reverse=True)
        recent = entries[:3]  # 每类最多 3 条
        lines.append(f"## {category_labels[cat]}:")
        for e in recent:
            entry_line = f"- {e['content']}"
            if total + len(entry_line) > max_chars:
                return "\n".join(lines)
            lines.append(entry_line)
            total += len(entry_line)

    return "\n".join(lines) if len(lines) > 1 else ""


# ==================== 结构化条目操作 ====================

import uuid
from datetime import datetime as _dt

_MEMORY_CATEGORIES = {
    "writing_style": "## 写作偏好",
    "milestone": "## 进度里程碑",
    "decision": "## 重要决策记录",
}


def append_memory_entry(
    category: str,
    content: str,
    project_path: Optional[Path] = None,
) -> bool:
    """向 memory.md 追加一条结构化条目

    条目格式（Markdown 列表项）：
    - [2026-06-17 14:30] (abc123) 写作偏好: 用户喜欢第一人称视角

    Args:
        category: 类别（writing_style / milestone / decision）
        content: 条目内容（一句话摘要）
        project_path: 项目路径

    Returns:
        True = 写入成功
    """
    if category not in _MEMORY_CATEGORIES:
        logger.warning(f"未知记忆类别: {category}")
        return False

    entry_id = uuid.uuid4().hex[:8]
    timestamp = _dt.now().strftime("%Y-%m-%d %H:%M")
    section_header = _MEMORY_CATEGORIES[category]
    entry_line = f"- [{timestamp}] ({entry_id}) {content}"

    current = read_memory(project_path)
    lines = current.split("\n")
    new_lines = []
    inserted = False
    in_target_section = False

    for line in lines:
        if line.strip() == section_header:
            in_target_section = True
            new_lines.append(line)
            # 检查下一行是否是占位符
            continue
        elif line.startswith("## ") and in_target_section:
            # 到达下一个 section，在此插入
            if not inserted:
                new_lines.append(entry_line)
                new_lines.append("")
                inserted = True
            in_target_section = False
            new_lines.append(line)
        elif in_target_section and line.strip() == "（暂无记录）":
            # 替换占位符
            new_lines.append(entry_line)
            inserted = True
        else:
            new_lines.append(line)

    # 如果目标 section 是文件末尾
    if not inserted and in_target_section:
        new_lines.append(entry_line)
        inserted = True

    if not inserted:
        logger.warning(f"未找到 section {section_header}，添加在文件末尾")
        new_lines.append(f"\n{section_header}")
        new_lines.append(entry_line)

    result = "\n".join(new_lines)
    success = write_memory(result, project_path)
    if success:
        logger.info(f"🧠 记忆条目已追加: [{category}] {content[:50]}")
    return success


def list_memory_entries(
    category: Optional[str] = None,
    project_path: Optional[Path] = None,
) -> list[dict]:
    """读取结构化记忆条目

    Args:
        category: 过滤类别，None 返回全部
        project_path: 项目路径

    Returns:
        条目列表，每条包含 {id, timestamp, category, content}
    """
    content = read_memory(project_path)
    entries = []
    current_category = None

    for line in content.split("\n"):
        line = line.strip()
        if line.startswith("## "):
            for cat, header in _MEMORY_CATEGORIES.items():
                if line == header:
                    current_category = cat
                    break
            else:
                current_category = None
            continue

        # 解析条目: - [2026-06-17 14:30] (abc123) content
        if line.startswith("- [") and "] (" in line and current_category:
            try:
                ts_end = line.index("] ")
                ts = line[3:ts_end]
                id_start = line.index("(", ts_end) + 1
                id_end = line.index(")", id_start)
                entry_id = line[id_start:id_end]
                content_text = line[id_end + 2:].strip()
                if category is None or category == current_category:
                    entries.append({
                        "id": entry_id,
                        "timestamp": ts,
                        "category": current_category,
                        "content": content_text,
                    })
            except (ValueError, IndexError):
                pass

    return entries


def compact_memory_entries(
    category: str,
    max_entries: int = 10,
    project_path: Optional[Path] = None,
) -> int:
    """裁剪类别条目，只保留最近 max_entries 条

    Returns:
        裁剪的条目数
    """
    entries = list_memory_entries(category, project_path)
    entries.sort(key=lambda e: e["timestamp"], reverse=True)

    if len(entries) <= max_entries:
        return 0

    # 保留最近的，重建 section
    keep_ids = {e["id"] for e in entries[:max_entries]}
    content = read_memory(project_path)
    section_header = _MEMORY_CATEGORIES[category]

    lines = content.split("\n")
    new_lines = []
    in_target = False
    removed = 0

    for line in lines:
        if line.strip() == section_header:
            in_target = True
            new_lines.append(line)
            continue
        elif line.startswith("## ") and in_target:
            in_target = False
            new_lines.append(line)
            continue

        if in_target and line.startswith("- [") and "] (" in line:
            # 检查条目 ID
            try:
                id_start = line.index("(", line.index("] ")) + 1
                id_end = line.index(")", id_start)
                eid = line[id_start:id_end]
                if eid not in keep_ids:
                    removed += 1
                    continue
            except (ValueError, IndexError):
                pass

        new_lines.append(line)

    if removed > 0:
        write_memory("\n".join(new_lines), project_path)
        logger.info(f"🧹 记忆裁剪: [{category}] 移除 {removed} 条，保留 {max_entries} 条")

    return removed
