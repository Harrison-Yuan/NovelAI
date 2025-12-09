
@router.post("/works/{work_id}/chapters/{chapter_id}/extract", response_model=ApiResponse)
async def trigger_chapter_extraction_endpoint(
    work_id: str,
    chapter_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    手动触发单个章节的知识图谱提取
    
    - **work_id**: 作品ID
    - **chapter_id**: 章节ID
    """
    try:
        # 验证章节存在且属于当前用户
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == current_user.id
        ).first()
        
        if not chapter:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="章节不存在或无权访问"
            )
        
        # 触发提取
        from app.services.knowledge_graph.extraction_trigger import trigger_single_extraction
        
        task_id = await trigger_single_extraction(
            chapter_id=chapter_id,
            work_id=work_id,
            user_id=current_user.id,
            priority="high",
            trigger_source="manual"
        )
        
        logger.info(f"✅ 手动触发章节提取: chapter_id={chapter_id}, task_id={task_id}")
        
        return ApiResponse(
            success=True,
            message=f"已触发章节《{chapter.title}》的提取任务",
            data={"task_id": task_id}
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 触发章节提取失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"触发提取失败: {str(e)}"
        )
