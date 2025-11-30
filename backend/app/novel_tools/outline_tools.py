"""
大纲查询工具
提供查询作品大纲列表和单个大纲详情的功能
"""
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models import Outline, Work, User
from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="get_work_outlines",
    description="""获取指定作品的所有大纲列表（作品自己的大纲，不是模板）。

**重要区分**：
- 本工具：获取作品自己创建的大纲（用于实际写作）
- get_outline_templates：获取模板中心的模板（用于参考）

**使用场景**：
- 查看作品有哪些大纲版本："这部小说有几个大纲？"、"列出所有大纲"
- 对比不同版本："第一版和第二版大纲有什么区别？"
- 选择大纲："用哪个大纲来写？"

**返回数据**：
- 大纲ID、标题、总章节数、目标字数、叙事结构
- 创建和更新时间
- 不包含具体章节内容

**注意**：如果需要查看大纲的详细章节信息，请使用 get_outline_detail 工具。""",
    category="outline",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        }
    ]
)
async def get_work_outlines_tool(
    work_id: str,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取作品大纲列表工具"""
    try:
        result = get_work_outlines(db, user.id, work_id)
        
        if not result:
            return ToolResult(
                success=True,
                data=[],
                message=f"作品 {work_id} 暂无大纲"
            )
        
        return ToolResult(
            success=True,
            data=result,
            message=f"成功获取 {len(result)} 个大纲"
        )
        
    except Exception as e:
        logger.error(f"获取大纲列表失败: {str(e)}")
        return ToolResult(
            success=False,
            error=str(e),
            message="获取大纲列表失败"
        )


@tool(
    name="get_all_outlines",
    description="""获取用户所有大纲列表（包括系统模板和用户自建大纲）。

**重要说明**：
- 返回用户可见的所有大纲，包括系统模板和用户自己创建的大纲
- 通过 is_template 字段区分是否为系统模板
- 大纲是独立的，不绑定到具体作品

**使用场景**：
- 查看所有大纲："我有哪些大纲？"、"列出所有大纲"
- 统计数量："一共有多少个大纲？"
- 搜索大纲："找到包含'修仙'的大纲"

**返回数据**：
- 大纲ID、标题、是否为模板
- 分类、总章节数、目标字数、叙事结构
- 创建和更新时间

**与 get_outline_templates 的区别**：
- get_all_outlines：返回所有大纲（模板+自建）
- get_outline_templates：只返回系统模板""",
    category="outline",
    parameters=[]
)
async def get_all_outlines_tool(
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取用户所有大纲工具"""
    try:
        result = get_all_outlines(db, user.id)
        
        if not result:
            return ToolResult(
                success=True,
                data=[],
                message="暂无大纲"
            )
        
        return ToolResult(
            success=True,
            data=result,
            message=f"成功获取 {len(result)} 个大纲"
        )
        
    except Exception as e:
        logger.error(f"获取所有大纲失败: {str(e)}")
        return ToolResult(
            success=False,
            error=str(e),
            message="获取所有大纲失败"
        )


def get_all_outlines(
    db: Session,
    user_id: int
) -> List[Dict[str, Any]]:
    """
    获取用户所有大纲列表（包括系统模板和用户自建大纲）
    
    Args:
        db: 数据库会话
        user_id: 用户ID
        
    Returns:
        大纲列表，包含大纲基本信息和是否为模板的标识
    """
    try:
        # 查询用户的所有大纲
        outlines = db.query(Outline).filter(
            Outline.user_id == user_id
        ).order_by(Outline.updated_at.desc()).all()
        
        result = []
        for outline in outlines:
            context = outline.generation_context or {}
            structure = outline.structure or {}
            
            # 判断是否为系统模板
            is_template = 'source' in context
            
            result.append({
                "id": outline.id,
                "title": outline.title,
                "is_template": is_template,
                "source": context.get("source") if is_template else None,
                "category": context.get("category", "general"),
                "total_chapters": structure.get("total_chapters", 0),
                "target_word_count": structure.get("target_word_count", 0),
                "narrative_structure": structure.get("narrative_structure", ""),
                "created_at": outline.created_at.isoformat() if outline.created_at else None,
                "updated_at": outline.updated_at.isoformat() if outline.updated_at else None
            })
        
        logger.info(f"查询所有大纲成功: user_id={user_id}, count={len(result)}")
        return result
        
    except Exception as e:
        logger.error(f"查询所有大纲失败: user_id={user_id}, error={str(e)}")
        return []


def get_work_outlines(
    db: Session,
    user_id: int,
    work_id: str
) -> List[Dict[str, Any]]:
    """
    获取指定作品的所有大纲列表
    
    Args:
        db: 数据库会话
        user_id: 用户ID
        work_id: 作品ID
        
    Returns:
        大纲列表，包含每个大纲的基本信息
        
    Example:
        [
            {
                "id": 1,
                "title": "第一版大纲",
                "total_chapters": 100,
                "target_word_count": 300000,
                "narrative_structure": "三幕式",
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-01T00:00:00"
            }
        ]
    """
    try:
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        if not work:
            logger.warning(f"作品不存在或无权限: work_id={work_id}, user_id={user_id}")
            return []
        
        # 查询该作品的所有大纲
        outlines = db.query(Outline).filter(
            Outline.work_id == work_id,
            Outline.user_id == user_id
        ).order_by(Outline.created_at.desc()).all()
        
        result = []
        for outline in outlines:
            structure = outline.structure or {}
            result.append({
                "id": outline.id,
                "title": outline.title,
                "total_chapters": structure.get("total_chapters", 0),
                "target_word_count": structure.get("target_word_count", 0),
                "narrative_structure": structure.get("narrative_structure", ""),
                "created_at": outline.created_at.isoformat() if outline.created_at else None,
                "updated_at": outline.updated_at.isoformat() if outline.updated_at else None
            })
        
        logger.info(f"查询作品大纲列表成功: work_id={work_id}, count={len(result)}")
        return result
        
    except Exception as e:
        logger.error(f"查询作品大纲列表失败: work_id={work_id}, error={str(e)}")
        return []


@tool(
    name="get_outline_detail",
    description="""获取单个大纲的完整详情，包括所有章节信息。

**使用场景**：
- 查看大纲详情："第一版大纲的内容是什么？"、"莲花地图总纲的内容"
- 查看章节规划："这个大纲一共规划了多少章？"、"每章的概要是什么？"
- 分析大纲结构："这个大纲采用什么叙事结构？"、"目标字数是多少？"

**参数说明**：
- 可以通过 outline_id（大纲ID）查询
- 也可以通过 title（大纲标题）查询，支持模糊匹配

**返回数据**：
- 大纲基本信息（ID、标题、作品ID等）
- 完整的章节列表（每章的标题、概要、目标字数、备注）
- 叙事结构、总章节数、目标总字数
- 生成提示词和上下文

**注意**：这会返回完整的章节规划，数据量较大。如果只需要大纲列表，请使用 get_all_outlines 工具。""",
    category="outline",
    parameters=[
        {
            "name": "outline_id",
            "type": "integer",
            "description": "大纲ID（与title二选一）",
            "required": False
        },
        {
            "name": "title",
            "type": "string",
            "description": "大纲标题（与outline_id二选一，支持模糊匹配）",
            "required": False
        }
    ]
)
async def get_outline_detail_tool(
    outline_id: str = None,
    title: str = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取大纲详情工具"""
    try:
        # 如果提供了标题，先通过标题查找 outline_id
        if title and not outline_id:
            outlines = db.query(Outline).filter(
                Outline.user_id == user.id,
                Outline.title.contains(title)
            ).all()
            
            if not outlines:
                return ToolResult(
                    success=False,
                    error=f"未找到标题包含'{title}'的大纲",
                    message=f"未找到标题包含'{title}'的大纲。您可能需要先创建或导入这个大纲。"
                )
            
            if len(outlines) > 1:
                # 多个匹配，返回列表让用户选择
                outline_list = [{"id": o.id, "title": o.title} for o in outlines]
                return ToolResult(
                    success=False,
                    error=f"找到多个匹配的大纲，请指定更精确的标题",
                    data={"outlines": outline_list},
                    message=f"找到 {len(outlines)} 个匹配的大纲，请指定更精确的标题"
                )
            
            outline_id = outlines[0].id
            logger.info(f"通过标题'{title}'找到大纲 ID: {outline_id}")
        
        if not outline_id:
            return ToolResult(
                success=False,
                error="必须提供 outline_id 或 title 参数",
                message="必须提供大纲ID或标题"
            )
        
        result = get_outline_detail(db, user.id, outline_id)
        
        if not result:
            return ToolResult(
                success=False,
                error="大纲不存在或无权限访问",
                message=f"未找到大纲 ID: {outline_id}"
            )
        
        chapter_count = len(result.get("structure", {}).get("chapters", []))
        
        return ToolResult(
            success=True,
            data=result,
            message=f"成功获取大纲详情，包含 {chapter_count} 个章节"
        )
        
    except Exception as e:
        logger.error(f"获取大纲详情失败: {str(e)}")
        return ToolResult(
            success=False,
            error=str(e),
            message="获取大纲详情失败"
        )


def get_outline_detail(
    db: Session,
    user_id: int,
    outline_id: str
) -> Optional[Dict[str, Any]]:
    """
    获取单个大纲的完整详情，包括所有章节信息
    
    Args:
        db: 数据库会话
        user_id: 用户ID
        outline_id: 大纲ID
        
    Returns:
        大纲详情，包含完整的章节列表和所有信息
        
    Example:
        {
            "id": 1,
            "title": "第一版大纲",
            "work_id": "ABC123",
            "work_title": "我的小说",
            "structure": {
                "total_chapters": 100,
                "target_word_count": 300000,
                "narrative_structure": "三幕式",
                "chapters": [
                    {
                        "chapter_number": 1,
                        "title": "第一章 开端",
                        "summary": "主角登场...",
                        "word_count_target": 3000,
                        "notes": "注意节奏"
                    }
                ]
            },
            "generation_prompt": "生成提示词",
            "created_at": "2024-01-01T00:00:00",
            "updated_at": "2024-01-01T00:00:00"
        }
    """
    try:
        # 查询大纲并验证所有权
        outline = db.query(Outline).filter(
            Outline.id == outline_id,
            Outline.user_id == user_id
        ).first()
        
        if not outline:
            logger.warning(f"大纲不存在或无权限: outline_id={outline_id}, user_id={user_id}")
            return None
        
        # 获取作品信息
        work = db.query(Work).filter(Work.id == outline.work_id).first()
        work_title = work.title if work else ""
        
        # 构建返回数据
        result = {
            "id": outline.id,
            "title": outline.title,
            "work_id": outline.work_id,
            "work_title": work_title,
            "structure": outline.structure or {},
            "generation_prompt": outline.generation_prompt,
            "generation_context": outline.generation_context or {},
            "created_at": outline.created_at.isoformat() if outline.created_at else None,
            "updated_at": outline.updated_at.isoformat() if outline.updated_at else None
        }
        
        logger.info(f"查询大纲详情成功: outline_id={outline_id}")
        return result
        
    except Exception as e:
        logger.error(f"查询大纲详情失败: outline_id={outline_id}, error={str(e)}")
        return None


@tool(
    name="search_outline_chapters",
    description="""在大纲中搜索章节。

**使用场景**：
- 关键词搜索："大纲中哪些章节提到了'战斗'？"、"找出所有关于主角的章节"
- 范围查询："第10到20章的内容是什么？"、"前三章的规划"
- 组合搜索："第一卷中提到'反派'的章节"

**搜索方式**：
- 关键词：在章节标题和概要中搜索
- 章节范围：指定起始和结束章节号

**返回数据**：
- 匹配的章节列表（章节号、标题、概要、目标字数、备注）

**注意**：如果不提供任何搜索条件，将返回所有章节。""",
    category="outline",
    parameters=[
        {
            "name": "outline_id",
            "type": "integer",
            "description": "大纲ID",
            "required": True
        },
        {
            "name": "keyword",
            "type": "string",
            "description": "搜索关键词（可选）",
            "required": False
        },
        {
            "name": "start_chapter",
            "type": "integer",
            "description": "起始章节号（可选，与end_chapter配合使用）",
            "required": False
        },
        {
            "name": "end_chapter",
            "type": "integer",
            "description": "结束章节号（可选，与start_chapter配合使用）",
            "required": False
        }
    ]
)
async def search_outline_chapters_tool(
    outline_id: str,
    keyword: Optional[str] = None,
    start_chapter: Optional[int] = None,
    end_chapter: Optional[int] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """搜索大纲章节工具"""
    try:
        # 构建章节范围
        chapter_range = None
        if start_chapter is not None and end_chapter is not None:
            chapter_range = (start_chapter, end_chapter)
        
        result = search_outline_chapters(
            db, user.id, outline_id, keyword, chapter_range
        )
        
        if not result:
            search_desc = []
            if keyword:
                search_desc.append(f"关键词'{keyword}'")
            if chapter_range:
                search_desc.append(f"章节范围{chapter_range[0]}-{chapter_range[1]}")
            
            message = f"未找到匹配的章节"
            if search_desc:
                message += f"（{', '.join(search_desc)}）"
            
            return ToolResult(
                success=True,
                data=[],
                message=message
            )
        
        return ToolResult(
            success=True,
            data=result,
            message=f"找到 {len(result)} 个匹配的章节"
        )
        
    except Exception as e:
        logger.error(f"搜索大纲章节失败: {str(e)}")
        return ToolResult(
            success=False,
            error=str(e),
            message="搜索大纲章节失败"
        )


def search_outline_chapters(
    db: Session,
    user_id: int,
    outline_id: str,
    keyword: Optional[str] = None,
    chapter_range: Optional[tuple] = None
) -> List[Dict[str, Any]]:
    """
    搜索大纲中的章节
    
    Args:
        db: 数据库会话
        user_id: 用户ID
        outline_id: 大纲ID
        keyword: 搜索关键词（在标题和概要中搜索）
        chapter_range: 章节范围，如 (1, 10) 表示第1到第10章
        
    Returns:
        匹配的章节列表
        
    Example:
        [
            {
                "chapter_number": 1,
                "title": "第一章 开端",
                "summary": "主角登场...",
                "word_count_target": 3000,
                "notes": "注意节奏"
            }
        ]
    """
    try:
        # 获取大纲详情
        outline = db.query(Outline).filter(
            Outline.id == outline_id,
            Outline.user_id == user_id
        ).first()
        
        if not outline:
            logger.warning(f"大纲不存在或无权限: outline_id={outline_id}, user_id={user_id}")
            return []
        
        structure = outline.structure or {}
        chapters = structure.get("chapters", [])
        
        # 过滤章节
        result = []
        for chapter in chapters:
            # 章节范围过滤
            if chapter_range:
                chapter_num = chapter.get("chapter_number", 0)
                if not (chapter_range[0] <= chapter_num <= chapter_range[1]):
                    continue
            
            # 关键词过滤
            if keyword:
                title = chapter.get("title", "")
                summary = chapter.get("summary", "")
                if keyword.lower() not in title.lower() and keyword.lower() not in summary.lower():
                    continue
            
            result.append(chapter)
        
        logger.info(f"搜索大纲章节成功: outline_id={outline_id}, count={len(result)}")
        return result
        
    except Exception as e:
        logger.error(f"搜索大纲章节失败: outline_id={outline_id}, error={str(e)}")
        return []


@tool(
    name="get_outline_templates",
    description="""获取系统模板库中的大纲模板列表（不是作品的大纲）。

**重要说明**：
- 这是系统提供的通用模板库，供所有用户参考使用
- 模板是独立的，不属于任何具体作品
- 用户可以基于模板创建自己作品的大纲

**与其他工具的区别**：
- get_all_outlines：获取用户创建的所有大纲（用于写作的实际大纲）
- get_work_outlines：获取指定作品的大纲（作品专属）
- get_outline_templates：获取系统模板库的模板（通用参考）

**使用场景**：
- 查看模板库："有哪些大纲模板？"、"模板中心有多少模板？"
- 选择模板："有没有玄幻类的大纲模板？"、"推荐一个适合新手的模板"
- 了解模板："这个模板适合什么类型的小说？"

**返回数据**：
- 模板ID、名称、描述
- 分类（general/detailed/opening）、作者、来源
- 使用次数、是否包含思维导图

**注意**：返回的是模板列表，如需查看具体模板的详细内容，请使用 get_outline_detail 工具。""",
    category="outline",
    parameters=[
        {
            "name": "category",
            "type": "string",
            "description": "模板分类（可选）：general-总纲模板, detailed-细纲模板, opening-开头模板",
            "required": False
        }
    ]
)
async def get_outline_templates_tool(
    category: str = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取大纲模板列表工具"""
    try:
        from app.core.settings import DATABASE_TYPE
        
        # 兼容 SQLite 和 PostgreSQL
        if DATABASE_TYPE == "sqlite":
            # SQLite: 获取所有大纲，然后在 Python 中过滤
            all_outlines = db.query(Outline).filter(
                Outline.user_id == user.id
            ).order_by(Outline.id).all()
            # 过滤出包含 'source' 字段的模板
            outlines = [o for o in all_outlines if o.generation_context and 'source' in o.generation_context]
        else:
            # PostgreSQL: 使用 JSONB 操作符
            from sqlalchemy import cast
            from sqlalchemy.dialects.postgresql import JSONB
            query = db.query(Outline).filter(
                Outline.user_id == user.id,
                cast(Outline.generation_context, JSONB).op('?')('source')
            )
            outlines = query.order_by(Outline.id).all()
        
        # 转换为工具返回格式
        templates = []
        for outline in outlines:
            context = outline.generation_context or {}
            template_category = context.get("category", "general")
            
            # 如果指定了分类，进行过滤
            if category and template_category != category:
                continue
            
            templates.append({
                "id": outline.id,
                "name": outline.title,
                "description": outline.generation_prompt or "",
                "category": template_category,
                "author": context.get("author", "阅文创作"),
                "source": context.get("source", "unknown"),
                "usageCount": context.get("usage_count", 0),
                "hasMindMap": bool(context.get("mindmap"))
            })
        
        logger.info(f"获取大纲模板成功: count={len(templates)}, category={category}")
        
        # 构建详细的返回消息
        if len(templates) == 0:
            message = "模板中心暂无大纲模板"
        else:
            message = f"模板中心共有 {len(templates)} 个大纲模板可供选择"
            if category:
                message += f"（分类：{category}）"
            
            # 列出模板名称
            template_names = [t["name"] for t in templates[:5]]  # 最多显示5个
            message += "，包括：" + "、".join(template_names)
            if len(templates) > 5:
                message += f" 等{len(templates)}个模板"
        
        return ToolResult(
            success=True,
            data=templates,
            message=message
        )
        
    except Exception as e:
        logger.error(f"获取大纲模板失败: error={str(e)}")
        return ToolResult(
            success=False,
            error=str(e),
            message="获取大纲模板失败"
        )


@tool(
    name="get_outline_template_detail",
    description="""获取大纲模板库中某个模板的详细信息。

**与 get_outline_detail 的区别**：
- get_outline_detail：获取用户创建的大纲详情（用于写作的实际大纲）
- get_outline_template_detail：获取模板库中的模板详情（用于参考的模板）

**使用场景**：
- 查看模板详情："这个模板的具体内容是什么？"
- 了解模板结构："模板包含哪些章节？"
- 查看思维导图："模板的思维导图是怎样的？"
- 参考模板创建大纲："用这个模板创建一个新大纲"

**返回数据**：
- 模板的完整信息（ID、名称、描述、分类等）
- 大纲结构（章节列表、字数目标等）
- 思维导图数据（如果有）
- 生成提示词和上下文

**注意**：返回的是单个模板的完整详情，包含所有可用信息。""",
    category="outline",
    parameters=[
        {
            "name": "template_id",
            "type": "string",
            "description": "模板ID（6位字符串）",
            "required": True
        }
    ]
)
async def get_outline_template_detail_tool(
    template_id: str,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取大纲模板详情工具"""
    try:
        from app.models import Work
        
        # 查找"大纲模板库"作品
        template_work = db.query(Work).filter(
            Work.user_id == user.id,
            Work.work_name == "大纲模板库"
        ).first()
        
        if not template_work:
            return ToolResult(
                success=False,
                error="模板库不存在",
                message="未找到大纲模板库"
            )
        
        # 查询指定模板
        outline = db.query(Outline).filter(
            Outline.id == template_id,
            Outline.work_id == template_work.id,
            Outline.user_id == user.id
        ).first()
        
        if not outline:
            return ToolResult(
                success=False,
                error="模板不存在",
                message=f"未找到ID为 {template_id} 的模板"
            )
        
        # 提取模板数据
        context = outline.generation_context or {}
        mindmap = context.get("mindmap")
        
        template_detail = {
            "id": outline.id,
            "name": outline.title,
            "description": outline.generation_prompt or "",
            "category": context.get("category", "general"),
            "author": context.get("author", "阅文创作"),
            "source": context.get("source", "yuewen"),
            "usageCount": context.get("usage_count", 0),
            "structure": outline.structure,
            "mindMap": mindmap,
            "generationPrompt": outline.generation_prompt,
            "generationContext": outline.generation_context
        }
        
        logger.info(f"获取模板详情成功: template_id={template_id}")
        
        return ToolResult(
            success=True,
            data=template_detail,
            message=f"成功获取模板：{outline.title}"
        )
        
    except Exception as e:
        logger.error(f"获取模板详情失败: template_id={template_id}, error={str(e)}")
        return ToolResult(
            success=False,
            error=str(e),
            message="获取模板详情失败"
        )
