"""
小说项目导入 API 端点
"""
import os
import json
import asyncio
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, get_current_user_from_token_param, TokenUser
from app.models import User, Work
from app.schemas.base import ApiResponse
from app.services.novel_import.novel_project_importer import NovelProjectImporter
from app.services.search.faiss_local_search import get_faiss_search
from app.services.background_tasks import task_manager, BackgroundTask
from app.core.logging_config import get_logger

from app.services.novel_import.import_task_manager import import_task_manager
from app.services.novel_import.novel_parser import NovelParser
from app.services.novel_import.novel_importer import NovelImporter

logger = get_logger(__name__)
router = APIRouter()


async def _import_file_background(
    task: BackgroundTask,
    temp_dir: str,
    final_path: str,
    work_name: str,
    options: Dict[str, Any],
    db: Session,
):
    """后台导入文件任务"""
    try:
        await task_manager.update_progress(task.task_id, 10, "开始导入...")
        
        # 懒加载 Faiss 搜索服务（可能比较耗时，只在后台任务中执行）
        faiss_search = await get_faiss_search()

        # 创建导入器
        importer = NovelProjectImporter(db, faiss_search)
        
        # 设置进度回调
        async def progress_callback(progress: int, message: str):
            await task_manager.update_progress(task.task_id, progress, message)
        
        # 执行导入（传入进度回调）
        # 从 task 对象获取 user_id
        await task_manager.update_progress(task.task_id, 20, "分析文件结构...")
        
        try:
            result = await importer.import_project(
                user_id=task.user_id,
                project_path=temp_dir,
                import_options=options,
                progress_callback=progress_callback
            )
        except ValueError as e:
            # 章节识别失败等业务逻辑错误
            await task_manager.update_progress(task.task_id, 0, f"导入失败：{str(e)}")
            raise e
        except Exception as e:
            # 其他系统错误
            await task_manager.update_progress(task.task_id, 0, f"系统错误：{str(e)}")
            raise e
        
        # 更新作品名称
        if work_name:
            await task_manager.update_progress(task.task_id, 95, "更新作品信息...")
            work = db.query(Work).filter(Work.id == result["work_id"]).first()
            if work:
                work.work_name = work_name
                db.commit()
        
        # ❌ 已移除: 触发批量索引(第79-94行)
        # 现在使用双通道提取系统替代
        
        # 🆕 触发批量双通道提取
        await task_manager.update_progress(task.task_id, 98, "启动知识图谱提取...")
        try:
            from app.services.knowledge_graph.extraction_trigger import trigger_batch_extraction
            from app.models import Chapter
            
            # 获取所有章节ID
            chapters = db.query(Chapter).filter(
                Chapter.work_id == result["work_id"],
                Chapter.user_id == task.user_id
            ).order_by(Chapter.order).all()
            
            chapter_ids = [ch.id for ch in chapters]
            
            if chapter_ids:
                extraction_task_id = await trigger_batch_extraction(
                    work_id=result["work_id"],
                    chapter_ids=chapter_ids,
                    user_id=task.user_id,
                    priority="high"
                )
                logger.info(f"✅ [双通道提取] 批量提取已触发: task_id={extraction_task_id}, chapters={len(chapter_ids)}")
            
        except Exception as e:
            logger.error(f"❌ 双通道提取触发失败: {e}", exc_info=True)
        
        await task_manager.update_progress(task.task_id, 100, "导入完成！")
        return result
        
    finally:
        # 清理临时文件
        try:
            os.unlink(final_path)
            os.rmdir(temp_dir)
        except:
            pass


class ProjectImportRequest(BaseModel):
    """项目导入请求"""
    project_path: str
    import_options: Optional[Dict[str, Any]] = None


class FileImportRequest(BaseModel):
    """文件导入请求"""
    work_name: str
    import_options: Optional[Dict[str, Any]] = None


@router.post("/import-project", response_model=ApiResponse)
async def import_novel_project(
    request: ProjectImportRequest,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user),
    faiss_search = Depends(get_faiss_search)
):
    """
    导入小说项目
    
    支持的项目类型：
    - 单文件长篇小说 (.txt, .md)
    - 多章节小说项目 (多个文件)
    - 结构化小说项目 (包含配置文件)
    """
    try:
        # 验证路径存在
        if not os.path.exists(request.project_path):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="项目路径不存在"
            )
        
        # 创建导入器
        importer = NovelProjectImporter(db, faiss_search)
        
        # 执行导入
        result = await importer.import_project(
            user_id=current_user.id,
            project_path=request.project_path,
            import_options=request.import_options or {}
        )
        
        logger.info(f"用户 {current_user.id} 成功导入项目: {request.project_path}")
        
        return ApiResponse(
            success=True,
            message="项目导入成功",
            data=result
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"项目导入失败: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"项目导入失败: {str(e)}"
        )


@router.post("/import-file")
async def import_novel_file(
    file: UploadFile = File(...),
    work_name: str = Form(...),
    options: str = Form(default="{}"),
    current_user: TokenUser = Depends(get_current_user),
) -> ApiResponse:
    """
    导入单个小说文件（TXT格式）
    
    【三阶段导入流程】
    阶段1 (同步): 接收文件并保存 -> 立即返回task_id
    阶段2 (异步): 后台解析章节结构
    阶段3 (异步): 后台导入数据库
    
    支持的文件格式：
    - .txt: 纯文本小说文件
    
    Args:
        file: 上传的文件
        work_name: 作品名称
        options: 导入选项（JSON字符串）
        current_user: 当前用户
        
    Returns:
        ApiResponse: 包含task_id的响应，前端可通过 /api/import/task/{task_id} 查询进度
    """
    try:
        # 验证文件类型
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in [".txt"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"不支持的文件格式: {file_ext}，仅支持 .txt 文件"
            )
        
        # 解析导入选项
        try:
            import_options = json.loads(options)
        except json.JSONDecodeError:
            import_options = {}
        
        logger.info(f"📥 开始导入文件: {file.filename}, 用户: {current_user.id}")
        
        # 【阶段1】快速上传并保存文件
        content = await file.read()
        task_id = await import_task_manager.create_upload_task(
            user_id=current_user.id,
            filename=file.filename,
            file_content=content
        )
        
        logger.info(f"✅ 文件上传成功，task_id={task_id}，开始后台处理")
        
        # 【立即返回】让前端停止加载状态
        response = ApiResponse(
            success=True,
            message="文件上传成功，后台正在处理",
            data={"task_id": task_id}
        )
        
        # 【阶段2+3】在后台异步执行解析和导入
        async def background_pipeline():
            """后台执行完整的解析和导入流程"""
            try:
                await import_task_manager.execute_full_pipeline(
                    task_id=task_id,
                    work_name=work_name,
                    options=import_options,
                    parser_func=NovelParser.parse_txt_file,
                    importer_func=NovelImporter.import_to_database
                )
            except Exception as e:
                logger.error(f"❌ 后台处理失败: {str(e)}", exc_info=True)
        
        # 启动后台任务（不阻塞响应）
        asyncio.create_task(background_pipeline())
        
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 文件导入失败: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"文件导入失败: {str(e)}"
        )


@router.get("/task/{task_id}")
async def get_import_task_status(
    task_id: str,
    current_user: TokenUser = Depends(get_current_user),
) -> ApiResponse:
    """
    查询导入任务状态和进度
    
    Returns:
        任务详情，包括：
        - stage: 当前阶段 (uploading/uploaded/parsing/parsed/importing/completed/failed)
        - progress: 进度 (0-100)
        - message: 当前消息
        - work_id: 完成后的作品ID
        - error: 错误信息（如果失败）
    """
    task = import_task_manager.get_task(task_id)
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )
    
    # 验证任务所有权
    if task.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问此任务"
        )
    
    return ApiResponse(
        success=True,
        data=task.to_dict()
    )


@router.get("/import-progress/{task_id}")
async def get_import_progress(
    task_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    查询导入任务进度
    
    返回任务状态、进度和消息
    """
    task = await task_manager.get_task(task_id)
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )
    
    # 验证任务所有权
    if task.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问此任务"
        )
    
    return ApiResponse(
        success=True,
        message="获取任务进度成功",
        data=task.to_dict()
    )


@router.get("/import-progress-stream/{task_id}")
async def stream_import_progress(
    task_id: str,
    current_user: User = Depends(get_current_user_from_token_param)
):
    """
    SSE 流式推送导入进度
    
    前端使用 EventSource 连接此接口，实时接收进度更新
    """
    task = await task_manager.get_task(task_id)
    
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="任务不存在"
        )
    
    if task.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权访问此任务"
        )
    
    async def event_generator():
        """SSE 事件生成器"""
        import json
        
        while True:
            task = await task_manager.get_task(task_id)
            if not task:
                break
            
            # 发送进度事件
            data = {
                "progress": task.progress,
                "message": task.message,
                "status": task.status
            }
            yield f"data: {json.dumps(data)}\n\n"
            
            # 任务完成或失败，发送最终事件并结束
            if task.status in ["completed", "failed", "cancelled"]:
                final_data = task.to_dict()
                yield f"data: {json.dumps(final_data)}\n\n"
                break
            
            # 每秒更新一次
            await asyncio.sleep(1)
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # 禁用 nginx 缓冲
        }
    )


@router.get("/import-formats", response_model=ApiResponse)
def get_supported_formats():
    """
    获取支持的导入格式
    """
    formats = {
        "file_formats": [
            {
                "extension": ".txt",
                "description": "纯文本文件",
                "features": ["自动分章", "角色提取", "矛盾识别"]
            },
            {
                "extension": ".md",
                "description": "Markdown 文件",
                "features": ["标题识别", "结构化导入", "格式保持"]
            },
            {
                "extension": ".docx",
                "description": "Word 文档",
                "features": ["样式识别", "章节结构", "格式转换"]
            }
        ],
        "project_types": [
            {
                "type": "single_file_novel",
                "description": "单文件长篇小说",
                "features": ["智能分章", "语义分割", "自动索引"]
            },
            {
                "type": "multi_chapter_novel",
                "description": "多章节小说项目",
                "features": ["批量导入", "章节排序", "关系识别"]
            },
            {
                "type": "structured_novel",
                "description": "结构化小说项目",
                "features": ["配置解析", "完整导入", "关系网络"]
            }
        ],
        "import_options": {
            "target_chapter_length": {
                "type": "integer",
                "default": 3000,
                "description": "目标章节长度（字符数）"
            },
            "min_chapter_length": {
                "type": "integer", 
                "default": 1000,
                "description": "最小章节长度（字符数）"
            },
            "auto_extract_characters": {
                "type": "boolean",
                "default": True,
                "description": "自动提取角色"
            },
            "auto_extract_conflicts": {
                "type": "boolean",
                "default": True,
                "description": "自动提取矛盾"
            },
            "build_index": {
                "type": "boolean",
                "default": True,
                "description": "立即建立索引"
            }
        }
    }
    
    return ApiResponse(
        success=True,
        message="获取支持格式成功",
        data=formats
    )
