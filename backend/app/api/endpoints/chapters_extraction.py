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
    """手动触发单个章节的 L1 知识图谱提取"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.data.chapter_reader import get_chapter_content_by_id
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
        from app.services.summary.l1_index_store import L1IndexStore

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=404, detail="未打开任何项目")

        # 1. 读章节正文
        content = get_chapter_content_by_id(project_path, chapter_id)
        if not content:
            raise HTTPException(status_code=404, detail="章节内容不存在")

        # 2. 提取 L1
        extractor = UnifiedIndexExtractor(project_path)
        from app.llm.factory import get_llm_provider
        llm = get_llm_provider("deepseek-v4-flash")
        result = await extractor.extract(content, llm=llm)

        # 3. 保存 L1 索引
        store = L1IndexStore(project_path)
        store.save_l1(chapter_id, result)

        logger.info(f"✅ L1 提取完成: chapter_id={chapter_id}")
        return ApiResponse(
            success=True,
            message="L1 提取完成",
            data={"chapter_id": chapter_id}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"触发章节提取失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"触发提取失败: {str(e)}"
        )


@router.post("/{work_id}/extract-all-l1", response_model=ApiResponse)
async def trigger_batch_l1_extraction(
    work_id: str,
):
    """批量提取所有缺失 L1 的章节"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.data.chapter_reader import get_chapter_content_by_id
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
        from app.services.summary.l1_index_store import L1IndexStore
        from app.novel_services.chapter_utils import get_total_chapters, get_chapter_metadata_fresh
        from app.services.chapter.chapter_registry import ChapterRegistry
        from app.llm.factory import get_llm_provider

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=404, detail="未打开任何项目")

        # 找出所有缺失 L1 的章节
        registry = ChapterRegistry(project_path)
        missing = []
        total = get_total_chapters(project_path)
        for order in range(1, total + 1):
            meta = get_chapter_metadata_fresh(project_path, order)
            ch_id = meta.get("id") or f"chapter_{order:05d}"
            has_l1 = meta.get("has_l1_index", False)
            if not has_l1:
                missing.append((order, ch_id))

        if not missing:
            return ApiResponse(success=True, message="所有章节均已提取 L1", data={"extracted": 0})

        extractor = UnifiedIndexExtractor(project_path)
        store = L1IndexStore(project_path)
        llm = get_llm_provider("deepseek-v4-flash")
        extracted = 0

        for order, ch_id in missing:
            content = get_chapter_content_by_id(project_path, ch_id)
            if not content:
                continue
            result = await extractor.extract(content, llm=llm)
            store.save_l1(ch_id, result)
            extracted += 1
            logger.info(f"  ✅ L1 #{order}/{total}: {ch_id}")

        logger.info(f"✅ 批量 L1 提取完成: {extracted}/{len(missing)} 章")
        return ApiResponse(
            success=True,
            message=f"L1 提取完成: {extracted} 章",
            data={"extracted": extracted, "total_missing": len(missing)}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量 L1 提取失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"批量提取失败: {str(e)}"
        )
