"""
DeepSeek API相关的Pydantic模式定义
"""
from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.base import ApiResponse
from app.models import CallType


# ===================== 请求模式 =====================

class DeepSeekCallRequest(BaseModel):
    """DeepSeek API调用请求"""
    call_type: CallType = Field(..., description="调用类型")
    user_input: str = Field(..., description="用户输入内容", min_length=1, max_length=10000)
    max_tokens: Optional[int] = Field(2048, description="最大token数", ge=1, le=8192)
    temperature: Optional[float] = Field(0.7, description="温度参数", ge=0.0, le=2.0)
    session_id: Optional[str] = Field(None, description="会话ID，用于保持上下文连续性")
    session_name: Optional[str] = Field(None, description="会话名称，首次创建会话时使用")
    context_data: Optional[Dict[str, Any]] = Field(None, description="额外的上下文数据")
    response_format: Optional[str] = Field("full", description="响应格式：full(完整), detail_only(仅details), custom(自定义)")
    custom_format_config: Optional[Dict[str, Any]] = Field(None, description="自定义格式配置")
    
    class Config:
        json_schema_extra = {
            "example": {
                "call_type": "inspiration",
                "user_input": "我想写一个关于时间旅行的科幻小说",
                "max_tokens": 2048,
                "temperature": 0.7,
                "session_id": "abc123def456",
                "session_name": "时间旅行小说创作",
                "context_data": {"genre": "sci-fi", "target_length": "long"}
            }
        }


class PromptTemplateCreate(BaseModel):
    """创建提示词模板请求"""
    call_type: CallType = Field(..., description="调用类型")
    name: str = Field(..., description="模板名称", min_length=1, max_length=100)
    description: Optional[str] = Field(None, description="模板描述", max_length=500)
    system_prompt: str = Field(..., description="系统提示词", min_length=1)
    user_prompt_template: str = Field(..., description="用户提示词模板", min_length=1)
    max_tokens: int = Field(2048, description="最大token数", ge=1, le=8192)
    temperature: float = Field(0.7, description="温度参数", ge=0.0, le=2.0)
    is_active: bool = Field(True, description="是否启用")


class PromptTemplateUpdate(BaseModel):
    """更新提示词模板请求"""
    name: Optional[str] = Field(None, description="模板名称", min_length=1, max_length=100)
    description: Optional[str] = Field(None, description="模板描述", max_length=500)
    system_prompt: Optional[str] = Field(None, description="系统提示词", min_length=1)
    user_prompt_template: Optional[str] = Field(None, description="用户提示词模板", min_length=1)
    max_tokens: Optional[int] = Field(None, description="最大token数", ge=1, le=8192)
    temperature: Optional[float] = Field(None, description="温度参数", ge=0.0, le=2.0)
    is_active: Optional[bool] = Field(None, description="是否启用")


# ===================== 响应模式 =====================

class PromptTemplateResponse(BaseModel):
    """提示词模板响应"""
    id: int
    call_type: CallType
    name: str
    description: Optional[str]
    system_prompt: str
    user_prompt_template: str
    max_tokens: int
    temperature: float
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime]
    
    class Config:
        from_attributes = True


class DeepSeekSessionResponse(BaseModel):
    """DeepSeek会话响应"""
    id: str
    user_id: int
    call_type: CallType
    session_name: Optional[str]
    context_data: Optional[Dict[str, Any]]
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime]
    call_count: Optional[int] = Field(None, description="会话中的调用次数")
    
    class Config:
        from_attributes = True


class DeepSeekCallResponse(BaseModel):
    """DeepSeek调用响应"""
    id: int
    session_id: str
    user_id: int
    call_type: CallType
    user_input: str
    response: Optional[str]
    tokens_used: Optional[int]
    cost: Optional[float]
    error_message: Optional[str]
    is_success: bool
    created_at: datetime
    
    class Config:
        from_attributes = True


class DeepSeekCallResult(BaseModel):
    """DeepSeek API调用结果"""
    call_id: int = Field(..., description="调用ID")
    session_id: str = Field(..., description="会话ID")
    content: str = Field(..., description="AI生成的回复内容")
    parsed_content: Optional[Dict[str, Any]] = Field(None, description="解析后的JSON内容")
    tokens_used: int = Field(..., description="使用的token数量")
    cost: float = Field(..., description="调用成本")
    success: bool = Field(..., description="调用是否成功")
    
    class Config:
        json_schema_extra = {
            "example": {
                "call_id": 123,
                "session_id": "abc123def456",
                "content": "这是一个关于时间旅行的绝妙构思...",
                "parsed_content": {
                    # "title": "时间旅行设定",
                    # "summary": "一个关于时间旅行的科幻世界",
                    "details": {
                        "environment": "未来科技城市",
                        "technology": "量子时间机器"
                    },
                    # "features": ["时间悖论", "多重宇宙", "因果关系"],
                    # "keywords": ["时间", "科技", "未来"]
                },
                "tokens_used": 256,
                "cost": 0.001,
                "success": True
            }
        }


# ===================== 统计和列表响应 =====================

class DeepSeekCallHistory(BaseModel):
    """调用历史项"""
    id: int
    call_type: CallType
    user_input: str
    response: Optional[str]
    is_success: bool
    created_at: datetime
    tokens_used: Optional[int]
    cost: Optional[float]


class SessionCallHistory(BaseModel):
    """会话调用历史"""
    session: DeepSeekSessionResponse
    calls: List[DeepSeekCallHistory]
    total_calls: int
    total_tokens: int
    total_cost: float


class DeepSeekStats(BaseModel):
    """DeepSeek使用统计"""
    total_calls: int = Field(..., description="总调用次数")
    successful_calls: int = Field(..., description="成功调用次数")
    total_tokens: int = Field(..., description="总使用token数")
    total_cost: float = Field(..., description="总成本")
    active_sessions: int = Field(..., description="活跃会话数")
    call_type_distribution: Dict[str, int] = Field(..., description="调用类型分布")
    
    class Config:
        json_schema_extra = {
            "example": {
                "total_calls": 156,
                "successful_calls": 152,
                "total_tokens": 15632,
                "total_cost": 2.45,
                "active_sessions": 8,
                "call_type_distribution": {
                    "inspiration": 45,
                    "outline_main": 23,
                    "character_create": 18
                }
            }
        }


# ===================== API响应封装 =====================

# 为不同响应类型创建特化的ApiResponse
DeepSeekCallApiResponse = ApiResponse[DeepSeekCallResult]
DeepSeekSessionApiResponse = ApiResponse[DeepSeekSessionResponse]
PromptTemplateApiResponse = ApiResponse[PromptTemplateResponse]
DeepSeekStatsApiResponse = ApiResponse[DeepSeekStats]
SessionCallHistoryApiResponse = ApiResponse[SessionCallHistory]
PromptTemplateListApiResponse = ApiResponse[List[PromptTemplateResponse]]
SessionListApiResponse = ApiResponse[List[DeepSeekSessionResponse]] 