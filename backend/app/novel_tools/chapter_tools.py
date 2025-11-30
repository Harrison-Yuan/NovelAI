"""
章节管理工具集
提供章节和卷的读取、创建、编辑功能
"""

from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, Volume, Chapter, User
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message

logger = get_logger(__name__)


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
            "description": "作品ID",
            "required": True
        }
    ]
)
async def get_chapter_tree_tool(
    work_id: str,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取章节树结构工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型
        work_id = str(work_id)
        
        logger.info(f"Getting chapter tree: work_id={work_id}, user_id={user.id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user.id
        ).first()
        
        if not work:
            return ToolResult(
                success=False,
                error="作品不存在或无权访问"
            )
        
        # 获取所有卷（按顺序）
        volumes = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == user.id
        ).order_by(Volume.order).all()
        
        # 构建章节树
        tree = {
            "work_id": work_id,
            "work_title": work.work_name,
            "total_volumes": len(volumes),
            "volumes": []
        }
        
        total_chapters = 0
        
        for volume in volumes:
            # 获取该卷下的所有章节（按顺序）
            chapters = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.volume_id == volume.id,
                Chapter.user_id == user.id
            ).order_by(Chapter.order).all()
            
            total_chapters += len(chapters)
            
            volume_data = {
                "volume_id": volume.id,
                "title": volume.title,
                "order": volume.order,
                "chapter_count": len(chapters),
                "chapters": [
                    {
                        "chapter_id": ch.id,
                        "title": ch.title,
                        "order": ch.order,
                        "word_count": ch.word_count,
                        "has_content": bool(ch.content and len(ch.content) > 0)
                    }
                    for ch in chapters
                ]
            }
            
            tree["volumes"].append(volume_data)
        
        tree["total_chapters"] = total_chapters
        
        # 生成可读的摘要
        summary_lines = [f"📚 作品：{work.work_name}"]
        summary_lines.append(f"📖 共 {len(volumes)} 个卷，{total_chapters} 个章节")
        summary_lines.append("")
        
        for vol in tree["volumes"]:
            summary_lines.append(f"卷 {vol['order']}: {vol['title']} ({vol['chapter_count']} 章)")
            for ch in vol["chapters"]:
                status = "✓" if ch["has_content"] else "○"
                summary_lines.append(f"  {status} 第 {ch['order']} 章: {ch['title']} ({ch['word_count']} 字)")
        
        summary = "\n".join(summary_lines)
        
        logger.info(f"Chapter tree retrieved: {len(volumes)} volumes, {total_chapters} chapters")
        
        return ToolResult(
            success=True,
            data=tree,
            message=summary
        )
        
    except Exception as e:
        logger.error(f"Get chapter tree failed: {e}")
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

**查询方式**（按优先级）：
1. 使用 chapter_id（最精确，推荐）
2. 使用 absolute_order（全书第几章，如"第6章"指全书第6章）
3. 使用 volume_number + chapter_number（卷号+章节号，如"第2卷第1章"）
4. 使用 chapter_title（模糊匹配，兜底方案）

**示例**：
- 用户说"第六章" → absolute_order=6（全书第6章）
- 用户说"第二卷第一章" → volume_number=2, chapter_number=1
- 用户说"第一章"（默认第一卷） → volume_number=1, chapter_number=1
- 用户说"序章" → chapter_title="序章"

**返回数据**：
- 章节完整内容（content）
- 章节元数据（标题、字数、所属卷等）

**注意**：
- 一次只能查询一个章节
- 如需查看多个章节或整体结构，请使用 get_chapter_tree 工具""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID（最精确，优先使用）",
            "required": False
        },
        {
            "name": "absolute_order",
            "type": "integer",
            "description": "全书章节序号（如'第6章'指全书第6章，order=6）",
            "required": False
        },
        {
            "name": "volume_number",
            "type": "integer",
            "description": "卷号（第几卷，从1开始）",
            "required": False
        },
        {
            "name": "chapter_number",
            "type": "integer",
            "description": "章节号（卷内第几章，从1开始）",
            "required": False
        },
        {
            "name": "chapter_title",
            "type": "string",
            "description": "章节标题（模糊匹配，如'序章'等，兜底方案）",
            "required": False
        }
    ]
)
async def get_chapter_content_tool(
    work_id: str,
    chapter_id: Optional[str] = None,
    absolute_order: Optional[int] = None,
    volume_number: Optional[int] = None,
    chapter_number: Optional[int] = None,
    chapter_title: Optional[str] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """获取章节内容工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型
        work_id = str(work_id)
        
        logger.info(f"Getting chapter: work_id={work_id}, chapter_id={chapter_id}, chapter_title={chapter_title}, user_id={user.id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user.id
        ).first()
        
        if not work:
            return ToolResult(
                success=False,
                error="作品不存在或无权访问"
            )
        
        # 获取章节
        chapter = None
        
        # 策略1: 使用 chapter_id（最精确）
        if chapter_id:
            chapter = db.query(Chapter).filter(
                Chapter.id == chapter_id,
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).first()
            
            if not chapter:
                return ToolResult(
                    success=False,
                    error=f"未找到 ID 为 {chapter_id} 的章节"
                )
        
        # 策略2: 使用全书序号（如"第6章"）
        elif absolute_order is not None:
            chapter = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user.id,
                Chapter.order == absolute_order
            ).first()
            
            if not chapter:
                return ToolResult(
                    success=False,
                    error=f"未找到全书第 {absolute_order} 章"
                )
            
            logger.info(f"✅ 通过全书序号定位成功: 第{absolute_order}章 → '{chapter.title}'")
        
        # 策略3: 使用卷号+章节号（简单明确）
        elif volume_number is not None and chapter_number is not None:
            # 找到目标卷
            volume = db.query(Volume).filter(
                Volume.work_id == work_id,
                Volume.user_id == user.id,
                Volume.order == volume_number
            ).first()
            
            if not volume:
                return ToolResult(
                    success=False,
                    error=f"未找到第 {volume_number} 卷"
                )
            
            # 直接查询卷内第N章
            chapter = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.volume_id == volume.id,
                Chapter.user_id == user.id,
                Chapter.order_in_volume == chapter_number
            ).first()
            
            if not chapter:
                return ToolResult(
                    success=False,
                    error=f"第 {volume_number} 卷中未找到第 {chapter_number} 章"
                )
            
            logger.info(f"✅ 通过卷号+章节号定位成功: 第{volume_number}卷第{chapter_number}章 → '{chapter.title}'")
        
        # 策略3: 使用 chapter_title（模糊匹配，兜底）
        elif chapter_title:
            # 先尝试精确匹配
            chapter = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user.id,
                Chapter.title == chapter_title
            ).first()
            
            # 如果精确匹配失败，尝试模糊匹配
            if not chapter:
                logger.info(f"精确匹配失败，尝试模糊匹配章节标题: {chapter_title}")
                all_chapters = db.query(Chapter).filter(
                    Chapter.work_id == work_id,
                    Chapter.user_id == user.id
                ).all()
                
                # 中文数字转换
                chinese_nums = {
                    '一': '1', '二': '2', '三': '3', '四': '4', '五': '5',
                    '六': '6', '七': '7', '八': '8', '九': '9', '十': '10',
                    '十一': '11', '十二': '12', '十三': '13', '十四': '14', '十五': '15',
                    '十六': '16', '十七': '17', '十八': '18', '十九': '19', '二十': '20'
                }
                
                def normalize_title(t: str) -> str:
                    """标准化标题：中文数字转阿拉伯数字"""
                    for cn, num in chinese_nums.items():
                        t = t.replace(cn, num)
                    return t.lower().strip()
                
                normalized_input = normalize_title(chapter_title)
                
                # 尝试多种匹配方式
                for ch in all_chapters:
                    normalized_ch = normalize_title(ch.title)
                    
                    # 1. 包含匹配
                    if normalized_input in normalized_ch or normalized_ch in normalized_input:
                        chapter = ch
                        logger.info(f"✅ 包含匹配成功: '{chapter_title}' → '{ch.title}'")
                        break
                    
                    # 2. 数字转换后完全匹配
                    if normalized_input == normalized_ch:
                        chapter = ch
                        logger.info(f"✅ 标准化匹配成功: '{chapter_title}' → '{ch.title}'")
                        break
            
            if not chapter:
                # 提供相似章节建议
                all_chapters = db.query(Chapter).filter(
                    Chapter.work_id == work_id,
                    Chapter.user_id == user.id
                ).order_by(Chapter.order).all()
                
                if all_chapters:
                    suggestions = [f"《{ch.title}》" for ch in all_chapters[:5]]
                    return ToolResult(
                        success=False,
                        error=f"未找到标题为 '{chapter_title}' 的章节。\n\n可用的章节：{', '.join(suggestions)}"
                    )
                else:
                    return ToolResult(
                        success=False,
                        error="当前作品还没有章节"
                    )
        
        # 3. 都不提供，返回最新章节
        else:
            chapter = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).order_by(Chapter.updated_at.desc()).first()
            
            if not chapter:
                return ToolResult(
                    success=False,
                    error="当前作品还没有章节"
                )
        
        # 获取卷信息
        volume = None
        if chapter.volume_id:
            volume = db.query(Volume).filter(Volume.id == chapter.volume_id).first()
        
        content = chapter.content or ""
        word_count = chapter.word_count or 0
        
        logger.info(f"Chapter retrieved: id={chapter.id}, title={chapter.title}, word_count={word_count}")
        
        # 获取 NST 抽象（如果有）
        nst_abstract = None
        nst_summary = None
        try:
            from app.services.core.nst_unified_index import get_nst_unified_index
            nst_index = await get_nst_unified_index()
            nst = await nst_index.get_chapter_nst(chapter.id, user.id)
            
            if nst:
                from app.nst import NSTDecompiler
                decompiler = NSTDecompiler()
                
                # 使用紧凑格式作为摘要
                nst_summary = decompiler.decompile_to_text(nst, format="compact")
                
                # 完整的 NST 数据
                nst_abstract = {
                    "plot_point": nst.narrative_layer.plot_point,
                    "conflict": nst.narrative_layer.conflict,
                    "scene": nst.story_layer.scene,
                    "characters": nst.story_layer.characters,
                    "location": nst.story_layer.location,
                    "events": nst.key_elements.events,
                    "emotions": nst.key_elements.emotions,
                    "summary": nst.summary,
                    "keywords": nst.keywords
                }
                logger.info(f"✅ 已加载章节 NST 抽象")
        except Exception as e:
            logger.warning(f"获取 NST 抽象失败: {e}")
        
        # 构建可读的摘要信息
        summary_lines = [
            f"📖 章节：《{chapter.title}》",
            f"📊 字数：{word_count} 字",
        ]
        
        if volume:
            summary_lines.append(f"📚 所属卷：《{volume.title}》")
        
        summary_lines.append(f"📝 顺序：第 {chapter.order} 章")
        
        # 添加 NST 摘要
        if nst_summary:
            summary_lines.append(f"\n🎯 核心内容：{nst_summary}")
        
        # 如果有内容，显示内容预览
        if content:
            # 显示前200字作为预览
            preview = content[:200] + "..." if len(content) > 200 else content
            summary_lines.append(f"\n内容预览：\n{preview}")
            summary_lines.append(f"\n完整内容见下方 data.content 字段")
        else:
            summary_lines.append("\n⚠️ 该章节暂无内容")
        
        summary = "\n".join(summary_lines)
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter.id,
                "title": chapter.title,
                "content": content,
                "word_count": word_count,
                "volume_id": chapter.volume_id,
                "volume_title": volume.title if volume else None,
                "order": chapter.order,
                "created_at": chapter.created_at.isoformat() if chapter.created_at else None,
                "updated_at": chapter.updated_at.isoformat() if chapter.updated_at else None,
                "nst_abstract": nst_abstract  # NST 抽象数据
            },
            message=summary
        )
        
    except Exception as e:
        logger.error(f"Get chapter failed: {e}")
        return ToolResult(
            success=False,
            error=f"获取章节失败: {str(e)}"
        )



@tool(
    name="create_volumes_and_chapters",
    description="批量创建多个卷和章节（用于大纲生成）",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "volumes",
            "type": "array",
            "description": "卷和章节列表，格式: [{title: '卷标题', chapters: [{title: '章节标题', content: '章节内容'}]}]",
            "required": True
        },
        {
            "name": "preview_mode",
            "type": "boolean",
            "description": "是否为预览模式（不实际创建，只返回预览数据）",
            "required": False
        }
    ]
)
async def create_volumes_and_chapters_tool(
    work_id: str,
    volumes: List[Dict[str, Any]],
    preview_mode: bool = True,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """批量创建卷和章节工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型
        work_id = str(work_id)
        
        logger.info(f"Creating volumes and chapters: work_id={work_id}, volumes_count={len(volumes)}, preview_mode={preview_mode}, user_id={user.id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user.id
        ).first()
        
        if not work:
            return ToolResult(
                success=False,
                error="作品不存在或无权访问"
            )
        
        # 预览模式：只返回预览数据，不实际创建
        if preview_mode:
            total_chapters = sum(len(v.get('chapters', [])) for v in volumes)
            
            preview_volumes = []
            for volume_data in volumes:
                preview_volumes.append({
                    "title": volume_data.get('title', '未命名卷'),
                    "chapters": [
                        {
                            "title": ch.get('title', f'第{idx}章'),
                            "content": ch.get('content', '')
                        }
                        for idx, ch in enumerate(volume_data.get('chapters', []), 1)
                    ]
                })
            
            return ToolResult(
                success=True,
                data={
                    "volumes": preview_volumes,
                    "total_volumes": len(volumes),
                    "total_chapters": total_chapters,
                    "preview": True
                },
                message=f"预览：将创建 {len(volumes)} 个卷和 {total_chapters} 个章节",
                metadata={
                    "action": "create_volumes_and_chapters",
                    "requires_confirmation": True,
                    "preview_mode": True
                }
            )
        
        # 实际创建模式
        created_volumes = []
        created_chapters = []
        
        # 获取当前最大 order
        current_volume_order = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == user.id
        ).count()
        
        for volume_data in volumes:
            volume_title = volume_data.get('title', '未命名卷')
            chapters_data = volume_data.get('chapters', [])
            
            # 创建卷
            current_volume_order += 1
            volume = Volume(
                work_id=work_id,
                user_id=user.id,
                title=volume_title,
                order=current_volume_order
            )
            
            db.add(volume)
            db.flush()  # 获取 volume.id
            
            created_volumes.append({
                "volume_id": volume.id,
                "title": volume.title,
                "order": volume.order
            })
            
            # 创建章节（字数默认为0）
            for idx, chapter_data in enumerate(chapters_data, 1):
                chapter_title = chapter_data.get('title', f'第{idx}章')
                chapter_content = chapter_data.get('content', '')
                
                chapter = Chapter(
                    work_id=work_id,
                    volume_id=volume.id,
                    user_id=user.id,
                    title=chapter_title,
                    content=chapter_content,
                    word_count=0,
                    order=idx
                )
                
                db.add(chapter)
                
                created_chapters.append({
                    "chapter_id": chapter.id,
                    "title": chapter.title,
                    "volume_id": volume.id,
                    "volume_title": volume.title,
                    "word_count": chapter.word_count,
                    "order": chapter.order
                })
        
        db.commit()
        
        logger.info(f"Created {len(created_volumes)} volumes and {len(created_chapters)} chapters")
        
        return ToolResult(
            success=True,
            data={
                "volumes": created_volumes,
                "chapters": created_chapters,
                "total_volumes": len(created_volumes),
                "total_chapters": len(created_chapters)
            },
            message=f"成功创建 {len(created_volumes)} 个卷和 {len(created_chapters)} 个章节"
        )
        
    except Exception as e:
        logger.error(f"Create volumes and chapters failed: {e}")
        db.rollback()
        return ToolResult(
            success=False,
            error=f"批量创建失败: {str(e)}"
        )


@tool(
    name="delete_chapter",
    description="""删除单个章节（支持多种定位方式）。

**使用场景**：
- 删除指定章节："删除第六章"、"删除第二卷第一章"
- 删除错误章节："删除序章"

**定位方式**（按优先级）：
1. chapter_id（最精确）
2. absolute_order（全书第几章，如"第6章"）
3. volume_number + chapter_number（卷内定位）
4. chapter_title（标题匹配）

**示例**：
- "删除第六章" → absolute_order=6
- "删除第二卷第一章" → volume_number=2, chapter_number=1
- "删除序章" → chapter_title="序章"

**注意**：
- 删除后会自动重排序后续章节
- 删除操作不可恢复，请谨慎使用""",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "chapter_id",
            "type": "string",
            "description": "章节ID（最精确）",
            "required": False
        },
        {
            "name": "absolute_order",
            "type": "integer",
            "description": "全书章节序号（如'第6章'指全书第6章）",
            "required": False
        },
        {
            "name": "volume_number",
            "type": "integer",
            "description": "卷号（第几卷）",
            "required": False
        },
        {
            "name": "chapter_number",
            "type": "integer",
            "description": "章节号（卷内第几章）",
            "required": False
        },
        {
            "name": "chapter_title",
            "type": "string",
            "description": "章节标题（模糊匹配）",
            "required": False
        }
    ]
)
async def delete_chapter_tool(
    work_id: str,
    chapter_id: Optional[str] = None,
    absolute_order: Optional[int] = None,
    volume_number: Optional[int] = None,
    chapter_number: Optional[int] = None,
    chapter_title: Optional[str] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """删除单个章节工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="数据库连接或用户信息缺失"
            )
        
        # 验证作品存在
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user.id
        ).first()
        
        if not work:
            return ToolResult(
                success=False,
                error="作品不存在或无权访问"
            )
        
        # 使用 get_chapter_content_tool 的逻辑查找章节
        chapter = None
        
        logger.info(f"🔍 查找要删除的章节: work_id={work_id}, chapter_id={chapter_id}, absolute_order={absolute_order}, volume_number={volume_number}, chapter_number={chapter_number}, chapter_title={chapter_title}")
        
        # 策略1: 使用 chapter_id
        if chapter_id:
            chapter = db.query(Chapter).filter(
                Chapter.id == chapter_id,
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).first()
        
        # 策略2: 使用全书序号
        elif absolute_order is not None:
            chapter = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user.id,
                Chapter.order == absolute_order
            ).first()
            
            if chapter:
                logger.info(f"✅ 通过全书序号找到章节: order={absolute_order} → '{chapter.title}' (id={chapter.id})")
        
        # 策略3: 使用卷号+章节号
        elif volume_number is not None and chapter_number is not None:
            volume = db.query(Volume).filter(
                Volume.work_id == work_id,
                Volume.user_id == user.id,
                Volume.order == volume_number
            ).first()
            
            if volume:
                chapter = db.query(Chapter).filter(
                    Chapter.work_id == work_id,
                    Chapter.volume_id == volume.id,
                    Chapter.user_id == user.id,
                    Chapter.order_in_volume == chapter_number
                ).first()
        
        # 策略4: 使用标题
        elif chapter_title:
            chapter = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user.id,
                Chapter.title == chapter_title
            ).first()
        
        if not chapter:
            # 提供更详细的错误信息
            error_msg = "未找到要删除的章节。"
            
            # 查询当前作品的所有章节，提供建议
            all_chapters = db.query(Chapter).filter(
                Chapter.work_id == work_id,
                Chapter.user_id == user.id
            ).order_by(Chapter.order).all()
            
            if all_chapters:
                chapter_list = []
                for ch in all_chapters[:10]:  # 最多显示10个
                    chapter_list.append(f"第{ch.order}章《{ch.title}》")
                
                error_msg += f"\n\n当前作品共有 {len(all_chapters)} 个章节："
                error_msg += "\n" + "\n".join(chapter_list)
                if len(all_chapters) > 10:
                    error_msg += f"\n... 还有 {len(all_chapters) - 10} 个章节"
                
                # 显示查询条件
                if absolute_order is not None:
                    error_msg += f"\n\n查询条件：全书第 {absolute_order} 章"
                elif volume_number is not None and chapter_number is not None:
                    error_msg += f"\n\n查询条件：第 {volume_number} 卷第 {chapter_number} 章"
                elif chapter_title:
                    error_msg += f"\n\n查询条件：标题为 '{chapter_title}'"
            else:
                error_msg += "\n\n当前作品还没有任何章节。"
            
            return ToolResult(
                success=False,
                error=error_msg
            )
        
        # 保存章节信息
        deleted_title = chapter.title
        deleted_order = chapter.order
        deleted_order_in_volume = chapter.order_in_volume
        deleted_volume_id = chapter.volume_id
        
        # 删除章节
        db.delete(chapter)
        db.commit()
        
        # 重新排序（调用 API 中的辅助函数）
        from app.api.endpoints.chapters import reorder_all_chapters, reorder_chapters_in_volume
        
        reorder_all_chapters(db, work_id, user.id)
        if deleted_volume_id:
            reorder_chapters_in_volume(db, deleted_volume_id, user.id)
        
        logger.info(f"✅ 删除章节成功: '{deleted_title}' (order={deleted_order}, order_in_volume={deleted_order_in_volume})")
        
        return ToolResult(
            success=True,
            message=f"成功删除章节《{deleted_title}》，已自动重排序后续章节",
            data={
                "deleted_chapter": {
                    "title": deleted_title,
                    "order": deleted_order,
                    "order_in_volume": deleted_order_in_volume
                }
            }
        )
        
    except Exception as e:
        logger.error(f"删除章节失败: {e}")
        db.rollback()
        return ToolResult(
            success=False,
            error=f"删除章节失败: {str(e)}"
        )


@tool(
    name="update_chapter_content",
    description="更新章节内容（替换整个章节内容或追加内容）",
    category="chapter",
    parameters=[
        {
            "name": "work_id",
            "type": "string",
            "description": "作品ID",
            "required": True
        },
        {
            "name": "chapter_id",
            "type": "integer",
            "description": "章节ID",
            "required": True
        },
        {
            "name": "content",
            "type": "string",
            "description": "新内容",
            "required": True
        },
        {
            "name": "mode",
            "type": "string",
            "description": "更新模式: 'replace'(替换) 或 'append'(追加)，默认 'replace'",
            "required": False
        }
    ]
)
async def update_chapter_content_tool(
    work_id: str,
    chapter_id: str,
    content: str,
    mode: str = "replace",
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """更新章节内容工具"""
    try:
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        # 确保 work_id 是字符串类型
        work_id = str(work_id)
        
        logger.info(f"Updating chapter content: chapter_id={chapter_id}, mode={mode}, user_id={user.id}")
        
        # 验证章节所有权
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        ).first()
        
        if not chapter:
            return ToolResult(
                success=False,
                error="章节不存在或无权访问"
            )
        
        old_content = chapter.content or ""
        
        # 根据模式更新内容
        if mode == "append":
            new_content = old_content + content
        else:  # replace
            new_content = content
        
        chapter.content = new_content
        chapter.word_count = len(new_content)
        
        db.commit()
        db.refresh(chapter)
        
        logger.info(f"Chapter content updated: id={chapter.id}, word_count={chapter.word_count}")
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter.id,
                "title": chapter.title,
                "content": chapter.content,
                "word_count": chapter.word_count,
                "mode": mode,
                "old_word_count": len(old_content),
                "new_word_count": chapter.word_count
            },
            message=f"成功更新章节《{chapter.title}》内容，字数: {len(old_content)} → {chapter.word_count}",
            metadata={
                "action": "update_chapter_content",
                "edit_operation": {
                    "type": mode,
                    "chapter_id": chapter.id,
                    "old_content": old_content,
                    "new_content": new_content,
                    "confidence": 1.0
                }
            }
        )
        
    except Exception as e:
        logger.error(f"Update chapter content failed: {e}")
        db.rollback()
        return ToolResult(
            success=False,
            error=f"更新章节内容失败: {str(e)}"
        )


