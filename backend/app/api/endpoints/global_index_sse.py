"""
全局索引进度 SSE 推送端点
"""
from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import StreamingResponse
from pathlib import Path
import asyncio
import json
from typing import AsyncGenerator

from app.core.logging_config import get_logger
from app.services.project.project_manager import ProjectManager
from app.services.summary import understanding
from app.api.endpoints.global_index import _validate_project_path

logger = get_logger(__name__)

router = APIRouter(prefix="/global-index", tags=["global-index"])


async def progress_event_generator(project_path: str) -> AsyncGenerator[str, None]:
    """
    SSE 事件生成器：推送索引进度
    
    Args:
        project_path: 项目路径
        
    Yields:
        SSE 格式的进度事件
    """
    try:
        path = _validate_project_path(project_path)
        work_id = ProjectManager.get_work_id(path)
        
        logger.info(f"🔄 开始推送索引进度: work_id={work_id}")
        
        last_status = None
        last_progress = None
        
        while True:
            try:
                # 获取当前进度
                if work_id in understanding.build_progress:
                    progress_data = understanding.build_progress[work_id]
                    current_status = progress_data.get("status")
                    current_progress = progress_data.get("progress")
                    
                    # 只在进度变化时推送
                    if current_status != last_status or current_progress != last_progress:
                        event_data = {
                            "work_id": work_id,
                            "status": current_status,
                            "progress": current_progress,
                            "error": progress_data.get("error")
                        }
                        
                        # 发送 SSE 事件
                        yield f"data: {json.dumps(event_data, ensure_ascii=False)}\n\n"
                        
                        last_status = current_status
                        last_progress = current_progress
                        
                        # 如果索引完成或失败，发送最后一个事件后退出
                        if current_status in ['completed', 'failed']:
                            logger.info(f"✅ 索引{current_status}，停止推送")
                            break
                else:
                    # 没有进度数据，发送 idle 状态
                    if last_status != 'idle':
                        event_data = {
                            "work_id": work_id,
                            "status": "idle",
                            "progress": None,
                            "error": None
                        }
                        yield f"data: {json.dumps(event_data, ensure_ascii=False)}\n\n"
                        last_status = 'idle'
                
                # 每秒检查一次进度
                await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"❌ 推送进度失败: {e}")
                # 发送错误事件
                error_data = {
                    "work_id": work_id,
                    "status": "error",
                    "progress": None,
                    "error": str(e)
                }
                yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"
                break
                
    except Exception as e:
        logger.error(f"❌ SSE 生成器初始化失败: {e}")
        error_data = {
            "work_id": "unknown",
            "status": "error",
            "progress": None,
            "error": str(e)
        }
        yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"


@router.get("/progress-stream")
async def stream_build_progress(project_path: str = Query(..., description="项目根目录路径")):
    """
    SSE 端点：实时推送索引构建进度
    
    Args:
        project_path: 项目路径
        
    Returns:
        StreamingResponse: SSE 流
    """
    return StreamingResponse(
        progress_event_generator(project_path),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # 禁用 Nginx 缓冲
        }
    )
