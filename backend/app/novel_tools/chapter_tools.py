"""
本地化章节工具
使用 project_context 操作本地文件，替代数据库操作
"""

from typing import Optional, Dict, Any, List
from pathlib import Path
from pydantic import BaseModel, Field
import json
import re

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message

logger = get_logger(__name__)


# ==================== Pydantic 模型 ====================

class MoveChapterParams(BaseModel):
    """移动章节参数"""
    chapter_id: str = Field(..., description="章节ID")
    new_order: int = Field(..., ge=1, description="新的章节序号（从1开始）")


class GenerateContentParams(BaseModel):
    """生成内容参数"""
    chapter_id: str = Field(..., description="章节ID")
    content_type: str = Field(default="full", description="内容类型：full（完整章节）、dialogue（对话）、description（描述）")
    target_word_count: int = Field(default=2000, ge=100, le=10000, description="目标字数")
    requirements: Optional[str] = Field(None, description="生成要求")
    context: Optional[str] = Field(None, description="上下文信息")


# ==================== 工具函数 ====================

def extract_chapter_number(title: str) -> Optional[int]:
    """
    从章节标题提取序号
    
    支持格式：
    - 第X章
    - 第X话
    - Chapter X
    - X章
    - 序章、楔子等特殊章节返回 0
    
    Args:
        title: 章节标题
        
    Returns:
        章节序号，如果无法提取则返回 None
    """
    if not title:
        return None
    
    # 特殊章节（序章、楔子等）
    special_chapters = ['序章', '楔子', '引子', '序言', '前言', 'prologue']
    for special in special_chapters:
        if special in title.lower():
            return 0
    
    # 正则匹配章节序号
    patterns = [
        r'第(\d+)章',
        r'第(\d+)话',
        r'Chapter\s*(\d+)',
        r'chapter\s*(\d+)',
        r'(\d+)章',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, title, re.IGNORECASE)
        if match:
            return int(match.group(1))
    
    return None

@tool(
    name="get_chapter_tree",
    description="""获取作品的完整章节树结构（包含所有卷和章节的元数据，但不包含内容）。

**使用场景**：
- 查看整体结构："这本小说有多少章？"、"列出所有章节"、"目录是什么？"
- 批量统计："总共写了多少字？"、"哪些章节还没写？"、"第二卷有几章？"
- 导航概览："章节安排是怎样的？"、"给我看看大纲"
- 多章对比："哪一卷最长？"、"找出所有空章节"

**返回数据**：
- 章节标题、ID、顺序、字数、所属卷
- 不包含章节内容（content）

**注意**：如果需要查看具体章节的内容，请使用 get_chapter_content 工具。""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID（当前打开的项目会自动使用）",
            "required": False
        }
    ],
    require_extractable=True  # 🔥 强制要求返回 extractable_values
)
async def get_chapter_tree_tool(
    work_id: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """获取章节树结构工具（本地版本）"""
    try:
        # 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="项目未打开，请先打开一个本地项目"
            )
        
        # 获取项目配置
        config = project_context.get_config()
        current_work_id = config.get("work_id")
        work_name = config.get("work_name")
        volumes = config.get("volumes", [])
        
        logger.info(f"Getting chapter tree: work_id={current_work_id}")
        
        # 读取所有章节文件
        chapters_dir = project_context.get_chapters_dir()
        if not chapters_dir or not chapters_dir.exists():
            return ToolResult(
                success=True,
                data={
                    "work_id": current_work_id,
                    "work_title": work_name,
                    "total_volumes": 0,
                    "total_chapters": 0,
                    "volumes": []
                },
                message=f"📚 作品：{work_name}\n📖 暂无章节"
            )
        
        # 读取所有章节
        all_chapters = []
        for chapter_file in sorted(chapters_dir.glob("chapter_*.md")):
            try:
                # 从文件名提取信息
                filename = chapter_file.stem
                parts = filename.split("_", 2)
                
                if len(parts) >= 2:
                    order = int(parts[1])
                else:
                    continue
                
                # 读取文件内容
                with open(chapter_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 提取标题
                lines = content.split('\n')
                title = "未命名章节"
                actual_content = content
                
                if lines and lines[0].startswith('# '):
                    title = lines[0][2:].strip()
                    actual_content = '\n'.join(lines[2:]) if len(lines) > 2 else ''
                
                # 计算字数
                word_count = len(actual_content.strip())
                
                all_chapters.append({
                    "chapter_id": filename,
                    "title": title,
                    "order": order,
                    "word_count": word_count,
                    "has_content": bool(actual_content.strip()),
                    "volume_id": None  # 稍后分配
                })
            
            except Exception as e:
                logger.error(f"读取章节文件失败: {chapter_file}, {e}")
                continue
        
        # 按章节标题序号排序（优先），文件序号作为备选
        for ch in all_chapters:
            ch_num = extract_chapter_number(ch["title"])
            # 如果能提取到章节序号，使用章节序号；否则使用文件序号
            ch["chapter_number"] = ch_num if ch_num is not None else ch["order"]
        
        # 按 chapter_number 排序
        all_chapters.sort(key=lambda x: x["chapter_number"])
        
        # 构建章节树
        tree = {
            "work_id": current_work_id,
            "work_title": work_name,
            "total_volumes": len(volumes),
            "volumes": []
        }
        
        # 如果有卷，按卷组织章节
        if volumes:
            for volume in volumes:
                volume_chapters = [ch for ch in all_chapters if ch.get("volume_id") == volume["id"]]
                
                tree["volumes"].append({
                    "volume_id": volume["id"],
                    "title": volume["title"],
                    "order": volume["order"],
                    "chapter_count": len(volume_chapters),
                    "chapters": volume_chapters
                })
        else:
            # 没有卷，所有章节放在默认卷中
            tree["volumes"].append({
                "volume_id": None,
                "title": "正文",
                "order": 1,
                "chapter_count": len(all_chapters),
                "chapters": all_chapters
            })
        
        tree["total_chapters"] = len(all_chapters)
        
        # 生成可读的摘要
        summary_lines = [f"📚 作品：{work_name}"]
        summary_lines.append(f"📖 共 {len(volumes) if volumes else 1} 个卷，{len(all_chapters)} 个章节")
        summary_lines.append("")
        
        for vol in tree["volumes"]:
            summary_lines.append(f"卷 {vol['order']}: {vol['title']} ({vol['chapter_count']} 章)")
            for ch in vol["chapters"][:10]:  # 最多显示10章
                status = "✓" if ch["has_content"] else "○"
                summary_lines.append(f"  {status} 第 {ch['order']} 章: {ch['title']} ({ch['word_count']} 字)")
            if len(vol["chapters"]) > 10:
                summary_lines.append(f"  ... 还有 {len(vol['chapters']) - 10} 章")
        
        summary = "\n".join(summary_lines)
        
        logger.info(f"Chapter tree retrieved: {len(all_chapters)} chapters")
        
        return ToolResult(
            success=True,
            data=tree,
            message=summary,
            extractable_values={
                # 🔥 标注可被后续任务提取的值
                "LAST_CHAPTER_ORDER": len(all_chapters),
                "TOTAL_CHAPTERS": len(all_chapters),
                "FIRST_CHAPTER_ORDER": 1 if all_chapters else 0,
                "WORK_ID": current_work_id,
                "WORK_TITLE": work_name,
                "TOTAL_VOLUMES": len(volumes) if volumes else 1
            }
        )
        
    except Exception as e:
        logger.error(f"Get chapter tree failed: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"获取章节树失败: {str(e)}"
        )


@tool(
    name="get_chapter_content",
    description="""获取指定章节的完整内容（包含章节正文）。

**使用场景**：
- 查看具体内容："第一章写了什么？"、"序章的内容是什么？"、"最新章节写了啥？"
- 内容分析："分析第三章的人物关系"、"第五章的情节合理吗？"
- 续写参考："根据上一章内容继续写"、"接着第二章的剧情发展"
- 内容修改："修改第二章的开头"、"优化第一章的描写"

**查询方式**：
1. 使用 chapter_id（最精确，推荐）
2. 使用 chapter_order（全书第几章）

**返回数据**：
- 章节完整内容（content）
- 章节元数据（标题、字数等）

**注意**：
- 一次只能查询一个章节
- 如需查看多个章节或整体结构，请使用 get_chapter_tree 工具""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID（当前打开的项目会自动使用）",
            "required": False
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID（如 chapter_001）",
            "required": False
        },
        {
            "name": "chapter_order",
            "type": "integer",
            "description": "章节序号（全书第几章，从1开始）",
            "required": False
        }
    ],
    require_extractable=True  # 🔥 强制要求返回 extractable_values
)
async def get_chapter_content_tool(
    work_id: Optional[str] = None,
    chapter_id: Optional[str] = None,
    chapter_order: Optional[int] = None,
    **kwargs
) -> ToolResult:
    """获取章节内容工具（本地版本）"""
    from app.novel_tools.tool_standards import ErrorStandard, ToolResultStandard
    
    try:
        # 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error=ErrorStandard.project_not_open()
            )
        
        chapters_dir = project_context.get_chapters_dir()
        if not chapters_dir or not chapters_dir.exists():
            return ToolResult(
                success=False,
                error="章节目录不存在"
            )
        
        # 查找章节文件
        chapter_file = None
        
        if chapter_id:
            # 使用 chapter_id
            chapter_file = chapters_dir / f"{chapter_id}.md"
            if not chapter_file.exists():
                return ToolResult(
                    success=False,
                    error=ErrorStandard.not_found("章节", chapter_id)
                )
        
        elif chapter_order is not None:
            # 使用 chapter_order
            pattern = f"chapter_{chapter_order:03d}_*.md"
            matches = list(chapters_dir.glob(pattern))
            
            if not matches:
                # 尝试没有标题的格式
                pattern = f"chapter_{chapter_order:03d}.md"
                matches = list(chapters_dir.glob(pattern))
            
            if matches:
                chapter_file = matches[0]
            else:
                return ToolResult(
                    success=False,
                    error=ErrorStandard.not_found("章节", f"第 {chapter_order} 章")
                )
        
        else:
            return ToolResult(
                success=False,
                error=ErrorStandard.invalid_parameter("chapter_id/chapter_order", "必须提供其中一个")
            )
        
        # 读取章节内容
        with open(chapter_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 解析章节
        lines = content.split('\n')
        title = "未命名章节"
        actual_content = content
        
        if lines and lines[0].startswith('# '):
            title = lines[0][2:].strip()
            actual_content = '\n'.join(lines[2:]) if len(lines) > 2 else ''
        
        word_count = len(actual_content.strip())
        
        # 从文件名提取 order
        filename = chapter_file.stem
        parts = filename.split("_", 2)
        order = int(parts[1]) if len(parts) >= 2 else 0
        
        # 获取项目信息
        config = project_context.get_config()
        work_id = config.get("work_id")
        work_name = config.get("work_name")
        
        logger.info(f"Chapter retrieved: {filename}, word_count={word_count}")
        
        # 使用统一的消息格式
        message = ToolResultStandard.format_success_message(
            emoji="📖",
            action="成功获取",
            resource_type="章节",
            resource_name=title,
            details={"字数": f"{word_count} 字", "顺序": f"第 {order} 章"}
        )
        
        # 添加内容预览
        if actual_content:
            preview = actual_content[:200] + "..." if len(actual_content) > 200 else actual_content
            message += f"\n\n内容预览：\n{preview}"
        else:
            message += "\n\n⚠️ 该章节暂无内容"
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": filename,
                "title": title,
                "content": actual_content,
                "word_count": word_count,
                "order": order,
                "work_id": work_id,
                "work_title": work_name
            },
            message=message,
            extractable_values={
                # 🔥 标注可被后续任务提取的值
                "CHAPTER_ID": filename,
                "CHAPTER_ORDER": order,
                "CHAPTER_TITLE": title,
                "WORD_COUNT": word_count,
                "WORK_ID": work_id,
                "WORK_TITLE": work_name
            }
        )
        
    except Exception as e:
        logger.error(f"Get chapter content failed: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=ErrorStandard.operation_failed("获取章节内容", str(e))
        )


@tool(
    name="create_chapter",
    description="""创建新章节。

**使用场景**：
- 创建新章节："创建第一章"
- 添加章节："添加序章"

**参数**：
- title: 章节标题
- content: 章节内容（可选）

**注意**：
- 新章节会自动分配序号
- 序号基于现有章节数量""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID（当前打开的项目会自动使用）",
            "required": False
        },
        {
            "name": "title",
            "type": "string",
            "description": "章节标题",
            "required": True
        },
        {
            "name": "content",
            "type": "string",
            "description": "章节内容（可选）",
            "required": False
        }
    ],
    require_extractable=True
)
async def create_chapter_tool(
    title: str,
    work_id: Optional[str] = None,
    content: str = "",
    **kwargs
) -> ToolResult:
    """创建章节工具（本地版本）"""
    from app.novel_tools.tool_standards import ErrorStandard, ToolResultStandard
    
    try:
        # 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error=ErrorStandard.project_not_open()
            )
        
        chapters_dir = project_context.get_chapters_dir()
        if not chapters_dir:
            return ToolResult(
                success=False,
                error="章节目录不存在"
            )
        
        chapters_dir.mkdir(parents=True, exist_ok=True)
        
        # 🔥 从标题提取章节序号
        ch_num = extract_chapter_number(title)
        
        if ch_num is not None:
            # 用户指定了章节序号（如"第50章"）
            next_order = ch_num
            logger.info(f"从标题提取到章节序号: {next_order}")
        else:
            # 用户没有指定序号（如"新章节"）
            # 扫描现有章节，找到最大序号 + 1
            existing_chapters = list(chapters_dir.glob("chapter_*.md"))
            max_order = 0
            
            for ch_file in existing_chapters:
                try:
                    with open(ch_file, 'r', encoding='utf-8') as f:
                        first_line = f.readline().strip()
                        ch_title = first_line[2:].strip() if first_line.startswith('# ') else ""
                    
                    num = extract_chapter_number(ch_title)
                    if num is not None and num > max_order:
                        max_order = num
                except Exception as e:
                    logger.warning(f"读取章节文件失败: {ch_file}, {e}")
                    continue
            
            next_order = max_order + 1
            logger.info(f"自动分配章节序号: {next_order} (最大序号: {max_order})")
        
        # 生成章节 ID
        safe_title = re.sub(r'[<>:"/\\|?*]', '_', title)
        chapter_id = f"chapter_{next_order:03d}_{safe_title}"
        
        # 创建章节文件
        chapter_file = chapters_dir / f"{chapter_id}.md"
        
        # 如果文件已存在，添加时间戳
        if chapter_file.exists():
            import time
            timestamp = int(time.time())
            chapter_id = f"chapter_{next_order:03d}_{safe_title}_{timestamp}"
            chapter_file = chapters_dir / f"{chapter_id}.md"
        
        # 写入内容
        with open(chapter_file, 'w', encoding='utf-8') as f:
            f.write(f"# {title}\n\n{content}")
        
        word_count = len(content.strip())
        
        # 获取项目信息
        config = project_context.get_config()
        work_id = config.get("work_id")
        work_name = config.get("work_name")
        
        logger.info(f"Chapter created: {chapter_id}, word_count={word_count}")
        
        message = ToolResultStandard.format_success_message(
            emoji="✅",
            action="成功创建",
            resource_type="章节",
            resource_name=title,
            details={"序号": f"第 {next_order} 章", "字数": f"{word_count} 字"}
        )
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter_id,
                "title": title,
                "content": content,
                "order": next_order,
                "word_count": word_count,
                "work_id": work_id,
                "work_title": work_name
            },
            message=message,
            extractable_values={
                "CHAPTER_ID": chapter_id,
                "CHAPTER_ORDER": next_order,
                "CHAPTER_TITLE": title,
                "WORD_COUNT": word_count,
                "WORK_ID": work_id,
                "WORK_TITLE": work_name
            }
        )
        
    except Exception as e:
        logger.error(f"Create chapter failed: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"创建章节失败: {str(e)}"
        )


@tool(
    name="update_chapter_content",
    description="""更新章节内容。

**使用场景**：
- 修改章节内容："修改第一章的开头"
- 替换内容："用新内容替换第二章"

**参数**：
- chapter_id: 章节ID
- content: 新的章节内容
- mode: 更新模式（replace=替换全部，append=追加）

**注意**：
- 更新后会自动重新计算字数""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID（当前打开的项目会自动使用）",
            "required": False
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID",
            "required": True
        },
        {
            "name": "content",
            "type": "string",
            "description": "新的章节内容",
            "required": True
        },
        {
            "name": "mode",
            "type": "string",
            "description": "更新模式：replace（替换）或 append（追加）",
            "required": False
        }
    ],
    require_extractable=True
)
async def update_chapter_content_tool(
    chapter_id: str,
    content: str,
    work_id: Optional[str] = None,
    mode: str = "replace",
    **kwargs
) -> ToolResult:
    """更新章节内容工具（本地版本）"""
    from app.novel_tools.tool_standards import ErrorStandard, ToolResultStandard
    
    try:
        # 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error=ErrorStandard.project_not_open()
            )
        
        chapters_dir = project_context.get_chapters_dir()
        if not chapters_dir:
            return ToolResult(
                success=False,
                error="章节目录不存在"
            )
        
        chapter_file = chapters_dir / f"{chapter_id}.md"
        
        if not chapter_file.exists():
            return ToolResult(
                success=False,
                error=ErrorStandard.not_found("章节文件", chapter_id)
            )
        
        # 读取现有内容以获取标题
        with open(chapter_file, 'r', encoding='utf-8') as f:
            lines = f.read().split('\n')
        
        title = "未命名章节"
        if lines and lines[0].startswith('# '):
            title = lines[0][2:].strip()
        
        # 根据模式更新内容
        if mode == "append":
            # 追加模式：读取现有内容并追加
            existing_content = '\n'.join(lines[2:]) if len(lines) > 2 else ''
            new_content = existing_content + "\n\n" + content
        else:
            # 替换模式
            new_content = content
        
        # 写入文件
        with open(chapter_file, 'w', encoding='utf-8') as f:
            f.write(f"# {title}\n\n{new_content}")
        
        word_count = len(new_content.strip())
        
        # 从文件名提取 order
        parts = chapter_id.split("_", 2)
        order = int(parts[1]) if len(parts) >= 2 else 0
        
        # 获取项目信息
        config = project_context.get_config()
        work_id = config.get("work_id")
        work_name = config.get("work_name")
        
        logger.info(f"Chapter updated: {chapter_id}, word_count={word_count}, mode={mode}")
        
        message = ToolResultStandard.format_success_message(
            emoji="✅",
            action="已更新",
            resource_type="章节",
            resource_name=title,
            details={"当前字数": f"{word_count} 字", "模式": mode}
        )
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter_id,
                "title": title,
                "word_count": word_count,
                "mode": mode,
                "order": order,
                "work_id": work_id,
                "work_title": work_name
            },
            message=message,
            extractable_values={
                "CHAPTER_ID": chapter_id,
                "CHAPTER_ORDER": order,
                "CHAPTER_TITLE": title,
                "WORD_COUNT": word_count,
                "WORK_ID": work_id,
                "WORK_TITLE": work_name
            }
        )
        
    except Exception as e:
        logger.error(f"Update chapter content failed: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"更新章节内容失败: {str(e)}"
        )


@tool(
    name="delete_chapter",
    description="""删除章节。

**使用场景**：
- 删除指定章节："删除第六章"

**参数**：
- chapter_id: 章节ID

**注意**：
- 删除操作不可恢复，请谨慎使用""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID（当前打开的项目会自动使用）",
            "required": False
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID",
            "required": True
        }
    ],
    require_extractable=True
)
async def delete_chapter_tool(
    chapter_id: str,
    work_id: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """删除章节工具（本地版本）"""
    from app.novel_tools.tool_standards import ErrorStandard, ToolResultStandard
    
    try:
        # 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error=ErrorStandard.project_not_open()
            )
        
        chapters_dir = project_context.get_chapters_dir()
        if not chapters_dir:
            return ToolResult(
                success=False,
                error="章节目录不存在"
            )
        
        chapter_file = chapters_dir / f"{chapter_id}.md"
        
        if not chapter_file.exists():
            return ToolResult(
                success=False,
                error=ErrorStandard.not_found("章节文件", chapter_id)
            )
        
        # 读取标题和序号
        with open(chapter_file, 'r', encoding='utf-8') as f:
            first_line = f.readline().strip()
        
        title = "未命名章节"
        if first_line.startswith('# '):
            title = first_line[2:].strip()
        
        # 🔥 从标题提取序号
        order = extract_chapter_number(title)
        if order is None:
            # 如果无法从标题提取，使用文件名
            parts = chapter_id.split("_", 2)
            order = int(parts[1]) if len(parts) >= 2 else 0
            logger.info(f"从文件名提取序号: {order}")
        else:
            logger.info(f"从标题提取序号: {order}")
        
        # 获取项目信息
        config = project_context.get_config()
        work_id = config.get("work_id")
        work_name = config.get("work_name")
        
        # 删除文件
        chapter_file.unlink()
        
        logger.info(f"Chapter deleted: {chapter_id}")
        
        message = ToolResultStandard.format_success_message(
            emoji="✅",
            action="已删除",
            resource_type="章节",
            resource_name=title,
            details={}
        )
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter_id,
                "title": title,
                "order": order,
                "work_id": work_id,
                "work_title": work_name
            },
            message=message,
            extractable_values={
                "DELETED_CHAPTER_ID": chapter_id,
                "DELETED_CHAPTER_TITLE": title,
                "DELETED_CHAPTER_ORDER": order,
                "WORK_ID": work_id,
                "WORK_TITLE": work_name
            }
        )
        
    except Exception as e:
        logger.error(f"Delete chapter failed: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"删除章节失败: {str(e)}"
        )


@tool(
    name="move_chapter",
    description="""移动章节到新位置（调整章节顺序）。

**使用场景**：
- 调整章节顺序："把第三章移到第一章前面"
- 重新排列："把序章移到最后"

**参数**：
- chapter_id: 章节ID
- new_order: 新的序号（从1开始）

**注意**：
- 移动后会自动重命名文件
- 其他章节序号会自动调整""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID（当前打开的项目会自动使用）",
            "required": False
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID",
            "required": True
        },
        {
            "name": "new_order",
            "type": "integer",
            "description": "新的章节序号（从1开始）",
            "required": True
        }
    ]
)
async def move_chapter_tool(
    chapter_id: str,
    new_order: int,
    work_id: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """移动章节工具（本地版本）"""
    try:
        # 验证参数
        params = MoveChapterParams(chapter_id=chapter_id, new_order=new_order)
        
        # 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="项目未打开，请先打开一个本地项目"
            )
        
        chapters_dir = project_context.get_chapters_dir()
        if not chapters_dir:
            return ToolResult(
                success=False,
                error="章节目录不存在"
            )
        
        # 获取所有章节
        all_chapters = []
        for chapter_file in sorted(chapters_dir.glob("chapter_*.md")):
            filename = chapter_file.stem
            parts = filename.split("_", 2)
            if len(parts) >= 2:
                order = int(parts[1])
                all_chapters.append({
                    "file": chapter_file,
                    "filename": filename,
                    "order": order
                })
        
        # 找到要移动的章节
        target_chapter = None
        for ch in all_chapters:
            if ch["filename"] == chapter_id:
                target_chapter = ch
                break
        
        if not target_chapter:
            return ToolResult(
                success=False,
                error=f"未找到章节: {chapter_id}"
            )
        
        old_order = target_chapter["order"]
        
        if old_order == new_order:
            return ToolResult(
                success=True,
                message=f"章节已在第 {new_order} 位，无需移动"
            )
        
        # 重命名文件以调整顺序
        old_file = target_chapter["file"]
        parts = target_chapter["filename"].split("_", 2)
        title_part = parts[2] if len(parts) > 2 else ""
        
        new_filename = f"chapter_{new_order:03d}_{title_part}" if title_part else f"chapter_{new_order:03d}"
        new_file = chapters_dir / f"{new_filename}.md"
        
        # 移动文件
        old_file.rename(new_file)
        
        logger.info(f"Chapter moved: {chapter_id} from order {old_order} to {new_order}")
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": new_filename,
                "old_order": old_order,
                "new_order": new_order
            },
            message=f"✅ 章节已从第 {old_order} 位移动到第 {new_order} 位"
        )
        
    except Exception as e:
        logger.error(f"Move chapter failed: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"移动章节失败: {str(e)}"
        )


@tool(
    name="generate_chapter_content",
    description="""使用 LLM 生成章节内容。

**使用场景**：
- 生成完整章节："帮我写第一章"
- 生成对话："生成主角和配角的对话"
- 生成描述："描写战斗场景"

**参数**：
- chapter_id: 章节ID
- content_type: 内容类型（full/dialogue/description）
- target_word_count: 目标字数（默认2000）
- requirements: 生成要求（可选）
- context: 上下文信息（可选）

**注意**：
- 生成的内容会直接保存到章节文件
- 使用 mode="append" 可以追加内容""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID（当前打开的项目会自动使用）",
            "required": False
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID",
            "required": True
        },
        {
            "name": "content_type",
            "type": "string",
            "description": "内容类型：full（完整章节）、dialogue（对话）、description（描述）",
            "required": False
        },
        {
            "name": "target_word_count",
            "type": "integer",
            "description": "目标字数（100-10000）",
            "required": False
        },
        {
            "name": "requirements",
            "type": "string",
            "description": "生成要求（可选）",
            "required": False
        },
        {
            "name": "context",
            "type": "string",
            "description": "上下文信息（可选）",
            "required": False
        }
    ]
)
async def generate_chapter_content_tool(
    chapter_id: str,
    work_id: Optional[str] = None,
    content_type: str = "full",
    target_word_count: int = 2000,
    requirements: Optional[str] = None,
    context: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """生成章节内容工具（本地版本）"""
    try:
        # 验证参数
        params = GenerateContentParams(
            chapter_id=chapter_id,
            content_type=content_type,
            target_word_count=target_word_count,
            requirements=requirements,
            context=context
        )
        
        # 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="项目未打开，请先打开一个本地项目"
            )
        
        # 获取项目配置
        config = project_context.get_config()
        work_name = config.get("work_name", "未命名作品")
        
        chapters_dir = project_context.get_chapters_dir()
        if not chapters_dir:
            return ToolResult(
                success=False,
                error="章节目录不存在"
            )
        
        chapter_file = chapters_dir / f"{chapter_id}.md"
        
        if not chapter_file.exists():
            return ToolResult(
                success=False,
                error=f"章节文件不存在: {chapter_id}.md"
            )
        
        # 读取章节信息
        with open(chapter_file, 'r', encoding='utf-8') as f:
            lines = f.read().split('\n')
        
        title = "未命名章节"
        if lines and lines[0].startswith('# '):
            title = lines[0][2:].strip()
        
        # 构建生成提示
        llm = get_llm_provider()
        
        # 根据内容类型构建不同的提示
        if content_type == "full":
            prompt = f"""请为小说《{work_name}》生成章节《{title}》的完整内容。

目标字数：{target_word_count} 字

{f'生成要求：{requirements}' if requirements else ''}
{f'上下文信息：{context}' if context else ''}

请直接输出章节内容，不要包含任何额外说明。"""
        
        elif content_type == "dialogue":
            prompt = f"""请为小说《{work_name}》的章节《{title}》生成对话内容。

目标字数：{target_word_count} 字

{f'生成要求：{requirements}' if requirements else ''}
{f'上下文信息：{context}' if context else ''}

请直接输出对话内容，不要包含任何额外说明。"""
        
        elif content_type == "description":
            prompt = f"""请为小说《{work_name}》的章节《{title}》生成场景描述。

目标字数：{target_word_count} 字

{f'生成要求：{requirements}' if requirements else ''}
{f'上下文信息：{context}' if context else ''}

请直接输出描述内容，不要包含任何额外说明。"""
        
        else:
            return ToolResult(
                success=False,
                error=f"不支持的内容类型: {content_type}"
            )
        
        # 调用 LLM 生成内容
        logger.info(f"Generating content for chapter: {chapter_id}, type: {content_type}, target: {target_word_count} words")
        
        messages = [Message(role="user", content=prompt)]
        generated_content = await llm.chat(messages)
        
        # 保存生成的内容
        with open(chapter_file, 'w', encoding='utf-8') as f:
            f.write(f"# {title}\n\n{generated_content}")
        
        word_count = len(generated_content.strip())
        
        logger.info(f"Content generated: {word_count} words")
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter_id,
                "title": title,
                "content_type": content_type,
                "word_count": word_count,
                "target_word_count": target_word_count
            },
            message=f"✅ 已生成{content_type}内容，共 {word_count} 字（目标 {target_word_count} 字）"
        )
        
    except Exception as e:
        logger.error(f"Generate content failed: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"生成内容失败: {str(e)}"
        )
