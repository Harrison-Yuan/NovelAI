"""
文件系统 API 端点

提供基于文件系统的项目管理接口
"""

from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

from app.services.filesystem import get_project_manager
from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)

router = APIRouter()


# ==================== Schemas ====================

class ProjectCreate(BaseModel):
    """创建项目请求"""
    title: str
    metadata: Optional[Dict[str, Any]] = None


class VolumeCreate(BaseModel):
    """创建卷请求"""
    title: str
    order: int
    description: Optional[str] = ""


class ChapterCreate(BaseModel):
    """创建章节请求"""
    title: str
    content: Optional[str] = ""
    order: int


class ChapterUpdate(BaseModel):
    """更新章节请求"""
    content: str


# ==================== API 端点 ====================

@router.post("/projects/create")
async def create_project(request: ProjectCreate):
    """
    创建新项目
    
    Returns:
        项目路径和配置
    """
    try:
        pm = get_project_manager()
        project_path = pm.create_project(
            title=request.title,
            metadata=request.metadata
        )
        
        return {
            "success": True,
            "projectPath": project_path,
            "message": f"项目创建成功: {request.title}"
        }
        
    except Exception as e:
        logger.error(f"创建项目失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/projects/import-txt")
async def import_txt_file(
    file: UploadFile = File(...),
    project_title: Optional[str] = None
):
    """
    导入 TXT 文件，自动创建项目
    
    Args:
        file: TXT 文件
        project_title: 项目标题（可选）
    
    Returns:
        项目路径和统计信息
    """
    try:
        # 保存上传的文件到临时位置
        import tempfile
        import os
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.txt') as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            tmp_path = tmp_file.name
        
        try:
            # 导入文件
            pm = get_project_manager()
            project_path = pm.import_txt_file(
                txt_path=tmp_path,
                project_title=project_title or file.filename.replace('.txt', '')
            )
            
            return {
                "success": True,
                "projectPath": project_path,
                "message": "TXT 文件导入成功"
            }
            
        finally:
            # 清理临时文件
            os.unlink(tmp_path)
        
    except Exception as e:
        logger.error(f"导入 TXT 失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/volumes/create")
async def create_volume(
    project_path: str,
    request: VolumeCreate
):
    """
    创建卷
    
    Args:
        project_path: 项目路径
        request: 卷信息
    
    Returns:
        卷路径
    """
    try:
        pm = get_project_manager()
        volume_path = pm.create_volume(
            project_path=project_path,
            title=request.title,
            order=request.order,
            description=request.description
        )
        
        return {
            "success": True,
            "volumePath": volume_path,
            "message": f"卷创建成功: {request.title}"
        }
        
    except Exception as e:
        logger.error(f"创建卷失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chapters/create")
async def create_chapter(
    volume_path: str,
    request: ChapterCreate
):
    """
    创建章节
    
    Args:
        volume_path: 卷路径
        request: 章节信息
    
    Returns:
        章节文件路径
    """
    try:
        pm = get_project_manager()
        chapter_path = pm.create_chapter(
            volume_path=volume_path,
            title=request.title,
            content=request.content or "",
            order=request.order
        )
        
        return {
            "success": True,
            "chapterPath": chapter_path,
            "message": f"章节创建成功: {request.title}"
        }
        
    except Exception as e:
        logger.error(f"创建章节失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chapters/read")
async def read_chapter(chapter_path: str):
    """
    读取章节
    
    Args:
        chapter_path: 章节文件路径
    
    Returns:
        章节数据
    """
    try:
        pm = get_project_manager()
        chapter_data = pm.read_chapter(chapter_path)
        
        return {
            "success": True,
            "data": chapter_data
        }
        
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"读取章节失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/chapters/update")
async def update_chapter(
    chapter_path: str,
    request: ChapterUpdate
):
    """
    更新章节内容
    
    Args:
        chapter_path: 章节文件路径
        request: 新内容
    
    Returns:
        更新结果
    """
    try:
        pm = get_project_manager()
        pm.update_chapter(chapter_path, request.content)
        
        # ❌ 已移除：旧的NST索引系统
        # 现在使用新的全局索引系统（GlobalIndexBuilder）
        
        return {
            "success": True,
            "message": "章节更新成功"
        }
        
    except Exception as e:
        logger.error(f"更新章节失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/list")
async def list_projects():
    """
    列出所有项目
    
    Returns:
        项目列表
    """
    try:
        pm = get_project_manager()
        projects_root = pm.projects_root
        
        projects = []
        for item in projects_root.iterdir():
            if item.is_dir() and not item.name.startswith('.'):
                # 读取项目配置
                config_file = StorageConfig.get_project_config_path(item)
                if config_file.exists():
                    import json
                    config = json.loads(config_file.read_text(encoding='utf-8'))
                    # 兼容新旧两种配置格式
                    # 新格式: work_name, work_id, created_at
                    # 旧格式: metadata.title, projectId, metadata.createdAt
                    metadata = config.get('metadata', {})
                    projects.append({
                        "path": str(item),
                        "title": (config.get('work_name')
                                  or metadata.get('title')
                                  or item.name),
                        "projectId": (config.get('work_id')
                                      or config.get('projectId', '')),
                        "createdAt": (config.get('created_at')
                                      or metadata.get('createdAt', '')),
                        "updatedAt": (config.get('updated_at')
                                      or metadata.get('updatedAt', '')),
                        "statistics": metadata or config.get('statistics', {}),
                    })
        
        return {
            "success": True,
            "data": projects
        }
        
    except Exception as e:
        logger.error(f"列出项目失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
