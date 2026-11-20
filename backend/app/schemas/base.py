from typing import Generic, Optional, TypeVar, Dict, Any, List
from pydantic import BaseModel, Field

T = TypeVar('T')  # 定义泛型类型变量

class ApiResponse(BaseModel, Generic[T]):
    """
    API基础响应模式
    """
    success: bool = Field(default=True, description="接口是否调用成功")
    message: str = Field(default="操作成功", description="响应消息")
    data: Optional[T] = Field(default=None, description="响应数据")
    
    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "success": True,
                "message": "操作成功",
                "data": {}
            }
        }

class ErrorResponse(ApiResponse):
    """
    错误响应模式
    """
    success: bool = Field(default=False, description="接口调用失败")
    message: str = Field(default="操作失败", description="错误消息")
    error_code: Optional[str] = Field(default=None, description="错误代码")
    details: Optional[Dict[str, Any]] = Field(default=None, description="错误详情")
    
    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "success": False,
                "message": "操作失败",
                "error_code": "BAD_REQUEST",
                "details": {
                    "field": "email",
                    "error": "无效的邮箱格式"
                }
            }
        }

class PaginatedResponse(BaseModel, Generic[T]):
    """
    分页响应模式
    """
    items: List[T] = Field(default_factory=list, description="数据项列表")
    total: int = Field(default=0, description="总数据量")
    page: int = Field(default=1, description="当前页码")
    page_size: int = Field(default=20, description="每页数据量")
    total_pages: int = Field(default=0, description="总页数")
    
    class Config:
        populate_by_name = True
        json_schema_extra = {
            "example": {
                "items": [],
                "total": 100,
                "page": 1,
                "page_size": 20,
                "total_pages": 5
            }
        } 