"""
工具装饰器
"""

from typing import Callable, List, Dict, Any
from app.tools.base import Tool, ToolParameter, ParameterType


def tool(
    name: str,
    description: str,
    category: str = "general",
    parameters: List[Dict[str, Any]] = None
):
    """
    工具装饰器
    
    用于将函数注册为工具
    """
    def decorator(func: Callable) -> Callable:
        # 转换参数定义
        tool_parameters = []
        if parameters:
            for param in parameters:
                tool_param = ToolParameter(
                    name=param["name"],
                    type=ParameterType(param.get("type", "string")),
                    description=param.get("description", ""),
                    required=param.get("required", False),
                    default=param.get("default"),
                    enum=param.get("enum")
                )
                tool_parameters.append(tool_param)
        
        # 创建工具对象并附加到函数
        tool_obj = Tool(
            name=name,
            description=description,
            category=category,
            parameters=tool_parameters,
            function=func
        )
        
        # 将工具对象附加到函数
        func._tool = tool_obj
        
        return func
    
    return decorator


def get_tool_from_function(func: Callable) -> Tool:
    """从函数获取工具对象"""
    return getattr(func, "_tool", None)

