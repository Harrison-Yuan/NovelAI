"""json_edit_tool — JSON 文件精准编辑（对齐 trae-agent json_edit_tool）

对 JSON 结构化数据用 JSONPath 精准修改（view/set/add/remove），
避免 write_file 全量覆盖导致的格式破坏与字段丢失。
适用于 L1 索引、世界设定、角色状态等 JSON 数据维护。

JSONPath 语法（jsonpath-ng 库）：
- $                   根元素
- $.a.b[0]            对象属性 / 数组索引
- $.items[*]          数组全部元素
- ..key               递归查找任意层级 key
"""
import json

from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType, ToolCategory,
    RiskLevel, ok, fail,
)
from app.tools.base import ErrorCode
from app.tools.atomic.file_tools import _get_project_path, _resolve_safe_path
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _parse_jsonpath(expr: str):
    """解析 JSONPath 表达式（带错误处理）"""
    from jsonpath_ng import parse as jsonpath_parse
    from jsonpath_ng.exceptions import JSONPathError

    try:
        return jsonpath_parse(expr)
    except JSONPathError as e:
        raise ValueError(f"JSONPath 表达式无效 '{expr}': {e}") from e


def _load_json(resolved):
    """读取并解析 JSON 文件"""
    if not resolved.exists():
        raise FileNotFoundError(f"文件不存在: {resolved}")
    content = resolved.read_text(encoding="utf-8").strip()
    if not content:
        raise ValueError("JSON 文件为空")
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON 解析失败: {e}") from e


def _save_json(resolved, data, pretty_print: bool) -> None:
    """写回 JSON 文件"""
    resolved.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) if pretty_print
        else json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )


def _parse_value(value: str):
    """解析 value 参数：JSON 文本解析为对象，非 JSON 按字面量"""
    if value is None:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


async def _json_edit_fn(
    operation: str = "view",
    file_path: str = "",
    json_path: str = "$",
    value: str = "",
    pretty_print: bool = True,
) -> ToolResult:
    """按 JSONPath 精准编辑 JSON 文件

    Args:
        operation: view（查看）/ set（改值）/ add（加键或数组元素）/ remove（删除）
        file_path: 项目内 JSON 文件相对路径
        json_path: JSONPath 表达式，如 "$.users[0].name"
        value: 要写入的 JSON 值（文本形式）；非 JSON 文本按字面量处理
        pretty_print: 是否格式化缩进写回，默认 true
    """
    project_path = _get_project_path()
    if not project_path:
        return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)
    if not file_path:
        return fail("file_path 参数为必需", ErrorCode.INVALID_INPUT)

    try:
        resolved = _resolve_safe_path(project_path, file_path)
    except ValueError as e:
        return fail(str(e), ErrorCode.INVALID_INPUT)

    if resolved.suffix != ".json":
        return fail(f"仅支持 JSON 文件: {file_path}", ErrorCode.INVALID_INPUT)

    try:
        data = _load_json(resolved)
    except (FileNotFoundError, ValueError) as e:
        return fail(str(e), ErrorCode.NOT_FOUND if isinstance(e, FileNotFoundError)
                    else ErrorCode.INVALID_INPUT)

    # ── view：只读不修改 ──
    if operation == "view":
        if json_path in ("", "$"):
            return ok(data={"value": data}, message=f"JSON 内容: {file_path}")
        try:
            expr = _parse_jsonpath(json_path)
        except ValueError as e:
            return fail(str(e), ErrorCode.INVALID_INPUT)
        matches = [m.value for m in expr.find(data)]
        return ok(
            data={"matches": matches, "count": len(matches)},
            message=f"JSONPath '{json_path}' 匹配 {len(matches)} 处: "
                    f"{json.dumps(matches if len(matches) != 1 else matches[0], ensure_ascii=False)[:1500]}",
        )

    # ── set / add / remove：需要写回 ──
    try:
        expr = _parse_jsonpath(json_path)
    except ValueError as e:
        return fail(str(e), ErrorCode.INVALID_INPUT)

    try:
        from jsonpath_ng import Fields, Index

        if operation == "set":
            parsed_value = _parse_value(value)
            matches = expr.find(data)
            if not matches:
                return fail(f"JSONPath 无匹配: {json_path}", ErrorCode.NOT_FOUND)
            updated = expr.update(data, parsed_value)
            _save_json(resolved, updated, pretty_print)
            return ok(
                data={"updated": len(matches)},
                message=f"已更新 {len(matches)} 处: {json_path} = {json.dumps(parsed_value, ensure_ascii=False)[:500]}",
            )

        if operation == "add":
            if value is None:
                return fail("add 操作需要 value 参数", ErrorCode.INVALID_INPUT)
            parsed_value = _parse_value(value)
            parent_path, target = expr.left, expr.right
            parent_matches = parent_path.find(data)
            if not parent_matches:
                return fail(f"父路径无匹配: {parent_path}", ErrorCode.NOT_FOUND)
            for pm in parent_matches:
                parent_obj = pm.value
                if isinstance(target, Fields):
                    if not isinstance(parent_obj, dict):
                        return fail(f"目标不是对象，无法加键: {parent_path}", ErrorCode.INVALID_INPUT)
                    parent_obj[target.fields[0]] = parsed_value
                elif isinstance(target, Index):
                    if not isinstance(parent_obj, list):
                        return fail(f"目标不是数组，无法插入: {parent_path}", ErrorCode.INVALID_INPUT)
                    parent_obj.insert(target.indices[0], parsed_value)
                else:
                    return fail(
                        f"不支持的 add 路径类型（须以 key 或数组索引结尾）: {json_path}",
                        ErrorCode.INVALID_INPUT,
                    )
            _save_json(resolved, data, pretty_print)
            return ok(data={}, message=f"已添加值到 JSONPath '{json_path}'")

        if operation == "remove":
            matches = expr.find(data)
            if not matches:
                return fail(f"JSONPath 无匹配: {json_path}", ErrorCode.NOT_FOUND)
            count = len(matches)
            for m in reversed(matches):  # 逆序删除，防数组索引偏移
                parent_path, target = m.full_path.left, m.path
                for pm in parent_path.find(data):
                    parent_obj = pm.value
                    try:
                        if isinstance(target, Fields):
                            key = target.fields[0]
                            if isinstance(parent_obj, dict) and key in parent_obj:
                                del parent_obj[key]
                        elif isinstance(target, Index):
                            idx = target.indices[0]
                            if isinstance(parent_obj, list) and -len(parent_obj) <= idx < len(parent_obj):
                                parent_obj.pop(idx)
                    except (KeyError, IndexError):
                        continue
            _save_json(resolved, data, pretty_print)
            return ok(data={"removed": count}, message=f"已删除 {count} 处: {json_path}")

        return fail(f"未知操作: {operation}（支持 view/set/add/remove）", ErrorCode.INVALID_INPUT)
    except ValueError as e:
        return fail(str(e), ErrorCode.INVALID_INPUT)
    except Exception as e:
        logger.error(f"json_edit 执行失败: {e}")
        return fail(f"json_edit 失败: {e}", ErrorCode.INTERNAL)


json_edit_tool = Tool(
    name="json_edit",
    description=(
        "精准编辑 JSON 文件（JSONPath 表达式定位）。"
        "操作: view（查看）/ set（改值）/ add（加键或数组元素）/ remove（删除）。"
        "示例: json_edit(operation='set', file_path='.novelai/xxx.json', "
        "json_path='$.metadata.title', value='\"新标题\"')。"
        "比 write_file 全量覆盖更安全——只改目标字段，不破坏其他结构。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(name="operation", type=ParameterType.STRING,
                      description="操作类型: view / set / add / remove", required=True),
        ToolParameter(name="file_path", type=ParameterType.STRING,
                      description="JSON 文件路径，相对于项目根目录", required=True),
        ToolParameter(name="json_path", type=ParameterType.STRING,
                      description="JSONPath 表达式，如 '$.users[0].name'（view 可省略）",
                      required=False),
        ToolParameter(name="value", type=ParameterType.STRING,
                      description="要写入的 JSON 值（文本），如 '{\"a\":1}'；非 JSON 按字面量",
                      required=False),
        ToolParameter(name="pretty_print", type=ParameterType.BOOLEAN,
                      description="是否格式化缩进写回，默认 true", required=False),
    ],
    function=_json_edit_fn,
)
