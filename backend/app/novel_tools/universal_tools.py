"""
通用资源工具
参考 Cursor 设计理念：资源无关、参数驱动、高度通用
"""

import re
from typing import Optional, Dict, Any, List, Literal
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import (
    Work, Volume, Chapter, User, Character, 
    Outline, Material, WorkWorldBuilding
)
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message

logger = get_logger(__name__)


# ==================== 通用查询工具 ====================

@tool(
    name="get_resource_list",
    description="""获取资源列表 - 查询章节列表、角色列表、大纲等基础信息。

**重要**：此工具只返回列表和基本信息，不返回详细内容！

**支持的资源类型**：
- chapters: 章节和卷的树形结构（列表）
- characters: 角色列表
- outlines: 大纲模板列表
- materials: 素材列表
- worldbuilding: 世界观设定

**使用示例**：
1. 获取章节列表：get_resource_list(resource_type="chapters", work_id="abc123")
2. 获取角色列表：get_resource_list(resource_type="characters", work_id="abc123")
3. 获取大纲列表：get_resource_list(resource_type="outlines")

**不支持**：
- ❌ 查询章节详细内容 → 使用 query_chapter_content 或 KuzuDB 工具
- ❌ 查询关系、事件、矛盾 → 使用 KuzuDB 工具
"""
)
async def get_resource_list(
    resource_type: Literal[
        "chapters", "characters", "character_detail", "materials", "material_detail",
        "worldbuilding", "search"
    ],
    work_id: Optional[str] = None,
    resource_id: Optional[str] = None,
    query: Optional[str] = None,
    filters: Optional[Dict[str, Any]] = None,
    flatten: bool = False,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """通用资源查询"""
    try:
        if not db or not user:
            return ToolResult(success=False, error="缺少数据库会话或用户信息")
        
        # 路由到具体的查询函数
        if resource_type == "chapters":
            return await _query_chapters(db, user, work_id, flatten=flatten)
        elif resource_type == "chapter_content":
            return await _query_chapter_content(db, user, work_id, resource_id)
        elif resource_type == "chapter_characters":
            return await _query_chapter_characters(db, user, resource_id)
        elif resource_type == "outlines":
            return await _query_outlines(db, user, filters)
        elif resource_type == "outline_detail":
            return await _query_outline_detail(db, user, resource_id)
        elif resource_type == "characters":
            return await _query_characters(db, user, work_id, filters)
        elif resource_type == "character_detail":
            return await _query_character_detail(db, user, resource_id)
        elif resource_type == "materials":
            return await _query_materials(db, user, work_id, filters)
        elif resource_type == "material_detail":
            return await _query_material_detail(db, user, resource_id)
        elif resource_type == "worldbuilding":
            return await _query_worldbuilding(db, user, work_id)
        elif resource_type == "search":
            return await _search_all_resources(db, user, work_id, query)
        else:
            return ToolResult(success=False, error=f"不支持的资源类型: {resource_type}")
            
    except Exception as e:
        import traceback
        logger.error(f"查询资源失败: {e}\n{traceback.format_exc()}")
        return ToolResult(success=False, error=f"查询失败: {str(e)}")


# ==================== 通用修改工具 ====================

@tool(
    name="modify_resource",
    description="""通用资源修改工具 - 可修改任何类型的资源。

**支持的操作**：
- create: 创建新资源
- update: 更新现有资源
- delete: 删除资源
- move: 移动资源（调整顺序）

**支持的资源类型**：
- chapter: 章节
- volume: 卷
- character: 角色
- outline: 大纲
- material: 素材
- worldbuilding: 世界观设定

**使用示例**：
1. 创建角色：modify_resource(action="create", resource_type="character", work_id="abc", data={"name": "张三"})
2. 删除章节：modify_resource(action="delete", resource_type="chapter", resource_id="ch123")
3. 更新大纲：modify_resource(action="update", resource_type="outline", resource_id="ol456", data={"title": "新标题"})
"""
)
async def modify_resource_tool(
    action: Literal["create", "update", "delete", "move"],
    resource_type: Literal["chapter", "volume", "character", "outline", "material", "worldbuilding"],
    work_id: Optional[str] = None,
    resource_id: Optional[str] = None,
    data: Optional[Dict[str, Any]] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """通用资源修改"""
    try:
        if not db or not user:
            return ToolResult(success=False, error="缺少数据库会话或用户信息")
        
        # 路由到具体的修改函数
        if resource_type == "chapter":
            return await _modify_chapter(db, user, action, work_id, resource_id, data)
        elif resource_type == "volume":
            return await _modify_volume(db, user, action, work_id, resource_id, data)
        elif resource_type == "character":
            return await _modify_character(db, user, action, work_id, resource_id, data)
        elif resource_type == "outline":
            return await _modify_outline(db, user, action, resource_id, data)
        elif resource_type == "material":
            return await _modify_material(db, user, action, work_id, resource_id, data)
        elif resource_type == "worldbuilding":
            return await _modify_worldbuilding(db, user, action, work_id, resource_id, data)
        else:
            return ToolResult(success=False, error=f"不支持的资源类型: {resource_type}")
            
    except Exception as e:
        import traceback
        logger.error(f"修改资源失败: {e}\n{traceback.format_exc()}")
        return ToolResult(success=False, error=f"修改失败: {str(e)}")


# ==================== 通用生成工具 ====================

@tool(
    name="generate_resource",
    description="""通用内容生成工具 - 可生成任何类型的内容。

**支持的内容类型**：
- chapter: 章节正文
- dialogue: 对话片段
- description: 场景描述
- character: 角色设定
- outline: 大纲内容
- worldbuilding: 世界观设定
- plot: 情节构思

**使用示例**：
1. 生成章节：generate_resource(content_type="chapter", resource_id="ch123", target_length=1500)
2. 生成角色：generate_resource(content_type="character", work_id="abc", requirements="男主角，25岁")
3. 生成大纲：generate_resource(content_type="outline", requirements="悬疑推理小说")
"""
)
async def generate_resource_tool(
    content_type: Literal["chapter", "dialogue", "description", "character", "outline", "worldbuilding", "plot"],
    work_id: Optional[str] = None,
    resource_id: Optional[str] = None,
    target_length: int = 1000,
    requirements: Optional[str] = None,
    context: Optional[str] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """通用内容生成"""
    try:
        if not db or not user:
            return ToolResult(success=False, error="缺少数据库会话或用户信息")
        
        # 路由到具体的生成函数
        if content_type == "chapter":
            return await _generate_chapter(db, user, work_id, resource_id, target_length, requirements, context)
        elif content_type == "dialogue":
            return await _generate_dialogue(db, user, work_id, resource_id, target_length, requirements, context)
        elif content_type == "description":
            return await _generate_description(db, user, work_id, resource_id, target_length, requirements, context)
        elif content_type == "character":
            return await _generate_character(db, user, work_id, requirements, context)
        elif content_type == "outline":
            return await _generate_outline(db, user, requirements, context)
        elif content_type == "worldbuilding":
            return await _generate_worldbuilding(db, user, work_id, requirements, context)
        elif content_type == "plot":
            return await _generate_plot(db, user, work_id, requirements, context)
        else:
            return ToolResult(success=False, error=f"不支持的内容类型: {content_type}")
            
    except Exception as e:
        import traceback
        logger.error(f"生成内容失败: {e}\n{traceback.format_exc()}")
        return ToolResult(success=False, error=f"生成失败: {str(e)}")


# ==================== 查询实现函数 ====================

async def _query_chapters(db: Session, user: User, work_id: str, flatten: bool = False) -> ToolResult:
    """查询章节树"""
    # 复用现有的 get_chapter_tree 逻辑
    from app.novel_tools.agent.chapter_tools import get_chapter_tree
    result = await get_chapter_tree(work_id=work_id, db=db, user=user)
    
    # 如果需要扁平化
    if flatten and result.success:
        tree_data = result.data
        flat_chapters = []
        chapter_index = 0
        
        for volume in tree_data.get("volumes", []):
            for chapter in volume.get("chapters", []):
                chapter_index += 1
                flat_chapters.append({
                    "chapter_id": chapter["chapter_id"],
                    "title": chapter["title"],
                    "order": chapter_index,  # 全书顺序
                    "order_in_volume": chapter["order"],  # 卷内顺序
                    "volume_id": volume["volume_id"],
                    "volume_title": volume["title"],
                    "word_count": chapter["word_count"],
                    "has_content": chapter["has_content"]
                })
        
        # 生成扁平化的摘要
        summary_lines = [f"📚 作品：{tree_data['work_title']}"]
        summary_lines.append(f"📖 共 {len(flat_chapters)} 个章节")
        summary_lines.append("")
        
        for ch in flat_chapters:
            status = "✓" if ch["has_content"] else "○"
            summary_lines.append(
                f"{status} 第 {ch['order']} 章: {ch['title']} "
                f"({ch['volume_title']}) - {ch['word_count']} 字"
            )
        
        return ToolResult(
            success=True,
            data={
                "chapters": flat_chapters,
                "total": len(flat_chapters),
                "work_title": tree_data["work_title"]
            },
            message="\n".join(summary_lines)
        )
    
    return result


async def _query_chapter_content(db: Session, user: User, work_id: str, chapter_id: str) -> ToolResult:
    """查询章节内容"""
    from app.novel_tools.agent.chapter_tools import get_chapter_content
    return await get_chapter_content(work_id=work_id, chapter_id=chapter_id, db=db, user=user)


async def _query_outlines(db: Session, user: User, filters: Optional[Dict] = None) -> ToolResult:
    """查询大纲列表"""
    from app.novel_tools.outline_tools import get_all_outlines_tool
    return await get_all_outlines_tool(db=db, user=user)


async def _query_outline_detail(db: Session, user: User, outline_id: str) -> ToolResult:
    """查询大纲详情"""
    from app.novel_tools.outline_tools import get_outline_detail_tool
    return await get_outline_detail_tool(outline_id=outline_id, db=db, user=user)


async def _query_chapter_characters(db: Session, user: User, chapter_id: str) -> ToolResult:
    """查询特定章节中出现的角色"""
    from app.models import ChapterCharacter
    
    # 验证章节所有权
    chapter = db.query(Chapter).filter(
        Chapter.id == chapter_id,
        Chapter.user_id == user.id
    ).first()
    
    if not chapter:
        return ToolResult(success=False, error=f"未找到章节 ID: {chapter_id}")
    
    # 查询章节中的角色
    chapter_characters = db.query(ChapterCharacter, Character).join(
        Character, ChapterCharacter.character_id == Character.id
    ).filter(
        ChapterCharacter.chapter_id == chapter_id,
        ChapterCharacter.user_id == user.id
    ).all()
    
    characters_data = [
        {
            "id": character.id,
            "name": character.name,
            "description": character.description[:100] if character.description else None,
            "personality": character.personality[:100] if character.personality else None,
            "mentioned_at": mention.created_at.isoformat() if mention.created_at else None
        }
        for mention, character in chapter_characters
    ]
    
    return ToolResult(
        success=True,
        data={
            "chapter_id": chapter_id,
            "chapter_title": chapter.title,
            "characters": characters_data,
            "total": len(characters_data)
        },
        message=f"章节「{chapter.title}」中有 {len(characters_data)} 个角色"
    )


async def _query_characters(db: Session, user: User, work_id: str, filters: Optional[Dict] = None) -> ToolResult:
    """查询角色列表（作品中所有角色）"""
    characters = db.query(Character).filter(
        Character.work_id == work_id,
        Character.user_id == user.id
    ).all()
    
    return ToolResult(
        success=True,
        data={
            "characters": [
                {
                    "id": ch.id,
                    "name": ch.name,
                    "relationship": ch.character_relationship,
                    "status": ch.character_status,
                    "description": ch.description[:100] if ch.description else None
                }
                for ch in characters
            ]
        },
        message=f"找到 {len(characters)} 个角色"
    )


async def _query_character_detail(db: Session, user: User, character_id: str) -> ToolResult:
    """查询角色详情"""
    character = db.query(Character).filter(
        Character.id == character_id,
        Character.user_id == user.id
    ).first()
    
    if not character:
        return ToolResult(success=False, error=f"未找到角色 ID: {character_id}")
    
    return ToolResult(
        success=True,
        data={
            "id": character.id,
            "name": character.name,
            "relationship": character.character_relationship,
            "status": character.character_status,
            "description": character.description,
            "personality": character.personality,
            "background": character.background,
            "appearance": character.appearance,
            "other": character.other
        }
    )


async def _query_materials(db: Session, user: User, work_id: str, filters: Optional[Dict] = None) -> ToolResult:
    """查询素材列表"""
    materials = db.query(Material).filter(
        Material.work_id == work_id,
        Material.user_id == user.id
    ).all()
    
    return ToolResult(
        success=True,
        data={
            "materials": [
                {
                    "id": m.id,
                    "name": m.name,
                    "type": m.type,
                    "description": m.description[:100] if m.description else None
                }
                for m in materials
            ]
        },
        message=f"找到 {len(materials)} 个素材"
    )


async def _query_material_detail(db: Session, user: User, material_id: str) -> ToolResult:
    """查询素材详情"""
    material = db.query(Material).filter(
        Material.id == material_id,
        Material.user_id == user.id
    ).first()
    
    if not material:
        return ToolResult(success=False, error=f"未找到素材 ID: {material_id}")
    
    return ToolResult(
        success=True,
        data={
            "id": material.id,
            "name": material.name,
            "type": material.type,
            "description": material.description,
            "content": material.content,
            "tags": material.tags
        }
    )


async def _query_worldbuilding(db: Session, user: User, work_id: str) -> ToolResult:
    """查询世界观设定"""
    worldbuilding = db.query(WorkWorldBuilding).filter(
        WorkWorldBuilding.work_id == work_id,
        WorkWorldBuilding.user_id == user.id
    ).first()
    
    if not worldbuilding:
        return ToolResult(success=False, error="该作品还没有世界观设定")
    
    # 构建世界观数据（使用新的数据结构）
    data = {
        "id": worldbuilding.id,
        "work_id": worldbuilding.work_id,
        "environment_setting": worldbuilding.environment_setting,
        "social_structure": worldbuilding.social_structure,
        "rule_system": worldbuilding.rule_system,
        "historical_background": worldbuilding.historical_background,
        "worldbuilding_extra": worldbuilding.worldbuilding_extra or {},
        "created_at": worldbuilding.created_at.isoformat(),
        "updated_at": worldbuilding.updated_at.isoformat()
    }
    
    # 提取简化数据格式
    if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
        simplified_data = worldbuilding.worldbuilding_extra["simplified_data"]
        data["simplified_data"] = simplified_data
    
    return ToolResult(
        success=True,
        message="成功获取世界观设定",
        data=data
    )


async def _search_all_resources(db: Session, user: User, work_id: str, query: str) -> ToolResult:
    """全文搜索所有资源（包括章节和世界观）"""
    try:
        # 搜索章节内容（使用新的语义搜索）
        from app.novel_tools.agent.search_tools import search_chapters_semantic
        chapter_results = await search_chapters_semantic(query=query, limit=5)
        
        # 搜索世界观设定（使用新的语义搜索）
        # TODO: 将 worldbuilding 搜索也迁移到新架构
        from app.novel_tools.worldbuilding_search_tool import search_worldbuilding_tool
        worldbuilding_results = await search_worldbuilding_tool(
            work_id=work_id, 
            query=query, 
            db=db, 
            user=user,
            limit=3,
            score_threshold=0.6
        )
        
        # 合并结果
        all_results = []
        total_found = 0
        
        # 添加章节结果
        if chapter_results.success and chapter_results.data:
            chapter_data = chapter_results.data.get('results', [])
            for result in chapter_data:
                result['resource_type'] = 'chapter'
                all_results.append(result)
            total_found += len(chapter_data)
        
        # 添加世界观结果
        if worldbuilding_results.success and worldbuilding_results.data:
            wb_data = worldbuilding_results.data.get('results', [])
            for result in wb_data:
                result['resource_type'] = 'worldbuilding'
                all_results.append(result)
            total_found += len(wb_data)
        
        # 按相似度排序
        all_results.sort(key=lambda x: x.get('similarity', 0), reverse=True)
        
        if not all_results:
            return ToolResult(
                success=True,
                message=f"未找到与'{query}'相关的内容",
                data={
                    "query": query,
                    "results": [],
                    "total": 0,
                    "chapter_count": 0,
                    "worldbuilding_count": 0
                }
            )
        
        # 统计各类型结果数量
        chapter_count = len([r for r in all_results if r.get('resource_type') == 'chapter'])
        worldbuilding_count = len([r for r in all_results if r.get('resource_type') == 'worldbuilding'])
        
        # 生成摘要消息
        summary_parts = []
        if chapter_count > 0:
            summary_parts.append(f"{chapter_count}个章节")
        if worldbuilding_count > 0:
            summary_parts.append(f"{worldbuilding_count}个世界观设定")
        
        summary = f"找到与'{query}'相关的内容: {', '.join(summary_parts)}"
        
        return ToolResult(
            success=True,
            message=summary,
            data={
                "query": query,
                "results": all_results,
                "total": total_found,
                "chapter_count": chapter_count,
                "worldbuilding_count": worldbuilding_count
            }
        )
        
    except Exception as e:
        logger.error(f"搜索所有资源失败: {e}")
        return ToolResult(
            success=False,
            error=f"搜索失败: {str(e)}"
        )


# ==================== 修改实现函数（示例） ====================

async def _modify_chapter(db: Session, user: User, action: str, work_id: str, resource_id: str, data: Dict) -> ToolResult:
    """修改章节"""
    from app.novel_tools.unified_chapter_tools import modify_chapter_tool
    return await modify_chapter_tool(
        action=action,
        work_id=work_id,
        chapter_id=resource_id,
        db=db,
        user=user,
        **data
    )


async def _modify_volume(db: Session, user: User, action: str, work_id: str, resource_id: str, data: Dict) -> ToolResult:
    """修改卷"""
    # TODO: 实现卷的修改逻辑
    return ToolResult(success=False, error="卷修改功能待实现")


async def _modify_character(db: Session, user: User, action: str, work_id: str, resource_id: str, data: Dict) -> ToolResult:
    """修改角色"""
    if action == "create":
        character = Character(
            work_id=work_id,
            user_id=user.id,
            **data
        )
        db.add(character)
        db.commit()
        return ToolResult(success=True, message=f"成功创建角色: {data.get('name')}")
    
    elif action == "update":
        character = db.query(Character).filter(
            Character.id == resource_id,
            Character.user_id == user.id
        ).first()
        
        if not character:
            return ToolResult(success=False, error=f"未找到角色 ID: {resource_id}")
        
        for key, value in data.items():
            setattr(character, key, value)
        
        db.commit()
        return ToolResult(success=True, message=f"成功更新角色: {character.name}")
    
    elif action == "delete":
        character = db.query(Character).filter(
            Character.id == resource_id,
            Character.user_id == user.id
        ).first()
        
        if not character:
            return ToolResult(success=False, error=f"未找到角色 ID: {resource_id}")
        
        db.delete(character)
        db.commit()
        return ToolResult(success=True, message=f"成功删除角色: {character.name}")
    
    return ToolResult(success=False, error=f"不支持的操作: {action}")


async def _modify_outline(db: Session, user: User, action: str, resource_id: str, data: Dict) -> ToolResult:
    """修改大纲"""
    # TODO: 实现大纲修改逻辑
    return ToolResult(success=False, error="大纲修改功能待实现")


async def _modify_material(db: Session, user: User, action: str, work_id: str, resource_id: str, data: Dict) -> ToolResult:
    """修改素材"""
    # TODO: 实现素材修改逻辑
    return ToolResult(success=False, error="素材修改功能待实现")


async def _modify_worldbuilding(db: Session, user: User, action: str, work_id: str, resource_id: str, data: Dict) -> ToolResult:
    """修改世界观"""
    # TODO: 实现世界观修改逻辑
    return ToolResult(success=False, error="世界观修改功能待实现")


# ==================== 生成实现函数（示例） ====================

async def _generate_chapter(db: Session, user: User, work_id: str, resource_id: str, target_length: int, requirements: str, context: str) -> ToolResult:
    """生成章节内容"""
    from app.novel_tools.unified_chapter_tools import generate_content_tool
    return await generate_content_tool(
        content_type="chapter",
        work_id=work_id,
        chapter_id=resource_id,  # resource_id 就是 chapter_id
        target_word_count=target_length,
        requirements=requirements,
        context=context,
        db=db,
        user=user
    )


async def _generate_dialogue(db: Session, user: User, work_id: str, resource_id: str, target_length: int, requirements: str, context: str) -> ToolResult:
    """生成对话"""
    from app.novel_tools.unified_chapter_tools import generate_content_tool
    return await generate_content_tool(
        content_type="dialogue",
        work_id=work_id,
        chapter_id=resource_id,
        target_word_count=target_length,
        requirements=requirements,
        context=context,
        db=db,
        user=user
    )


async def _generate_description(db: Session, user: User, work_id: str, resource_id: str, target_length: int, requirements: str, context: str) -> ToolResult:
    """生成描述"""
    from app.novel_tools.unified_chapter_tools import generate_content_tool
    return await generate_content_tool(
        content_type="description",
        work_id=work_id,
        chapter_id=resource_id,
        target_word_count=target_length,
        requirements=requirements,
        context=context,
        db=db,
        user=user
    )


async def _generate_character(db: Session, user: User, work_id: str, requirements: str, context: str) -> ToolResult:
    """生成角色设定"""
    # TODO: 实现角色生成逻辑
    return ToolResult(success=False, error="角色生成功能待实现")


async def _generate_outline(db: Session, user: User, requirements: str, context: str) -> ToolResult:
    """生成大纲"""
    # TODO: 实现大纲生成逻辑
    return ToolResult(success=False, error="大纲生成功能待实现")


async def _generate_worldbuilding(db: Session, user: User, work_id: str, requirements: str, context: str) -> ToolResult:
    """生成世界观"""
    # TODO: 实现世界观生成逻辑
    return ToolResult(success=False, error="世界观生成功能待实现")


async def _generate_plot(db: Session, user: User, work_id: str, requirements: str, context: str) -> ToolResult:
    """生成情节"""
    # TODO: 实现情节生成逻辑
    return ToolResult(success=False, error="情节生成功能待实现")
