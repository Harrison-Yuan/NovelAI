"""
工具装饰器 — 2026 最佳实践

支持 output_schema / risk_level / approval_required 等新字段。
"""

from typing import Callable, List, Dict, Any, Optional, Type
from pydantic import BaseModel
from app.tools.base import (
    Tool, ToolParameter, ParameterType, ToolCategory, RiskLevel,
)


def tool(
    name: str,
    description: str,
    category: str = "read",
    risk_level: str = "low",
    approval_required: bool = False,
    parameters: List[Dict[str, Any]] = None,
    output_schema: Optional[Type[BaseModel]] = None,
    require_extractable: bool = False,
):
    """
    工具装饰器

    Args:
        name: 工具名称
        description: 工具描述
        category: 工具分类（read/inspect/mutate/run/interact/search）
        risk_level: 风险等级（low/medium/high）
        approval_required: 是否需审批
        parameters: 参数列表
        output_schema: 输出 Pydantic Model（执行后自动校验）
        require_extractable: 是否强制要求返回 extractable_values
    """
    def decorator(func: Callable) -> Callable:
        tool_parameters = []
        if parameters:
            for param in parameters:
                tool_param = ToolParameter(
                    name=param["name"],
                    type=ParameterType(param.get("type", "string")),
                    description=param.get("description", ""),
                    required=param.get("required", False),
                    default=param.get("default"),
                    enum=param.get("enum"),
                )
                tool_parameters.append(tool_param)

        async def wrapped_func(*args, **kwargs):
            from app.tools.base import ToolResult
            from app.core.logging_config import get_logger
            logger = get_logger(__name__)
            result = await func(*args, **kwargs)
            if isinstance(result, ToolResult):
                if require_extractable and result.success and not result.extractable_values:
                    logger.warning(f"⚠️ 工具 {name} 要求返回 extractable_values，但未提供")
            return result

        tool_obj = Tool(
            name=name,
            description=description,
            category=ToolCategory(category),
            risk_level=RiskLevel(risk_level),
            approval_required=approval_required,
            parameters=tool_parameters,
            function=wrapped_func,
            output_schema=output_schema,
        )
        wrapped_func._tool = tool_obj
        return wrapped_func

    return decorator


def get_tool_from_function(func: Callable) -> Tool:
    """从函数获取工具对象"""
    return getattr(func, "_tool", None)
