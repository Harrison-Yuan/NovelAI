"""
场景拆分的 Pydantic 模型
"""

from pydantic import BaseModel, Field
from typing import List, Optional


class Scene(BaseModel):
    """场景模型"""
    scene_id: int = Field(..., description="场景编号")
    summary: str = Field(..., description="场景摘要")
    location: Optional[str] = Field(default=None, description="场景地点")
    time_period: Optional[str] = Field(default=None, description="时间段")
    main_characters: List[str] = Field(default_factory=list, description="主要角色")
    content: str = Field(..., description="场景内容（从原文提取）")
    start_pos: int = Field(..., description="在原文中的起始位置")
    end_pos: int = Field(..., description="在原文中的结束位置")


class SceneSplitResult(BaseModel):
    """场景拆分结果"""
    scenes: List[Scene] = Field(..., description="场景列表")
