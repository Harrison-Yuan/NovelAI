"""文件系统原子工具 - 单核Agent的"手"和"眼"

对标 Cursor 的 read_file / glob_file_search / grep_search / edit_file。
每个工具只做一件事，参数精确，不包含自然语言解析。
"""

import re
import json
import os
import tempfile
from pathlib import Path
from typing import Optional, List

from app.tools.base import Tool, ToolParameter, ToolResult, ParameterType, ToolCategory, RiskLevel, ok, fail, not_found
from app.tools.registry import get_tool_registry
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _get_project_path() -> Optional[Path]:
    """获取当前打开的项目路径"""
    try:
        from app.services.project.project_context import project_context
        if project_context.is_project_open():
            return project_context.get_project_path()
    except Exception as e:
        logger.error(f"获取项目路径失败: {e}")
    return None


# ═══════════════════════════════════════════════════════════
# refs/ 白名单映射 — Agent 只读访问后端知识库
# ═══════════════════════════════════════════════════════════
# 设计（对齐 Claude Code skills 机制）：
#   refs/<file>  → backend/app/langgraph_agent/data/writing_references/  (MD 写作参考)
#   rules/<file> → backend/app/data/writing_rules/                     (JSON 写作规则)
# 两个目录为后端内置知识库（只读），不进入作品目录，单一事实源、更新即生效。
# LLM 通过 read_file("refs/xxx.md") / read_file("rules/xxx.json") 按需拉取。

# 后端代码根目录（app/tools/atomic/ → backend/app/）
_BACKEND_APP_DIR = Path(__file__).resolve().parent.parent.parent

REFS_DIRS = {
    "refs": _BACKEND_APP_DIR / "langgraph_agent" / "data" / "writing_references",
    "rules": _BACKEND_APP_DIR / "data" / "writing_rules",
}


def _resolve_refs_path(file_path: str) -> Optional[Path]:
    """解析 refs/ 或 rules/ 前缀路径为后端知识库文件路径

    Args:
        file_path: 如 "refs/hooks-chapter.md" 或 "rules/show_dont_tell.json"

    Returns:
        解析后的绝对路径；前缀不匹配或越界返回 None
    """
    for prefix, base_dir in REFS_DIRS.items():
        if file_path.startswith(prefix + "/"):
            rel = file_path[len(prefix) + 1:]
            resolved = (base_dir / rel).resolve()
            try:
                resolved.relative_to(base_dir.resolve())
            except ValueError:
                logger.warning(f"refs 路径越界: {file_path}")
                return None
            return resolved
    return None


def _resolve_safe_path(project_path: Path, file_path: str) -> Path:
    """解析文件路径并验证在可访问范围内

    优先匹配 refs/rules 白名单（后端知识库，只读）；
    否则解析到作品目录内。
    """
    refs_path = _resolve_refs_path(file_path)
    if refs_path is not None:
        return refs_path

    resolved = (project_path / file_path).resolve()
    try:
        resolved.relative_to(project_path.resolve())
    except ValueError:
        raise ValueError(f"路径越界: {file_path} → {resolved} 超出项目目录 {project_path.resolve()}")
    return resolved


def _display_rel_path(project_path: Path, resolved: Path) -> str:
    """显示用相对路径：项目内相对项目根，refs/rules 后端文件相对自身"""
    try:
        return str(resolved.relative_to(project_path))
    except ValueError:
        return str(resolved)


# ==================== glob ====================

async def _glob_fn(
    pattern: str = "",
    path: str = ".",
) -> ToolResult:
    """按 glob 模式查找文件

    Args:
        pattern: glob 模式（如 "**/*.md", "chapters/chapter_*.md"）
        path: 搜索起始目录（相对于项目根目录）
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    try:
        search_dir = _resolve_safe_path(project_path, path)
        matches = sorted(search_dir.glob(pattern))

        # 排除隐藏文件和目录
        files = [
            m for m in matches
            if m.is_file() and not any(part.startswith('.') for part in m.parts)
        ]

        # 返回相对于项目根目录的路径
        rel_paths = [str(f.relative_to(project_path)) for f in files]

        return ToolResult(
            success=True,
            data={"matches": rel_paths, "count": len(rel_paths)},
            message=f"找到 {len(rel_paths)} 个匹配文件: {', '.join(rel_paths[:20])}"
            + ("..." if len(rel_paths) > 20 else ""),
        )
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        logger.error(f"glob 执行失败: {e}")
        return ToolResult(success=False, error=f"glob 失败: {e}")


# ==================== grep ====================

async def _grep_fn(
    pattern: str = "",
    path: str = ".",
    glob_pattern: str = "*.md",
    max_matches: int = 50,
    case_sensitive: bool = False,
) -> ToolResult:
    """在文件中搜索文本模式

    Args:
        pattern: 搜索模式（支持正则表达式）
        path: 搜索起始目录
        glob_pattern: 文件名过滤
        max_matches: 最大返回结果数
        case_sensitive: 是否区分大小写
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not pattern:
        return ToolResult(success=False, error="pattern 参数为必需")

    try:
        import re as _re
        search_dir = _resolve_safe_path(project_path, path)

        flags = 0 if case_sensitive else _re.IGNORECASE
        try:
            regex = _re.compile(pattern, flags)
        except _re.error as e:
            return ToolResult(success=False, error=f"正则表达式无效: {e}")

        results = []
        for file_path in sorted(search_dir.glob(glob_pattern)):
            if file_path.is_file() and not any(p.startswith('.') for p in file_path.parts):
                try:
                    content = file_path.read_text(encoding="utf-8")
                except Exception:
                    continue

                for line_no, line in enumerate(content.splitlines(), 1):
                    if regex.search(line):
                        rel_path = str(file_path.relative_to(project_path))
                        results.append({
                            "file": rel_path,
                            "line": line_no,
                            "content": line.strip()[:200],
                        })
                        if len(results) >= max_matches:
                            break
                if len(results) >= max_matches:
                    break

        return ToolResult(
            success=True,
            data={"matches": results, "count": len(results)},
            message=f"在 {len(results)} 处找到 '{pattern}' 的匹配",
        )
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        logger.error(f"grep 执行失败: {e}")
        return ToolResult(success=False, error=f"grep 失败: {e}")


# ==================== read_file ====================

async def _read_file_fn(
    file_path: str = "",
    offset: int = 1,
    limit: int = 500,
) -> ToolResult:
    """读取文件内容

    对章节文件（chapters/chapter_*.md）自动提取标题和字数。
    对 L1 索引文件（.novelai/indexes/l1_index/*.json）直接返回解析后的内容。

    Args:
        file_path: 相对于项目根目录的文件路径
        offset: 起始行号（1-based）
        limit: 最大读取行数
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not file_path:
        return ToolResult(success=False, error="file_path 参数为必需")

    try:
        resolved = _resolve_safe_path(project_path, file_path)

        if not resolved.exists():
            return ToolResult(success=False, error=f"文件不存在: {file_path}")

        if resolved.is_dir():
            # 目录：列出内容
            items = sorted(resolved.iterdir())
            try:
                visible = [str(i.relative_to(project_path)) for i in items
                           if not i.name.startswith('.')]
            except ValueError:
                # refs/rules 后端目录：相对于自身显示
                visible = [i.name for i in items if not i.name.startswith('.')]
            file_list = "\n".join(f"  {v}" for v in visible[:50])
            if len(visible) > 50:
                file_list += f"\n  ... 还有 {len(visible) - 50} 项"
            return ToolResult(
                success=True,
                data={"type": "directory", "items": visible, "count": len(visible)},
                message=f"目录 {file_path}，共 {len(visible)} 项:\n{file_list}",
            )

        # 文件：读取内容
        content = resolved.read_text(encoding="utf-8")
        lines = content.splitlines()

        # 行范围处理
        total_lines = len(lines)
        start = max(0, offset - 1)
        end = min(total_lines, start + limit)
        selected = lines[start:end]

        result_text = "\n".join(selected)
        truncated = end < total_lines

        # 对章节文件自动提取元数据
        extra = {}
        if "chapters/chapter_" in str(resolved):
            title_match = re.match(r'^#\s+(.+)$', content.strip())
            extra["title"] = title_match.group(1).strip() if title_match else "(无标题)"
            extra["word_count"] = len(content)
            extra["line_count"] = total_lines
            extra["is_chapter"] = True

        # 对 rules/ 写作规则 JSON：提取 content 字段（规则正文），跳过 frontmatter
        if _resolve_refs_path(file_path) is not None and resolved.suffix == ".json":
            try:
                parsed = json.loads(content)
                if isinstance(parsed, dict) and parsed.get("content"):
                    result_text = parsed["content"]
                    truncated = False
            except json.JSONDecodeError:
                pass

        # 对 L1 索引文件：解析 JSON，提取可读摘要
        if ".novelai/indexes/l1_index/" in str(resolved) and resolved.suffix == ".json":
            try:
                parsed = json.loads(content)
                extra["l1_data"] = parsed
                extra["is_l1_index"] = True

                l1_lines = []
                if isinstance(parsed, dict):
                    # 优先从 metadata/tree_data 中提取（L1索引的真实结构）
                    meta = parsed.get("metadata", {})
                    tree = parsed.get("tree_data", {})
                    title = meta.get("chapter_title", parsed.get("title", ""))
                    if title:
                        l1_lines.append(f"章节: {title}")
                    wc = meta.get("word_count")
                    if wc:
                        l1_lines.append(f"字数: {wc}")
                    summary = tree.get("detailed_summary", parsed.get("summary", ""))
                    if summary:
                        l1_lines.append(f"概要: {summary}")
                    events = tree.get("events", parsed.get("events", parsed.get("plot_points", [])))
                    if events:
                        l1_lines.append(f"事件数: {len(events)}")
                        for ev in (events if isinstance(events, list) else [])[:5]:
                            if isinstance(ev, dict):
                                l1_lines.append(f"  • {ev.get('description', ev.get('desc', str(ev)))}")
                    conflicts = tree.get("conflicts", parsed.get("conflicts", []))
                    if conflicts:
                        l1_lines.append(f"冲突数: {len(conflicts)}")
                        for c in (conflicts if isinstance(conflicts, list) else [])[:3]:
                            if isinstance(c, dict):
                                l1_lines.append(f"  • [{c.get('type','')}] {c.get('desc','')}")
                    loops = tree.get("open_loops", [])
                    if loops:
                        l1_lines.append(f"活跃伏笔: {len(loops)}条")
                    concepts = tree.get("concepts", [])
                    if concepts:
                        l1_lines.append(f"概念/设定: {len(concepts)}条")

                result_text = "\n".join(l1_lines) if l1_lines else result_text[:3000]
            except json.JSONDecodeError:
                pass

        msg_parts = [f"读取 {file_path}"]
        if truncated:
            msg_parts.append(f"（第{offset}-{end}行/{total_lines}行）")
        else:
            msg_parts.append(f"（共{total_lines}行）")
        if extra.get("title"):
            msg_parts.append(f" | 标题: {extra['title']}")
        if extra.get("word_count"):
            msg_parts.append(f" | {extra['word_count']}字")
        if extra.get("is_l1_index") and result_text:
            msg_parts.append(f"\n{result_text}")

        return ToolResult(
            success=True,
            data={
                "file_path": _display_rel_path(project_path, resolved),
                "content": result_text,
                "line_range": [offset, end],
                "total_lines": total_lines,
                "truncated": truncated,
                **extra,
            },
            message="".join(msg_parts),
        )
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        logger.error(f"read_file 执行失败: {e}")
        return ToolResult(success=False, error=f"读取文件失败: {e}")


# ==================== write_file ====================

async def _write_file_fn(
    file_path: str = "",
    content: str = "",
    mode: str = "replace",
) -> ToolResult:
    """写入或编辑文件

    Args:
        file_path: 相对于项目根目录的文件路径
        content: 要写入的内容
        mode: "replace"（覆盖）或 "append"（追加）
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not file_path:
        return ToolResult(success=False, error="file_path 参数为必需")

    try:
        resolved = _resolve_safe_path(project_path, file_path)

        # 确保父目录存在
        resolved.parent.mkdir(parents=True, exist_ok=True)

        if mode == "append" and resolved.exists():
            existing = resolved.read_text(encoding="utf-8")
            content = existing + "\n" + content

        # 🔥 自动备份（章节文件）
        if resolved.exists() and "chapters/chapter_" in str(resolved):
            from app.novel_services.data.chapter_version_manager import ChapterVersionManager
            version_mgr = ChapterVersionManager(project_path)
            old_content = resolved.read_text(encoding="utf-8")
            chapter_id = resolved.stem
            version_mgr.save_version(
                chapter_id=chapter_id,
                content=old_content,
                source="pre_write_backup",
            )

        # 🔥 原子写入：先写临时文件再 os.replace，防止写一半崩溃损坏文件
        fd, tmp_path = tempfile.mkstemp(suffix=".tmp", dir=resolved.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
            os.replace(tmp_path, resolved)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

        # 🔥 章节标题同步：从写入内容中提取 # 标题并更新 ChapterRegistry
        if "chapters/chapter_" in str(resolved):
            try:
                title_match = re.match(r'^#\s+(.+)$', content.strip().split('\n')[0]) if content.strip() else None
                if title_match:
                    title = title_match.group(1).strip()
                    from app.services.chapter import ChapterRegistry
                    reg = ChapterRegistry(project_path)
                    match = re.search(r'chapter_0*(\d+)', resolved.stem)
                    if match:
                        order = int(match.group(1))
                        reg.update_chapter(order, {
                            "title": title,
                            "word_count": len(content.strip()),
                            "has_content": True,
                        })
                        logger.info(f"📝 章节标题已同步到映射表: order={order}, title={title}")
            except Exception as e:
                logger.warning(f"⚠️ 章节标题同步失败（不影响写入）: {e}")

        return ToolResult(
            success=True,
            data={
                "file_path": str(resolved.relative_to(project_path)),
                "size": len(content),
                "mode": mode,
                "action": "update" if mode == "replace" and resolved.exists() else "create_or_append",
            },
            message=f"✅ 已写入 {file_path}（{len(content)}字，{mode}模式）",
        )
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        logger.error(f"write_file 执行失败: {e}")
        return ToolResult(success=False, error=f"写入文件失败: {e}")


# ==================== 工具定义 ====================

glob_tool = Tool(
    name="glob",
    description=(
        "按 glob 模式查找文件，返回匹配的文件路径列表。"
        "典型用法: glob(pattern='chapters/chapter_*.md') 获取所有章节文件列表"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="pattern", type=ParameterType.STRING,
                      description="glob 模式，如 '**/*.md', 'chapters/chapter_203.md'", required=True),
        ToolParameter(name="path", type=ParameterType.STRING,
                      description="搜索起始目录，相对于项目根目录，默认 '.'", required=False),
    ],
    function=_glob_fn,
)

grep_tool = Tool(
    name="grep",
    description="在项目文件中搜索文本模式（支持正则），返回匹配的文件、行号和内容",
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="pattern", type=ParameterType.STRING,
                      description="搜索模式，支持正则表达式", required=True),
        ToolParameter(name="path", type=ParameterType.STRING,
                      description="搜索目录，默认 '.'", required=False),
        ToolParameter(name="glob_pattern", type=ParameterType.STRING,
                      description="文件名过滤，默认 '*.md'", required=False),
        ToolParameter(name="max_matches", type=ParameterType.INTEGER,
                      description="最大返回数，默认 50", required=False),
        ToolParameter(name="case_sensitive", type=ParameterType.BOOLEAN,
                      description="区分大小写，默认 false", required=False),
    ],
    function=_grep_fn,
)

read_file_tool = Tool(
    name="read_file",
    description=(
        "读取文件内容。章节文件自动提取标题/字数，L1索引文件自动解析JSON。"
        "目录路径返回文件列表。"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="file_path", type=ParameterType.STRING,
                      description="文件路径，相对于项目根目录", required=True),
        ToolParameter(name="offset", type=ParameterType.INTEGER,
                      description="起始行号（1-based），默认 1", required=False),
        ToolParameter(name="limit", type=ParameterType.INTEGER,
                      description="最大读取行数，默认 500", required=False),
    ],
    function=_read_file_fn,
)

write_file_tool = Tool(
    name="write_file",
    description="写入/编辑文件。章节文件会自动备份旧版本。支持 replace 和 append 模式。",
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(name="file_path", type=ParameterType.STRING,
                      description="文件路径，相对于项目根目录", required=True),
        ToolParameter(name="content", type=ParameterType.STRING,
                      description="要写入的内容", required=True),
        ToolParameter(name="mode", type=ParameterType.STRING,
                      description="写入模式: 'replace'(覆盖) 或 'append'(追加)，默认 'replace'", required=False),
    ],
    function=_write_file_fn,
)


# ==================== edit_file ====================

async def _apply_edit(
    resolved: Path, original_content: str, new_content: str,
    file_path: str, project_path: Path, applied: int = 1, context_line: str = "",
) -> ToolResult:
    """编辑写盘公共流程：章节备份 → 原子写入（replace/insert/multi 共用）"""
    # 自动备份（章节文件）
    if "chapters/chapter_" in str(resolved):
        from app.novel_services.data.chapter_version_manager import ChapterVersionManager
        version_mgr = ChapterVersionManager(project_path)
        version_mgr.save_version(
            chapter_id=resolved.stem,
            content=original_content,
            source="pre_edit_backup",
        )

    # 原子写入
    fd, tmp_path = tempfile.mkstemp(suffix=".tmp", dir=resolved.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(new_content)
        os.replace(tmp_path, resolved)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    msg = f"✅ 已编辑 {file_path}"
    if applied > 1:
        msg += f"（{applied} 处改动）"
    msg += f"\n   文件大小: {len(original_content)} → {len(new_content)} 字"
    if context_line:
        msg += f"\n   位置: ...{context_line.strip()[:80]}..."

    return ToolResult(
        success=True,
        data={
            "file_path": str(resolved.relative_to(project_path)),
            "old_size": len(original_content),
            "new_size": len(new_content),
            "applied": applied,
        },
        message=msg,
    )


async def _edit_file_fn(
    file_path: str = "",
    old_string: str = "",
    new_string: str = "",
    mode: str = "replace",
    replacements: Optional[list] = None,
) -> ToolResult:
    """精准编辑文件（对标 Cursor 的 edit_file / trae-agent edit_tool）

    三种模式（mode 参数）：
    - replace（默认）：old_string 唯一匹配后替换为 new_string
    - insert：在唯一锚点 old_string 之后插入 new_string（补段落/伏笔，免整章重写）
    - multi：replacements 批量替换（每对 old_string 必须唯一匹配，任一失败则全部不写）

    Args:
        file_path: 相对于项目根目录的文件路径
        old_string: replace=被替换文本 / insert=插入位置锚点
        new_string: replace=替换文本 / insert=要插入的内容
        mode: 编辑模式 replace / insert / multi
        replacements: multi 模式用，[{"old_string": "...", "new_string": "..."}, ...]
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not file_path:
        return ToolResult(success=False, error="file_path 参数为必需")

    try:
        resolved = _resolve_safe_path(project_path, file_path)

        if not resolved.exists():
            return ToolResult(success=False, error=f"文件不存在: {file_path}")

        content = resolved.read_text(encoding="utf-8")
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        return ToolResult(success=False, error=f"读取文件失败: {e}")

    # ── insert：在唯一锚点后插入 ──
    if mode == "insert":
        if not old_string:
            return ToolResult(success=False, error="insert 模式需要 old_string（作为插入位置锚点）")
        if not new_string:
            return ToolResult(success=False, error="insert 模式需要 new_string（要插入的内容）")
        count = content.count(old_string)
        if count == 0:
            return ToolResult(success=False, error="未找到锚点文本。请用 read_file 确认文件内容后重试。")
        if count > 1:
            return ToolResult(success=False, error=f"找到 {count} 处锚点，必须唯一。请扩大锚点使匹配唯一。")
        new_content = content.replace(old_string, old_string + "\n" + new_string, 1)
        return await _apply_edit(
            resolved, content, new_content, file_path, project_path,
            context_line=old_string,
        )

    # ── multi：批量替换（事务性——任一失败全部不写，防半成品落盘）──
    if mode == "multi":
        if not replacements or not isinstance(replacements, list):
            return ToolResult(
                success=False,
                error="multi 模式需要 replacements 数组: [{'old_string': '...', 'new_string': '...'}, ...]",
            )
        new_content = content
        for i, repl in enumerate(replacements):
            if not isinstance(repl, dict):
                return ToolResult(success=False, error=f"replacements[{i}] 不是对象（未写入，全部取消）")
            old = repl.get("old_string", "")
            new = repl.get("new_string", "")
            if not old:
                return ToolResult(success=False, error=f"replacements[{i}].old_string 为空（未写入，全部取消）")
            cnt = new_content.count(old)
            if cnt == 0:
                return ToolResult(success=False, error=f"第 {i + 1} 项 old_string 未找到匹配: {old[:60]}...（未写入，全部取消）")
            if cnt > 1:
                return ToolResult(success=False, error=f"第 {i + 1} 项 old_string 有 {cnt} 处匹配，须唯一: {old[:60]}...（未写入，全部取消）")
            new_content = new_content.replace(old, new, 1)
        return await _apply_edit(
            resolved, content, new_content, file_path, project_path,
            applied=len(replacements),
        )

    # ── replace（默认）：精准替换 ──
    if not old_string:
        return ToolResult(success=False, error="old_string 参数为必需")

    # 🔥 防无效替换：old == new 说明 LLM 参数重复/占位复制
    # （DeepSeek 在长参数 tool_call 生成时可能出现值复制），
    # 静默执行等于浪费轮次，必须明确拒绝并提示修正方向。
    if old_string == new_string:
        return ToolResult(
            success=False,
            error="old_string 与 new_string 内容完全相同，修改无效果。"
                  "请提供不同的 new_string；若文本无需修改，请不要调用本工具。",
        )

    # 查找 old_string
    count = content.count(old_string)
    if count == 0:
        # 尝试模糊匹配：去掉首尾空白
        stripped = old_string.strip()
        if stripped and content.count(stripped) > 0:
            return ToolResult(
                success=False,
                error=f"未找到精确匹配（包括空白字符）。尝试去掉首尾空白后找到 {content.count(stripped)} 处匹配，请用 exact old_string 重试。"
            )
        return ToolResult(success=False, error=f"未找到匹配的文本。请用 read_file 确认文件内容后再试。")

    if count > 1:
        # 找到所有匹配位置的行号范围
        lines = content.splitlines()
        positions = []
        idx = 0
        for line_no, line in enumerate(lines, 1):
            pos = line.find(old_string.split('\n')[0])
            if pos >= 0:
                positions.append(f"  第{line_no}行: ...{line[max(0,pos-20):pos+len(old_string)+20]}...")
            if len(positions) >= 5:
                break
        return ToolResult(
            success=False,
            error=f"找到 {count} 处匹配，old_string 必须唯一。请扩大 old_string 使匹配唯一。匹配位置：\n" + "\n".join(positions[:5])
        )

    # 唯一匹配 → 替换
    new_content = content.replace(old_string, new_string, 1)

    # 上下文摘要：替换处的上下文
    idx = content.find(old_string)
    line_start = content.rfind('\n', 0, idx) + 1
    line_end = content.find('\n', idx + len(old_string))
    if line_end == -1:
        line_end = len(content)
    context_line = content[line_start:line_end]

    return await _apply_edit(
        resolved, content, new_content, file_path, project_path,
        context_line=context_line,
    )


edit_file_tool = Tool(
    name="edit_file",
    description=(
        "精准编辑文件，三种模式（mode 参数）：\n"
        "1. replace（默认）: old_string 唯一匹配后替换为 new_string——适合改称呼/润色一句/修正错误\n"
        "2. insert: 在唯一锚点 old_string 之后插入 new_string——适合中间补段落/插伏笔，免整章重写\n"
        "3. multi: replacements 批量替换多处（每对 old_string 须唯一；任一失败则全部不写）——适合多段润色一次完成\n"
        "old_string 必须唯一匹配（保持空白字符一致）。new_string 必须与 old_string 不同；"
        "若文本无需修改，请不要调用本工具。比 write_file 更高效、更安全。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(name="file_path", type=ParameterType.STRING,
                      description="文件路径，相对于项目根目录", required=True),
        ToolParameter(name="old_string", type=ParameterType.STRING,
                      description="replace=被替换的原始文本（精确匹配）；insert=插入位置锚点", required=False),
        ToolParameter(name="new_string", type=ParameterType.STRING,
                      description="replace=替换后的新文本；insert=要插入的内容", required=False),
        ToolParameter(name="mode", type=ParameterType.STRING,
                      description="编辑模式: replace / insert / multi，默认 replace", required=False,
                      enum=["replace", "insert", "multi"]),
        ToolParameter(name="replacements", type=ParameterType.ARRAY,
                      description="multi 模式用：替换对列表 [{'old_string':'...','new_string':'...'}, ...]",
                      required=False, items={"type": "object"}),
    ],
    function=_edit_file_fn,
)
