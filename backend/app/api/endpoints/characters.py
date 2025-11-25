from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from datetime import datetime
import json
from loguru import logger

from app.api.deps import get_db, get_current_user
from app.schemas.base import ApiResponse, PaginatedResponse
from app.schemas.character import (
    CharacterCreateRequest, 
    CharacterUpdateRequest, CharacterSectionUpdateRequest,
    CharacterResponse, CharacterListItem, CharacterAnalysisRequest, CharacterAnalysisResponse,
    CharacterConfigResponse, CharacterGenerationRequest, CharacterGenerationResponse,
    CharacterProfile, CharacterMetadata, CompletionStatus
)
from app.models import User, Character, CharacterCategory, ChapterCharacter, Chapter
from app.middlewares.resource_ownership import validate_resource_ownership
from app.utils import generate_hash_id
from app.services.search.character_index_service import get_character_index_service

router = APIRouter()

# 创建资源所有权验证器
validate_character_ownership = validate_resource_ownership(Character)

@router.post("/create", response_model=ApiResponse)
def create_character(
    character_data: CharacterCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建新角色
    """
    try:
        # 检查同名角色
        existing = db.query(Character).filter(
            Character.user_id == current_user.id,
            Character.name == character_data.name
        )
        if character_data.work_id:
            existing = existing.filter(Character.work_id == character_data.work_id)
        
        if existing.first():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"角色名称「{character_data.name}」已存在"
            )
        
        # 准备角色数据
        character_extra = {}
        if character_data.character_profile:
            character_extra["character_profile"] = character_data.character_profile.dict(exclude_none=True)
        
        # 初始化元数据
        character_extra["metadata"] = {
            "completion_status": CompletionStatus().dict(),
            "completeness_score": 0.0,
            "last_edited_section": None,
            "ai_generation_history": []
        }
        
        # 生成唯一的 6 位哈希 ID
        character_id = generate_hash_id(6)
        
        # 创建角色
        character = Character(
            id=character_id,  # 使用生成的 ID
            name=character_data.name,
            work_id=character_data.work_id,
            category_id=character_data.category_id,  # 保存分类ID
            description=character_data.description,
            character_extra=character_extra,
            user_id=current_user.id
        )

        db.add(character)
        db.commit()
        db.refresh(character)
        
        # 异步索引角色（包含关系网）
        try:
            import asyncio
            from app.models import CharacterRelationship
            
            # 获取角色的所有关系
            relationships = db.query(CharacterRelationship).filter(
                (CharacterRelationship.source_character_id == character.id) |
                (CharacterRelationship.target_character_id == character.id),
                CharacterRelationship.user_id == current_user.id
            ).all()
            
            # 构建关系数据
            rel_data = []
            for rel in relationships:
                source_char = db.query(Character).filter(Character.id == rel.source_character_id).first()
                target_char = db.query(Character).filter(Character.id == rel.target_character_id).first()
                rel_data.append({
                    'id': rel.id,
                    'source_character_id': rel.source_character_id,
                    'target_character_id': rel.target_character_id,
                    'source_character_name': source_char.name if source_char else '',
                    'target_character_name': target_char.name if target_char else '',
                    'relationship_type': rel.relationship_type,
                    'relationship_label': rel.relationship_label,
                    'description': rel.description,
                    'strength': rel.strength,
                    'is_bidirectional': rel.is_bidirectional
                })
            
            character_index = get_character_index_service()
            asyncio.create_task(character_index.index_character(
                character_id=character.id,
                work_id=character.work_id or '',
                user_id=current_user.id,
                character_data={
                    'name': character.name,
                    'background': character_data.description,
                    'personality': character_extra.get('character_profile', {}).get('personality'),
                    'appearance': character_extra.get('character_profile', {}).get('appearance'),
                    'relationship': character_extra.get('character_profile', {}).get('relationship'),
                    'status': character_extra.get('character_profile', {}).get('status'),
                    'other': character_extra.get('character_profile', {}).get('other')
                },
                relationships=rel_data
            ))
        except Exception as e:
            logger.warning(f"角色索引失败: {e}")
        
        return ApiResponse(
            success=True,
            message="创建角色成功",
            data={"id": character.id, "name": character.name}
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建角色失败: {str(e)}"
        )

@router.get("/list", response_model=ApiResponse)
def get_characters(
    work_id: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取角色列表 - 只返回当前用户的角色
    """
    try:
        # 查询当前用户的角色
        query = db.query(Character).filter(Character.user_id == current_user.id)
        
        # 如果指定了作品ID，进一步过滤
        if work_id:
            query = query.filter(Character.work_id == work_id)
        
        # 计算总数
        total = query.count()
        
        # 分页查询
        characters = query.offset(skip).limit(limit).all()
        
        # 构建响应数据
        items = []
        for c in characters:
            completeness_score = 0.0
            if c.character_extra and "metadata" in c.character_extra:
                completeness_score = c.character_extra["metadata"].get("completeness_score", 0.0)
            
            items.append({
                "id": c.id,
                "name": c.name,
                "work_id": c.work_id,
                "category_id": c.category_id,  # 添加分类ID
                "completeness_score": completeness_score,
                "created_at": c.created_at,
                "updated_at": c.updated_at
            })
        
        return ApiResponse(
            success=True,
            message="获取角色列表成功",
            data={
                "items": items,
                "total": total
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取角色列表失败: {str(e)}"
        )

@router.get("/{character_id}", response_model=ApiResponse)
def get_character(
    character_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    获取角色详情
    """
    try:
        # 验证角色所有权并获取角色对象
        character = db.query(Character).filter(
            Character.id == character_id,
            Character.user_id == current_user.id
        ).first()
        
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在或无权访问"
            )
        
        # 构建响应数据
        character_profile = None
        completion_status = None
        completeness_score = 0.0
        
        if character.character_extra:
            # 获取角色档案
            if "character_profile" in character.character_extra:
                character_profile = character.character_extra["character_profile"]
            
            # 获取元数据
            if "metadata" in character.character_extra:
                metadata = character.character_extra["metadata"]
                completion_status = metadata.get("completion_status")
                completeness_score = metadata.get("completeness_score", 0.0)
        
        # 获取角色出现的章节ID列表
        chapter_ids = [mention.chapter_id for mention in character.chapter_mentions]
        
        return ApiResponse(
            success=True,
            message="获取角色详情成功",
            data={
                "id": character.id,
                "name": character.name,
                "work_id": character.work_id,
                "category_id": character.category_id,
                "description": character.description,
                "personality": character.personality,
                "background": character.background,
                "appearance": character.appearance,
                "other": character.other,
                "relationship": character.character_relationship,
                "status": character.character_status,
                "chapter_ids": chapter_ids,
                "character_profile": character_profile,
                "completion_status": completion_status,
                "completeness_score": completeness_score,
                "created_at": character.created_at,
                "updated_at": character.updated_at
            }
        )
    except HTTPException:
        # 重新抛出 HTTP 异常（如 404）
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取角色详情失败: {str(e)}"
        )

@router.put("/{character_id}", response_model=ApiResponse)
def update_character(
    character_id: str,
    character_data: CharacterUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    更新角色 - 通过所有权验证器确保只能更新自己的角色
    """
    try:
        # 验证角色所有权
        validator = validate_character_ownership
        validated_character_id = validator(character_id=character_id, current_user=current_user, db=db)
        
        # 在当前会话中重新查询角色对象
        character = db.query(Character).filter(Character.id == validated_character_id).first()
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在"
            )
        # 更新基本信息
        if character_data.name is not None:
            character.name = character_data.name
        if character_data.description is not None:
            character.description = character_data.description
        
        # 更新角色档案
        if character_data.character_profile is not None:
            if not character.character_extra:
                character.character_extra = {}
            
            # 合并现有数据和新数据
            existing_profile = character.character_extra.get("character_profile", {})
            new_profile = character_data.character_profile.dict(exclude_none=True)
            
            # 深度合并
            def deep_merge(existing, new):
                for key, value in new.items():
                    if key in existing and isinstance(existing[key], dict) and isinstance(value, dict):
                        deep_merge(existing[key], value)
                    else:
                        existing[key] = value
            
            deep_merge(existing_profile, new_profile)
            character.character_extra["character_profile"] = existing_profile
            
            # 更新元数据
            if "metadata" not in character.character_extra:
                character.character_extra["metadata"] = {
                    "completion_status": CompletionStatus().dict(),
                    "completeness_score": 0.0,
                    "last_edited_section": None,
                    "ai_generation_history": []
                }
            
            # 计算完整度评分
            completeness_score = _calculate_completeness_score(existing_profile)
            character.character_extra["metadata"]["completeness_score"] = completeness_score
            
            # 更新完成状态
            completion_status = _calculate_completion_status(existing_profile)
            character.character_extra["metadata"]["completion_status"] = completion_status
        
        db.commit()
        db.refresh(character)
        
        return ApiResponse(
            success=True,
            message="更新角色成功",
            data={"id": character.id, "name": character.name}
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新角色失败: {str(e)}"
        )

@router.delete("/{character_id}", response_model=ApiResponse)
async def delete_character(
    character_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除角色（级联删除）
    1. 删除角色的所有关系数据
    2. 清理关系索引
    3. 更新其他角色的索引（移除已删除角色的关系）
    4. 删除角色本身
    5. 清理角色索引
    """
    try:
        # 验证角色所有权
        validator = validate_character_ownership
        validated_character_id = validator(character_id=character_id, current_user=current_user, db=db)
        
        # 在当前会话中重新查询角色对象
        character = db.query(Character).filter(Character.id == validated_character_id).first()
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在"
            )
        
        character_name = character.name
        work_id = character.work_id
        
        # 1. 获取所有与该角色相关的关系
        from app.models import CharacterRelationship
        related_relationships = db.query(CharacterRelationship).filter(
            (CharacterRelationship.source_character_id == character_id) |
            (CharacterRelationship.target_character_id == character_id),
            CharacterRelationship.user_id == current_user.id
        ).all()
        
        # 收集受影响的其他角色ID（用于后续索引更新）
        affected_character_ids = set()
        relationship_ids = []
        
        for rel in related_relationships:
            relationship_ids.append(rel.id)
            # 收集其他角色ID
            if rel.source_character_id != character_id:
                affected_character_ids.add(rel.source_character_id)
            if rel.target_character_id != character_id:
                affected_character_ids.add(rel.target_character_id)
        
        # 2. 删除所有相关的关系数据
        if related_relationships:
            for rel in related_relationships:
                db.delete(rel)
            logger.info(f"删除角色 {character_name} 的 {len(related_relationships)} 个关系")
        
        # 3. 删除角色本身（ChapterCharacter 关联会自动删除，因为设置了 cascade）
        db.delete(character)
        db.commit()
        
        logger.info(f"删除角色 {character_name} (ID: {character_id}) 成功")
        
        # 4. 异步清理索引
        try:
            import asyncio
            from app.services.search.character_index_service import get_character_index_service
            from app.services.search.character_relationship_index_service import get_relationship_index_service
            
            # 删除角色索引
            character_index = get_character_index_service()
            asyncio.create_task(character_index.delete_character(
                character_id=character_id,
                user_id=current_user.id
            ))
            
            # 删除关系索引
            if relationship_ids:
                relationship_index = get_relationship_index_service()
                for rel_id in relationship_ids:
                    asyncio.create_task(relationship_index.delete_relationship(
                        relationship_id=rel_id,
                        user_id=current_user.id
                    ))
            
            # 更新受影响的其他角色的索引（移除已删除角色的关系）
            for affected_char_id in affected_character_ids:
                affected_char = db.query(Character).filter(Character.id == affected_char_id).first()
                if not affected_char:
                    continue
                
                # 获取该角色的剩余关系
                remaining_relationships = db.query(CharacterRelationship).filter(
                    (CharacterRelationship.source_character_id == affected_char_id) |
                    (CharacterRelationship.target_character_id == affected_char_id),
                    CharacterRelationship.user_id == current_user.id
                ).all()
                
                # 构建关系数据
                rel_data = []
                for rel in remaining_relationships:
                    src = db.query(Character).filter(Character.id == rel.source_character_id).first()
                    tgt = db.query(Character).filter(Character.id == rel.target_character_id).first()
                    if src and tgt:  # 确保角色仍然存在
                        rel_data.append({
                            'id': rel.id,
                            'source_character_id': rel.source_character_id,
                            'target_character_id': rel.target_character_id,
                            'source_character_name': src.name,
                            'target_character_name': tgt.name,
                            'relationship_type': rel.relationship_type,
                            'relationship_label': rel.relationship_label,
                            'description': rel.description,
                            'strength': rel.strength,
                            'is_bidirectional': rel.is_bidirectional
                        })
                
                # 重新索引受影响的角色（不包含已删除角色的关系）
                asyncio.create_task(character_index.index_character(
                    character_id=affected_char.id,
                    work_id=affected_char.work_id or '',
                    user_id=current_user.id,
                    character_data={
                        'name': affected_char.name,
                        'background': affected_char.description,
                        'personality': affected_char.personality,
                        'appearance': affected_char.appearance,
                        'relationship': affected_char.character_relationship,
                        'status': affected_char.character_status,
                        'other': affected_char.other
                    },
                    relationships=rel_data
                ))
            
            logger.info(f"已触发索引清理：角色索引、{len(relationship_ids)} 个关系索引、{len(affected_character_ids)} 个受影响角色的索引更新")
            
        except Exception as e:
            logger.warning(f"索引清理失败: {e}")
        
        return ApiResponse(
            success=True,
            message=f"删除角色成功，同时清理了 {len(related_relationships)} 个相关关系",
            data={
                "deleted_character_id": character_id,
                "deleted_character_name": character_name,
                "deleted_relationships_count": len(related_relationships),
                "affected_characters_count": len(affected_character_ids)
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除角色失败: {str(e)}"
        )

# ===================== 新增接口 =====================

@router.patch("/{character_id}/section/{section}", response_model=ApiResponse)
def update_character_section(
    character_id: str,
    section: str,
    section_data: CharacterSectionUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    部分更新角色的某个部分
    """
    try:
        # 验证角色所有权
        validator = validate_character_ownership
        validated_character_id = validator(character_id=character_id, current_user=current_user, db=db)
        
        # 在当前会话中重新查询角色对象
        character = db.query(Character).filter(Character.id == validated_character_id).first()
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在"
            )
        if not character.character_extra:
            character.character_extra = {}
        
        if "character_profile" not in character.character_extra:
            character.character_extra["character_profile"] = {}
        
        # 更新指定部分
        character.character_extra["character_profile"][section] = section_data.section_data
        
        # 更新元数据
        if "metadata" not in character.character_extra:
            character.character_extra["metadata"] = {
                "completion_status": CompletionStatus().dict(),
                "completeness_score": 0.0,
                "last_edited_section": None,
                "ai_generation_history": []
            }
        
        character.character_extra["metadata"]["last_edited_section"] = section
        
        # 标记JSON字段已修改，确保SQLAlchemy能检测到变化
        flag_modified(character, "character_extra")
        
        # 重新计算完整度
        profile = character.character_extra["character_profile"]
        completeness_score = _calculate_completeness_score(profile)
        completion_status = _calculate_completion_status(profile)
        
        character.character_extra["metadata"]["completeness_score"] = completeness_score
        character.character_extra["metadata"]["completion_status"] = completion_status
        
        db.commit()
        db.refresh(character)
        
        return ApiResponse(
            success=True,
            message=f"更新角色{section}部分成功",
            data={
                "id": character.id,
                "section": section,
                "completeness_score": completeness_score
            }
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新角色部分失败: {str(e)}"
        )

@router.get("/config", response_model=ApiResponse)
def get_character_config():
    """
    获取角色配置信息，用于前端显示选项
    """
    try:
        config = {
            "sections": [
                "motivation", "personality", "arc", "identity", 
                "pain_and_desire", "tags_and_abilities", "action_and_conflict",
                "dialogue_and_relations", "highs_and_lows", "transformation"
            ],
            "driving_forces": [
                "power", "love", "revenge", "justice", "survival", "knowledge", 
                "freedom", "honor", "family", "duty", "redemption", "discovery"
            ],
            "personality_traits": [
                "勇敢", "智慧", "善良", "冷静", "热情", "谨慎", "冲动", "理性",
                "感性", "坚韧", "温和", "严厉", "幽默", "严肃", "乐观", "悲观",
                "内向", "外向", "独立", "依赖", "自信", "自卑", "宽容", "严格"
            ],
            "speech_styles": [
                "正式", "随意", "幽默", "严肃", "温和", "尖锐", "简洁", "啰嗦",
                "文雅", "粗俗", "古典", "现代", "诗意", "直白", "委婉", "直接"
            ],
            "relationship_types": [
                "盟友", "敌人", "恋人", "家人", "师父", "徒弟", "朋友", "竞争对手",
                "合作伙伴", "下属", "上司", "同事", "邻居", "陌生人"
            ]
        }
        
        return ApiResponse(
            success=True,
            message="获取角色配置成功",
            data=config
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取角色配置失败: {str(e)}"
        )

@router.post("/{character_id}/analyze", response_model=ApiResponse)
def analyze_character(
    analysis_request: CharacterAnalysisRequest,
    character: Character = Depends(validate_character_ownership),
    db: Session = Depends(get_db)
):
    """
    分析角色，提供改进建议
    """
    try:
        if not character.character_extra or "character_profile" not in character.character_extra:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="角色档案数据不完整，无法进行分析"
            )
        
        profile = character.character_extra["character_profile"]
        analysis_result = _analyze_character_profile(profile, analysis_request.analysis_type)
        
        return ApiResponse(
            success=True,
            message="角色分析完成",
            data={
                "character_id": character.id,
                "analysis_type": analysis_request.analysis_type,
                "analysis_result": analysis_result["result"],
                "suggestions": analysis_result["suggestions"]
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"角色分析失败: {str(e)}"
        )

@router.post("/{character_id}/generate", response_model=ApiResponse)
def generate_character_content(
    generation_request: CharacterGenerationRequest,
    character: Character = Depends(validate_character_ownership),
    db: Session = Depends(get_db)
):
    """
    AI生成角色内容
    """
    try:
        # 这里应该调用AI服务生成内容
        # 目前返回模拟数据
        generated_content = _generate_character_section(
            character, 
            generation_request.section, 
            generation_request.context,
            generation_request.prompt
        )
        
        # 记录生成历史
        if not character.character_extra:
            character.character_extra = {}
        if "metadata" not in character.character_extra:
            character.character_extra["metadata"] = {
                "completion_status": CompletionStatus().dict(),
                "completeness_score": 0.0,
                "last_edited_section": None,
                "ai_generation_history": []
            }
        
        generation_record = {
            "section": generation_request.section,
            "generated_at": datetime.now().isoformat(),
            "prompt_used": generation_request.prompt or "默认提示词"
        }
        
        character.character_extra["metadata"]["ai_generation_history"].append(generation_record)
        
        db.commit()
        
        return ApiResponse(
            success=True,
            message="AI生成内容成功",
            data={
                "character_id": character.id,
                "section": generation_request.section,
                "generated_content": generated_content,
                "prompt_used": generation_request.prompt or "默认提示词",
                "generated_at": generation_record["generated_at"]
            }
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"AI生成内容失败: {str(e)}"
        )

@router.get("/relationships/{work_id}", response_model=ApiResponse)
def get_character_relationships(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取作品中角色关系图 - 只返回当前用户作品中的角色
    """
    try:
        # 查询当前用户指定作品中的角色
        characters = db.query(Character).filter(
            Character.user_id == current_user.id,
            Character.work_id == work_id
        ).all()
        
        # 这里应该实现角色关系图的逻辑
        # 目前返回空的关系图
        return ApiResponse(
            success=True,
            message="获取角色关系图成功",
            data={
                "nodes": [{"id": c.id, "name": c.name} for c in characters],
                "edges": []
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取角色关系图失败: {str(e)}"
        )

# ===================== 辅助函数 =====================

def _calculate_completeness_score(character_profile: Dict[str, Any]) -> float:
    """
    计算角色档案完整度分数
    """
    if not character_profile:
        return 0.0
    
    sections = [
        "motivation", "personality", "arc", "identity", 
        "pain_and_desire", "tags_and_abilities", "action_and_conflict",
        "dialogue_and_relations", "highs_and_lows", "transformation"
    ]
    
    completed_sections = 0
    total_weight = 0
    
    for section in sections:
        if section in character_profile and character_profile[section]:
            section_data = character_profile[section]
            if isinstance(section_data, dict):
                # 检查字典中是否有非空值
                if any(value for value in section_data.values() if value):
                    completed_sections += 1
            elif isinstance(section_data, list):
                # 检查列表是否非空
                if section_data:
                    completed_sections += 1
            elif section_data:
                # 其他类型的非空值
                completed_sections += 1
        total_weight += 1
    
    return (completed_sections / total_weight) * 100 if total_weight > 0 else 0.0

def _calculate_completion_status(character_profile: Dict[str, Any]) -> Dict[str, bool]:
    """
    计算各部分完成状态
    """
    sections = [
        "motivation", "personality", "arc", "identity", 
        "pain_and_desire", "tags_and_abilities", "action_and_conflict",
        "dialogue_and_relations", "highs_and_lows", "transformation"
    ]
    
    status = {}
    for section in sections:
        if section in character_profile and character_profile[section]:
            section_data = character_profile[section]
            if isinstance(section_data, dict):
                status[section] = any(value for value in section_data.values() if value)
            elif isinstance(section_data, list):
                status[section] = bool(section_data)
            else:
                status[section] = bool(section_data)
        else:
            status[section] = False
    
    return status

def _analyze_character_profile(character_profile: Dict[str, Any], analysis_type: str) -> Dict[str, Any]:
    """
    分析角色档案，提供改进建议
    """
    # 这里应该实现具体的分析逻辑
    # 目前返回模拟数据
    
    if analysis_type == "consistency":
        return {
            "result": "角色设定基本一致，但在某些方面可以进一步完善",
            "suggestions": [
                "建议在人格特质和行为模式之间建立更强的关联",
                "可以进一步细化角色的内在冲突",
                "考虑添加更多具体的行为习惯"
            ]
        }
    elif analysis_type == "depth":
        return {
            "result": "角色深度中等，有进一步挖掘的空间",
            "suggestions": [
                "可以深入探索角色的童年经历对现在的影响",
                "建议添加更多内心独白和思考过程",
                "考虑角色在不同情境下的反应差异"
            ]
        }
    elif analysis_type == "development":
        return {
            "result": "角色发展弧线清晰，但可以增加更多转折点",
            "suggestions": [
                "在关键转折点增加更多情感冲击",
                "考虑添加意外的性格转变",
                "建议设计更多成长催化事件"
            ]
        }
    else:
        return {
            "result": "角色设定完整度良好",
            "suggestions": [
                "继续完善角色的各个方面",
                "保持角色设定的一致性"
            ]
        }

def _generate_character_section(character: Character, section: str, context: str = None, prompt: str = None) -> Dict[str, Any]:
    """
    AI生成角色内容的模拟函数
    """
    # 这里应该调用实际的AI服务
    # 目前返回模拟数据
    
    base_content = {
        "motivation": {
            "core_desire": "寻求真相和正义",
            "driving_force": "justice",
            "internal_goal": "证明自己的价值",
            "external_goal": "揭露腐败",
            "stakes": "失去信任和地位"
        },
        "personality": {
            "core_traits": ["正直", "坚韧", "理性"],
            "behavioral_patterns": ["深思熟虑后行动", "坚持原则"],
            "emotional_responses": ["面对不公时愤怒", "成功时谦逊"],
            "quirks_and_habits": ["思考时摸下巴", "喜欢整理文件"]
        },
        "identity": {
            "role_in_story": "主角",
            "social_position": "调查记者",
            "reputation": "以正直著称",
            "self_perception": "正义的守护者",
            "others_perception": "可信赖的专业人士"
        }
    }
    
    return base_content.get(section, {"generated": f"AI生成的{section}内容"})

# ===================== 角色分类相关接口 =====================

@router.post("/categories/create", response_model=ApiResponse)
def create_category(
    name: str,
    work_id: Optional[str] = None,
    order: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """创建角色分类"""
    try:
        # 检查同名分类
        existing = db.query(CharacterCategory).filter(
            CharacterCategory.user_id == current_user.id,
            CharacterCategory.name == name
        )
        if work_id:
            existing = existing.filter(CharacterCategory.work_id == work_id)
        
        if existing.first():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"分类名称「{name}」已存在"
            )
        
        # 生成唯一的 6 位哈希 ID
        category_id = generate_hash_id(6)
        
        category = CharacterCategory(
            id=category_id,  # 使用生成的 ID
            name=name,
            work_id=work_id,
            order=order,
            user_id=current_user.id
        )
        db.add(category)
        db.commit()
        db.refresh(category)
        
        return ApiResponse(
            success=True,
            message="创建分类成功",
            data={"id": category.id, "name": category.name, "order": category.order}
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建分类失败: {str(e)}"
        )

@router.get("/categories/list", response_model=ApiResponse)
def get_categories(
    work_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """获取角色分类列表"""
    try:
        query = db.query(CharacterCategory).filter(CharacterCategory.user_id == current_user.id)
        
        if work_id:
            query = query.filter(CharacterCategory.work_id == work_id)
        
        categories = query.order_by(CharacterCategory.order).all()
        
        items = [{
            "id": c.id,
            "name": c.name,
            "work_id": c.work_id,
            "order": c.order,
            "created_at": c.created_at,
            "updated_at": c.updated_at
        } for c in categories]
        
        return ApiResponse(
            success=True,
            message="获取分类列表成功",
            data=items  # 直接返回数组，符合标准格式
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取分类列表失败: {str(e)}"
        )

@router.put("/categories/{category_id}", response_model=ApiResponse)
def update_category(
    category_id: str,
    name: Optional[str] = None,
    order: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """更新角色分类"""
    try:
        category = db.query(CharacterCategory).filter(
            CharacterCategory.id == category_id,
            CharacterCategory.user_id == current_user.id
        ).first()
        
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="分类不存在"
            )
        
        if name is not None:
            category.name = name
        if order is not None:
            category.order = order
        
        db.commit()
        db.refresh(category)
        
        return ApiResponse(
            success=True,
            message="更新分类成功",
            data={"id": category.id, "name": category.name, "order": category.order}
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新分类失败: {str(e)}"
        )

@router.delete("/categories/{category_id}", response_model=ApiResponse)
def delete_category(
    category_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """删除角色分类"""
    try:
        category = db.query(CharacterCategory).filter(
            CharacterCategory.id == category_id,
            CharacterCategory.user_id == current_user.id
        ).first()
        
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="分类不存在"
            )
        
        # 检查分类下是否有角色
        character_count = db.query(Character).filter(
            Character.category_id == category_id,
            Character.user_id == current_user.id
        ).count()
        
        if character_count > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"该分类下还有 {character_count} 个角色，无法删除"
            )
        
        db.delete(category)
        db.commit()
        
        return ApiResponse(
            success=True,
            message="删除分类成功",
            data=None
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除分类失败: {str(e)}"
        )

# ===================== 角色搜索接口 =====================

@router.get("/search", response_model=ApiResponse)
async def search_characters(
    query: str,
    work_id: Optional[str] = None,
    top_k: int = 5,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """语义搜索角色"""
    try:
        character_index = get_character_index_service()
        
        # 确保索引已初始化
        if character_index.index is None:
            await character_index.initialize()
        
        # 搜索角色
        results = await character_index.search_characters(
            query=query,
            user_id=current_user.id,
            work_id=work_id,
            top_k=top_k
        )
        
        return ApiResponse(
            success=True,
            message="搜索成功",
            data=results
        )
    except Exception as e:
        logger.error(f"搜索角色失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"搜索角色失败: {str(e)}"
        )

# ===================== 角色提及章节相关接口 =====================

@router.get("/{character_id}/chapters", response_model=ApiResponse)
def get_character_chapters(
    character_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """获取角色出现的章节列表"""
    try:
        logger.info(f"获取角色提及章节: character_id={character_id}, user_id={current_user.id}")
        
        # 验证角色所有权
        character = db.query(Character).filter(
            Character.id == character_id,
            Character.user_id == current_user.id
        ).first()
        
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在"
            )
        
        # 查询角色出现的章节（包含卷信息）
        from app.models import Volume
        chapter_mentions = db.query(ChapterCharacter, Chapter, Volume).join(
            Chapter, ChapterCharacter.chapter_id == Chapter.id
        ).outerjoin(
            Volume, Chapter.volume_id == Volume.id
        ).filter(
            ChapterCharacter.character_id == character_id,
            ChapterCharacter.user_id == current_user.id
        ).order_by(Chapter.order).all()
        
        logger.info(f"查询到 {len(chapter_mentions)} 个提及章节")
        
        chapters = [{
            "id": chapter.id,
            "title": chapter.title,
            "order": chapter.order,
            "volume_id": chapter.volume_id,
            "volume_title": volume.title if volume else None,
            "mentioned_at": mention.created_at.isoformat() if mention.created_at else None
        } for mention, chapter, volume in chapter_mentions]
        
        logger.info(f"返回章节列表: {len(chapters)} 个章节")
        
        return ApiResponse(
            success=True,
            message="获取角色章节列表成功",
            data={"items": chapters, "total": len(chapters)}
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取角色章节列表失败: {str(e)}"
        )

@router.post("/{character_id}/chapters/{chapter_id}", response_model=ApiResponse)
def add_character_to_chapter(
    character_id: str,
    chapter_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """添加角色到章节"""
    try:
        # 验证角色和章节所有权
        character = db.query(Character).filter(
            Character.id == character_id,
            Character.user_id == current_user.id
        ).first()
        
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.user_id == current_user.id
        ).first()
        
        if not character:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="角色不存在")
        if not chapter:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="章节不存在")
        
        # 检查是否已存在
        existing = db.query(ChapterCharacter).filter(
            ChapterCharacter.character_id == character_id,
            ChapterCharacter.chapter_id == chapter_id
        ).first()
        
        if existing:
            return ApiResponse(
                success=True,
                message="角色已在该章节中",
                data=None
            )
        
        # 创建关联
        chapter_character = ChapterCharacter(
            character_id=character_id,
            chapter_id=chapter_id,
            user_id=current_user.id
        )
        db.add(chapter_character)
        db.commit()
        
        return ApiResponse(
            success=True,
            message="添加角色到章节成功",
            data=None
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"添加角色到章节失败: {str(e)}"
        )

@router.delete("/{character_id}/chapters/{chapter_id}", response_model=ApiResponse)
def remove_character_from_chapter(
    character_id: str,
    chapter_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """从章节中移除角色"""
    try:
        chapter_character = db.query(ChapterCharacter).filter(
            ChapterCharacter.character_id == character_id,
            ChapterCharacter.chapter_id == chapter_id,
            ChapterCharacter.user_id == current_user.id
        ).first()
        
        if not chapter_character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色章节关联不存在"
            )
        
        db.delete(chapter_character)
        db.commit()
        
        return ApiResponse(
            success=True,
            message="从章节中移除角色成功",
            data=None
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"从章节中移除角色失败: {str(e)}"
        )

# ===================== 角色字段快速更新接口（用于自动保存） =====================

@router.patch("/{character_id}/field", response_model=ApiResponse)
def update_character_field(
    character_id: str,
    field: str,
    value: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """快速更新角色单个字段（用于自动保存）"""
    try:
        character = db.query(Character).filter(
            Character.id == character_id,
            Character.user_id == current_user.id
        ).first()
        
        if not character:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="角色不存在"
            )
        
        # 允许更新的字段列表
        allowed_fields = ['name', 'description', 'personality', 'background', 'appearance', 'other', 'character_relationship', 'character_status', 'category_id']
        
        if field not in allowed_fields:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"不允许更新字段: {field}"
            )
        
        # 记录旧值（用于判断是否需要重新扫描）
        old_value = getattr(character, field, None)
        
        # 更新字段
        setattr(character, field, value)
        
        db.commit()
        db.refresh(character)
        
        # 如果是名称变更，触发重新扫描该作品的所有章节
        rescan_triggered = False
        if field == 'name' and old_value != value:
            try:
                from app.services.character_mention_detector import CharacterMentionDetector
                detector = CharacterMentionDetector(db)
                stats = detector.rescan_work_chapters(
                    work_id=character.work_id,
                    user_id=current_user.id
                )
                rescan_triggered = True
                logger.info(f"✅ 角色名称变更，重新扫描完成: {stats}")
            except Exception as e:
                logger.warning(f"⚠️ 重新扫描失败: {e}")
        
        # 异步更新角色索引（包含关系网）
        try:
            import asyncio
            from app.models import CharacterRelationship
            
            # 获取角色的所有关系
            relationships = db.query(CharacterRelationship).filter(
                (CharacterRelationship.source_character_id == character.id) |
                (CharacterRelationship.target_character_id == character.id),
                CharacterRelationship.user_id == current_user.id
            ).all()
            
            # 构建关系数据
            rel_data = []
            for rel in relationships:
                source_char = db.query(Character).filter(Character.id == rel.source_character_id).first()
                target_char = db.query(Character).filter(Character.id == rel.target_character_id).first()
                rel_data.append({
                    'id': rel.id,
                    'source_character_id': rel.source_character_id,
                    'target_character_id': rel.target_character_id,
                    'source_character_name': source_char.name if source_char else '',
                    'target_character_name': target_char.name if target_char else '',
                    'relationship_type': rel.relationship_type,
                    'relationship_label': rel.relationship_label,
                    'description': rel.description,
                    'strength': rel.strength,
                    'is_bidirectional': rel.is_bidirectional
                })
            
            character_index = get_character_index_service()
            asyncio.create_task(character_index.index_character(
                character_id=character.id,
                work_id=character.work_id or '',
                user_id=current_user.id,
                character_data={
                    'name': character.name,
                    'background': character.description,
                    'personality': character.personality,
                    'appearance': character.appearance,
                    'relationship': character.character_relationship,
                    'status': character.character_status,
                    'other': character.other
                },
                relationships=rel_data
            ))
        except Exception as e:
            logger.warning(f"更新角色索引失败: {e}")
        
        return ApiResponse(
            success=True,
            message=f"更新{field}成功",
            data={
                "id": character.id, 
                "field": field, 
                "value": value,
                "rescan_triggered": rescan_triggered
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新字段失败: {str(e)}"
        )


@router.post("/works/{work_id}/rescan-mentions", response_model=ApiResponse)
def rescan_character_mentions(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    重新扫描作品的所有章节，检测角色提及
    
    使用场景：
    - 批量导入角色后
    - 角色名称批量修改后
    - 用户手动触发刷新
    """
    try:
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        # 执行重新扫描
        from app.services.character_mention_detector import CharacterMentionDetector
        detector = CharacterMentionDetector(db)
        stats = detector.rescan_work_chapters(
            work_id=work_id,
            user_id=current_user.id
        )
        
        logger.info(f"✅ 手动触发重新扫描完成: 作品 {work_id}, 统计: {stats}")
        
        return ApiResponse(
            success=True,
            message="重新扫描完成",
            data=stats
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"重新扫描失败: {str(e)}"
        )