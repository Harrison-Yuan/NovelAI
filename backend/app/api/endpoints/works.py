from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request, Body
from sqlalchemy.orm import Session
import json
import asyncio

from app.core.logging_config import get_logger
from app.api.deps import get_db, get_current_user, TokenUser
from app.schemas.work import (
    WorkCreate, WorkUpdate, WorkResponse, WorkSimpleResponse,
    WorkListResponse, WorkDetailResponse, WorkSimpleUpdateResponse,
    WorldBuildingApiResponse, WorldBuildingUpdate, WorldBuildingResponse, SimplifiedWorldbuildingData,
    SimplifiedWorldbuildingUpdate, SimplifiedWorldbuildingResponse, SimplifiedWorldbuildingApiResponse,
    WorkCompleteConfig, WorkCompleteConfigResponse,
    WorkConfigUpdate, WorkConfigUpdateResponse,
    WorkBasicConfig, WorkBasicConfigResponse,
    StepBasicConfig, StepThemeConfig, StepWorldConfig, StepCharacterConfig,
    StepBasicConfigResponse, WorkThemeConfigResponse, WorkWorldConfigResponse, WorkCharacterConfigResponse,
    WorkStepStatus, StepConfigStatus,
    CharacterBasic, OutlineBasic, ChapterBasic
)
from app.models import User, Work, WorkWorldBuilding, CallType  # 导入模型
from app.middlewares import validate_resource_ownership
from app.services.deepseek_service import DeepSeekService
from app.schemas.deepseek import DeepSeekCallRequest
from fastapi.responses import StreamingResponse

logger = get_logger(__name__)

router = APIRouter()

# 创建资源所有权验证器
validate_work_ownership = validate_resource_ownership(Work)


# ===================== 作品索引构建（使用统一协调器） =====================

async def _trigger_work_index(db: Session, work_id: str, user_id: str):  # 6位UUID字符串
    """
    触发作品索引构建（使用统一索引协调器）
    
    场景：用户创建新作品
    策略：
    1. 立即构建作品结构索引
    2. 立即索引作品元信息向量
    3. 不索引章节（因为还没有章节）
    """
    try:
        from app.db.session import SessionLocal
        # from app.services.search.unified_index_coordinator import get_unified_index_coordinator  # 服务已删除
        
        logger.info(f"📚 [场景1] 触发作品索引: work_id={work_id}")
        
        # 创建独立的数据库会话
        db_session = SessionLocal()
        try:
            # 使用统一索引协调器
            # coordinator = await get_unified_index_coordinator()  # 服务已删除
            # result = await coordinator.on_work_created(db_session, work_id, user_id)  # 服务已删除
            result = {}  # 占位符
            
            logger.info(f"✅ 作品索引完成: {result}")
            
        finally:
            db_session.close()
            
    except Exception as e:
        logger.error(f"❌ 作品索引失败: work_id={work_id}, error={e}", exc_info=True)


@router.get("/{work_id}/index-status")
async def get_work_index_status(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品索引状态
    """
    try:
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        from app.services.search.faiss_local_search import get_faiss_search
        faiss_search = await get_faiss_search()
        
        # 检查作品是否有索引
        # 简单检查：查询作品的章节数和已索引章节数
        from app.models import Chapter
        total_chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == current_user.id
        ).count()
        
        # 检查 Faiss 索引中的章节数
        indexed_count = 0
        if faiss_search and hasattr(faiss_search, 'id_to_metadata'):
            for chapter_id, metadata in faiss_search.id_to_metadata.items():
                if metadata.get('work_id') == work_id:
                    indexed_count += 1
        
        # 判断索引状态
        if total_chapters == 0:
            status_text = "empty"  # 空作品
        elif indexed_count == 0:
            status_text = "pending"  # 待索引
        elif indexed_count < total_chapters:
            status_text = "building"  # 构建中
        else:
            status_text = "completed"  # 已完成
        
        return {
            "success": True,
            "data": {
                "work_id": work_id,
                "index_status": status_text,
                "total_chapters": total_chapters,
                "indexed_chapters": indexed_count,
                "progress": round(indexed_count / max(total_chapters, 1) * 100, 2)
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取作品索引状态失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取索引状态失败: {str(e)}"
        )

@router.post("/create", response_model=WorkDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_work(
    request: Request,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    # 手动解析参数，完全绕过 FastAPI 的参数解析机制
    try:
        body = await request.json()
        work_data = WorkCreate(**body)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid request body: {str(e)}")
    """
    创建新作品（包含基本信息和世界观构建）
    同时自动构建作品级索引
    """
    try:
        # 创建作品基本信息
        work = Work(
            work_name=work_data.work_name,
            novel_genre=work_data.novel_genre,
            writing_style=work_data.writing_style,
            core_selling_point=work_data.core_selling_point,
            target_audience=work_data.target_audience,
            protagonist_archetype=work_data.protagonist_archetype,
            core_theme=work_data.core_theme,
            basic_info_extra=work_data.basic_info_extra or {},
            user_id=current_user.id
        )
        
        db.add(work)
        db.commit()
        db.refresh(work)
        
        logger.info(f"Created work: {work.id} for user: {current_user.id}")
        
        # 如果包含世界观数据，创建世界观记录
        if work_data.worldbuilding:
            from app.models import WorkWorldBuilding
            worldbuilding = WorkWorldBuilding(
                work_id=work.id,
                user_id=current_user.id,
                environment_setting=work_data.worldbuilding.environment_setting,
                social_structure=work_data.worldbuilding.social_structure,
                rule_system=work_data.worldbuilding.rule_system,
                historical_background=work_data.worldbuilding.historical_background,
                worldbuilding_extra=work_data.worldbuilding.worldbuilding_extra or {}
            )
            db.add(worldbuilding)
            db.commit()
            logger.info(f"Created worldbuilding for work: {work.id}")
        
        # 使用统一索引协调器构建索引（不阻塞响应）
        asyncio.create_task(_trigger_work_index(db, work.id, current_user.id))
        
        logger.info(f"Triggered unified index coordinator for: {work.id}")
        
        return {
            "success": True,
            "message": "作品创建成功，正在构建索引...",
            "data": {
                "id": work.id,
                "work_name": work.work_name,
                "novel_genre": work.novel_genre,
                "writing_style": work.writing_style,
                "core_selling_point": work.core_selling_point,
                "target_audience": work.target_audience,
                "protagonist_archetype": work.protagonist_archetype,
                "core_theme": work.core_theme,
                "basic_info_extra": work.basic_info_extra,
                "created_at": work.created_at.isoformat(),
                "updated_at": work.updated_at.isoformat(),
                "index_status": "building"  # 索引构建状态
            }
        }
        
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to create work: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建作品失败: {str(e)}"
        )


# ===================== AI生成接口 =====================

@router.post("/{work_id}/generate/work-title/stream")
async def generate_work_title_stream(
    work_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    AI流式生成作品名称 - 简化版本，直接返回DeepSeek流式内容
    """
    # 获取请求ID
    request_id = request.headers.get("X-Request-ID")
    if not request_id:
        request_id = f"work_title_{current_user.id}_{int(asyncio.get_event_loop().time() * 1000)}"
    
    logger.info(f"开始流式生成作品名称: request_id={request_id}, work_id={work_id}")
    
    async def generate_stream():
        try:
            # 验证作品所有权
            work = db.query(Work).filter(
                Work.id == work_id, 
                Work.user_id == current_user.id
            ).first()
            
            if not work:
                error_data = {
                    "type": "error",
                    "message": "作品不存在或您无权访问",
                    "success": False,
                    "request_id": request_id
                }
                yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
                return
            
            # 构建生成提示词 - 使用作品信息作为用户输入
            user_input = f"小说类型：{work.novel_genre}，写作风格：{work.writing_style}"
            if work.core_selling_point:
                user_input += f"，核心卖点：{work.core_selling_point}"
            if work.target_audience:
                user_input += f"，目标读者：{work.target_audience}"
            if work.core_theme:
                user_input += f"，核心主题：{work.core_theme}"
            if work.protagonist_archetype:
                user_input += f"，主角原型：{work.protagonist_archetype}"
            
            # 构建上下文数据
            context_data = {
                "work_id": work_id,
                "novel_genre": work.novel_genre,
                "writing_style": work.writing_style,
                "core_selling_point": work.core_selling_point,
                "target_audience": work.target_audience,
                "core_theme": work.core_theme,
                "protagonist_archetype": work.protagonist_archetype
            }
            
            # 创建DeepSeek请求 - 让DeepSeek服务使用用户自定义的提示词模板
            deepseek_request = DeepSeekCallRequest(
                call_type=CallType.WORK_TITLE,
                user_input=user_input,
                context_data=context_data
            )
            
            # 创建DeepSeek服务实例
            deepseek_service = DeepSeekService(db)
            
            # 直接流式调用DeepSeek API，不做额外处理
            async for chunk in deepseek_service.process_call_stream_with_id(
                current_user.id, 
                deepseek_request,
                request_id
            ):
                # 格式化为SSE数据
                yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                
        except Exception as e:
            logger.error(f"生成作品名称时发生错误: {str(e)}")
            error_data = {
                "type": "error",
                "message": f"生成失败: {str(e)}",
                "success": False,
                "request_id": request_id
            }
            yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
    
    return StreamingResponse(
        generate_stream(),
        media_type="text/plain",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Request-ID": request_id
        }
    )

@router.post("/{work_id}/generate/protagonist-archetype/stream")
async def generate_protagonist_archetype_stream(
    work_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    AI流式生成主角原型 - 简化版本，直接返回DeepSeek流式内容
    """
    # 获取请求ID
    request_id = request.headers.get("X-Request-ID")
    if not request_id:
        request_id = f"protagonist_{current_user.id}_{int(asyncio.get_event_loop().time() * 1000)}"
    
    logger.info(f"开始流式生成主角原型: request_id={request_id}, work_id={work_id}")
    
    async def generate_stream():
        try:
            # 验证作品所有权
            work = db.query(Work).filter(
                Work.id == work_id, 
                Work.user_id == current_user.id
            ).first()
            
            if not work:
                error_data = {
                    "type": "error",
                    "message": "作品不存在或您无权访问",
                    "success": False,
                    "request_id": request_id
                }
                yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
                return
            
            # 构建生成提示词 - 使用作品信息作为用户输入
            user_input = f"作品名称：{work.work_name}，小说类型：{work.novel_genre}，写作风格：{work.writing_style}"
            
            # 构建上下文数据
            context_data = {
                "work_id": work_id,
                "work_name": work.work_name,
                "novel_genre": work.novel_genre,
                "writing_style": work.writing_style
            }
            
            # 创建DeepSeek请求 - 让DeepSeek服务使用用户自定义的提示词模板
            deepseek_request = DeepSeekCallRequest(
                call_type=CallType.PROTAGONIST_ARCHETYPE,
                user_input=user_input,
                context_data=context_data
            )
            
            # 创建DeepSeek服务实例
            deepseek_service = DeepSeekService(db)
            
            # 直接流式调用DeepSeek API，不做额外处理
            async for chunk in deepseek_service.process_call_stream_with_id(
                current_user.id, 
                deepseek_request,
                request_id
            ):
                # 直接转发DeepSeek的流式内容到前端
                yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    
        except Exception as e:
            logger.error(f"流式生成主角原型失败: request_id={request_id}, error={str(e)}")
            error_data = {
                "type": "error",
                "message": f"生成失败: {str(e)}",
                "success": False,
                "request_id": request_id
            }
            yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
    
    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Credentials": "true",
            "X-Request-ID": request_id,
        }
    )

@router.post("/{work_id}/generate/core-theme/stream")
async def generate_core_theme_stream(
    work_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    AI流式生成核心主题 - 简化版本，直接返回DeepSeek流式内容
    """
    # 获取请求ID
    request_id = request.headers.get("X-Request-ID")
    if not request_id:
        request_id = f"theme_{current_user.id}_{int(asyncio.get_event_loop().time() * 1000)}"
    
    logger.info(f"开始流式生成核心主题: request_id={request_id}, work_id={work_id}")
    
    async def generate_stream():
        try:
            # 验证作品所有权
            work = db.query(Work).filter(
                Work.id == work_id, 
                Work.user_id == current_user.id
            ).first()
            
            if not work:
                error_data = {
                    "type": "error",
                    "message": "作品不存在或您无权访问",
                    "success": False,
                    "request_id": request_id
                }
                yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
                return
            
            # 构建生成提示词 - 使用作品信息作为用户输入
            user_input = f"作品名称：{work.work_name}，小说类型：{work.novel_genre}，写作风格：{work.writing_style}"
            
            # 构建上下文数据
            context_data = {
                "work_id": work_id,
                "work_name": work.work_name,
                "novel_genre": work.novel_genre,
                "writing_style": work.writing_style
            }
            
            # 创建DeepSeek请求 - 让DeepSeek服务使用用户自定义的提示词模板
            deepseek_request = DeepSeekCallRequest(
                call_type=CallType.CORE_THEME,
                user_input=user_input,
                context_data=context_data
            )
            
            # 创建DeepSeek服务实例
            deepseek_service = DeepSeekService(db)
            
            # 直接流式调用DeepSeek API，不做额外处理
            async for chunk in deepseek_service.process_call_stream_with_id(
                current_user.id, 
                deepseek_request,
                request_id
            ):
                # 直接转发DeepSeek的流式内容到前端
                yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    
        except Exception as e:
            logger.error(f"流式生成核心主题失败: request_id={request_id}, error={str(e)}")
            error_data = {
                "type": "error",
                "message": f"生成失败: {str(e)}",
                "success": False,
                "request_id": request_id
            }
            yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
    
    return StreamingResponse(
        generate_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Credentials": "true",
            "X-Request-ID": request_id,
        }
    )

@router.post("/{work_id}/generate/core-conflict/stream")
async def generate_core_conflict_stream(
    work_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    流式生成核心冲突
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
                detail="作品不存在或您无权访问"
            )
        
        # 构建作品信息用于生成
        work_info = f"作品名称：{work.work_name}\n"
        work_info += f"小说类型：{work.novel_genre}\n"
        work_info += f"写作风格：{work.writing_style}\n"
        if work.protagonist_archetype:
            work_info += f"主角原型：{work.protagonist_archetype}\n"
        if work.core_theme:
            work_info += f"核心主题：{work.core_theme}\n"
        
        # 创建DeepSeek调用请求
        deepseek_request = DeepSeekCallRequest(
            call_type=CallType.CORE_CONFLICT,
            user_input=work_info
        )
        
        # 生成请求ID
        request_id = request.headers.get("X-Request-ID")
        if not request_id:
            request_id = f"conflict_{current_user.id}_{int(asyncio.get_event_loop().time() * 1000)}"
        
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        
        # 定义流式生成函数
        async def generate_stream():
            try:
                async for chunk in deepseek_service.process_call_stream_with_id(
                    current_user.id,
                    deepseek_request, 
                    request_id
                ):
                    # 直接转发DeepSeek的流式内容到前端
                    yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    
            except Exception as e:
                logger.error(f"流式生成核心冲突失败: request_id={request_id}, error={str(e)}")
                error_data = {
                    "type": "error",
                    "message": f"生成失败: {str(e)}",
                    "success": False,
                    "request_id": request_id
                }
                yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
        
        return StreamingResponse(
            generate_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Credentials": "true",
                "X-Request-ID": request_id,
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"核心冲突生成接口错误: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"生成核心冲突失败: {str(e)}"
        )


@router.post("/{work_id}/generate/main-plot-conflict/stream")
async def generate_main_plot_conflict_stream(
    work_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """生成主线冲突"""
    try:
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 构建上下文数据
        context_data = {
            "work_title": work.work_name,
            "genre": work.novel_genre,
            "style": work.writing_style,
            "protagonist": work.protagonist_archetype,
            "core_theme": work.core_theme
        }
        
        # 创建DeepSeek请求
        deepseek_request = DeepSeekCallRequest(
            call_type=CallType.MAIN_PLOT_CONFLICT,
            user_input=f"作品：{work.work_name}，类型：{work.novel_genre}，风格：{work.writing_style}",
            context_data=context_data
        )
        
        # 生成流式响应
        deepseek_service = DeepSeekService(db)
        
        async def generate():
            try:
                # 生成请求ID
                request_id = request.headers.get("X-Request-ID")
                if not request_id:
                    request_id = f"main_conflict_{current_user.id}_{int(asyncio.get_event_loop().time() * 1000)}"
                
                async for chunk in deepseek_service.process_call_stream_with_id(
                    current_user.id,
                    deepseek_request,
                    request_id
                ):
                    if isinstance(chunk, dict):
                        yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    else:
                        yield chunk
            except Exception as e:
                logger.error(f"生成主线冲突失败: {str(e)}")
                yield f"data: {{\"error\": \"{str(e)}\"}}\n\n"
        
        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Credentials": "true",
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"主线冲突生成接口错误: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"生成主线冲突失败: {str(e)}"
        )


@router.post("/{work_id}/generate/episodic-conflict/stream")
async def generate_episodic_conflict_stream(
    work_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """生成情景冲突"""
    try:
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 构建上下文数据
        context_data = {
            "work_title": work.work_name,
            "genre": work.novel_genre,
            "style": work.writing_style,
            "protagonist": work.protagonist_archetype,
            "core_theme": work.core_theme
        }
        
        # 创建DeepSeek请求
        deepseek_request = DeepSeekCallRequest(
            call_type=CallType.EPISODIC_CONFLICT,
            user_input=f"作品：{work.work_name}，类型：{work.novel_genre}，风格：{work.writing_style}",
            context_data=context_data
        )
        
        # 生成流式响应
        deepseek_service = DeepSeekService(db)
        
        async def generate():
            try:
                # 生成请求ID
                request_id = request.headers.get("X-Request-ID")
                if not request_id:
                    request_id = f"episodic_conflict_{current_user.id}_{int(asyncio.get_event_loop().time() * 1000)}"
                
                async for chunk in deepseek_service.process_call_stream_with_id(
                    current_user.id,
                    deepseek_request,
                    request_id
                ):
                    if isinstance(chunk, dict):
                        yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    else:
                        yield chunk
            except Exception as e:
                logger.error(f"生成情景冲突失败: {str(e)}")
                yield f"data: {{\"error\": \"{str(e)}\"}}\n\n"
        
        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Credentials": "true",
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"情景冲突生成接口错误: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"生成情景冲突失败: {str(e)}"
        )


@router.post("/{work_id}/generate/internal-conflict/stream")
async def generate_internal_conflict_stream(
    work_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """生成内在冲突"""
    try:
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权限访问"
            )
        
        # 构建上下文数据
        context_data = {
            "work_title": work.work_name,
            "genre": work.novel_genre,
            "style": work.writing_style,
            "protagonist": work.protagonist_archetype,
            "core_theme": work.core_theme
        }
        
        # 创建DeepSeek请求
        deepseek_request = DeepSeekCallRequest(
            call_type=CallType.INTERNAL_CONFLICT,
            user_input=f"作品：{work.work_name}，类型：{work.novel_genre}，风格：{work.writing_style}",
            context_data=context_data
        )
        
        # 生成流式响应
        deepseek_service = DeepSeekService(db)
        
        async def generate():
            try:
                # 生成请求ID
                request_id = request.headers.get("X-Request-ID")
                if not request_id:
                    request_id = f"internal_conflict_{current_user.id}_{int(asyncio.get_event_loop().time() * 1000)}"
                
                async for chunk in deepseek_service.process_call_stream_with_id(
                    current_user.id,
                    deepseek_request,
                    request_id
                ):
                    if isinstance(chunk, dict):
                        yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    else:
                        yield chunk
            except Exception as e:
                logger.error(f"生成内在冲突失败: {str(e)}")
                yield f"data: {{\"error\": \"{str(e)}\"}}\n\n"
        
        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Credentials": "true",
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"内在冲突生成接口错误: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"生成内在冲突失败: {str(e)}"
        )


@router.get("/list", response_model=WorkListResponse)
def list_works(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    work_name: Optional[str] = None,
    novel_genre: Optional[str] = None,
    writing_style: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取当前用户的作品列表
    """
    try:
        # 查询作品，包含世界观构建信息
        query = db.query(Work).filter(Work.user_id == current_user.id)
        
        # 添加筛选条件
        if work_name:
            query = query.filter(Work.work_name.ilike(f"%{work_name}%"))
        if novel_genre:
            query = query.filter(Work.novel_genre == novel_genre)
        if writing_style:
            query = query.filter(Work.writing_style == writing_style)
        
        # 计算总数
        total = query.count()
        
        # 分页查询
        works = query.offset(skip).limit(limit).all()
        
        # 批量获取世界观构建信息
        work_ids = [work.id for work in works]
        worldbuildings = {}
        if work_ids:
            worldbuilding_list = db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id.in_(work_ids)
            ).all()
            for wb in worldbuilding_list:
                worldbuildings[wb.work_id] = WorldBuildingResponse.model_validate(wb)
        
        # 批量计算总字数
        from app.models import Chapter
        work_ids = [work.id for work in works]
        word_counts = {}
        if work_ids:
            from sqlalchemy import func
            word_count_query = db.query(
                Chapter.work_id,
                func.sum(Chapter.word_count).label('total_words')
            ).filter(
                Chapter.work_id.in_(work_ids)
            ).group_by(Chapter.work_id).all()
            
            for work_id, total in word_count_query:
                word_counts[work_id] = total or 0
        
        # 构建响应数据
        works_data = []
        for work in works:
            work_response = WorkResponse.model_validate(work)
            work_response.worldbuilding = worldbuildings.get(work.id)
            work_response.total_words = word_counts.get(work.id, 0)
            works_data.append(work_response)
        
        return WorkListResponse(
            success=True,
            message="获取作品列表成功",
            data={"items": works_data, "total": total}
        )
        
    except Exception as e:
        logger.error(f"获取作品列表失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品列表失败: {str(e)}"
        )

# ===================== 配置管理API =====================

@router.get("/theme-config", response_model=WorkThemeConfigResponse)
def get_work_theme_config(
    workId: str = Query(..., description="作品ID"),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的主题配置信息
    
    返回标准格式：
    {
        "success": true,
        "message": "获取成功",
        "data": {
            "protagonist_archetype": "主角原型",
            "core_theme": "核心主题"
        }
    }
    """
    try:
        work_id = workId  # 使用传入的参数
        logger.info(f"[theme-config] 获取作品主题配置，workId: {work_id}, userId: {current_user.id}")
        
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            logger.warning(f"[theme-config] 作品不存在或无权限访问，workId: {work_id}, userId: {current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"作品不存在或您无权访问，作品ID: {work_id}"
            )
        
        logger.info(f"[theme-config] 找到作品: {work.work_name} (ID: {work.id})")
        
        # 构建主题配置数据（只包含主题相关字段）
        step_theme = StepThemeConfig(
            protagonist_archetype=work.protagonist_archetype,
            core_theme=work.core_theme
        )
        
        logger.info(f"[theme-config] 成功构建主题配置数据: 主角原型={step_theme.protagonist_archetype}, 核心主题={step_theme.core_theme}")
        
        return WorkThemeConfigResponse(
            success=True,
            message="获取作品主题配置成功",
            data=step_theme
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[theme-config] 获取作品主题配置失败: {str(e)}")
        logger.exception("[theme-config] 详细错误信息:")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品主题配置失败: {str(e)}"
        )

@router.get("/world-config", response_model=WorkWorldConfigResponse)
def get_work_world_config(
    workId: str = Query(..., description="作品ID"),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的世界观构建详情配置信息
    
    返回标准格式：
    {
        "success": true,
        "message": "获取成功",
        "data": {
            "env": ["环境设定1", "环境设定2"],
            "soc": ["社会结构1"],
            "rules": ["规则体系1"],
            "history": ["历史背景1"]
        }
    }
    """
    try:
        work_id = workId
        logger.info(f"[world-config] 获取作品世界观配置，workId: {work_id}, userId: {current_user.id}")
        
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            logger.warning(f"[world-config] 作品不存在或无权限访问，workId: {work_id}, userId: {current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"作品不存在或您无权访问，作品ID: {work_id}"
            )
        
        logger.info(f"[world-config] 找到作品: {work.work_name} (ID: {work.id})")
        
        # 获取世界观信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建世界观配置数据 - 确保始终返回数组格式
        env_data = []
        soc_data = []
        rules_data = []
        history_data = []
        
        if worldbuilding:
            logger.info(f"[world-config] 找到世界观记录，ID: {worldbuilding.id}")
            
            # 优先使用新的简化数据格式
            if worldbuilding.worldbuilding_extra and isinstance(worldbuilding.worldbuilding_extra, dict):
                simplified_data = worldbuilding.worldbuilding_extra.get("simplified_data", {})
                if isinstance(simplified_data, dict):
                    env_data = simplified_data.get("env", []) or []
                    soc_data = simplified_data.get("soc", []) or []
                    rules_data = simplified_data.get("rules", []) or []
                    history_data = simplified_data.get("history", []) or []
                    logger.info(f"[world-config] 使用简化数据格式: env={len(env_data)}, soc={len(soc_data)}, rules={len(rules_data)}, history={len(history_data)}")
                else:
                    logger.warning("[world-config] simplified_data 不是字典格式")
            
            # 如果没有简化数据，尝试从传统字段转换
            if not any([env_data, soc_data, rules_data, history_data]):
                logger.info("[world-config] 使用传统字段转换")
                if worldbuilding.environment_setting:
                    env_data = [worldbuilding.environment_setting]
                if worldbuilding.social_structure:
                    soc_data = [worldbuilding.social_structure]
                if worldbuilding.rule_system:
                    rules_data = [worldbuilding.rule_system]
                if worldbuilding.historical_background:
                    history_data = [worldbuilding.historical_background]
        else:
            logger.info("[world-config] 未找到世界观记录")
        
        # 确保所有字段都是数组
        step_world = StepWorldConfig(
            env=env_data if isinstance(env_data, list) else [str(env_data)] if env_data else [],
            soc=soc_data if isinstance(soc_data, list) else [str(soc_data)] if soc_data else [],
            rules=rules_data if isinstance(rules_data, list) else [str(rules_data)] if rules_data else [],
            history=history_data if isinstance(history_data, list) else [str(history_data)] if history_data else []
        )
        
        logger.info(f"[world-config] 成功构建世界观配置数据: env={len(step_world.env)}, soc={len(step_world.soc)}, rules={len(step_world.rules)}, history={len(step_world.history)}")
        
        return WorkWorldConfigResponse(
            success=True,
            message="获取作品世界观配置成功",
            data=step_world
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[world-config] 获取作品世界观配置失败: {str(e)}")
        logger.exception("[world-config] 详细错误信息:")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品世界观配置失败: {str(e)}"
        )

@router.get("/character-list", response_model=dict)
def get_work_character_list(
    workId: str = Query(..., description="作品ID"),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的角色列表（仅包含ID和名称）
    
    返回标准格式：
    {
        "success": true,
        "message": "获取成功",
        "data": {
            "characters": [{"id": "abc123", "name": "角色名"}],
            "character_count": 1
        }
    }
    """
    try:
        work_id = workId
        logger.info(f"[character-list] 获取作品角色列表，workId: {work_id}, userId: {current_user.id}")
        
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            logger.warning(f"[character-list] 作品不存在或无权限访问，workId: {work_id}, userId: {current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"作品不存在或您无权访问，作品ID: {work_id}"
            )
        
        logger.info(f"[character-list] 找到作品: {work.work_name} (ID: {work.id})")
        
        # 获取角色列表（仅查询ID和名称）
        from app.models import Character
        characters = db.query(Character.id, Character.name).filter(
            Character.work_id == work.id
        ).all()
        
        # 构建角色列表数据
        character_list = [
            {"id": character.id, "name": character.name}
            for character in characters
        ]
        
        logger.info(f"[character-list] 成功获取角色列表: 总角色数={len(character_list)}")
        
        return {
            "success": True,
            "message": "获取角色列表成功",
            "data": {
                "characters": character_list,
                "character_count": len(character_list)
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[character-list] 获取角色列表失败: {str(e)}")
        logger.exception("[character-list] 详细错误信息:")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取角色列表失败: {str(e)}"
        )

@router.get("/character-detail", response_model=dict)
def get_character_detail(
    workId: str = Query(..., description="作品ID"),
    characterId: str = Query(..., description="角色ID"),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    通过作品ID和角色ID获取单个角色的详情配置信息
    
    返回标准格式：
    {
        "success": true,
        "message": "获取成功",
        "data": {
            "id": "abc123",
            "name": "角色名",
            "description": "描述",
            "character_profile": {}
        }
    }
    """
    try:
        work_id = workId
        character_id = characterId
        logger.info(f"[character-detail] 获取角色详情，workId: {work_id}, characterId: {character_id}, userId: {current_user.id}")
        
        # 验证作品存在且属于当前用户
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            logger.warning(f"[character-detail] 作品不存在或无权限访问，workId: {work_id}, userId: {current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"作品不存在或您无权访问，作品ID: {work_id}"
            )
        
        # 获取指定角色详情
        from app.models import Character
        character = db.query(Character).filter(
            Character.id == character_id,
            Character.work_id == work.id,
            Character.user_id == current_user.id
        ).first()
        
        if not character:
            logger.warning(f"[character-detail] 角色不存在或无权限访问，characterId: {character_id}, workId: {work_id}, userId: {current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"角色不存在或您无权访问，角色ID: {character_id}"
            )
        
        logger.info(f"[character-detail] 找到角色: {character.name} (ID: {character.id})")
        
        # 构建角色详情数据
        character_data = {
            "id": character.id,
            "name": character.name,
            "description": character.description,
            "character_profile": character.character_extra.get("character_profile", {}) if character.character_extra else {}
        }
        
        logger.info(f"[character-detail] 成功获取角色详情: {character.name}")
        
        return {
            "success": True,
            "message": "获取角色详情成功",
            "data": character_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[character-detail] 获取角色详情失败: {str(e)}")
        logger.exception("[character-detail] 详细错误信息:")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取角色详情失败: {str(e)}"
        )

@router.get("/{work_id}", response_model=WorkDetailResponse)
def get_work(
    work: Work = Depends(validate_work_ownership),
    db: Session = Depends(get_db)
):
    """
    获取指定作品详情（包含世界观构建信息）
    """
    try:
        # 获取世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建响应数据
        worldbuilding_response = None
        if worldbuilding:
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        return WorkDetailResponse(
            success=True,
            message="获取作品详情成功",
            data=work_response
        )
        
    except Exception as e:
        logger.error(f"获取作品详情失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品详情失败: {str(e)}"
        )

@router.put("/{work_id}", response_model=WorkDetailResponse)
def update_work(
    work_data: WorkUpdate,
    work: Work = Depends(validate_work_ownership),
    db: Session = Depends(get_db)
):
    """
    更新作品信息（包含基本信息和世界观构建）
    """
    try:
        # 更新作品基本信息
        if work_data.work_name:
            work.work_name = work_data.work_name
        if work_data.novel_genre:
            work.novel_genre = work_data.novel_genre
        if work_data.writing_style:
            work.writing_style = work_data.writing_style
        if work_data.core_selling_point is not None:
            work.core_selling_point = work_data.core_selling_point
        if work_data.target_audience is not None:
            work.target_audience = work_data.target_audience
        if work_data.protagonist_archetype is not None:
            work.protagonist_archetype = work_data.protagonist_archetype
        if work_data.core_theme is not None:
            work.core_theme = work_data.core_theme
        if work_data.basic_info_extra is not None:
            work.basic_info_extra = work_data.basic_info_extra
        
        # 更新世界观构建信息
        if work_data.worldbuilding:
            # 查找现有的世界观记录
            worldbuilding = db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id == work.id
            ).first()
            
            if worldbuilding:
                # 更新现有记录
                if work_data.worldbuilding.environment_setting is not None:
                    worldbuilding.environment_setting = work_data.worldbuilding.environment_setting
                if work_data.worldbuilding.social_structure is not None:
                    worldbuilding.social_structure = work_data.worldbuilding.social_structure
                if work_data.worldbuilding.rule_system is not None:
                    worldbuilding.rule_system = work_data.worldbuilding.rule_system
                if work_data.worldbuilding.historical_background is not None:
                    worldbuilding.historical_background = work_data.worldbuilding.historical_background
                if work_data.worldbuilding.worldbuilding_extra is not None:
                    worldbuilding.worldbuilding_extra = work_data.worldbuilding.worldbuilding_extra
            else:
                # 创建新的世界观记录
                worldbuilding = WorkWorldBuilding(
                    work_id=work.id,
                    environment_setting=work_data.worldbuilding.environment_setting,
                    social_structure=work_data.worldbuilding.social_structure,
                    rule_system=work_data.worldbuilding.rule_system,
                    historical_background=work_data.worldbuilding.historical_background,
                    worldbuilding_extra=work_data.worldbuilding.worldbuilding_extra or {},
                    user_id=work.user_id
                )
                db.add(worldbuilding)
        
        db.commit()
        db.refresh(work)
        
        # 获取最新的世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建响应数据
        worldbuilding_response = None
        if worldbuilding:
            db.refresh(worldbuilding)
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        return WorkDetailResponse(
            success=True,
            message="更新作品成功",
            data=work_response
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"更新作品失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品失败: {str(e)}"
        )

@router.delete("/{work_id}", response_model=WorkDetailResponse)
async def delete_work(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    删除作品（完整清理所有关联数据）
    
    清理内容：
    - 作品基本信息
    - 世界观构建信息（cascade）
    - 卷和章节（cascade）
    - 角色和角色分类（cascade）
    - 设定和设定分类（cascade）
    - 矛盾冲突数据
    - 情节数据
    - Faiss 向量索引
    """
    logger.info(f"尝试删除作品，ID: {work_id}，用户ID: {current_user.id}")
    
    try:
        # 首先检查作品是否存在且属于当前用户
        work = db.query(Work).filter(Work.id == work_id, Work.user_id == current_user.id).first()
        
        if not work:
            logger.warning(f"删除失败: 作品不存在或不属于当前用户，作品ID: {work_id}，用户ID: {current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权删除"
            )
        
        # 记录要删除的作品信息
        logger.info(f"找到要删除的作品: ID={work.id}, 名称='{work.work_name}', 用户ID={work.user_id}")
        
        # 1. 清理 Faiss 索引（异步，不阻塞删除）
        try:
            from app.services.search.faiss_local_search import get_faiss_search
            faiss_search = await get_faiss_search()
            
            # 获取所有章节ID
            from app.models import Chapter
            chapter_ids = [ch.id for ch in db.query(Chapter).filter(Chapter.work_id == work_id).all()]
            
            # 批量删除索引
            for chapter_id in chapter_ids:
                try:
                    await faiss_search.delete_content(chapter_id)
                except Exception as e:
                    logger.warning(f"删除章节索引失败 {chapter_id}: {str(e)}")
            
            logger.info(f"✅ 清理 Faiss 索引完成：{len(chapter_ids)} 个章节")
        except Exception as e:
            logger.warning(f"清理 Faiss 索引失败: {str(e)}")
        
        # 2. 清理矛盾冲突数据
        try:
            from app.models import Conflict
            conflicts = db.query(Conflict).filter(Conflict.work_id == work_id).all()
            for conflict in conflicts:
                db.delete(conflict)
            logger.info(f"✅ 清理矛盾冲突数据：{len(conflicts)} 条")
        except Exception as e:
            logger.warning(f"清理矛盾冲突数据失败: {str(e)}")
        
        # 3. 清理情节数据
        try:
            from app.models import Plot
            plots = db.query(Plot).filter(Plot.work_id == work_id).all()
            for plot in plots:
                db.delete(plot)
            logger.info(f"✅ 清理情节数据：{len(plots)} 条")
        except Exception as e:
            logger.warning(f"清理情节数据失败: {str(e)}")
        
        # 4. 删除作品（级联删除关联数据）
        # cascade="all, delete-orphan" 会自动删除：
        # - worldbuilding（世界观）
        # - volumes（卷）
        # - chapters（章节）
        # - characters（角色，通过 category）
        # - settings（设定，通过 category）
        db.delete(work)
        db.commit()
        
        logger.info(f"✅ 成功删除作品及所有关联数据，ID: {work_id}")
        
        return WorkDetailResponse(
            success=True,
            message="删除作品成功",
            data={"id": work_id}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除作品时发生错误，作品ID: {work_id}，错误: {str(e)}")
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除作品失败: {str(e)}"
        )

# ===================== 快速配置API =====================

@router.put("/{work_id}/step-basic-config", response_model=StepBasicConfigResponse)
def update_work_step_basic_config(
    work_id: str,
    basic_data: StepBasicConfig,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新作品基本配置步骤（独立基本配置页面）
    
    包含基本配置项：
    - 作品名称
    - 小说类型
    - 写作风格
    - 核心卖点
    - 目标读者
    """
    try:
        logger.info(f"更新作品基本配置步骤，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 更新基本配置信息
        work.novel_genre = basic_data.novel_genre
        work.writing_style = basic_data.writing_style
        work.core_selling_point = basic_data.core_selling_point
        work.target_audience = basic_data.target_audience
        
        db.commit()
        db.refresh(work)
        
        # 返回基本配置响应
        basic_config = StepBasicConfig(
            novel_genre=work.novel_genre,
            writing_style=work.writing_style,
            core_selling_point=work.core_selling_point,
            target_audience=work.target_audience
        )
        
        return StepBasicConfigResponse(
            success=True,
            message="更新作品基本配置成功",
            data=basic_config
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"更新作品基本配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品基本配置失败: {str(e)}"
        )

@router.get("/{work_id}/step-basic-config", response_model=StepBasicConfigResponse)
def get_work_step_basic_config(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品基本配置步骤（独立基本配置页面）
    
    返回基本配置项：
    - 作品名称
    - 小说类型
    - 写作风格
    - 核心卖点
    - 目标读者
    """
    try:
        logger.info(f"获取作品基本配置步骤，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 构建基本配置响应
        basic_config = StepBasicConfig(
            novel_genre=work.novel_genre,
            writing_style=work.writing_style,
            core_selling_point=work.core_selling_point or "",
            target_audience=work.target_audience or ""
        )
        
        return StepBasicConfigResponse(
            success=True,
            message="获取作品基本配置成功",
            data=basic_config
        )
        
    except Exception as e:
        logger.error(f"获取作品基本配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品基本配置失败: {str(e)}"
        )

@router.put("/{work_id}/basic-config", response_model=WorkBasicConfigResponse)
def update_work_basic_config(
    work_id: str,
    basic_data: StepBasicConfig,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新作品基本配置（前置配置页面）
    
    包含四项基本配置：
    - 作品名称
    - 小说类型
    - 写作风格
    - 核心卖点
    - 目标读者
    """
    try:
        logger.info(f"更新作品基本配置，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 更新基本配置信息
        work.work_name = basic_data.work_name
        work.novel_genre = basic_data.novel_genre
        work.writing_style = basic_data.writing_style
        work.core_selling_point = basic_data.core_selling_point
        work.target_audience = basic_data.target_audience
        
        db.commit()
        db.refresh(work)
        
        # 返回基本配置响应
        basic_config = StepBasicConfig(
            work_name=work.work_name,
            novel_genre=work.novel_genre,
            writing_style=work.writing_style,
            core_selling_point=work.core_selling_point,
            target_audience=work.target_audience
        )
        
        return WorkBasicConfigResponse(
            success=True,
            message="更新作品基本配置成功",
            data=basic_config
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"更新作品基本配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品基本配置失败: {str(e)}"
        )

@router.get("/{work_id}/basic-config", response_model=WorkBasicConfigResponse)
def get_work_basic_config(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品基本配置（包含所有步骤配置）
    
    返回完整的配置数据：
    - stepTheme: 主题配置
    - stepWorld: 世界观配置
    - stepCharacter: 角色配置
    """
    try:
        logger.info(f"获取作品基本配置，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 获取世界观数据
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work_id
        ).first()
        
        # 构建主题配置
        step_theme = StepThemeConfig(
            protagonist_archetype=work.protagonist_archetype,
            core_theme=work.core_theme
        )
        
        # 构建世界观配置
        step_world = StepWorldConfig(
            env=worldbuilding.simplified_data.get('social', {}).get('env', []) if worldbuilding and worldbuilding.simplified_data else [],
            soc=worldbuilding.simplified_data.get('social', {}).get('soc', []) if worldbuilding and worldbuilding.simplified_data else [],
            rules=worldbuilding.simplified_data.get('social', {}).get('rules', []) if worldbuilding and worldbuilding.simplified_data else [],
            history=worldbuilding.simplified_data.get('social', {}).get('history', []) if worldbuilding and worldbuilding.simplified_data else []
        )
        
        # 构建角色配置（暂时为空）
        step_character = StepCharacterConfig(
            characters=[],
            character_count=0,
            main_characters=[],
            supporting_characters=[]
        )
        
        # 构建完整配置
        basic_config = WorkBasicConfig(
            stepTheme=step_theme,
            stepWorld=step_world,
            stepCharacter=step_character
        )
        
        return WorkBasicConfigResponse(
            success=True,
            message="获取作品基本配置成功",
            data=basic_config
        )
        
    except Exception as e:
        logger.error(f"获取作品基本配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品基本配置失败: {str(e)}"
        )

@router.put("/{work_id}/theme-config", response_model=WorkThemeConfigResponse)
def update_work_theme_config(
    work_id: str,
    theme_data: StepThemeConfig,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新作品主题配置
    
    专用于主题相关配置更新：
    - 主角原型
    - 核心主题
    
    优势：
    - 响应数据最小化，不包含basic_info_extra
    - 专注主题字段，性能更佳
    - 避免不必要的数据传输
    """
    try:
        logger.info(f"更新作品主题配置，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 更新作品名称、主角原型和核心主题
        work.work_name = theme_data.work_name
        if theme_data.protagonist_archetype is not None:
            work.protagonist_archetype = theme_data.protagonist_archetype
        if theme_data.core_theme is not None:
            work.core_theme = theme_data.core_theme
        
        db.commit()
        db.refresh(work)
        
        # 返回主题配置响应
        theme_config = StepThemeConfig(
            work_name=work.work_name,
            protagonist_archetype=work.protagonist_archetype,
            core_theme=work.core_theme
        )
        
        return WorkThemeConfigResponse(
            success=True,
            message="更新作品主题配置成功",
            data=theme_config
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"更新作品主题配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品主题配置失败: {str(e)}"
        )

@router.get("/{work_id}/step-theme-config", response_model=WorkThemeConfigResponse)
def get_work_step_theme_config(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品主题配置步骤（独立主题配置页面）
    
    返回主题配置项：
    - 作品名称
    - 主角原型
    - 核心主题
    """
    try:
        logger.info(f"获取作品主题配置步骤，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 构建主题配置响应
        theme_config = StepThemeConfig(
            work_name=work.work_name,
            protagonist_archetype=work.protagonist_archetype or "",
            core_theme=work.core_theme or ""
        )
        
        return WorkThemeConfigResponse(
            success=True,
            message="获取作品主题配置成功",
            data=theme_config
        )
        
    except Exception as e:
        logger.error(f"获取作品主题配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品主题配置失败: {str(e)}"
        )

def _analyze_step_status(work: Work, worldbuilding: Optional[WorkWorldBuilding]) -> WorkStepStatus:
    """
    分析作品的步骤完成状态
    基于已有数据智能判断各步骤的完成情况
    """
    step_configs = StepConfigStatus()
    steps_completed = [False, False, False, False]
    current_step = 0
    
    # Step 1: 基础配置分析
    step1_completed_count = 0
    
    # 检查类型主题配置
    if work.work_name and work.work_name != "未命名作品" and work.novel_genre != "其他" and work.writing_style != "其他":
        step_configs.genre = True
        step1_completed_count += 1
    
    # 检查世界观构建配置 - 只检查简化数据格式
    if worldbuilding and worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
        simplified_data = worldbuilding.worldbuilding_extra["simplified_data"]
        if any(simplified_data.get(field, []) for field in ["env", "soc", "rules", "history"]):
            step_configs.worldbuilding = True
            step1_completed_count += 1
    
    # TODO: 角色和冲突配置 (未来实现时从相关表查询)
    # step_configs.characters = check_characters(work.id)
    # step_configs.conflicts = check_conflicts(work.id)
    
    # Step1完成判断 (当前只检查已实现的功能)
    if step1_completed_count >= 2:  # 类型主题 + 世界观构建
        steps_completed[0] = True
        current_step = max(current_step, 1)
    
    # Step 2: 大纲架构 (未来实现)
    # TODO: 检查大纲配置
    # if check_outlines(work.id):
    #     step_configs.outline = True
    #     steps_completed[1] = True
    #     current_step = max(current_step, 2)
    
    # Step 3: 逻辑检查 (未来实现)  
    # TODO: 检查章节和初稿
    # if check_chapters_and_draft(work.id):
    #     step_configs.chapters = True
    #     step_configs.draft = True
    #     steps_completed[2] = True
    #     current_step = max(current_step, 3)
    
    # Step 4: 可选配置 (未来实现)
    # TODO: 检查逻辑校验和文学性
    # if check_optional_configs(work.id):
    #     step_configs.logic = True
    #     step_configs.style = True
    #     steps_completed[3] = True
    #     current_step = 4
    
    return WorkStepStatus(
        current_step=current_step,
        step_configs=step_configs,
        steps_completed=steps_completed
    )

@router.get("/{work_id}/complete", response_model=WorkCompleteConfigResponse)
def get_work_complete_config(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品的完整配置信息
    
    包含：
    - 基础信息和世界观构建
    - 角色、大纲、章节信息 (当前为占位)
    - 步骤完成状态
    - 配置版本信息
    
    支持未来扩展：当模块实现后，将自动包含真实数据
    """
    try:
        logger.info(f"获取作品完整配置，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 获取世界观构建信息
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建基础信息响应，包含简化数据格式
        worldbuilding_response = None
        if worldbuilding:
            worldbuilding_response = WorldBuildingResponse.model_validate(worldbuilding)
            # 从worldbuilding_extra中提取simplified_data
            if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
                simplified_data_dict = worldbuilding.worldbuilding_extra["simplified_data"]
                worldbuilding_response.simplified_data = SimplifiedWorldbuildingData.model_validate(simplified_data_dict)
        
        work_response = WorkResponse.model_validate(work)
        work_response.worldbuilding = worldbuilding_response
        
        # 分析步骤状态
        step_status = _analyze_step_status(work, worldbuilding)
        
        # 获取扩展信息 (当前为占位，未来扩展)
        characters = []  # TODO: 从角色表查询
        outlines = []    # TODO: 从大纲表查询  
        chapters = []    # TODO: 从章节表查询
        
        # 构建完整配置响应
        complete_config = WorkCompleteConfig(
            basic_info=work_response,
            characters=characters,
            outlines=outlines,
            chapters=chapters,
            step_status=step_status,
            config_version="1.0",
            last_updated=work.updated_at
        )
        
        return WorkCompleteConfigResponse(
            success=True,
            message="获取作品完整配置成功",
            data=complete_config
        )
        
    except Exception as e:
        logger.error(f"获取作品完整配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取作品完整配置失败: {str(e)}"
        )

@router.put("/{work_id}/config", response_model=WorkConfigUpdateResponse)
def update_work_config(
    work_id: str,
    config_data: WorkConfigUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新作品配置信息 (优化版本：返回简化响应)
    
    支持部分更新：
    - 基础信息更新 (已实现)
    - 步骤状态更新
    - 未来模块配置更新 (预留)
    
    向后兼容：新版本的配置更新不会破坏旧版本数据
    优化：只返回必要的基础信息，不包含basic_info_extra
    """
    try:
        logger.info(f"更新作品配置，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 更新基础信息
        if config_data.basic_info:
            if config_data.basic_info.work_name:
                work.work_name = config_data.basic_info.work_name
            if config_data.basic_info.novel_genre:
                work.novel_genre = config_data.basic_info.novel_genre
            if config_data.basic_info.writing_style:
                work.writing_style = config_data.basic_info.writing_style
            
            # 仅在确实需要时更新basic_info_extra
            if config_data.basic_info.basic_info_extra is not None:
                work.basic_info_extra = config_data.basic_info.basic_info_extra
            
            # 更新世界观信息
            if config_data.basic_info.worldbuilding:
                worldbuilding = db.query(WorkWorldBuilding).filter(
                    WorkWorldBuilding.work_id == work.id
                ).first()
                
                wb_data = config_data.basic_info.worldbuilding
                
                if worldbuilding:
                    # 更新现有记录
                    if wb_data.environment_setting is not None:
                        worldbuilding.environment_setting = wb_data.environment_setting
                    if wb_data.social_structure is not None:
                        worldbuilding.social_structure = wb_data.social_structure
                    if wb_data.rule_system is not None:
                        worldbuilding.rule_system = wb_data.rule_system
                    if wb_data.historical_background is not None:
                        worldbuilding.historical_background = wb_data.historical_background
                    if wb_data.worldbuilding_extra is not None:
                        worldbuilding.worldbuilding_extra = wb_data.worldbuilding_extra
                    
                    # 处理简化数据格式
                    if wb_data.simplified_data is not None:
                        if not worldbuilding.worldbuilding_extra:
                            worldbuilding.worldbuilding_extra = {}
                        worldbuilding.worldbuilding_extra["simplified_data"] = wb_data.simplified_data.model_dump()
                        
                else:
                    # 创建新记录 - 只使用新的简化格式
                    extra_data = wb_data.worldbuilding_extra or {}
                    if wb_data.simplified_data:
                        extra_data["simplified_data"] = wb_data.simplified_data.model_dump()
                        
                    worldbuilding = WorkWorldBuilding(
                        work_id=work.id,
                        environment_setting=wb_data.environment_setting,
                        social_structure=wb_data.social_structure,
                        rule_system=wb_data.rule_system,
                        historical_background=wb_data.historical_background,
                        worldbuilding_extra=extra_data,
                        user_id=work.user_id
                    )
                    db.add(worldbuilding)
        
        # 更新步骤状态 (存储在专门的extra字段中)
        if config_data.step_status:
            if not work.basic_info_extra:
                work.basic_info_extra = {}
            work.basic_info_extra["step_status"] = config_data.step_status.model_dump()
        
        db.commit()
        db.refresh(work)
        
        # 返回简化响应，只包含基础字段，不包含basic_info_extra
        return WorkConfigUpdateResponse(
            success=True,
            message="更新作品配置成功",
            data={
                "work_id": work.id, 
                "work_name": work.work_name,
                "novel_genre": work.novel_genre,
                "writing_style": work.writing_style,
                "updated_at": work.updated_at
            }
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"更新作品配置失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新作品配置失败: {str(e)}"
        )

# ===================== 未来扩展预留接口 =====================

@router.get("/{work_id}/characters", response_model=WorkConfigUpdateResponse)
def get_work_characters(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品角色信息 (预留接口)
    
    当角色模块实现后，此接口将返回完整的角色数据
    当前返回占位数据
    """
    # 验证作品所有权
    work = db.query(Work).filter(
        Work.id == work_id, 
        Work.user_id == current_user.id
    ).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="作品不存在或您无权访问"
        )
    
    # TODO: 实现角色查询逻辑
    return WorkConfigUpdateResponse(
        success=True,
        message="获取角色信息成功 (当前为占位实现)",
        data={"characters": [], "placeholder": True}
    )

@router.get("/{work_id}/outlines", response_model=WorkConfigUpdateResponse)  
def get_work_outlines(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取作品大纲信息 (预留接口)
    
    当大纲模块实现后，此接口将返回完整的大纲数据
    当前返回占位数据
    """
    # 验证作品所有权
    work = db.query(Work).filter(
        Work.id == work_id, 
        Work.user_id == current_user.id
    ).first()
    
    if not work:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="作品不存在或您无权访问"
        )
    
    # TODO: 实现大纲查询逻辑
    return WorkConfigUpdateResponse(
        success=True,
        message="获取大纲信息成功 (当前为占位实现)",
        data={"outlines": [], "placeholder": True}
    )

# ===================== 世界观设定独立接口 =====================

@router.put("/{work_id}/worldbuilding", response_model=WorldBuildingApiResponse)
def save_worldbuilding(
    work_id: str,
    worldbuilding_data: WorldBuildingUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    独立保存世界观设定
    
    支持新的简化数据格式，根据用户关键词个数生成对应的数据结构
    """
    try:
        logger.info(f"保存世界观设定，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 查找现有的世界观记录
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        if worldbuilding:
            # 更新现有记录
            if worldbuilding_data.environment_setting is not None:
                worldbuilding.environment_setting = worldbuilding_data.environment_setting
            if worldbuilding_data.social_structure is not None:
                worldbuilding.social_structure = worldbuilding_data.social_structure
            if worldbuilding_data.rule_system is not None:
                worldbuilding.rule_system = worldbuilding_data.rule_system
            if worldbuilding_data.historical_background is not None:
                worldbuilding.historical_background = worldbuilding_data.historical_background
            if worldbuilding_data.worldbuilding_extra is not None:
                worldbuilding.worldbuilding_extra = worldbuilding_data.worldbuilding_extra
            
            # 处理新的简化数据格式
            if worldbuilding_data.simplified_data is not None:
                if not worldbuilding.worldbuilding_extra:
                    worldbuilding.worldbuilding_extra = {}
                worldbuilding.worldbuilding_extra["simplified_data"] = worldbuilding_data.simplified_data.model_dump()
                
        else:
            # 创建新记录
            extra_data = worldbuilding_data.worldbuilding_extra or {}
            if worldbuilding_data.simplified_data:
                extra_data["simplified_data"] = worldbuilding_data.simplified_data.model_dump()
                
            worldbuilding = WorkWorldBuilding(
                work_id=work.id,
                environment_setting=worldbuilding_data.environment_setting,
                social_structure=worldbuilding_data.social_structure,
                rule_system=worldbuilding_data.rule_system,
                historical_background=worldbuilding_data.historical_background,
                worldbuilding_extra=extra_data,
                user_id=work.user_id
            )
            db.add(worldbuilding)
        
        db.commit()
        db.refresh(worldbuilding)
        
        # 异步更新世界观索引（不阻塞响应）
        asyncio.create_task(_update_worldbuilding_index_async(work_id, current_user.id, worldbuilding))
        
        # 构建响应，包含简化数据格式
        response_data = WorldBuildingResponse.model_validate(worldbuilding)
        
        # 从worldbuilding_extra中提取simplified_data
        if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            simplified_data_dict = worldbuilding.worldbuilding_extra["simplified_data"]
            response_data.simplified_data = SimplifiedWorldbuildingData.model_validate(simplified_data_dict)
        
        return WorldBuildingApiResponse(
            success=True,
            message="保存世界观设定成功",
            data=response_data
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"保存世界观设定失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存世界观设定失败: {str(e)}"
        )

@router.get("/{work_id}/worldbuilding", response_model=WorldBuildingApiResponse)
def get_worldbuilding(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取世界观设定
    
    返回包含简化数据格式的世界观设定
    """
    try:
        logger.info(f"获取世界观设定，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 查找世界观记录
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        if not worldbuilding:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="世界观设定不存在"
            )
        
        # 构建响应，包含简化数据格式
        response_data = WorldBuildingResponse.model_validate(worldbuilding)
        
        # 从worldbuilding_extra中提取simplified_data
        if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            simplified_data_dict = worldbuilding.worldbuilding_extra["simplified_data"]
            response_data.simplified_data = SimplifiedWorldbuildingData.model_validate(simplified_data_dict)
        
        return WorldBuildingApiResponse(
            success=True,
            message="获取世界观设定成功",
            data=response_data
        )
        
    except Exception as e:
        logger.error(f"获取世界观设定失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取世界观设定失败: {str(e)}"
        )

# ===================== 简化世界观设定接口 =====================

@router.put("/{work_id}/worldbuilding-simple", response_model=SimplifiedWorldbuildingApiResponse)
def save_simplified_worldbuilding(
    work_id: str,
    worldbuilding_data: SimplifiedWorldbuildingUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    保存简化世界观设定 - 只包含必要的4个字段
    
    入参格式：
    {
        "env": ["地理环境：这片大陆被称作"雾霭之境"..."],
        "soc": ["", ""],
        "rules": ["", ""],
        "history": ["", ""]
    }
    """
    try:
        logger.info(f"保存简化世界观设定，作品ID: {work_id}")
        logger.info(f"接收到的数据: {worldbuilding_data.model_dump()}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            logger.error(f"作品不存在或无权访问: work_id={work_id}, user_id={current_user.id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 查找现有的世界观记录
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        if worldbuilding:
            # 更新现有记录 - 只使用新的简化数据格式
            # 创建新的dict对象确保SQLAlchemy检测到变化
            updated_extra = worldbuilding.worldbuilding_extra.copy() if worldbuilding.worldbuilding_extra else {}
            updated_extra["simplified_data"] = {
                "env": worldbuilding_data.env,
                "soc": worldbuilding_data.soc,
                "rules": worldbuilding_data.rules,
                "history": worldbuilding_data.history
            }
            
            # 重新赋值整个字段，确保SQLAlchemy检测到变化
            worldbuilding.worldbuilding_extra = updated_extra
            
            # 显式标记字段为脏数据
            from sqlalchemy.orm.attributes import flag_modified
            flag_modified(worldbuilding, 'worldbuilding_extra')
            
        else:
            # 创建新记录 - 只使用新的简化数据格式
            worldbuilding = WorkWorldBuilding(
                work_id=work.id,
                worldbuilding_extra={
                    "simplified_data": {
                        "env": worldbuilding_data.env,
                        "soc": worldbuilding_data.soc,
                        "rules": worldbuilding_data.rules,
                        "history": worldbuilding_data.history
                    }
                },
                user_id=work.user_id
            )
            db.add(worldbuilding)
        
        db.commit()
        db.refresh(worldbuilding)
        
        # 异步更新世界观索引（不阻塞响应）
        asyncio.create_task(_update_worldbuilding_index_async(work_id, current_user.id, worldbuilding))
        
        # 构建简化响应数据 - 直接使用保存的数据而不是依赖数据库读取
        response_data = SimplifiedWorldbuildingResponse(
            env=worldbuilding_data.env,
            soc=worldbuilding_data.soc,
            rules=worldbuilding_data.rules,
            history=worldbuilding_data.history
        )
        
        # 添加日志确认保存后的数据状态
        logger.info(f"保存后数据库状态 - worldbuilding_extra: {worldbuilding.worldbuilding_extra}")
        logger.info(f"响应数据: {response_data.model_dump()}")
        
        return SimplifiedWorldbuildingApiResponse(
            success=True,
            message="保存世界观设定成功",
            data=response_data
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"保存简化世界观设定失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"保存世界观设定失败: {str(e)}"
        )

@router.get("/{work_id}/worldbuilding-simple", response_model=SimplifiedWorldbuildingApiResponse)
def get_simplified_worldbuilding(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取简化世界观设定 - 只返回必要的4个字段
    
    返回格式：
    {
        "env": ["地理环境：这片大陆被称作"雾霭之境"..."],
        "soc": ["", ""],
        "rules": ["", ""],
        "history": ["", ""]
    }
    """
    try:
        logger.info(f"获取简化世界观设定，作品ID: {work_id}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id, 
            Work.user_id == current_user.id
        ).first()
        
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或您无权访问"
            )
        
        # 查找世界观记录
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work.id
        ).first()
        
        # 构建响应数据
        if worldbuilding and worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            # 优先使用简化数据格式
            simplified_data = worldbuilding.worldbuilding_extra["simplified_data"]
            response_data = SimplifiedWorldbuildingResponse(
                env=simplified_data.get("env", []),
                soc=simplified_data.get("soc", []),
                rules=simplified_data.get("rules", []),
                history=simplified_data.get("history", [])
            )
        elif worldbuilding:
            # 兼容旧数据：从传统字段转换
            response_data = SimplifiedWorldbuildingResponse(
                env=[worldbuilding.environment_setting] if worldbuilding.environment_setting else [],
                soc=[worldbuilding.social_structure] if worldbuilding.social_structure else [],
                rules=[worldbuilding.rule_system] if worldbuilding.rule_system else [],
                history=[worldbuilding.historical_background] if worldbuilding.historical_background else []
            )
        else:
            # 没有数据时返回空数组
            response_data = SimplifiedWorldbuildingResponse(
                env=[],
                soc=[],
                rules=[],
                history=[]
            )
        
        return SimplifiedWorldbuildingApiResponse(
            success=True,
            message="获取世界观设定成功",
            data=response_data
        )
        
    except Exception as e:
        logger.error(f"获取简化世界观设定失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取世界观设定失败: {str(e)}"
        )


# ===================== 作品封面管理接口 =====================

@router.post("/{work_id}/cover", response_model=dict)
def update_work_cover(
    work_id: str,
    cover_data: dict,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新作品封面 URL
    
    前端先上传图片到 MinIO，然后将 URL 发送到这个接口保存
    
    请求体:
    {
        "cover_url": "https://img.cosvast.cn/ainovel-public/user_1/covers/xxx.jpg"
    }
    """
    try:
        # 验证作品所有权
        work = db.query(Work).filter(Work.id == work_id, Work.user_id == current_user.id).first()
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        # 获取封面 URL
        cover_url = cover_data.get("cover_url")
        if not cover_url:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="缺少 cover_url 参数"
            )
        
        # 验证 URL 格式（简单验证）
        if not cover_url.startswith(("http://", "https://")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="无效的图片 URL"
            )
        
        # 更新作品封面URL
        work.cover_image = cover_url
        db.commit()
        db.refresh(work)
        
        logger.info(f"作品封面更新成功: work_id={work_id}, url={cover_url}")
        
        return {
            "success": True,
            "message": "封面更新成功",
            "data": {
                "cover_url": cover_url,
                "work_id": work_id
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新作品封面失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新封面失败: {str(e)}"
        )


@router.delete("/{work_id}/cover", response_model=dict)
def delete_work_cover(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    删除作品封面（清空数据库中的封面 URL）
    
    注意：MinIO 中的文件需要前端自行删除
    """
    try:
        # 验证作品所有权
        work = db.query(Work).filter(Work.id == work_id, Work.user_id == current_user.id).first()
        if not work:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="作品不存在或无权访问"
            )
        
        if not work.cover_image:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="作品没有封面"
            )
        
        # 清空封面URL
        work.cover_image = None
        db.commit()
        
        logger.info(f"作品封面删除成功: work_id={work_id}")
        
        return {
            "success": True,
            "message": "封面删除成功",
            "data": {
                "work_id": work_id
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除作品封面失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除封面失败: {str(e)}"
        )


# ===================== 世界观索引构建 =====================

async def _update_worldbuilding_index_async(work_id: str, user_id: str, worldbuilding: WorkWorldBuilding):  # 6位UUID字符串
    """
    异步更新世界观索引
    类似 Cursor 的文件保存时立即索引
    """
    try:
        from app.db.session import SessionLocal
        from app.services.search.worldbuilding_index_service import get_worldbuilding_index_service
        
        logger.info(f"开始更新世界观索引: work_id={work_id}, user_id={user_id}")
        
        # 获取世界观索引服务
        index_service = await get_worldbuilding_index_service()
        if not index_service:
            logger.warning("世界观索引服务不可用")
            return
        
        # 更新索引
        success = await index_service.index_worldbuilding(
            work_id=work_id,
            user_id=user_id,
            worldbuilding=worldbuilding
        )
        
        if success:
            logger.info(f"✅ 世界观索引更新成功: work_id={work_id}")
        else:
            logger.error(f"❌ 世界观索引更新失败: work_id={work_id}")
            
    except Exception as e:
        logger.error(f"世界观索引更新异常: work_id={work_id}, error={e}")