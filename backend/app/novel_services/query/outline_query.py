"""大纲查询服务 - 纯业务逻辑，无IO操作"""

from typing import List, Dict, Optional, Any
from sqlalchemy.orm import Session
from app.novel_services.data.outline_reader import OutlineReader
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class OutlineQueryService:
    """大纲查询服务
    
    职责：
    - 组合 data 层的数据
    - 实现业务逻辑
    - 格式化输出
    - 不直接进行IO操作
    """
    
    def __init__(self, user_id: int):
        """初始化
        
        Args:
            user_id: 用户ID
        """
        self.user_id = user_id
    
    def get_all_outlines(self, db: Session) -> List[Dict[str, Any]]:
        """获取用户所有大纲列表
        
        Args:
            db: 数据库会话
            
        Returns:
            格式化的大纲列表
        """
        outlines = OutlineReader.get_outlines_by_user(db, self.user_id)
        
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
        
        logger.info(f"获取所有大纲成功: count={len(result)}")
        return result
    
    def get_work_outlines(self, db: Session, work_id: str) -> List[Dict[str, Any]]:
        """获取作品的所有大纲列表
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            
        Returns:
            格式化的大纲列表
        """
        # 验证作品所有权
        work = OutlineReader.get_work_by_id(db, work_id, self.user_id)
        if not work:
            logger.warning(f"作品不存在或无权限: work_id={work_id}")
            return []
        
        outlines = OutlineReader.get_outlines_by_work(db, work_id, self.user_id)
        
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
        
        logger.info(f"获取作品大纲成功: work_id={work_id}, count={len(result)}")
        return result
    
    def get_outline_detail(self, db: Session, outline_id: str) -> Optional[Dict[str, Any]]:
        """获取大纲详情
        
        Args:
            db: 数据库会话
            outline_id: 大纲ID
            
        Returns:
            格式化的大纲详情，不存在返回 None
        """
        outline = OutlineReader.get_outline_by_id(db, outline_id, self.user_id)
        if not outline:
            return None
        
        # 获取作品信息
        work = None
        work_title = ""
        if outline.work_id:
            work = OutlineReader.get_work_by_id(db, outline.work_id, self.user_id)
            work_title = work.title if work else ""
        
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
        
        logger.info(f"获取大纲详情成功: outline_id={outline_id}")
        return result
    
    def get_outline_by_title(self, db: Session, title: str) -> Optional[Dict[str, Any]]:
        """通过标题查询大纲
        
        Args:
            db: 数据库会话
            title: 大纲标题（模糊匹配）
            
        Returns:
            如果找到唯一匹配，返回大纲详情
            如果找到多个匹配，返回 {"multiple": True, "outlines": [...]}
            如果未找到，返回 None
        """
        outlines = OutlineReader.get_outlines_by_title(db, title, self.user_id)
        
        if not outlines:
            return None
        
        if len(outlines) > 1:
            # 多个匹配，返回列表让用户选择
            outline_list = [{"id": o.id, "title": o.title} for o in outlines]
            return {
                "multiple": True,
                "outlines": outline_list,
                "count": len(outlines)
            }
        
        # 唯一匹配，返回详情
        return self.get_outline_detail(db, outlines[0].id)
    
    def search_outline_chapters(
        self,
        db: Session,
        outline_id: str,
        keyword: Optional[str] = None,
        chapter_range: Optional[tuple] = None
    ) -> List[Dict[str, Any]]:
        """搜索大纲章节
        
        Args:
            db: 数据库会话
            outline_id: 大纲ID
            keyword: 搜索关键词
            chapter_range: 章节范围，如 (1, 10)
            
        Returns:
            匹配的章节列表
        """
        outline = OutlineReader.get_outline_by_id(db, outline_id, self.user_id)
        if not outline:
            logger.warning(f"大纲不存在: outline_id={outline_id}")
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
    
    def get_outline_templates(self, db: Session, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取大纲模板列表
        
        Args:
            db: 数据库会话
            category: 模板分类（可选）
            
        Returns:
            格式化的模板列表
        """
        outlines = OutlineReader.get_template_outlines(db, self.user_id, category)
        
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
                "author": context.get("author", "在线平台"),
                "source": context.get("source", "unknown"),
                "usageCount": context.get("usage_count", 0),
                "hasMindMap": bool(context.get("mindmap"))
            })
        
        logger.info(f"获取大纲模板成功: count={len(templates)}, category={category}")
        return templates
    
    def get_template_detail(self, db: Session, template_id: str) -> Optional[Dict[str, Any]]:
        """获取模板详情
        
        Args:
            db: 数据库会话
            template_id: 模板ID
            
        Returns:
            格式化的模板详情，不存在返回 None
        """
        # 查找"大纲模板库"作品
        template_work = OutlineReader.get_work_by_name(db, "大纲模板库", self.user_id)
        if not template_work:
            logger.warning("模板库不存在")
            return None
        
        # 查询指定模板
        outline = OutlineReader.get_outline_by_id(db, template_id, self.user_id)
        if not outline or outline.work_id != template_work.id:
            logger.warning(f"模板不存在: template_id={template_id}")
            return None
        
        # 提取模板数据
        context = outline.generation_context or {}
        mindmap = context.get("mindmap")
        
        template_detail = {
            "id": outline.id,
            "name": outline.title,
            "description": outline.generation_prompt or "",
            "category": context.get("category", "general"),
            "author": context.get("author", "在线平台"),
            "source": context.get("source", "yuewen"),
            "usageCount": context.get("usage_count", 0),
            "structure": outline.structure,
            "mindMap": mindmap,
            "generationPrompt": outline.generation_prompt,
            "generationContext": outline.generation_context
        }
        
        logger.info(f"获取模板详情成功: template_id={template_id}")
        return template_detail
    
    def format_template_list_message(self, templates: List[Dict]) -> str:
        """格式化模板列表消息
        
        Args:
            templates: 模板列表
            
        Returns:
            格式化的消息
        """
        if not templates:
            return "模板中心暂无大纲模板"
        
        message = f"模板中心共有 {len(templates)} 个大纲模板可供选择"
        
        # 列出模板名称
        template_names = [t["name"] for t in templates[:5]]  # 最多显示5个
        message += "，包括：" + "、".join(template_names)
        if len(templates) > 5:
            message += f" 等{len(templates)}个模板"
        
        return message
