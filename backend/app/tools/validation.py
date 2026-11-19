"""工具参数运行时校验（对齐 trae-agent 每个工具 execute 前的严格校验）

LLM 传入参数可能存在三类问题：
- 缺少必填参数
- 类型不匹配（字符串 vs 整数/布尔/数组/对象）
- enum 取值越界

在 registry.execute 统一校验/转换，返回可操作的错误消息，
避免工具函数内部 TypeError 或误导性错误（错误会回流给 LLM 修正）。
"""
import json
from typing import Any, Dict, Optional, Tuple

from app.tools.base import Tool, ParameterType, ToolParameter


def validate_and_coerce(
    tool: Tool, arguments: Dict[str, Any]
) -> Tuple[Dict[str, Any], Optional[str]]:
    """按 ToolParameter 定义校验并转换参数

    Returns:
        (有效参数字典, None)：校验通过
        ({}, 错误消息)：校验失败（错误消息含参数名与修正方向）
    """
    param_map = {p.name: p for p in tool.parameters}
    coerced: Dict[str, Any] = {}

    # 1. 必填检查 + 显式默认值
    for p in tool.parameters:
        if p.required and p.name not in arguments:
            # 必须报"实际收到了什么"：模型最常见的两种错法是漏传与**把嵌套对象摊平到
            # 顶层**（`{chapter_no, characters...}` 而不是 `{updates: {...}}`）。后者光说
            # "缺少 updates"是没用的 —— 它以为自己传了。未知参数在下面被静默忽略，
            # 所以这一行是唯一能把那半件事告诉它的地方。
            got = "、".join(arguments) if arguments else "一个参数都没有"
            return {}, (
                f"缺少必填参数 '{p.name}'（实际收到的参数: {got}）。"
                f"说明: {p.description[:200]}"
            )
        if p.name not in arguments and p.default is not None:
            coerced[p.name] = p.default

    # 2. 传入参数：enum 校验 + 类型转换
    for name, value in arguments.items():
        p = param_map.get(name)
        if p is None:
            continue  # 未知参数由工具函数自行忽略（保持向后兼容）

        if p.enum is not None:
            allowed_strs = [str(e) for e in p.enum]
            if value not in p.enum and str(value) not in allowed_strs:
                allowed = ", ".join(allowed_strs)
                return {}, f"参数 '{name}' 取值 '{value}' 不在允许范围 [{allowed}]"

        converted, err = _coerce_value(p, value)
        if err:
            return {}, err
        coerced[name] = converted

    return coerced, None


def _coerce_value(p: ToolParameter, value: Any) -> Tuple[Any, Optional[str]]:
    """按参数类型转换；失败返回错误消息"""
    t = p.type
    if value is None:
        return None, None  # None 透传（函数默认值兜底）

    try:
        if t == ParameterType.STRING:
            if isinstance(value, str):
                return value, None
            # 对象/数组等复杂值转 JSON 字符串（DeepSeek 可能直接传结构化值）
            return json.dumps(value, ensure_ascii=False), None

        if t == ParameterType.INTEGER:
            if isinstance(value, bool):
                return None, f"参数 '{p.name}' 需要整数，收到布尔值"
            if isinstance(value, int):
                return value, None
            return int(float(value)), None  # "123" / 123.0 → 123

        if t == ParameterType.NUMBER:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return value, None
            return float(value), None

        if t == ParameterType.BOOLEAN:
            if isinstance(value, bool):
                return value, None
            if isinstance(value, str):
                low = value.strip().lower()
                if low in ("true", "是", "1", "yes"):
                    return True, None
                if low in ("false", "否", "0", "no", ""):
                    return False, None
            return None, f"参数 '{p.name}' 需要布尔值，收到 '{value}'"

        if t == ParameterType.ARRAY:
            if isinstance(value, list):
                return value, None
            if isinstance(value, str):
                parsed = json.loads(value)
                if not isinstance(parsed, list):
                    return None, f"参数 '{p.name}' 需要数组，收到非数组 JSON: {value[:80]}"
                return parsed, None
            return None, f"参数 '{p.name}' 需要数组，收到 {type(value).__name__}"

        if t == ParameterType.OBJECT:
            if isinstance(value, dict):
                return value, None
            if isinstance(value, str):
                parsed = json.loads(value)
                if not isinstance(parsed, dict):
                    return None, f"参数 '{p.name}' 需要对象，收到非对象 JSON: {value[:80]}"
                return parsed, None
            return None, f"参数 '{p.name}' 需要对象，收到 {type(value).__name__}"

        return value, None
    except (ValueError, TypeError, json.JSONDecodeError):
        return None, f"参数 '{p.name}' 类型不匹配: 需要 {t.value}，收到 '{value}'"
