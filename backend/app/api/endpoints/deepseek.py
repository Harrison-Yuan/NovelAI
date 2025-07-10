"""
DeepSeek API路由端点
提供DeepSeek API调用、会话管理、统计等功能的HTTP接口
"""
import logging
import json
import asyncio
from typing import List, Optional, Dict, Set
from fastapi import APIRouter, Depends, HTTPException, status, Query, Path, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models import User, CallType, DeepSeekCall, DeepSeekSession
from app.services.deepseek_service import DeepSeekService, DeepSeekAPIError
from app.core.settings import ENV  # 添加环境变量导入
from sqlalchemy import and_
from app.schemas.deepseek import (
    DeepSeekCallRequest, DeepSeekCallApiResponse,
    DeepSeekSessionResponse, DeepSeekSessionApiResponse, SessionListApiResponse, SessionCallHistoryApiResponse,
    DeepSeekStatsApiResponse,
    PromptTemplateCreate, PromptTemplateUpdate, PromptTemplateResponse,
    PromptTemplateApiResponse, PromptTemplateListApiResponse
)

logger = logging.getLogger(__name__)
router = APIRouter()

# 全局任务管理器，用于跟踪和取消正在进行的流式任务
active_tasks: Dict[str, asyncio.Task] = {}
cancelled_requests: Set[str] = set()


# ===================== DeepSeek API调用 =====================

@router.post("/call", response_model=DeepSeekCallApiResponse, status_code=status.HTTP_200_OK)
async def deepseek_call(
    request: DeepSeekCallRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    处理DeepSeek API调用
    
    - **call_type**: 调用类型，决定使用哪个提示词模板
    - **user_input**: 用户输入内容
    - **session_id**: 可选，会话ID用于保持上下文连续性
    - **session_name**: 可选，创建新会话时的名称
    - **context_data**: 可选，额外的上下文数据
    
    Returns:
        包含AI响应、调用统计等信息的结果
    """
    try:
        logger.info(f"处理DeepSeek调用: user_id={current_user.id}, call_type={request.call_type}")
        
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        result = await deepseek_service.process_call(current_user.id, request)
        
        return DeepSeekCallApiResponse(
            success=True,
            message="DeepSeek API调用成功",
            data=result
        )
        
    except DeepSeekAPIError as e:
        logger.error(f"DeepSeek API调用失败: user_id={current_user.id}, error={e.message}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"DeepSeek API调用失败: {e.message}"
        )
    except ValueError as e:
        logger.warning(f"DeepSeek调用参数错误: user_id={current_user.id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"处理DeepSeek调用时发生异常: user_id={current_user.id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="处理调用时发生异常"
        )


@router.post("/call/stream")
async def deepseek_call_stream(
    request_body: DeepSeekCallRequest,
    http_request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    流式处理DeepSeek API调用（优化版：支持请求ID和任务取消）
    
    - **call_type**: 调用类型，决定使用哪个提示词模板
    - **user_input**: 用户输入内容
    - **session_id**: 可选，会话ID用于保持上下文连续性
    - **session_name**: 可选，创建新会话时的名称
    - **context_data**: 可选，额外的上下文数据
    
    Headers:
        - **X-Request-ID**: 可选，请求唯一标识符，用于任务管理和取消
    
    Returns:
        Server-Sent Events流式响应
    """
    # 获取请求ID
    request_id = http_request.headers.get("X-Request-ID")
    if not request_id:
        request_id = f"req_{current_user.id}_{int(asyncio.get_event_loop().time() * 1000)}"
    
    logger.info(f"开始处理流式请求: request_id={request_id}, user_id={current_user.id}, call_type={request_body.call_type}")
    
    async def generate_stream():
        try:
            # 取消同一用户的同类型任务（可选：根据需求决定是否启用）
            # cancel_user_tasks(current_user.id, request_body.call_type.value)
            
            # 创建DeepSeek服务实例
            deepseek_service = DeepSeekService(db)
            
            # 直接使用异步生成器，不包装为Task
            async def stream_generator():
                try:
                    async for chunk in deepseek_service.process_call_stream_with_id(
                        current_user.id, 
                        request_body,
                        request_id
                    ):
                        # 检查是否已被取消
                        if request_id in cancelled_requests:
                            logger.info(f"检测到取消信号，停止流式处理: request_id={request_id}")
                            yield {
                                "type": "cancelled",
                                "message": "请求已被取消",
                                "request_id": request_id
                            }
                            break
                        
                        yield chunk
                        
                        # 如果是错误或完成，结束流
                        if chunk.get("type") in ["error", "complete"]:
                            break
                except asyncio.CancelledError:
                    logger.info(f"流式任务被取消: request_id={request_id}")
                    yield {
                        "type": "cancelled",
                        "message": "请求已被取消",
                        "request_id": request_id
                    }
                finally:
                    # 清理任务记录
                    if request_id in active_tasks:
                        del active_tasks[request_id]
                    if request_id in cancelled_requests:
                        cancelled_requests.remove(request_id)
            
            # 记录活跃的流式生成器（用于取消控制）
            active_tasks[request_id] = True  # 简化为布尔值标记
            
            try:
                async for chunk in stream_generator():
                    # 格式化为SSE格式
                    sse_data = f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                    yield sse_data
            except asyncio.CancelledError:
                logger.info(f"流式响应生成被取消: request_id={request_id}")
                
        except DeepSeekAPIError as e:
            logger.error(f"DeepSeek流式调用失败: request_id={request_id}, user_id={current_user.id}, error={e.message}")
            error_data = {
                "type": "error",
                "message": f"DeepSeek API调用失败: {e.message}",
                "success": False,
                "request_id": request_id
            }
            yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.error(f"处理DeepSeek流式调用时发生异常: request_id={request_id}, user_id={current_user.id}, error={str(e)}")
            
            # 检查是否是数据库并发相关的错误
            error_message = "处理调用时发生异常"
            if "database" in str(e).lower() or "connection" in str(e).lower():
                error_message = "数据库连接错误，请稍后重试"
            elif "timeout" in str(e).lower():
                error_message = "请求超时，请稍后重试"
            elif "conflict" in str(e).lower() or "constraint" in str(e).lower():
                error_message = "并发请求冲突，请稍后重试"
            
            error_data = {
                "type": "error", 
                "message": error_message,
                "success": False,
                "request_id": request_id,
                "details": str(e) if ENV == "development" else None  # 开发环境显示详细错误
            }
            yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
        finally:
            # 最终清理
            if request_id in active_tasks:
                del active_tasks[request_id]
            if request_id in cancelled_requests:
                cancelled_requests.remove(request_id)
    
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


def cancel_user_tasks(user_id: int, call_type: str = None):
    """取消指定用户的活跃任务"""
    cancelled_count = 0
    for request_id in list(active_tasks.keys()):
        # 简单的用户ID匹配（可以根据需要优化匹配逻辑）
        if str(user_id) in request_id:
            if call_type is None or call_type in request_id:
                cancelled_requests.add(request_id)
                cancelled_count += 1
                logger.info(f"取消用户任务: user_id={user_id}, request_id={request_id}")
    
    if cancelled_count > 0:
        logger.info(f"已取消用户 {user_id} 的 {cancelled_count} 个任务")


@router.post("/call/cancel/{request_id}")
async def cancel_request(
    request_id: str = Path(..., description="要取消的请求ID"),
    current_user: User = Depends(get_current_user)
):
    """
    取消指定的流式请求
    
    - **request_id**: 要取消的请求ID
    
    Returns:
        取消操作的结果
    """
    if request_id in active_tasks:
        # 添加到取消列表
        cancelled_requests.add(request_id)
        
        logger.info(f"用户取消请求: user_id={current_user.id}, request_id={request_id}")
        
        return {
            "success": True,
            "message": f"请求 {request_id} 已被取消",
            "request_id": request_id
        }
    else:
        return {
            "success": False,
            "message": f"请求 {request_id} 不存在或已完成",
            "request_id": request_id
        }


# ===================== 会话管理 =====================

@router.get("/sessions", response_model=SessionListApiResponse)
def get_user_sessions(
    call_type: Optional[CallType] = Query(None, description="筛选特定类型的会话"),
    is_active: Optional[bool] = Query(None, description="筛选活跃/非活跃会话"),
    limit: int = Query(20, ge=1, le=100, description="返回数量限制"),
    offset: int = Query(0, ge=0, description="偏移量"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取用户的DeepSeek会话列表
    
    - **call_type**: 可选，筛选特定类型的会话
    - **is_active**: 可选，筛选活跃或非活跃会话
    - **limit**: 返回数量限制（1-100）
    - **offset**: 偏移量，用于分页
    
    Returns:
        用户会话列表
    """
    try:
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        sessions = deepseek_service.get_user_sessions(
            user_id=current_user.id,
            call_type=call_type,
            is_active=is_active,
            limit=limit,
            offset=offset
        )
        
        # 转换为响应格式
        session_responses = []
        for session in sessions:
            # 统计会话中的调用次数
            call_count = db.query(DeepSeekCall).filter(
                DeepSeekCall.session_id == session.id
            ).count()
            
            session_response = DeepSeekSessionResponse(
                id=session.id,
                user_id=session.user_id,
                call_type=session.call_type,
                session_name=session.session_name,
                context_data=session.context_data,
                is_active=session.is_active,
                created_at=session.created_at,
                updated_at=session.updated_at,
                call_count=call_count
            )
            session_responses.append(session_response)
        
        return SessionListApiResponse(
            success=True,
            message="获取会话列表成功",
            data=session_responses
        )
        
    except Exception as e:
        logger.error(f"获取用户会话失败: user_id={current_user.id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取会话列表失败"
        )


@router.get("/sessions/{session_id}/history", response_model=SessionCallHistoryApiResponse)
def get_session_history(
    session_id: str = Path(..., description="会话ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取指定会话的调用历史
    
    - **session_id**: 会话ID
    
    Returns:
        会话详情和调用历史记录
    """
    try:
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        history = deepseek_service.get_session_history(current_user.id, session_id)
        
        if not history:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="会话不存在或无权访问"
            )
        
        return SessionCallHistoryApiResponse(
            success=True,
            message="获取会话历史成功",
            data=history
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取会话历史失败: user_id={current_user.id}, session_id={session_id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取会话历史失败"
        )


@router.patch("/sessions/{session_id}/deactivate")
def deactivate_session(
    session_id: str = Path(..., description="会话ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    停用指定会话
    
    - **session_id**: 会话ID
    
    Returns:
        操作结果
    """
    try:
        session = db.query(DeepSeekSession).filter(
            and_(
                DeepSeekSession.id == session_id,
                DeepSeekSession.user_id == current_user.id
            )
        ).first()
        
        if not session:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="会话不存在或无权访问"
            )
        
        session.is_active = False
        db.commit()
        
        return {
            "success": True,
            "message": "会话已停用",
            "data": {"session_id": session_id}
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"停用会话失败: user_id={current_user.id}, session_id={session_id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="停用会话失败"
        )


# ===================== 统计数据 =====================

@router.get("/stats", response_model=DeepSeekStatsApiResponse)
def get_user_stats(
    days: int = Query(30, ge=1, le=365, description="统计天数（1-365）"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取用户的DeepSeek使用统计
    
    - **days**: 统计最近N天的数据（默认30天）
    
    Returns:
        包含调用次数、token使用量、成本等统计信息
    """
    try:
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        stats = deepseek_service.get_user_stats(current_user.id, days)
        
        return DeepSeekStatsApiResponse(
            success=True,
            message="获取统计数据成功",
            data=stats
        )
        
    except Exception as e:
        logger.error(f"获取用户统计失败: user_id={current_user.id}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取统计数据失败"
        )


# ===================== 提示词模板管理 =====================

@router.get("/templates", response_model=PromptTemplateListApiResponse)
def get_prompt_templates(
    is_active: Optional[bool] = Query(None, description="筛选活跃/非活跃模板"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    获取所有提示词模板
    
    - **is_active**: 可选，筛选活跃或非活跃模板
    
    Returns:
        提示词模板列表
    """
    try:
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        templates = deepseek_service.get_all_prompt_templates(is_active)
        
        template_responses = [
            PromptTemplateResponse.model_validate(template)
            for template in templates
        ]
        
        return PromptTemplateListApiResponse(
            success=True,
            message="获取提示词模板成功",
            data=template_responses
        )
        
    except Exception as e:
        logger.error(f"获取提示词模板失败: error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="获取提示词模板失败"
        )


@router.post("/templates", response_model=PromptTemplateApiResponse, status_code=status.HTTP_201_CREATED)
def create_prompt_template(
    template_data: PromptTemplateCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    创建新的提示词模板
    
    - **call_type**: 调用类型，必须唯一
    - **name**: 模板名称
    - **description**: 模板描述
    - **system_prompt**: 系统提示词
    - **user_prompt_template**: 用户提示词模板，可使用占位符
    - **max_tokens**: 最大token数
    - **temperature**: 温度参数
    - **is_active**: 是否启用
    
    Returns:
        创建的提示词模板
    """
    try:
        # 检查用户是否有权限创建模板（例如管理员权限）
        if not current_user.is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="只有管理员可以创建提示词模板"
            )
        
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        template = deepseek_service.create_prompt_template(template_data)
        
        template_response = PromptTemplateResponse.model_validate(template)
        
        return PromptTemplateApiResponse(
            success=True,
            message="创建提示词模板成功",
            data=template_response
        )
        
    except ValueError as e:
        logger.warning(f"创建提示词模板参数错误: error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建提示词模板失败: error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="创建提示词模板失败"
        )


@router.put("/templates/{call_type}", response_model=PromptTemplateApiResponse)
def update_prompt_template(
    template_data: PromptTemplateUpdate,
    call_type: CallType = Path(..., description="调用类型"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    更新指定类型的提示词模板
    
    - **call_type**: 调用类型
    - 其他字段为可选更新字段
    
    Returns:
        更新后的提示词模板
    """
    try:
        # 检查用户是否有权限更新模板
        if not current_user.is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="只有管理员可以更新提示词模板"
            )
        
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        template = deepseek_service.update_prompt_template(call_type, template_data)
        
        if not template:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"未找到类型为 {call_type} 的提示词模板"
            )
        
        template_response = PromptTemplateResponse.model_validate(template)
        
        return PromptTemplateApiResponse(
            success=True,
            message="更新提示词模板成功",
            data=template_response
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新提示词模板失败: call_type={call_type}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="更新提示词模板失败"
        )


@router.delete("/templates/{call_type}")
def delete_prompt_template(
    call_type: CallType = Path(..., description="调用类型"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    删除指定类型的提示词模板
    
    - **call_type**: 调用类型
    
    Returns:
        删除结果
    """
    try:
        # 检查用户是否有权限删除模板
        if not current_user.is_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="只有管理员可以删除提示词模板"
            )
        
        # 创建DeepSeek服务实例
        deepseek_service = DeepSeekService(db)
        success = deepseek_service.delete_prompt_template(call_type)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"未找到类型为 {call_type} 的提示词模板"
            )
        
        return {
            "success": True,
            "message": "删除提示词模板成功",
            "data": {"call_type": call_type}
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除提示词模板失败: call_type={call_type}, error={str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="删除提示词模板失败"
        ) 