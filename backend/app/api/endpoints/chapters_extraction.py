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
        from app.novel_services.data.chapter_reader import ChapterFileReader
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
        from app.services.summary.l1_index_store import L1IndexStore
        from pathlib import Path

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=404, detail="未打开任何项目")

        # 1. 读章节正文
        content = ChapterFileReader.read_chapter(Path(project_path), chapter_id)
        if not content:
            raise HTTPException(status_code=404, detail="章节内容不存在")

        # 2. 提取 L1
        extractor = UnifiedIndexExtractor(Path(project_path))
        from app.llm.factory import get_llm_provider
        llm = get_llm_provider("deepseek-v4-flash")
        result = await extractor.extract(content, llm=llm)

        # 3. 保存 L1 索引
        store = L1IndexStore(Path(project_path))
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


@router.get("/{work_id}/l1-status", response_model=ApiResponse)
async def get_l1_extraction_status(
    work_id: str,
):
    """查询 L1 提取状态：返回已提取/缺失的章节数"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters, get_chapter_metadata_fresh
        from pathlib import Path

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=404, detail="未打开任何项目")

        total = get_total_chapters(Path(project_path))
        indexed = 0
        missing = []

        for order in range(1, total + 1):
            meta = get_chapter_metadata_fresh(Path(project_path), order)
            has_l1 = meta.get("has_l1_index", False) if meta else False
            if has_l1:
                indexed += 1
            else:
                ch_id = meta.get("id", f"chapter_{order:05d}") if meta else f"chapter_{order:05d}"
                title = meta.get("title", f"第{order}章") if meta else f"第{order}章"
                missing.append({"order": order, "id": ch_id, "title": title})

        return ApiResponse(
            success=True,
            data={
                "total": total,
                "indexed": indexed,
                "missing_count": len(missing),
                "missing": missing,
            }
        )

    except Exception as e:
        logger.error(f"查询 L1 状态失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{work_id}/extract-all-l1", response_model=ApiResponse)
async def trigger_batch_l1_extraction(
    work_id: str,
    chapter_ids: list[str] = None,
):
    """批量提取指定章节的 L1（不传 chapter_ids 时提取全部缺失的）"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.data.chapter_reader import ChapterFileReader
        from app.novel_services.chapter_utils import get_total_chapters, get_chapter_metadata_fresh
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
        from app.services.summary.l1_index_store import L1IndexStore
        from app.llm.factory import get_llm_provider
        from pathlib import Path

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=404, detail="未打开任何项目")

        pp = Path(project_path)

        # 确定要提取的章节列表
        if chapter_ids:
            targets = [(0, cid) for cid in chapter_ids]
        else:
            total = get_total_chapters(pp)
            targets = []
            for order in range(1, total + 1):
                meta = get_chapter_metadata_fresh(pp, order)
                has_l1 = meta.get("has_l1_index", False) if meta else False
                if not has_l1:
                    ch_id = meta.get("id", f"chapter_{order:05d}") if meta else f"chapter_{order:05d}"
                    targets.append((order, ch_id))

        if not targets:
            return ApiResponse(success=True, message="所有章节均已提取 L1", data={"extracted": 0})

        extractor = UnifiedIndexExtractor(pp)
        store = L1IndexStore(pp)
        llm = get_llm_provider("deepseek-v4-flash")
        extracted = 0

        for order, ch_id in targets:
            content = ChapterFileReader.read_chapter(pp, ch_id)
            if not content:
                logger.warning(f"  ⚠️  跳过 {ch_id}: 文件不存在")
                continue
            result = await extractor.extract(content, llm=llm)
            store.save_l1(ch_id, result)
            extracted += 1
            logger.info(f"  ✅ L1 #{order}: {ch_id}")

        logger.info(f"✅ 批量 L1 提取完成: {extracted}/{len(targets)} 章")
        return ApiResponse(
            success=True,
            message=f"L1 提取完成: {extracted} 章",
            data={"extracted": extracted, "total_missing": len(targets)}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量 L1 提取失败: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"批量提取失败: {str(e)}"
        )
