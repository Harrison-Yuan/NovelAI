"""章节知识图谱提取 API（基于文件系统，不依赖数据库）"""

from fastapi import APIRouter, HTTPException, status
from app.schemas.base import ApiResponse
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.post("/{work_id}/chapters/{chapter_id}/extract", response_model=ApiResponse)
async def trigger_chapter_extraction_endpoint(
    work_id: str,
    chapter_id: str,
):
    """手动触发单个章节的知识图谱提取"""
    try:
        from app.services.project.project_context import project_context

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=404, detail="未打开任何项目")

        # TODO: 实现基于文件系统的章节提取
        # from app.services.knowledge_graph.extraction_trigger import trigger_single_extraction
        # task_id = await trigger_single_extraction(...)
        task_id = f"ext_{chapter_id}"

        logger.info(f"触发章节提取请求: work_id={work_id}, chapter_id={chapter_id}")

        return ApiResponse(
            success=True,
            message=f"已接收章节提取请求（提取服务尚未实现）",
            data={"task_id": task_id}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"触发章节提取失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"触发提取失败: {str(e)}"
        )
