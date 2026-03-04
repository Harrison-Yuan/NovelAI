"""
工具参数 Schema 定义

基于 Cursor 架构：使用 Pydantic 严格定义工具参数
"""

from pydantic import BaseModel, Field
from typing import Optional, Literal


# ==================== 章节查询工具 ====================

class QueryChapterContentInput(BaseModel):
    """查询章节内容的输入参数"""
    chapter_id: str = Field(
        ..., 
        description="章节ID（必需，6位UUID字符串）",
        pattern=r'^[a-z0-9]{6}$'
    )
    query: str = Field(
        ..., 
        description="查询问题（必需）",
        min_length=1,
        max_length=500
    )
    work_id: Optional[str] = Field(
        None, 
        description="作品ID（可选）",
        pattern=r'^[a-z0-9]{6}$'
    )
    top_k: int = Field(5, ge=1, le=20)


# ==================== 图查询工具 ====================

class QueryEntitiesInput(BaseModel):
    """查询实体的输入参数"""
    work_id: str = Field(..., pattern=r'^[a-z0-9]{6}$')
    entity_type: Optional[Literal["character", "location", "item"]] = None
    entity_name: Optional[str] = Field(None, max_length=100)
    limit: int = Field(10, ge=1, le=100)


# ==================== 通用工具 ====================

class GetResourceListInput(BaseModel):
    """获取资源列表的输入参数"""
    resource_type: Literal["chapters", "characters", "outlines", "worldbuilding"] = Field(...)
    work_id: str = Field(..., pattern=r'^[a-z0-9]{6}$')


# ==================== 参数解析工具 ====================

class GetChapterIdByOrderInput(BaseModel):
    """根据章节引用获取ID的输入参数"""
    chapter_reference: str = Field(..., min_length=1, max_length=50)
    work_id: str = Field(..., pattern=r'^[a-z0-9]{6}$')


class GetEntityIdByNameInput(BaseModel):
    """根据实体名称获取ID的输入参数"""
    entity_name: str = Field(..., min_length=1, max_length=100)
    work_id: str = Field(..., pattern=r'^[a-z0-9]{6}$')
