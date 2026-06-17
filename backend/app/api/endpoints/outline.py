"""
大纲 API 端点（使用世界圣经）

管理小说的大纲结构，包括卷、章节、情节点等
"""

from typing import Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel
from datetime import datetime

from app.api.deps import get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import (
    Outline,
    Volume,
    Arc,
    PlotPoint,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================

class VolumeCreateRequest(BaseModel):
    """创建卷请求"""
    title: str
    description: str = ""
    order: int


class ArcCreateRequest(BaseModel):
    """创建篇章请求"""
    title: str
    description: str = ""
    volume_id: str
    order: int


class PlotPointCreateRequest(BaseModel):
    """创建情节点请求"""
    title: str
    description: str
    arc_id: str
    chapter_range: str = ""  # 例如: "1-5"
    order: int


class VolumeUpdateRequest(BaseModel):
    """更新卷请求"""
    title: Optional[str] = None
    description: Optional[str] = None
    order: Optional[int] = None


class ArcUpdateRequest(BaseModel):
    """更新篇章请求"""
    title: Optional[str] = None
    description: Optional[str] = None
    order: Optional[int] = None


class PlotPointUpdateRequest(BaseModel):
    """更新情节点请求"""
    title: Optional[str] = None
    description: Optional[str] = None
    chapter_range: Optional[str] = None
    order: Optional[int] = None


# ==================== API Endpoints ====================

@router.get("")
async def get_outline(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取大纲"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        return ApiResponse(
            success=True,
            data=wb.outline.dict()
        )
    except Exception as e:
        logger.error(f"获取大纲失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("")
async def update_outline(
    project_path: str = Query(..., description="项目路径"),
    outline_data: dict = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新大纲（整体）"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 更新整个大纲
        wb._outline = Outline(**outline_data)
        
        # 保存
        wb.save_module("outline")
        
        logger.info("更新大纲成功")
        
        return ApiResponse(
            success=True,
            message="更新大纲成功"
        )
    except Exception as e:
        logger.error(f"更新大纲失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 卷管理 ====================

@router.get("/volumes")
async def get_volumes(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取卷列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        return ApiResponse(
            success=True,
            data={
                "volumes": [v.dict() for v in wb.outline.volumes],
                "total": len(wb.outline.volumes)
            }
        )
    except Exception as e:
        logger.error(f"获取卷列表失败: {e}")
        raise HTTPException(500, str(e))


@router.post("/volumes")
async def create_volume(
    project_path: str = Query(..., description="项目路径"),
    volume_data: VolumeCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建卷"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        import uuid
        new_volume = Volume(
            id=f"vol_{uuid.uuid4().hex[:8]}",
            title=volume_data.title,
            description=volume_data.description,
            order=volume_data.order,
            arcs=[]
        )
        
        wb.outline.volumes.append(new_volume)
        wb.save_module("outline")
        
        logger.info(f"创建卷成功: {volume_data.title}")
        
        return ApiResponse(success=True, data=new_volume.dict())
    except Exception as e:
        logger.error(f"创建卷失败: {e}")
        raise HTTPException(500, str(e))


@router.put("/volumes/{volume_id}")
async def update_volume(
    volume_id: str,
    project_path: str = Query(..., description="项目路径"),
    volume_data: VolumeUpdateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新卷"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        volume = next(
            (v for v in wb.outline.volumes if v.id == volume_id),
            None
        )
        
        if not volume:
            raise HTTPException(404, "卷不存在")
        
        # 更新字段
        if volume_data.title is not None:
            volume.title = volume_data.title
        if volume_data.description is not None:
            volume.description = volume_data.description
        if volume_data.order is not None:
            volume.order = volume_data.order
        
        wb.save_module("outline")
        
        return ApiResponse(success=True, message="更新卷成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新卷失败: {e}")
        raise HTTPException(500, str(e))


@router.delete("/volumes/{volume_id}")
async def delete_volume(
    volume_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除卷"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        volume = next(
            (v for v in wb.outline.volumes if v.id == volume_id),
            None
        )
        
        if not volume:
            raise HTTPException(404, "卷不存在")
        
        wb.outline.volumes.remove(volume)
        wb.save_module("outline")
        
        return ApiResponse(success=True, message="删除卷成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除卷失败: {e}")
        raise HTTPException(500, str(e))


# ==================== 篇章管理 ====================

@router.get("/volumes/{volume_id}/arcs")
async def get_arcs(
    volume_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取篇章列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        volume = next(
            (v for v in wb.outline.volumes if v.id == volume_id),
            None
        )
        
        if not volume:
            raise HTTPException(404, "卷不存在")
        
        return ApiResponse(
            success=True,
            data={
                "arcs": [a.dict() for a in volume.arcs],
                "total": len(volume.arcs)
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取篇章列表失败: {e}")
        raise HTTPException(500, str(e))


@router.post("/arcs")
async def create_arc(
    project_path: str = Query(..., description="项目路径"),
    arc_data: ArcCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建篇章"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        volume = next(
            (v for v in wb.outline.volumes if v.id == arc_data.volume_id),
            None
        )
        
        if not volume:
            raise HTTPException(404, "卷不存在")
        
        import uuid
        new_arc = Arc(
            id=f"arc_{uuid.uuid4().hex[:8]}",
            title=arc_data.title,
            description=arc_data.description,
            volume_id=arc_data.volume_id,
            order=arc_data.order,
            plot_points=[]
        )
        
        volume.arcs.append(new_arc)
        wb.save_module("outline")
        
        logger.info(f"创建篇章成功: {arc_data.title}")
        
        return ApiResponse(success=True, data=new_arc.dict())
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建篇章失败: {e}")
        raise HTTPException(500, str(e))


@router.put("/arcs/{arc_id}")
async def update_arc(
    arc_id: str,
    project_path: str = Query(..., description="项目路径"),
    arc_data: ArcUpdateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新篇章"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找篇章
        arc = None
        for volume in wb.outline.volumes:
            arc = next((a for a in volume.arcs if a.id == arc_id), None)
            if arc:
                break
        
        if not arc:
            raise HTTPException(404, "篇章不存在")
        
        # 更新字段
        if arc_data.title is not None:
            arc.title = arc_data.title
        if arc_data.description is not None:
            arc.description = arc_data.description
        if arc_data.order is not None:
            arc.order = arc_data.order
        
        wb.save_module("outline")
        
        return ApiResponse(success=True, message="更新篇章成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新篇章失败: {e}")
        raise HTTPException(500, str(e))


@router.delete("/arcs/{arc_id}")
async def delete_arc(
    arc_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除篇章"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        arc = None
        parent_volume = None
        for volume in wb.outline.volumes:
            arc = next((a for a in volume.arcs if a.id == arc_id), None)
            if arc:
                parent_volume = volume
                break
        
        if not arc:
            raise HTTPException(404, "篇章不存在")
        
        parent_volume.arcs.remove(arc)
        wb.save_module("outline")
        
        return ApiResponse(success=True, message=f"篇章 '{arc.title}' 已删除")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除篇章失败: {e}")
        raise HTTPException(500, str(e))


# ==================== 情节点管理 ====================

@router.post("/plot-points")
async def create_plot_point(
    project_path: str = Query(..., description="项目路径"),
    plot_point_data: PlotPointCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建情节点"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找篇章
        arc = None
        for volume in wb.outline.volumes:
            arc = next((a for a in volume.arcs if a.id == plot_point_data.arc_id), None)
            if arc:
                break
        
        if not arc:
            raise HTTPException(404, "篇章不存在")
        
        import uuid
        new_plot_point = PlotPoint(
            id=f"plot_{uuid.uuid4().hex[:8]}",
            title=plot_point_data.title,
            description=plot_point_data.description,
            arc_id=plot_point_data.arc_id,
            chapter_range=plot_point_data.chapter_range,
            order=plot_point_data.order
        )
        
        arc.plot_points.append(new_plot_point)
        wb.save_module("outline")
        
        logger.info(f"创建情节点成功: {plot_point_data.title}")
        
        return ApiResponse(success=True, data=new_plot_point.dict())
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建情节点失败: {e}")
        raise HTTPException(500, str(e))


@router.put("/plot-points/{plot_point_id}")
async def update_plot_point(
    plot_point_id: str,
    project_path: str = Query(..., description="项目路径"),
    plot_point_data: PlotPointUpdateRequest = ...,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新情节点"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        # 查找情节点
        plot_point = None
        for volume in wb.outline.volumes:
            for arc in volume.arcs:
                plot_point = next((p for p in arc.plot_points if p.id == plot_point_id), None)
                if plot_point:
                    break
            if plot_point:
                break
        
        if not plot_point:
            raise HTTPException(404, "情节点不存在")
        
        # 更新字段
        if plot_point_data.title is not None:
            plot_point.title = plot_point_data.title
        if plot_point_data.description is not None:
            plot_point.description = plot_point_data.description
        if plot_point_data.chapter_range is not None:
            plot_point.chapter_range = plot_point_data.chapter_range
        if plot_point_data.order is not None:
            plot_point.order = plot_point_data.order
        
        wb.save_module("outline")
        
        return ApiResponse(success=True, message="更新情节点成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新情节点失败: {e}")
        raise HTTPException(500, str(e))


@router.delete("/plot-points/{plot_point_id}")
async def delete_plot_point(
    plot_point_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除情节点"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        plot_point = None
        parent_arc = None
        for volume in wb.outline.volumes:
            for arc in volume.arcs:
                plot_point = next((p for p in arc.plot_points if p.id == plot_point_id), None)
                if plot_point:
                    parent_arc = arc
                    break
            if plot_point:
                break
        
        if not plot_point:
            raise HTTPException(404, "情节点不存在")
        
        parent_arc.plot_points.remove(plot_point)
        wb.save_module("outline")
        
        return ApiResponse(success=True, message=f"情节点 '{plot_point.title}' 已删除")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除情节点失败: {e}")
        raise HTTPException(500, str(e))


# ==================== 模板管理 ====================

@router.get("/templates")
async def get_outline_templates(
    category: Optional[str] = Query(None, description="分类过滤"),
):
    """获取大纲模板列表"""
    try:
        from app.services.local_template_service import LocalTemplateService
        
        service = LocalTemplateService()
        templates = service.get_all_templates(category=category)
        
        # 只返回前端需要的摘要字段
        items = []
        for t in templates:
            items.append({
                "id": t.get("id"),
                "name": t.get("title", ""),
                "title": t.get("title", ""),
                "category": t.get("category", ""),
                "description": t.get("description") or "",
                "tags": t.get("tags") or [],
            })
        
        return ApiResponse(success=True, data={"items": items, "total": len(items)})
    except Exception as e:
        logger.error(f"获取模板列表失败: {e}")
        raise HTTPException(500, str(e))


@router.get("/templates/{template_id}")
async def get_outline_template_detail(
    template_id: str,
):
    """获取单个大纲模板详情"""
    try:
        from app.services.local_template_service import LocalTemplateService
        
        service = LocalTemplateService()
        template = service.get_template_by_id(template_id)
        
        if not template:
            raise HTTPException(404, f"模板不存在: {template_id}")
        
        # 🔥 前端期望 camelCase 字段名（JSON 文件是 snake_case）
        data = dict(template)
        data["name"] = data.get("title", "")
        data["mindMap"] = data.pop("mindmap", data.pop("mindMap", None))
        data["usageCount"] = data.pop("usage_count", data.get("usageCount", 0))
        
        return ApiResponse(success=True, data=data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取模板详情失败: {e}")
        raise HTTPException(500, str(e))
