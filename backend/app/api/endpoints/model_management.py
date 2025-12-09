"""模型管理API端点

提供模型状态查询和下载功能
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from app.services.model_manager import get_model_manager
from app.core.logging_config import get_logger
import asyncio

logger = get_logger(__name__)

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("/status")
async def get_model_status():
    """
    获取BGE-M3模型状态
    
    Returns:
        {
            "ready": bool,
            "model_path": str,
            "model_repo": str,
            "size_mb": float (if ready)
        }
    """
    try:
        manager = get_model_manager()
        info = manager.get_model_info()
        return info
    except Exception as e:
        logger.error(f"获取模型状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/download")
async def start_model_download():
    """
    启动模型下载（异步后台任务）
    
    注意：建议使用WebSocket端点获取实时进度
    """
    try:
        manager = get_model_manager()
        
        if manager.is_model_ready():
            return {"message": "模型已存在", "ready": True}
        
        # 启动后台下载任务
        asyncio.create_task(manager.download_model())
        
        return {"message": "下载已开始", "ready": False}
    except Exception as e:
        logger.error(f"启动下载失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.websocket("/download-ws")
async def download_model_websocket(websocket: WebSocket):
    """
    WebSocket下载模型（实时进度更新）
    
    消息格式:
    - progress: {"type": "progress", "file": str, "downloaded": int, "total": int, "percentage": int}
    - complete: {"type": "complete", "message": str}
    - error: {"type": "error", "message": str}
    """
    await websocket.accept()
    manager = get_model_manager()
    
    try:
        # 检查模型是否已存在
        if manager.is_model_ready():
            await websocket.send_json({
                "type": "complete",
                "message": "模型已存在，无需下载"
            })
            await websocket.close()
            return
        
        # 发送开始消息
        await websocket.send_json({
            "type": "start",
            "message": "开始下载BGE-M3模型..."
        })
        
        # 进度回调函数
        async def progress_callback(file_name: str, downloaded: int, total: int):
            try:
                percentage = int(downloaded / total * 100) if total > 0 else 0
                await websocket.send_json({
                    "type": "progress",
                    "file": file_name,
                    "downloaded": downloaded,
                    "total": total,
                    "percentage": percentage,
                    "downloaded_mb": round(downloaded / 1024 / 1024, 2),
                    "total_mb": round(total / 1024 / 1024, 2)
                })
            except Exception as e:
                logger.warning(f"发送进度失败: {e}")
        
        # 下载模型
        await manager.download_model(progress_callback)
        
        # 发送完成消息
        await websocket.send_json({
            "type": "complete",
            "message": "模型下载完成！"
        })
        
    except WebSocketDisconnect:
        logger.info("WebSocket连接已断开")
    except Exception as e:
        logger.error(f"下载失败: {e}")
        try:
            await websocket.send_json({
                "type": "error",
                "message": str(e)
            })
        except:
            pass
    finally:
        try:
            await websocket.close()
        except:
            pass


@router.delete("/model")
async def delete_model():
    """删除已下载的模型"""
    try:
        manager = get_model_manager()
        manager.delete_model()
        return {"message": "模型已删除"}
    except Exception as e:
        logger.error(f"删除模型失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
