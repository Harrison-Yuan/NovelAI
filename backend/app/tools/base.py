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
    
    # 🔥 压缩的 MD 格式摘要（给 LLM 理解，减少 Token 消耗）
    message: Optional[str] = None
    
    # 🔥 可提取的值（用于任务依赖）
    # 格式：{"KEY_NAME": value}
    # 例如：{"LAST_CHAPTER_ORDER": 1715, "TOTAL_CHAPTERS": 1715}
    extractable_values: Optional[Dict[str, Any]] = None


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
                result = await self.function(**kwargs)
                
                # 如果返回的已经是 ToolResult，直接返回
                if isinstance(result, ToolResult):
                    return result
                
                # 如果返回字符串，包装为 ToolResult
                if isinstance(result, str):
                    return ToolResult(success=True, data=result)
                
                # 其他类型也包装为 ToolResult
                return ToolResult(success=True, data=result)
                
            except Exception as e:
                return ToolResult(success=False, error=str(e))
        return ToolResult(success=False, error="Tool function not implemented")
    
    def to_schema(self) -> Dict[str, Any]:
        """转换为 OpenAI/DeepSeek function calling schema"""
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
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

