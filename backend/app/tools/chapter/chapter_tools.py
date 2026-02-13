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
from app.novel_tools.data.chapter_version_manager import ChapterVersionManager
from app.novel_tools.data.chapter_writer import ChapterWriter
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


async def _write_chapter_fn(
    chapter_id: str,
    content: str,
    title: str = "",
) -> ToolResult:
    """写入章节内容（自动备份 + 智能 create/update）
    
    内部流程：
    1. 如果文件已存在 → 先备份旧版本 → update
    2. 如果文件不存在 → 直接 create
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(
            success=False,
            error="项目未打开，无法写入章节"
        )
    
    chapters_dir = project_path / "chapters"
    chapter_file = chapters_dir / f"{chapter_id}.md"
    
    version_mgr = ChapterVersionManager(project_path)
    writer = ChapterWriter()
    
    try:
        version_info = None
        
        if chapter_file.exists():
            # 文件已存在 → 备份旧版本 → update
            old_content = chapter_file.read_text(encoding="utf-8")
            version_info = version_mgr.save_version(
                chapter_id=chapter_id,
                content=old_content,
                source="pre_write_backup"
            )
            
            success = writer.update_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                content=content,
                mode="replace"
            )
        else:
            # 文件不存在 → create
            chapter_title = title or f"第{_extract_chapter_number(chapter_id)}章"
            success = writer.create_chapter(
                chapters_dir=chapters_dir,
                chapter_id=chapter_id,
                title=chapter_title,
                content=content
            )
        
        if success:
            backup_msg = f"（旧版本备份为 v{version_info['version']}）" if version_info else "（新建章节）"
            msg = f"✅ 已写入 {chapter_id}，{len(content)} 字{backup_msg}"
            logger.info(msg)
            return ToolResult(
                success=True,
                message=msg,
                data={
                    "chapter_id": chapter_id,
                    "word_count": len(content),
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
