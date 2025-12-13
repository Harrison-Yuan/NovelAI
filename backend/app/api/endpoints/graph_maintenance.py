"""
图维护 API 端点

提供图数据维护相关的 API 接口
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException
from typing import Dict, Any

from app.services.knowledge_graph.gardener_agent import get_gardener_agent
from app.services.knowledge_graph.gardener_scheduler import get_gardener_scheduler
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/graph/maintenance", tags=["图维护"])


@router.post("/trigger-gardener")
async def trigger_gardener(
    chapter_id: str,
    work_id: str,
    background_tasks: BackgroundTasks
) -> Dict[str, Any]:
    """
    手动触发园丁维护任务
    
    Args:
        chapter_id: 当前章节ID
        background_tasks: FastAPI 后台任务
        
    Returns:
        任务启动确认信息
    """
    try:
        scheduler = get_gardener_scheduler()
        
        # 在后台执行维护任务
        background_tasks.add_task(
            scheduler.trigger_manual_maintenance,
            chapter_id,
            work_id
        )
        
        return {
            "success": True,
            "message": "园丁维护任务已启动",
            "chapter_id": chapter_id
        }
        
    except Exception as e:
        logger.error(f"触发园丁维护失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/data-quality-report")
async def get_data_quality_report(work_id: str) -> Dict[str, Any]:
    """
    获取数据质量报告
    
    Returns:
        数据质量报告，包括：
        - 孤岛节点统计
        - 时空冲突统计
        - 质量评分
    """
    try:
        gardener = await get_gardener_agent()
        report = await gardener.get_data_quality_report(work_id)
        
        return {
            "success": True,
            "data": report
        }
        
    except Exception as e:
        logger.error(f"获取数据质量报告失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/scheduler-status")
async def get_scheduler_status() -> Dict[str, Any]:
    """
    获取园丁调度器状态
    
    Returns:
        调度器状态信息
    """
    try:
        scheduler = get_gardener_scheduler()
        status = scheduler.get_status()
        
        return {
            "success": True,
            "data": status
        }
        
    except Exception as e:
        logger.error(f"获取调度器状态失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/merge-entities")
async def merge_entities(
    source_name: str,
    target_name: str,
    work_id: str,
    entity_type: str = "Person"
) -> Dict[str, Any]:
    """
    手动合并实体
    
    Args:
        source_name: 源实体名称（将被删除）
        target_name: 目标实体名称（保留）
        work_id: 作品ID
        entity_type: 实体类型（Person/Location/Item）
        
    Returns:
        合并结果
    """
    try:
        kuzu_client = await get_kuzu_client(work_id)
        
        if entity_type == "Person":
            success = await kuzu_client.merge_persons(source_name, target_name)
        else:
            return {
                "success": False,
                "message": f"暂不支持合并 {entity_type} 类型实体"
            }
        
        if success:
            return {
                "success": True,
                "message": f"成功合并: {source_name} -> {target_name}"
            }
        else:
            return {
                "success": False,
                "message": "合并失败"
            }
        
    except Exception as e:
        logger.error(f"合并实体失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/add-alias")
async def add_alias(
    alias: str,
    canonical_name: str,
    work_id: str,
    entity_type: str = "Person",
    chapter_id: str = "manual"
) -> Dict[str, Any]:
    """
    添加实体别名
    
    Args:
        alias: 别名
        canonical_name: 规范名称
        work_id: 作品ID
        entity_type: 实体类型
        chapter_id: 章节ID
        
    Returns:
        添加结果
    """
    try:
        kuzu_client = await get_kuzu_client(work_id)
        success = await kuzu_client.add_alias(
            alias=alias,
            canonical_name=canonical_name,
            entity_type=entity_type,
            chapter_id=chapter_id
        )
        
        if success:
            return {
                "success": True,
                "message": f"成功添加别名: {alias} -> {canonical_name}"
            }
        else:
            return {
                "success": False,
                "message": "添加别名失败"
            }
        
    except Exception as e:
        logger.error(f"添加别名失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/resolve-alias")
async def resolve_alias(
    name: str,
    work_id: str,
    entity_type: str = "Person"
) -> Dict[str, Any]:
    """
    解析别名
    
    Args:
        name: 待解析的名称
        work_id: 作品ID
        entity_type: 实体类型
        
    Returns:
        规范名称
    """
    try:
        kuzu_client = await get_kuzu_client(work_id)
        canonical_name = await kuzu_client.resolve_alias(name, entity_type)
        
        return {
            "success": True,
            "data": {
                "input_name": name,
                "canonical_name": canonical_name,
                "is_alias": canonical_name != name
            }
        }
        
    except Exception as e:
        logger.error(f"解析别名失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/orphan-nodes")
async def delete_orphan_nodes(work_id: str) -> Dict[str, Any]:
    """
    删除所有孤岛节点
    
    Args:
        work_id: 作品ID
    
    Returns:
        删除结果
    """
    try:
        kuzu_client = await get_kuzu_client(work_id)
        
        # 检测孤岛节点
        orphans = await kuzu_client.detect_orphan_nodes()
        
        total_deleted = 0
        
        # 删除各类孤岛节点
        if orphans["persons"]:
            deleted = await kuzu_client.delete_orphan_nodes("Person", orphans["persons"])
            total_deleted += deleted
        
        if orphans["locations"]:
            deleted = await kuzu_client.delete_orphan_nodes("Location", orphans["locations"])
            total_deleted += deleted
        
        if orphans["items"]:
            deleted = await kuzu_client.delete_orphan_nodes("Item", orphans["items"])
            total_deleted += deleted
        
        return {
            "success": True,
            "message": f"成功删除 {total_deleted} 个孤岛节点",
            "data": {
                "total_deleted": total_deleted,
                "deleted_by_type": {
                    "persons": len(orphans["persons"]),
                    "locations": len(orphans["locations"]),
                    "items": len(orphans["items"])
                }
            }
        }
        
    except Exception as e:
        logger.error(f"删除孤岛节点失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
