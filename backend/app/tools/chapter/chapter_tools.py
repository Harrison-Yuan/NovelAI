"""
章节写入/回滚工具 - Supervisor 直写

注册为 Supervisor 可调用的工具：
- write_chapter: 写入章节内容（自动备份 + create/update）
- rollback_chapter: 回滚章节到历史版本
"""

from pathlib import Path
from typing import Optional

from app.tools.base import Tool, ToolParameter, ToolResult, ParameterType
from app.tools.registry import get_tool_registry
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.novel_services.data.chapter_writer import ChapterWriter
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


def _extract_title_from_content(content: str, chapter_id: str) -> tuple:
    """从 AI 生成的内容中自动提取章节标题，并返回清理后的正文
    
    匹配规则（按优先级）：
    1. 第X章 标题名 → 提取"标题名"
    2. # 标题名 （markdown一级标题）→ 提取"标题名"
    3. 第X章 标题名 后可能紧跟的 markdown 标题 → 同时移除
    
    Returns:
        (extracted_title, cleaned_content)
        如果未匹配到标题，返回 ("", original_content)
    """
    import re
    
    lines = content.split('\n')
    extracted_title = ""
    lines_to_remove = set()
    
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        
        # 🔥 匹配 "第X章 标题名" 或 "第X章：标题名"
        chapter_match = re.match(
            r'^第\s*[\d一二三四五六七八九十百千零]+\s*章\s*[：:\s]\s*(.+)$',
            stripped
        )
        if chapter_match:
            extracted_title = chapter_match.group(1).strip()
            lines_to_remove.add(i)
            logger.info(f"📖 从内容中提取标题: '{extracted_title}'（第{i+1}行）")
            break
        
        # 🔥 匹配 "# 标题名"（markdown 一级标题）
        md_match = re.match(r'^#\s+(.+)$', stripped)
        if md_match:
            extracted_title = md_match.group(1).strip()
            # 如果 markdown 标题本身包含 "第X章"，进一步提取纯标题
            inner_match = re.match(
                r'^第\s*[\d一二三四五六七八九十百千零]+\s*章\s*[：:\s]\s*(.+)$',
                extracted_title
            )
            if inner_match:
                extracted_title = inner_match.group(1).strip()
            lines_to_remove.add(i)
            logger.info(f"📖 从 markdown 标题提取: '{extracted_title}'（第{i+1}行）")
            break
        
        # 只检查前5行，避免误匹配正文
        if i >= 4:
            break
    
    if lines_to_remove:
        # 移除标题行，并清理标题后的空行
        cleaned_lines = [line for i, line in enumerate(lines) if i not in lines_to_remove]
        # 去掉开头的空行
        while cleaned_lines and not cleaned_lines[0].strip():
            cleaned_lines.pop(0)
        cleaned_content = '\n'.join(cleaned_lines)
    else:
        cleaned_content = content
    
    return extracted_title, cleaned_content


async def _write_chapter_fn(
    chapter_id: str,
    content: str,
    title: str = "",
) -> ToolResult:
    """写入章节内容（自动备份 + 智能 create/update）
    
    内部流程：
    1. 自动从内容中提取标题（避免标题写入正文导致重复）
    2. 如果文件已存在 → 先备份旧版本 → update
    3. 如果文件不存在 → 直接 create
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(
            success=False,
            error="项目未打开，无法写入章节"
        )

    chapters_dir = project_path / "chapters"
    chapter_file = chapters_dir / f"{chapter_id}.md"

    # 🔥 [Harness] 路径沙盒校验（Path Sandbox）
    # 不依赖 chapter_id 格式，通过 resolve() 解析绝对路径后
    # 检查最终路径是否在 chapters/ 目录边界内，防止路径穿越攻击。
    try:
        resolved_file = chapter_file.resolve()
        resolved_chapters_dir = chapters_dir.resolve()
        if not str(resolved_file).startswith(str(resolved_chapters_dir) + "/"):
            logger.error(
                f"❌ [PathSandbox] 路径越界拒绝: chapter_id={chapter_id!r} "
                f"→ {resolved_file} 超出 {resolved_chapters_dir}"
            )
            return ToolResult(
                success=False,
                error=f"[PathSandbox] 非法路径：chapter_id {chapter_id!r} 解析后超出项目 chapters/ 目录边界。"
            )
    except Exception as path_err:
        return ToolResult(success=False, error=f"路径解析失败: {path_err}")
    
    version_mgr = ChapterVersionManager(project_path)
    writer = ChapterWriter()
    
    # 🔥 自动提取标题，并从内容中移除标题行
    extracted_title, cleaned_content = _extract_title_from_content(content, chapter_id)
    if extracted_title:
        logger.info(f"📖 标题提取结果: '{extracted_title}'，正文 {len(cleaned_content)} 字")
    
    # 确定最终标题：优先使用显式传入的 title，其次提取的，最后默认
    final_title = title or extracted_title or f"第{_extract_chapter_number(chapter_id)}章"
    
    try:
        version_info = None
        
        if chapter_file.exists():
            # 文件已存在 → 备份旧版本 → update（带标题更新）
            old_content = chapter_file.read_text(encoding="utf-8")
            version_info = version_mgr.save_version(
                chapter_id=chapter_id,
                content=old_content,
                source="pre_write_backup"
            )
            
            success = writer.update_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                content=cleaned_content,
                mode="replace",
                new_title=final_title if extracted_title else None
            )
        else:
            # 文件不存在 → create
            success = writer.create_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                title=final_title,
                content=cleaned_content
            )
        
        if success:
            backup_msg = f"（旧版本备份为 v{version_info['version']}）" if version_info else "（新建章节）"
            msg = f"✅ 已写入 {chapter_id}，标题「{final_title}」，{len(cleaned_content)} 字{backup_msg}"
            logger.info(msg)
            return ToolResult(
                success=True,
                message=msg,
                data={
                    "chapter_id": chapter_id,
                    "title": final_title,
                    "word_count": len(cleaned_content),
                    "backup_version": version_info["version"] if version_info else None,
                    "action": "update" if chapter_file.exists() else "create",
                }
            )
        else:
            return ToolResult(
                success=False,
                error=f"写入 {chapter_id} 失败，请检查文件权限或路径"
            )
    
    except Exception as e:
        logger.error(f"❌ write_chapter 异常: {e}", exc_info=True)
        return ToolResult(success=False, error=f"写入异常: {str(e)}")


async def _rollback_chapter_fn(
    chapter_id: str,
    version: int = 0,
) -> ToolResult:
    """回滚章节到历史版本"""
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(
            success=False,
            error="项目未打开，无法回滚"
        )
    
    version_mgr = ChapterVersionManager(project_path)
    writer = ChapterWriter()
    chapters_dir = project_path / "chapters"
    
    try:
        # version=0 表示回滚到上一版本
        target_version = version if version > 0 else None
        
        # 获取可用版本列表
        versions = version_mgr.list_versions(chapter_id)
        if not versions:
            return ToolResult(
                success=False,
                error=f"{chapter_id} 没有历史版本，无法回滚"
            )
        
        # 执行回滚
        content = version_mgr.rollback(chapter_id, target_version)
        if content is None:
            target_desc = f"v{target_version}" if target_version else "上一版本"
            return ToolResult(
                success=False,
                error=f"无法回滚 {chapter_id} 到 {target_desc}，版本不存在"
            )
        
        # 🔥 回滚前备份当前版本（让回滚操作可以再撤销）
        chapter_file = chapters_dir / f"{chapter_id}.md"
        if chapter_file.exists():
            try:
                current_content = chapter_file.read_text(encoding="utf-8")
                if current_content.strip():
                    version_mgr.save_version(
                        chapter_id=chapter_id,
                        content=current_content,
                        source="pre_rollback"
                    )
            except Exception as ve:
                logger.warning(f"⚠️ 回滚前版本备份失败（不影响回滚）: {ve}")
        
        # 写回文件
        chapter_file = chapters_dir / f"{chapter_id}.md"
        if chapter_file.exists():
            success = writer.update_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                content=content,
                mode="replace"
            )
        else:
            # 文件被删除的情况，重新创建
            success = writer.create_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                title=f"第{_extract_chapter_number(chapter_id)}章",
                content=content
            )
        
        if success:
            actual_version = target_version or (versions[-2]["version"] if len(versions) >= 2 else versions[-1]["version"])
            msg = f"✅ 已回滚 {chapter_id} 至 v{actual_version}，{len(content)} 字"
            logger.info(msg)
            return ToolResult(
                success=True,
                message=msg,
                data={
                    "chapter_id": chapter_id,
                    "restored_version": actual_version,
                    "word_count": len(content),
                }
            )
        else:
            return ToolResult(success=False, error=f"回滚 {chapter_id} 写入失败")
    
    except Exception as e:
        logger.error(f"❌ rollback_chapter 异常: {e}", exc_info=True)
        return ToolResult(success=False, error=f"回滚异常: {str(e)}")


def _extract_chapter_number(chapter_id: str) -> str:
    """从 chapter_00202 提取 '202'"""
    import re
    match = re.match(r'chapter_0*(\d+)', chapter_id)
    return match.group(1) if match else chapter_id


# ==================== 工具定义 ====================

write_chapter_tool = Tool(
    name="write_chapter",
    description="写入章节内容到文件。如果章节文件已存在则自动备份旧版本后更新；如果不存在则自动创建。",
    category="chapter",
    parameters=[
        ToolParameter(
            name="chapter_id",
            type=ParameterType.STRING,
            description="章节ID，格式如 chapter_00202",
            required=True
        ),
        ToolParameter(
            name="content",
            type=ParameterType.STRING,
            description="章节正文内容",
            required=True
        ),
        ToolParameter(
            name="title",
            type=ParameterType.STRING,
            description="章节标题（仅新建时使用，如 '第202章 标题'）",
            required=False
        ),
    ],
    function=_write_chapter_fn
)

rollback_chapter_tool = Tool(
    name="rollback_chapter",
    description="将章节回滚到历史版本。不指定版本号时回滚到上一个版本。",
    category="chapter",
    parameters=[
        ToolParameter(
            name="chapter_id",
            type=ParameterType.STRING,
            description="章节ID，格式如 chapter_00202",
            required=True
        ),
        ToolParameter(
            name="version",
            type=ParameterType.INTEGER,
            description="目标版本号（不填则回滚到上一版本）",
            required=False
        ),
    ],
    function=_rollback_chapter_fn
)


def register_chapter_tools():
    """注册章节工具到全局 ToolRegistry"""
    registry = get_tool_registry()
    registry.register(write_chapter_tool)
    registry.register(rollback_chapter_tool)
    logger.info("📝 已注册章节写入工具: write_chapter, rollback_chapter")
