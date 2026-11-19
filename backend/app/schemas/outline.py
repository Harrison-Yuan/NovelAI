from typing import Optional, List, Dict, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.base import ApiResponse

# ======================== 大纲相关Schema ========================

class ChapterOutline(BaseModel):
    """章节大纲结构"""
    chapter_number: int = Field(..., description="章节编号")
    title: str = Field(..., description="章节标题")
    summary: str = Field(..., description="章节概要，不超过200字")
    word_count_target: int = Field(default=3000, description="目标字数")
    notes: Optional[str] = Field(None, description="备注")

class OutlineStructure(BaseModel):
    """大纲结构"""
    total_chapters: int = Field(..., description="总章节数")
    target_word_count: int = Field(..., description="目标总字数")
    narrative_structure: str = Field(..., description="叙事结构")
    chapters: List[ChapterOutline] = Field(default_factory=list, description="章节列表")

class OutlineCreate(BaseModel):
    """大纲创建模式"""
    work_id: str = Field(..., description="关联作品ID")
    title: str = Field(..., description="大纲标题")
    structure: OutlineStructure = Field(..., description="大纲结构")
    generation_prompt: Optional[str] = Field(None, description="生成提示词")
    generation_context: Optional[Dict[str, Any]] = Field(None, description="生成上下文数据")

class OutlineUpdate(BaseModel):
    """大纲更新模式"""
    title: Optional[str] = Field(None, description="大纲标题")
    structure: Optional[OutlineStructure] = Field(None, description="大纲结构")
    generation_prompt: Optional[str] = Field(None, description="生成提示词")
    generation_context: Optional[Dict[str, Any]] = Field(None, description="生成上下文数据")

class OutlineResponse(BaseModel):
    """大纲响应模式"""
    id: str  # 使用6位字符串ID，与Work、Character等模型保持一致
    work_id: str
    title: str
    structure: OutlineStructure
    generation_prompt: Optional[str] = None
    generation_context: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ======================== 大纲生成相关Schema ========================

class OutlineGenerationRequest(BaseModel):
    """大纲生成请求"""
    work_id: str = Field(..., description="作品ID")
    title: str = Field(..., description="大纲标题")
    narrative_structure: str = Field(default="三幕式", description="叙事结构")
    additional_requirements: Optional[str] = Field(None, description="额外要求")

class OutlineGenerationResponse(BaseModel):
    """大纲生成响应"""
    outline: OutlineResponse
    generation_time: float = Field(..., description="生成耗时（秒）")
    token_usage: Optional[Dict[str, int]] = Field(None, description="Token使用情况")

# ======================== API响应Schema ========================

class OutlineApiResponse(ApiResponse):
    """大纲API响应模式"""
    data: Optional[Union[OutlineResponse, Dict[str, Any], None]] = None

class OutlineListApiResponse(ApiResponse):
    """大纲列表API响应模式"""
    data: Optional[Union[Dict[str, Any], List[OutlineResponse], None]] = None

class OutlineGenerationApiResponse(ApiResponse):
    """大纲生成API响应模式"""
    data: Optional[Union[OutlineGenerationResponse, Dict[str, Any], None]] = None