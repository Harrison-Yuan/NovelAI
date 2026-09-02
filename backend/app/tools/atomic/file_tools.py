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


def _chapter_no_of(resolved: Path) -> Optional[int]:
    """是章节文件就返回它的 chapter_no，否则返回 None。

    判据全系统只有一处实现（chapter_identity.chapter_no_from_path）：
    "直接位于 chapters/ 下的 chapter_NNNNN[_标题].md"。
    """
    from app.services.chapter.chapter_identity import chapter_no_from_path

    return chapter_no_from_path(resolved)


def _chapter_write_gate(project_path: Path, resolved: Path, existed: bool) -> Optional[int]:
    """落盘前的章节身份校验：合法返回 chapter_no（非章节文件返回 None），非法抛 ValueError。

    为什么必须有这道闸：写入方（模型尤其）会自己拼章节文件名。曾经真实发生的是
    它为"排在第 1 章之前的序章"写了 chapters/chapter_00000.md —— 索引按 glob 抓到这个
    文件却解析不出编号（编号从 1 起），于是它既不在列表、也不在检索/L1/图谱里，
    而工具当场回报"写入成功"。内容 3299 字，静默丢了两天。

    两条规则各自堵一类静默失效：
    1. 名字像章节（chapters/chapter_*.md）却解析不出合法编号 → 拒。这类文件写下去就是孤儿。
    2. 凭空写一章未登记的编号 → 拒。编号由 chapters.json 发放，自己数号既会数出 0，
       也会数出与已有章撞号的名称，后者会把别人那一章的正文整篇覆盖掉。
       新建一律走 create_chapter：它发号、按标题投影命名、并把章放到指定顺序位置。
    """
    from app.services.chapter.chapter_identity import (
        MIN_CHAPTER_NO,
        format_id,
        is_chapter_shaped,
    )
    from app.services.chapter.chapter_manifest import ChapterManifest

    if not is_chapter_shaped(resolved):
        return None

    no = _chapter_no_of(resolved)
    if no is None:
        raise ValueError(
            f"非法章节文件名: {resolved.name}。chapters/ 下的 chapter_*.md 必须带一个"
            f">= {MIN_CHAPTER_NO} 的整数编号，否则索引扫得到名字却认不出它是哪一章 —— "
            f"写进去的正文在章节列表、检索、L1、图谱里全都看不见。"
            f"新建一章请改用 create_chapter(title, content[, at_order])，"
            f"它会发号并按标题生成文件名。"
        )

    if not existed and ChapterManifest(project_path).order_of(no) is None:
        raise ValueError(
            f"{format_id(no)} 没有登记在章节顺序表里，不能凭空写出来：编号只能由 "
            f"chapters.json 发放（自己数号会数出 0，也会撞上已有章节把别人的正文整篇覆盖）。"
            f"新建一章请用 create_chapter(title, content[, at_order])；"
            f"想改已有章节，先用 index_status / 章节列表拿到 chapter_id 再拼路径。"
        )

    return no


def _chapter_identity_fields(chapter_no: Optional[int]) -> dict:
    """工具出参里的章节身份字段（非章节文件返回空 dict）。

    以前 write_file / edit_file 的成功出参只有 file_path，模型下一步要么拿路径、
    要么自己从文件名里数编号去调 extract_chapter_l1 —— 那正是"路径当身份"的源头。
    写完直接回传规范 id，模型就不必再做任何一次换算。
    """
    if chapter_no is None:
        return {}
    from app.services.chapter.chapter_identity import format_id

    return {"chapter_id": format_id(chapter_no), "chapter_no": chapter_no}


def _is_l1_index_file(resolved: Path, project_path: Path) -> bool:
    """是不是 L1 索引文件（派生工件）。

    判据是"落在本书的 l1_index 目录下"，不是路径字符串里含不含某个片段 ——
    后者在项目根路径本身带那段文字时会误判，而且目录一改这里就静默失效。
    """
    if resolved.suffix != ".json":
        return False
    from app.services.summary.storage_config import StorageConfig

    l1_dir = StorageConfig.get_l1_index_dir(project_path, create=False).resolve()
    return resolved.parent == l1_dir


def _register_chapter(project_path: Path, resolved: Path, chapter_no: int) -> None:
    """新章节落盘后登记进顺序表。

    顺序是真数据（磁盘上没有任何地方存着它），必须显式维护 —— 这与旧实现里
    "把字数/标题/路径同步进映射表"是两回事：那些磁盘上本来就有，复制一份就成了
    第二套真相，会漂移、会漏更新（漏更新的那次就让 agent 报「章节不存在」而中断）。
    """
    from app.services.chapter.chapter_manifest import ChapterManifest

    try:
        if ChapterManifest(project_path).register(chapter_no):
            logger.info(f"📝 章节已登记进顺序表: {resolved.name} (chapter_no={chapter_no})")
    except Exception as e:
        logger.warning(f"⚠️ 章节登记失败（正文已写入）: {resolved.name}, {e}")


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
        # 判据与写入侧同一个：位于 chapters/ 下且文件名能反解出编号。
        # 原先用 `"chapters/chapter_" in str(resolved)`，会把 mychapters/chapter_x.md、
        # chapters/chapter_backup/… 也算成章节，给非章节文件加段落号、注入假标题。
        chapter_no = _chapter_no_of(resolved)
        if chapter_no is not None:
            from app.novel_services import chapter_utils
            from app.services.chapter.chapter_identity import format_id
            from app.services.chapter.chapter_text import count_words

            entry = chapter_utils.get_chapter(project_path, chapter_no)
            title_match = re.match(r'^#\s+(.+)$', content.strip())
            extra["chapter_id"] = format_id(chapter_no)
            extra["chapter_no"] = chapter_no
            # order 现算：它是"这本现在第几章"，不是身份，删过章就和编号不相等
            extra["display_order"] = entry.order if entry else None
            extra["title"] = title_match.group(1).strip() if title_match else "(无标题)"
            extra["word_count"] = count_words(content)
            extra["line_count"] = total_lines
            extra["is_chapter"] = True

            # L1 段落坐标：每个段落块首行加 ¶N 前缀（段落号按全文计算，不受行切片影响）
            para_map = _chapter_line_paragraph_map(content)
            annotated = []
            for idx, line in enumerate(selected):
                abs_idx = start + idx
                if abs_idx in para_map:
                    annotated.append(f"¶{para_map[abs_idx]} {line}")
                else:
                    annotated.append(line)
            result_text = "\n".join(annotated)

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
        if _is_l1_index_file(resolved, project_path):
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
        existed = resolved.exists()

        # 🔥 章节身份闸门：非法名字 / 凭空造号一律拒写，必须在建目录与写盘之前
        chapter_no = _chapter_write_gate(project_path, resolved, existed)
        from app.services.chapter.chapter_text import count_words

        # 确保父目录存在
        resolved.parent.mkdir(parents=True, exist_ok=True)

        if mode == "append" and existed:
            existing = resolved.read_text(encoding="utf-8")
            content = existing + "\n" + content

        # 🔥 写入边界净化：剥离 read_file 输出的 ¶N 段落坐标（防 LLM 回写污染正文）
        content = _strip_paragraph_markers(content)

        # 🔥 编辑差异基准（对齐 harness meta.diffs）：写盘前的原文，用于计算 unified diff
        before = resolved.read_text(encoding="utf-8") if existed else ""

        # 🔥 自动备份（章节文件）—— 版本目录按 chapter_id 命名，与文件名里的标题投影无关
        if existed and chapter_no is not None:
            from app.novel_services.data.chapter_version_manager import ChapterVersionManager
            from app.services.chapter.chapter_identity import format_id

            version_mgr = ChapterVersionManager(project_path)
            old_content = resolved.read_text(encoding="utf-8")
            version_mgr.save_version(
                chapter_id=format_id(chapter_no),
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

        if chapter_no is not None:
            _register_chapter(project_path, resolved, chapter_no)

        # 🔥 自动记账：章节写入后后台调度（fire-and-forget，不阻塞写入）
        try:
            if chapter_no is not None:
                from app.novel_services.data.story_state import schedule_auto_update
                schedule_auto_update(project_path, chapter_no, content)
        except Exception as e:
            logger.warning(f"⚠️ 自动记账调度失败（不影响写入）: {e}")

        # 🔥 写入差异（对齐 harness meta.diffs）：before/after unified diff → ToolResult.metadata
        meta: Optional[dict] = None
        try:
            from app.tools.diff import compute_unified_diff, diff_stats

            diff = compute_unified_diff(
                before, content, label=str(resolved.relative_to(project_path))
            )
            if diff:
                meta = {"diffs": diff, "diff_stats": diff_stats(diff)}
        except Exception:  # noqa: BLE001
            pass  # diff 计算失败不影响写入

        return ToolResult(
            success=True,
            data={
                "file_path": str(resolved.relative_to(project_path)),
                "size": len(content),
                "word_count": count_words(content),
                "mode": mode,
                "action": "update" if existed else "create",
                **_chapter_identity_fields(chapter_no),
            },
            message=f"✅ 已写入 {file_path}（{len(content)}字，{mode}模式）",
            metadata=meta,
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
    description=(
        "写入/编辑文件。章节文件会自动备份旧版本。支持 replace 和 append 模式。\n"
        "**新建章节不要用本工具**：chapters/ 下只能写已登记的章节，新章一律用 "
        "create_chapter —— 编号由 chapters.json 发放，文件名由「编号+标题」投影，"
        "自己拼名字要么写出索引认不出的孤儿文件，要么撞掉别人那一章的正文。"
    ),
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

_WS_RUN = re.compile(r"\s+")


def _fuzzy_spans(content: str, old_string: str) -> list:
    """空白归一化模糊匹配：LLM 给的 old_string 中空格/空行/全角空格与磁盘不一致时仍可命中。

    将 old_string 按空白切分为 token 流，token 之间用 \\s+ 连接成正则，
    在原文上匹配后返回 [(start, end, original_text)] —— original_text 是磁盘上的
    真实子串（保留真实空白），替换时以它为锚点，保证写回内容不破坏原排版。
    """
    tokens = [t for t in _WS_RUN.split(old_string.strip()) if t]
    if not tokens:
        return []
    pattern = r"\s+".join(re.escape(t) for t in tokens)
    try:
        rx = re.compile(pattern)
    except re.error:
        return []
    return [(m.start(), m.end(), m.group(0)) for m in rx.finditer(content)]


# 方案B：引导 LLM 使用短锚点（匹配失败时的统一修正建议）
_ANCHOR_HINT = "建议使用包含独特标点的 1-2 句短锚点（如某句对话或关键动作描写）作为 old_string 重试。"


# ─────────────────────────────────────────────
# L1 段落坐标系统：¶N 寻址
# 章节 = 空行分隔的段落块序列。¶N 是 LLM↔工具间的稳定坐标：
# read_file 输出带 ¶N 前缀，edit_file 用 paragraph_index 把匹配域
# 从全文缩小到单段落 → 短锚点在段内几乎必然唯一。
# ─────────────────────────────────────────────

def _split_paragraphs(content: str) -> list:
    """切分段落（空行分隔的连续非空行块，标题块也算一段）。

    Returns:
        [(start_char, end_char, text)] —— 全文中的字符区间 + 段落原文，
        索引即 ¶N（1-based = 列表下标 + 1）。text 不含首尾空行。
    """
    paras = []
    block_start = None
    block_lines: List[str] = []
    offset = 0
    for line in content.split("\n"):
        line_len = len(line) + 1  # + '\n'
        if line.strip():
            if block_start is None:
                block_start = offset
                block_lines = []
            block_lines.append(line)
        elif block_start is not None:
            text = "\n".join(block_lines)
            paras.append((block_start, block_start + len(text), text))
            block_start = None
        offset += line_len
    if block_start is not None:
        text = "\n".join(block_lines)
        paras.append((block_start, block_start + len(text), text))
    return paras


def _chapter_line_paragraph_map(content: str) -> dict:
    """{行号(0-based): 段落号} —— 每个段落块首行的映射，用于 read_file 加 ¶N 前缀"""
    mapping = {}
    para_no = 0
    in_block = False
    for i, line in enumerate(content.split("\n")):
        if line.strip():
            if not in_block:
                para_no += 1
                mapping[i] = para_no
                in_block = True
        else:
            in_block = False
    return mapping


def _strip_paragraph_markers(content: str) -> str:
    """剥离 read_file 输出的 ¶N 段落坐标前缀（写入边界净化）

    背景：read_file 对章节输出带 ¶N 前缀（供 LLM 定位段落），但 LLM 续写
    时可能把带标注的文本原样回写进 write_file/edit_file → ¶N 污染正文。
    最佳实践：坐标是工具→LLM 的输出装饰，绝不进入文件内容。所有写入路径
    （write_file / edit_file）落盘前统一剥离。

    Args:
        content: 待写入的内容

    Returns:
        剥离行首 ¶N 前缀后的内容（非 ¶N 行原样保留）
    """
    if not content or "¶" not in content:
        return content
    return "\n".join(
        re.sub(r"^\s*¶\d+\s", "", line) for line in content.split("\n")
    )


def _match_unique(text: str, old_string: str) -> tuple:
    """两级匹配（精确 → 空白归一化），要求唯一。

    Returns:
        ("ok", (start, end, original)) / ("none", 0) / ("multi", 匹配数)
    """
    cnt = text.count(old_string)
    if cnt == 1:
        s = text.find(old_string)
        return ("ok", (s, s + len(old_string), old_string))
    if cnt > 1:
        return ("multi", cnt)
    spans = _fuzzy_spans(text, old_string)
    if len(spans) == 1:
        return ("ok", spans[0])
    return ("multi", len(spans)) if len(spans) > 1 else ("none", 0)


async def _apply_edit(
    resolved: Path, original_content: str, new_content: str,
    file_path: str, project_path: Path, applied: int = 1, context_line: str = "",
) -> ToolResult:
    """编辑写盘公共流程：章节身份闸门 → 章节备份 → 原子写入（replace/insert/multi 共用）"""
    # 🔥 章节身份闸门：三种模式都汇到这一处写盘，闸只有这一道
    try:
        chapter_no = _chapter_write_gate(project_path, resolved, True)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    # 🔥 写入边界净化：剥离 read_file 输出的 ¶N 段落坐标（防 LLM 回写污染正文）
    new_content = _strip_paragraph_markers(new_content)

    # 自动备份（章节文件）—— 版本目录按 chapter_id 命名，不受文件名标题投影影响
    if chapter_no is not None:
        from app.novel_services.data.chapter_version_manager import ChapterVersionManager
        from app.services.chapter.chapter_identity import format_id

        version_mgr = ChapterVersionManager(project_path)
        version_mgr.save_version(
            chapter_id=format_id(chapter_no),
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

    if chapter_no is not None:
        _register_chapter(project_path, resolved, chapter_no)

    msg = f"✅ 已编辑 {file_path}"
    if applied > 1:
        msg += f"（{applied} 处改动）"
    msg += f"\n   文件大小: {len(original_content)} → {len(new_content)} 字"
    if context_line:
        msg += f"\n   位置: ...{context_line.strip()[:80]}..."

    # 🔥 自动记账：章节编辑后后台调度（fire-and-forget，不阻塞编辑）
    # 不再往任何"映射表"回写字数/标题：那些是派生值，读的时候现算，算完就准。
    try:
        if chapter_no is not None:
            from app.novel_services.data.story_state import schedule_auto_update
            schedule_auto_update(project_path, chapter_no, new_content)
    except Exception as e:
        logger.warning(f"⚠️ 自动记账调度失败（不影响编辑）: {e}")

    # 🔥 编辑差异（对齐 harness meta.diffs）：before/after unified diff → ToolResult.metadata
    # registry.execute 会把它写入会话事件流 tool/result.meta.diffs，回放可逐字复现。
    meta: Optional[dict] = None
    try:
        from app.tools.diff import compute_unified_diff, diff_stats

        rel = str(resolved.relative_to(project_path))
        diff = compute_unified_diff(original_content, new_content, label=rel)
        if diff:
            meta = {"diffs": diff, "diff_stats": diff_stats(diff)}
    except Exception:  # noqa: BLE001
        pass  # diff 计算失败不影响编辑

    return ToolResult(
        success=True,
        data={
            "file_path": str(resolved.relative_to(project_path)),
            "old_size": len(original_content),
            "new_size": len(new_content),
            "applied": applied,
            **_chapter_identity_fields(chapter_no),
        },
        message=msg,
        metadata=meta,
    )


async def _edit_file_fn(
    file_path: str = "",
    old_string: str = "",
    new_string: str = "",
    mode: str = "replace",
    replacements: Optional[list] = None,
    paragraph_index: Optional[int] = None,
) -> ToolResult:
    """精准编辑文件（对标 Cursor 的 edit_file / trae-agent edit_tool）

    三种模式（mode 参数）：
    - replace（默认）：old_string 唯一匹配后替换为 new_string
    - insert：在唯一锚点 old_string 之后插入 new_string（补段落/伏笔，免整章重写）
    - multi：replacements 批量替换（每对 old_string 必须唯一匹配，任一失败则全部不写）

    段落定位（paragraph_index，read_file 输出的 ¶N）：
    - replace：匹配域从全文缩小到 ¶N 段内 → 短锚点在段内几乎必然唯一
    - insert：无需 old_string，直接在 ¶N 段后插入新段落（自动补空行）

    Args:
        file_path: 相对于项目根目录的文件路径
        old_string: replace=被替换文本 / insert=插入位置锚点
        new_string: replace=替换文本 / insert=要插入的内容
        mode: 编辑模式 replace / insert / multi
        replacements: multi 模式用，[{"old_string": "...", "new_string": "..."}, ...]
        paragraph_index: 段落号（¶N，1-based），缩小匹配域/定位插入点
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
        if not new_string:
            return ToolResult(success=False, error="insert 模式需要 new_string（要插入的内容）")

        # ¶N 段落定位：直接在 ¶N 段后插入新段落（免锚点，自动补空行）
        if paragraph_index is not None:
            paras = _split_paragraphs(content)
            if not (1 <= paragraph_index <= len(paras)):
                return ToolResult(
                    success=False,
                    error=f"段落号 ¶{paragraph_index} 越界：全文共 {len(paras)} 段。请用 read_file 查看章节段落编号。",
                )
            p_start, p_end, p_text = paras[paragraph_index - 1]
            new_content = content[:p_end] + "\n\n" + new_string.strip("\n") + content[p_end:]
            return await _apply_edit(
                resolved, content, new_content, file_path, project_path,
                context_line=f"¶{paragraph_index} 段后 | {p_text.splitlines()[-1][:60]}",
            )

        if not old_string:
            return ToolResult(success=False, error="insert 模式需要 old_string（作为插入位置锚点），或提供 paragraph_index 在指定段落后插入")
        count = content.count(old_string)
        if count == 0:
            return ToolResult(success=False, error="未找到锚点文本。请用 read_file 确认文件内容后重试。")
        if count > 1:
            return ToolResult(success=False, error=f"找到 {count} 处锚点，必须唯一。请扩大锚点使匹配唯一，或用 paragraph_index 指定段落。")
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
                # 降级：空白归一化匹配（LLM 给的空行/空格与磁盘不一致时仍可命中）
                spans = _fuzzy_spans(new_content, old)
                if len(spans) == 1:
                    start, end, orig = spans[0]
                    logger.info(f"🔧 multi[{i + 1}] 空白归一化匹配命中: {file_path}")
                    new_content = new_content[:start] + new + new_content[end:]
                    continue
                if len(spans) > 1:
                    return ToolResult(success=False, error=f"第 {i + 1} 项 old_string 忽略空白后有 {len(spans)} 处匹配，须唯一: {old[:60]}...（未写入，全部取消）")
                return ToolResult(success=False, error=f"第 {i + 1} 项 old_string 未找到匹配（已尝试忽略空白差异）: {old[:60]}...（未写入，全部取消）。{_ANCHOR_HINT}")
            if cnt > 1:
                return ToolResult(success=False, error=f"第 {i + 1} 项 old_string 有 {cnt} 处匹配，须唯一: {old[:60]}...（未写入，全部取消）")
            new_content = new_content.replace(old, new, 1)
        return await _apply_edit(
            resolved, content, new_content, file_path, project_path,
            applied=len(replacements),
        )

    # ── replace（默认）：精准替换 ──

    # ¶N 段落定位：匹配域从全文缩小到单段落（短锚点在段内几乎必然唯一）；
    # 省略 old_string = 整段替换（new_string 为空 = 删除该段），免精确匹配整段原文。
    if paragraph_index is not None:
        paras = _split_paragraphs(content)
        if not (1 <= paragraph_index <= len(paras)):
            return ToolResult(
                success=False,
                error=f"段落号 ¶{paragraph_index} 越界：全文共 {len(paras)} 段。请用 read_file 查看章节段落编号。",
            )
        p_start, p_end, p_text = paras[paragraph_index - 1]

        # 整段替换 / 删除
        if not old_string:
            block = new_string.strip("\n")
            if block:
                new_content = content[:p_start] + block + content[p_end:]
                op = "替换"
            else:
                # 删除该段：一并清掉段落间的分隔空行，避免残留空行
                prefix = content[:p_start].rstrip("\n")
                suffix = content[p_end:].lstrip("\n")
                new_content = prefix + ("\n\n" + suffix if prefix and suffix else suffix)
                op = "删除"
            return await _apply_edit(
                resolved, content, new_content, file_path, project_path,
                context_line=f"¶{paragraph_index} 段{op} | {p_text.splitlines()[0][:40]}",
            )

        status, result = _match_unique(p_text, old_string)
        if status == "ok":
            rel_s, rel_e, orig = result
            abs_s, abs_e = p_start + rel_s, p_start + rel_e
            new_content = content[:abs_s] + new_string + content[abs_e:]
            line_start = content.rfind('\n', 0, abs_s) + 1
            line_end = content.find('\n', abs_e)
            if line_end == -1:
                line_end = len(content)
            return await _apply_edit(
                resolved, content, new_content, file_path, project_path,
                context_line=f"¶{paragraph_index} | {content[line_start:line_end]}",
            )
        if status == "multi":
            return ToolResult(
                success=False,
                error=f"¶{paragraph_index} 段内找到 {result} 处匹配，old_string 在该段内必须唯一。请扩大 old_string（带上前后文）使匹配唯一。",
            )
        return ToolResult(
            success=False,
            error=f"¶{paragraph_index} 段内未找到匹配（已尝试忽略空白差异）。段落原文：\n{p_text[:300]}\n请核对后用段内原文重试。",
        )

    if not old_string:
        return ToolResult(success=False, error="old_string 参数为必需（或传 paragraph_index 省略 old_string 整段替换该段）")

    # 🔥 防无效替换：old == new 说明 LLM 参数重复/占位复制
    if old_string == new_string:
        return ToolResult(
            success=False,
            error="old_string 与 new_string 内容完全相同，修改无效果。"
                  "请提供不同的 new_string；若文本无需修改，请不要调用本工具。",
        )

    # 查找 old_string
    count = content.count(old_string)
    if count == 0:
        # 方案A：空白归一化降级匹配——LLM 给的 old_string 中空行/空格/全角空格
        # 与磁盘不一致（read_file 截断记忆/脑补）时，按 token 流重新匹配原文。
        spans = _fuzzy_spans(content, old_string)
        if len(spans) == 1:
            start, end, orig = spans[0]
            logger.info(f"🔧 edit_file 空白归一化匹配命中: {file_path}（old_string 空白与磁盘不一致）")
            new_content = content[:start] + new_string + content[end:]
            line_start = content.rfind('\n', 0, start) + 1
            line_end = content.find('\n', end)
            if line_end == -1:
                line_end = len(content)
            return await _apply_edit(
                resolved, content, new_content, file_path, project_path,
                context_line=content[line_start:line_end],
            )
        if len(spans) > 1:
            return ToolResult(
                success=False,
                error=f"忽略空白差异后找到 {len(spans)} 处匹配，old_string 必须唯一。请扩大 old_string 使匹配唯一，或改用含独特标点的 1-2 句短锚点。",
            )
        return ToolResult(
            success=False,
            error=f"未找到匹配的文本（已尝试忽略空白差异）。请用 read_file 确认文件内容；{_ANCHOR_HINT}",
        )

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
        "段落定位（编辑章节正文优先用）：read_file 输出章节时带 ¶N 段落号，传 paragraph_index=N 后——\n"
        "replace 的匹配域缩小到该段内（段内短锚点即唯一）；省略 old_string 整段替换该段（new_string 为空则删除该段）；\n"
        "insert 免锚点直接在该段后插入新段落。\n"
        "old_string 必须唯一匹配；空白字符（空格/空行）与磁盘不完全一致时会自动归一化匹配，"
        "但 old_string 越长越容易多处匹配，建议用含独特标点（句号/逗号/引号）的 1-2 句短锚点。"
        "new_string 必须与 old_string 不同；若文本无需修改，请不要调用本工具。比 write_file 更高效、更安全。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(name="file_path", type=ParameterType.STRING,
                      description="文件路径，相对于项目根目录", required=True),
        ToolParameter(name="old_string", type=ParameterType.STRING,
                      description="replace=被替换的原始文本（精确匹配，配合 paragraph_index 可省略以整段替换）；insert=插入位置锚点", required=False),
        ToolParameter(name="new_string", type=ParameterType.STRING,
                      description="replace=替换后的新文本；insert=要插入的内容", required=False),
        ToolParameter(name="mode", type=ParameterType.STRING,
                      description="编辑模式: replace / insert / multi，默认 replace", required=False,
                      enum=["replace", "insert", "multi"]),
        ToolParameter(name="replacements", type=ParameterType.ARRAY,
                      description="multi 模式用：替换对列表 [{'old_string':'...','new_string':'...'}, ...]",
                      required=False, items={"type": "object"}),
        ToolParameter(name="paragraph_index", type=ParameterType.INTEGER,
                      description="段落号 ¶N（read_file 章节输出中标注）。replace=匹配域缩小到该段内；insert=免锚点在该段后插入新段落",
                      required=False),
    ],
    function=_edit_file_fn,
)


# ==================== create_chapter ====================

async def _create_chapter_fn(
    title: str = "",
    content: str = "",
    at_order: Optional[int] = None,
) -> ToolResult:
    """新建章节：领编号 → 按「编号+标题」投影文件名 → 落进顺序表，三个动作一次做完。

    为什么要有这个工具（而不是 write_file 直接写文件）：章节的三件事都不在正文里 ——
    编号由 chapters.json 单调发放（永不复用）、文件名是 (编号, 标题) 的投影、
    显示顺序是顺序表的数组位置。让写入方自己拼，历史上真出过两种事故：
    为"排在第 1 章之前的序章"写 chapter_00000.md（编号非法 → 索引认不出 → 内容永久隐身），
    以及数号数到已有章节上（write_file 的 replace 模式会把那一章整篇覆盖）。
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not title or not title.strip():
        return ToolResult(success=False, error="title 参数为必需（会成为 H1 与文件名投影）")

    order: Optional[int] = None
    if at_order is not None:
        try:
            order = int(at_order)
        except (TypeError, ValueError):
            return ToolResult(success=False, error=f"at_order 必须是整数（1-based 显示位置）: {at_order!r}")

    body = content or ""
    first_line = body.lstrip("\n").split("\n", 1)[0].strip() if body.strip() else ""
    if first_line.startswith("# "):
        return ToolResult(
            success=False,
            error="content 只要正文，标题行由 title 参数生成（这里不收两个 H1）。"
                  "请去掉正文开头的 `# ...` 行后重试。",
        )

    from app.services.chapter.chapter_store import ChapterNameCollision, ChapterStore

    try:
        entry = ChapterStore(project_path).create(title.strip(), body, at_order=order)
    except ChapterNameCollision as e:
        return ToolResult(success=False, error=f"建章失败：{e}")
    except Exception as e:
        logger.error(f"create_chapter 执行失败: {e}")
        return ToolResult(success=False, error=f"建章失败: {e}")

    if body.strip():
        try:
            from app.novel_services.data.story_state import schedule_auto_update

            schedule_auto_update(project_path, entry.chapter_no, entry.path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"⚠️ 自动记账调度失败（不影响建章）: {e}")

    return ToolResult(
        success=True,
        data={
            "chapter_id": entry.chapter_id,
            "chapter_no": entry.chapter_no,
            "order": entry.order,
            "file_path": str(entry.path.relative_to(project_path)),
            "word_count": entry.word_count,
        },
        message=(
            f"✅ 已创建 {entry.chapter_id}（第{entry.order}章「{entry.title}」，"
            f"{entry.word_count}字）；改正文用 write_file/edit_file 配这个路径"
        ),
    )


create_chapter_tool = Tool(
    name="create_chapter",
    description=(
        "新建章节的唯一入口。发号、生成文件名、进顺序表三件事都在这里做完，"
        "所以**不要**用 write_file 在 chapters/ 下凭空造一个 chapter_xxxxx.md —— "
        "编号得自己数（会数出 0，也会撞上已有章节被整篇覆盖），文件名得自己拼（投影规则你拿不到）。\n"
        "at_order 是 1-based 的显示位置：不传就追加到末尾；传 1 就插到最前面（写序章/楔子用）。"
        "返回的 chapter_id 从此固定，改名挪序都不变，后续 read_file / extract_chapter_l1 都用它。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(name="title", type=ParameterType.STRING,
                      description="章节标题（会成为正文 H1 与文件名里的投影）", required=True),
        ToolParameter(name="content", type=ParameterType.STRING,
                      description="正文（不含标题行）。留空则建一章空壳，之后用 edit_file 填", required=False),
        ToolParameter(name="at_order", type=ParameterType.INTEGER,
                      description="插入到第几章（1-based）；不传追加到末尾。越界按首/尾夹取", required=False),
    ],
    function=_create_chapter_fn,
)
