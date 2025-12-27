"""
工具装饰器
"""

from typing import Callable, List, Dict, Any
from app.tools.base import Tool, ToolParameter, ParameterType


def tool(
    name: str,
    description: str,
    category: str = "general",
    parameters: List[Dict[str, Any]] = None,
    require_extractable: bool = False  # 🔥 新增：是否强制要求 extractable_values
):
    """
    工具装饰器
    
    用于将函数注册为工具
    
    Args:
        name: 工具名称
        description: 工具描述
        category: 工具分类
        parameters: 参数列表
        require_extractable: 是否强制要求返回 extractable_values（查询类工具应设为 True）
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
        
        # 🔥 包装原函数，添加返回值验证
        async def wrapped_func(*args, **kwargs):
            from app.tools.base import ToolResult
            from app.core.logging_config import get_logger
            
            logger = get_logger(__name__)
            
            # 调用原函数
            result = await func(*args, **kwargs)
            
            # 验证返回值
            if isinstance(result, ToolResult):
                # 🔥 如果要求 extractable_values，但没有提供，发出警告
                if require_extractable and result.success and not result.extractable_values:
                    logger.warning(f"⚠️ 工具 {name} 要求返回 extractable_values，但未提供")
                    logger.warning(f"   建议在 ToolResult 中添加 extractable_values 字段")
            
            return result
        
        # 创建工具对象并附加到函数
        tool_obj = Tool(
            name=name,
            description=description,
            category=category,
            parameters=tool_parameters,
            function=wrapped_func  # 🔥 使用包装后的函数
        )
        
        # 将工具对象附加到函数
        wrapped_func._tool = tool_obj
        
        return wrapped_func
    
    return decorator


def get_tool_from_function(func: Callable) -> Tool:
    """从函数获取工具对象"""
    return getattr(func, "_tool", None)

