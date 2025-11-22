from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
import json

from app.core.logging_config import get_logger
from app.api.deps import get_db, get_current_user
from app.schemas.base import ApiResponse
from app.schemas.outline import (
    OutlineCreate, OutlineUpdate, OutlineResponse, OutlineApiResponse,
    OutlineListApiResponse, OutlineGenerationApiResponse,
    OutlineGenerationRequest, OutlineGenerationResponse
)
from app.schemas.conflict_system import ConflictEnhancedOutlineRequest
from app.models import User, Outline
from app.middlewares import validate_resource_ownership
from app.services.outline_service import OutlineService

logger = get_logger(__name__)
router = APIRouter()

# 创建资源所有权验证器
validate_outline_ownership = validate_resource_ownership(Outline)

@router.post("/generate", response_model=OutlineGenerationApiResponse)
async def generate_outline(
    request: OutlineGenerationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    根据前置配置数据生成大纲
    """
    try:
        outline_service = OutlineService(db)
        result = await outline_service.generate_outline(current_user.id, request)
        
        return OutlineGenerationApiResponse(
            success=True,
            message="大纲生成成功",
            data=result
        )
        
    except ValueError as e:
        logger.warning(f"大纲生成参数错误: user_id={current_user.id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"大纲生成失败: user_id={current_user.id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"大纲生成失败: {str(e)}"
        )

@router.post("/generate-stream")
async def generate_outline_stream(
    request: OutlineGenerationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    流式生成大纲 - 返回纯文本内容（与世界观生成保持一致）
    """
    async def generate():
        try:
            outline_service = OutlineService(db)
            
            # 流式生成大纲，只返回文本内容
            async for chunk in outline_service.generate_outline_stream(current_user.id, request):
                # 检查chunk的类型，只处理文本内容
                if isinstance(chunk, dict):
                    if chunk.get("type") == "chunk" and "content" in chunk:
                        # 直接返回文本内容，不包装为JSON
                        yield chunk["content"]
                    elif chunk.get("type") == "error":
                        # 错误情况下停止生成
                        logger.error(f"DeepSeek生成错误: {chunk.get('message', '未知错误')}")
                        break
                    # 忽略其他类型的chunk（如complete、start等）
                elif isinstance(chunk, str):
                    # 如果直接是字符串，直接返回
                    yield chunk
            
        except ValueError as e:
            logger.warning(f"流式大纲生成参数错误: user_id={current_user.id}, error={str(e)}")
            yield f"参数错误: {str(e)}"
        except Exception as e:
            logger.error(f"流式大纲生成失败: user_id={current_user.id}, error={str(e)}")
            yield f"生成失败: {str(e)}"
    
    return StreamingResponse(
        generate(),
        media_type="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "*",
            "Access-Control-Allow-Credentials": "true"
        }
    )

@router.post("/generate-conflict-enhanced", response_model=OutlineGenerationApiResponse)
async def generate_conflict_enhanced_outline(
    request: ConflictEnhancedOutlineRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    生成融入矛盾体系的增强大纲
    """
    try:
        outline_service = OutlineService(db)
        result = await outline_service.generate_conflict_enhanced_outline(current_user.id, request)
        
        return OutlineGenerationApiResponse(
            success=True,
            message="矛盾体系增强大纲生成成功" if result.success else "矛盾体系增强大纲生成失败",
            data=result
        )
        
    except ValueError as e:
        logger.warning(f"矛盾体系增强大纲生成参数错误: user_id={current_user.id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"矛盾体系增强大纲生成失败: user_id={current_user.id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"矛盾体系增强大纲生成失败: {str(e)}"
        )

@router.post("/create", response_model=OutlineApiResponse)
def create_outline(
    outline_data: OutlineCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建新大纲
    """
    try:
        outline_service = OutlineService(db)
        
        # 验证作品所有权
        from app.models import Work
        work = db.query(Work).filter(
            Work.id == outline_data.work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 创建大纲
        outline = Outline(
            work_id=outline_data.work_id,
            title=outline_data.title,
            structure=outline_data.structure.model_dump(),
            generation_prompt=outline_data.generation_prompt,
            generation_context=outline_data.generation_context,
            user_id=current_user.id
        )
        
        db.add(outline)
        db.commit()
        db.refresh(outline)
        
        outline_response = OutlineResponse.model_validate(outline)
        
        return OutlineApiResponse(
            success=True,
            message="创建大纲成功",
            data=outline_response
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"创建大纲失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建大纲失败: {str(e)}"
        )

@router.get("/all", response_model=OutlineListApiResponse)
def get_all_user_outlines(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取当前用户的所有大纲（跨作品）
    """
    try:
        # 查询用户的所有大纲
        outlines = db.query(Outline).filter(
            Outline.user_id == current_user.id
        ).order_by(Outline.updated_at.desc()).all()
        
        # 分页处理
        total = len(outlines)
        outlines = outlines[skip:skip + limit]
        
        # 转换为响应格式
        outlines_data = [OutlineResponse.model_validate(outline) for outline in outlines]
        
        return OutlineListApiResponse(
            success=True,
            message="获取大纲列表成功",
            data={
                "items": outlines_data,
                "total": total,
                "skip": skip,
                "limit": limit
            }
        )
        
    except Exception as e:
        logger.error(f"获取所有大纲失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取所有大纲失败: {str(e)}"
        )


@router.get("/work/{work_id}", response_model=OutlineListApiResponse)
def get_work_outlines(
    work_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取指定作品的所有大纲
    """
    try:
        # 验证作品所有权
        from app.models import Work
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        outline_service = OutlineService(db)
        outlines = outline_service.get_work_outlines(current_user.id, work_id)
        
        # 分页处理
        total = len(outlines)
        outlines = outlines[skip:skip + limit]
        
        # 转换为响应格式
        outlines_data = [OutlineResponse.model_validate(outline) for outline in outlines]
        
        return OutlineListApiResponse(
            success=True,
            message="获取大纲列表成功",
            data={
                "items": outlines_data,
                "total": total,
                "skip": skip,
                "limit": limit
            }
        )
        
    except Exception as e:
        logger.error(f"获取大纲列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取大纲列表失败: {str(e)}"
        )

@router.get("/templates/{template_id}", response_model=OutlineApiResponse)
def get_outline_template_detail(
    template_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取单个大纲模板详情
    """
    try:
        from app.models import Work
        
        # 查找"大纲模板库"作品
        template_work = db.query(Work).filter(
            Work.user_id == current_user.id,
            Work.work_name == "大纲模板库"
        ).first()
        
        if not template_work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="模板库不存在"
            )
        
        # 查询指定模板
        outline = db.query(Outline).filter(
            Outline.id == template_id,
            Outline.work_id == template_work.id,
            Outline.user_id == current_user.id
        ).first()
        
        if not outline:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="模板不存在"
            )
        
        # 提取模板元数据
        context = outline.generation_context or {}
        mindmap = context.get("mindmap")
        # 确保 mindmap 有效（有 topic 属性）或为 None
        if mindmap and not isinstance(mindmap, dict):
            mindmap = None
        elif mindmap and not mindmap.get("topic"):
            mindmap = None
        
        # 构建响应数据（直接使用字典，包含所有字段）
        template_data = {
            "id": outline.id,
            "work_id": outline.work_id,
            "title": outline.title,
            "name": outline.title,
            "description": outline.generation_prompt or "",
            "structure": outline.structure,
            "generation_prompt": outline.generation_prompt,
            "generation_context": outline.generation_context,
            "category": context.get("category", "general"),
            "author": context.get("author", "阅文创作"),
            "source": context.get("source", "yuewen"),
            "usageCount": context.get("usage_count", 0),
            "mindMap": mindmap,  # 可能是 None 或有效的 mindmap 对象
            "isTemplate": True,
            "created_at": outline.created_at.isoformat() if outline.created_at else None,
            "updated_at": outline.updated_at.isoformat() if outline.updated_at else None,
        }
        
        return OutlineApiResponse(
            success=True,
            message="获取模板详情成功",
            data=template_data
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取模板详情失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取模板详情失败: {str(e)}"
        )

@router.get("/templates", response_model=OutlineListApiResponse)
def get_outline_templates(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取大纲模板列表（从"大纲模板库"作品中获取）
    """
    try:
        from app.models import Work
        
        # 查找"大纲模板库"作品
        template_work = db.query(Work).filter(
            Work.user_id == current_user.id,
            Work.work_name == "大纲模板库"
        ).first()
        
        if not template_work:
            # 如果没有模板作品，返回空列表
            return OutlineListApiResponse(
                success=True,
                message="暂无模板",
                data={
                    "items": [],
                    "total": 0,
                    "skip": skip,
                    "limit": limit
                }
            )
        
        # 查询模板作品下的所有大纲
        outlines = db.query(Outline).filter(
            Outline.work_id == template_work.id,
            Outline.user_id == current_user.id
        ).order_by(Outline.id).all()
        
        # 分页处理
        total = len(outlines)
        outlines = outlines[skip:skip + limit]
        
        # 转换为响应格式，并添加模板特有字段
        outlines_data = []
        for outline in outlines:
            # 从 generation_context 中提取模板元数据
            context = outline.generation_context or {}
            mindmap = context.get("mindmap")
            # 确保 mindmap 有效或为 None
            if mindmap and not isinstance(mindmap, dict):
                mindmap = None
            elif mindmap and not mindmap.get("topic"):
                mindmap = None
            
            # 构建模板数据（直接使用字典）
            template_data = {
                "id": outline.id,
                "work_id": outline.work_id,
                "title": outline.title,
                "name": outline.title,
                "description": outline.generation_prompt or "",
                "structure": outline.structure,
                "generation_prompt": outline.generation_prompt,
                "generation_context": outline.generation_context,
                "category": context.get("category", "general"),
                "author": context.get("author", "阅文创作"),
                "source": context.get("source", "yuewen"),
                "usageCount": context.get("usage_count", 0),
                "mindMap": mindmap,  # 可能是 None 或有效的 mindmap 对象
                "isTemplate": True,
                "created_at": outline.created_at.isoformat() if outline.created_at else None,
                "updated_at": outline.updated_at.isoformat() if outline.updated_at else None,
            }
            outlines_data.append(template_data)
        
        return OutlineListApiResponse(
            success=True,
            message="获取模板列表成功",
            data={
                "items": outlines_data,
                "total": total,
                "skip": skip,
                "limit": limit
            }
        )
        
    except Exception as e:
        logger.error(f"获取模板列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取模板列表失败: {str(e)}"
        )

@router.get("/{outline_id}", response_model=OutlineApiResponse)
def get_outline(
    outline: Outline = Depends(validate_outline_ownership),
    db: Session = Depends(get_db)
):
    """
    获取大纲详情
    """
    try:
        outline_response = OutlineResponse.model_validate(outline)
        
        return OutlineApiResponse(
            success=True,
            message="获取大纲详情成功",
            data=outline_response
        )
        
    except Exception as e:
        logger.error(f"获取大纲详情失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取大纲详情失败: {str(e)}"
        )

@router.put("/{outline_id}", response_model=OutlineApiResponse)
def update_outline(
    outline_data: OutlineUpdate,
    outline: Outline = Depends(validate_outline_ownership),
    db: Session = Depends(get_db)
):
    """
    更新大纲
    """
    try:
        outline_service = OutlineService(db)
        
        # 构建更新数据
        update_data = {}
        if outline_data.title is not None:
            update_data["title"] = outline_data.title
        if outline_data.structure is not None:
            update_data["structure"] = outline_data.structure.model_dump()
        if outline_data.generation_prompt is not None:
            update_data["generation_prompt"] = outline_data.generation_prompt
        if outline_data.generation_context is not None:
            update_data["generation_context"] = outline_data.generation_context
        
        updated_outline = outline_service.update_outline(outline.user_id, outline.id, update_data)
        
        if not updated_outline:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="大纲不存在"
            )
        
        outline_response = OutlineResponse.model_validate(updated_outline)
        
        return OutlineApiResponse(
            success=True,
            message="更新大纲成功",
            data=outline_response
        )
        
    except Exception as e:
        logger.error(f"更新大纲失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新大纲失败: {str(e)}"
        )

@router.delete("/{outline_id}", response_model=ApiResponse)
def delete_outline(
    outline: Outline = Depends(validate_outline_ownership),
    db: Session = Depends(get_db)
):
    """
    删除大纲
    """
    try:
        outline_service = OutlineService(db)
        success = outline_service.delete_outline(outline.user_id, outline.id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="大纲不存在"
            )
        
        return ApiResponse(
            success=True,
            message="删除大纲成功",
            data=None
        )
        
    except Exception as e:
        logger.error(f"删除大纲失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除大纲失败: {str(e)}"
        )