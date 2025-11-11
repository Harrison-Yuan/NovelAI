"""
工具基类定义
"""

from typing import Any, Dict, List, Optional, Callable
from pydantic import BaseModel
from enum import Enum


class ParameterType(str, Enum):
    """参数类型"""
    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"


class ToolParameter(BaseModel):
    """工具参数"""
    name: str
    type: ParameterType
    description: str
    required: bool = False
    default: Optional[Any] = None
    enum: Optional[List[Any]] = None


class ToolResult(BaseModel):
    """工具执行结果"""
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class Tool(BaseModel):
    """工具基类"""
    name: str
    description: str
    category: str = "general"
    parameters: List[ToolParameter] = []
    function: Optional[Callable] = None
    metadata: Dict[str, Any] = {}
    
    class Config:
        arbitrary_types_allowed = True
    
    async def execute(self, **kwargs) -> ToolResult:
        """执行工具"""
        if self.function:
            try:
                return await self.function(**kwargs)
            except Exception as e:
                return ToolResult(success=False, error=str(e))
        return ToolResult(success=False, error="Tool function not implemented")
    
    def to_schema(self) -> Dict[str, Any]:
        """转换为 OpenAI function calling schema"""
        properties = {}
        required = []
        
        for param in self.parameters:
            properties[param.name] = {
                "type": param.type.value,
                "description": param.description
            }
            if param.enum:
                properties[param.name]["enum"] = param.enum
            if param.required:
                required.append(param.name)
        
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required
            }
        }

