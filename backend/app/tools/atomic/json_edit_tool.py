"""json_edit_tool — JSON 文件精准编辑（对齐 trae-agent json_edit_tool）

对 JSON 结构化数据用 JSONPath 精准修改（view/set/add/remove），
避免 write_file 全量覆盖导致的格式破坏与字段丢失。

派生工件（indexes/ 下一切）与章节清单不在可写范围内，见 _protected_write_reason。

JSONPath 语法（jsonpath-ng 库）：
- $                   根元素
- $.a.b[0]            对象属性 / 数组索引
- $.items[*]          数组全部元素
- ..key               递归查找任意层级 key
"""
import json
from pathlib import Path
from typing import Optional

from app.tools.base import (
    Tool, ToolParameter, ToolResult, ParameterType, ToolCategory,
    RiskLevel, ok, fail,
)
from app.tools.base import ErrorCode
from app.services.world_bible.assets import ASSET_WRITE_NOTE
from app.tools.atomic.file_tools import (
    AdoptionRejected, BaselineUnavailable, REFS_READONLY_REASON,
    _derived_write_guard, _get_project_path,
    _resolve_safe_path,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _relative_to(base: Path, target: Path) -> bool:
    """target 是否落在 base 之下（含 base 自身）"""
    try:
        target.relative_to(base)
        return True
    except ValueError:
        return False


def _protected_write_reason(resolved: Path, project_path: Path) -> Optional[str]:
    """这个 JSON 不许写？给出不许写的理由；可以写则返回 None。

    三类东西绝不能被工具直接改：后端 `refs`/`rules` 知识库、派生索引
    （`.novelai/indexes/**`）、章节清单（`chapters.json`）。
    ⚠️ **三句话的产地都不在这里**：前一类见 `file_tools.REFS_READONLY_REASON`，
    后两类见 `file_tools._derived_write_guard`（连理由一起），本函数只做"落到哪一类"的分派。

    为什么必须搬走：这句话原先**只住在这个文件里**，于是它只有 `json_edit` 这一个执行者，
    而 `write_file`/`edit_file` 走同一个 `_resolve_safe_path`、写侧零拦截 ——
    实测（`docs/impact-surface.md` §五）改 L1 回 `success=True` 且盘上真改了，
    手改那一格 `story_state.characters` 之后账本立刻当真（角色 10→11）。
    **一份目录里躺着两种措辞，就会有第三个点一句也不说**（§E6 契约 35）。
    """
    root = Path(project_path).resolve()
    if not _relative_to(root, resolved):
        return REFS_READONLY_REASON

    return _derived_write_guard(resolved, root)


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


def _save_json(resolved, data, pretty_print: bool, operation: str = "") -> None:
    """写回 JSON 文件，并记一笔「AI 改了非章节的记账文件」。

    这个工具能写的只有 `.json`（章节正文是 `.md`），而派生索引、`chapters.json`、
    后端 refs/rules 都已被 `_protected_write_reason` 挡在写盘之前 —— 所以走到这里的
    每一次落盘**天然就是**一次非章节写入（设定 / 大纲 / 账本 / 候选…）。
    先记不拦（§6.6 R5）：护栏该不该上、圈住哪几个目录，依据得是这份流量。

    两件先后有序的事：
    · **落盘之前**先过采纳态防线，再给作者资产存基线（`json_edit` 常整份重写
      `outline.json` 这类文件）。两者都抛在写盘之前 —— 这次落盘根本不发生，
      调用方把实话回给模型。与 `file_tools.write_file/edit_file` 同一道防线、
      同一个判据产地。
    · **落盘之后**埋点：一次失败的写入不该留下一条"AI 改过设定"的假事实。
    """
    from app.tools.atomic.file_tools import (
        _asset_adoption_guard, _asset_baseline_before_overwrite, _display_rel_path,
    )

    project_path = _get_project_path()
    display = _display_rel_path(project_path, resolved)
    payload = (
        json.dumps(data, indent=2, ensure_ascii=False) if pretty_print
        else json.dumps(data, ensure_ascii=False)
    )
    # 改前那一份直接问盘（`_load_json` 读过的那份已经是个改造中的对象，
    # 拿它当基线会让"改前"与"改后"是同一份东西）。
    old_text = resolved.read_text(encoding="utf-8") if resolved.exists() else ""
    _asset_adoption_guard(project_path, resolved, old_text, payload, display)
    baseline = _asset_baseline_before_overwrite(project_path, resolved, display)
    resolved.write_text(payload, encoding="utf-8")
    from app.langgraph_agent.event_log import note_nonchapter_write

    note_nonchapter_write(
        project_path, resolved, "json_edit",
        operation=operation, baseline=baseline,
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

    if operation != "view":
        blocked = _protected_write_reason(resolved, project_path)
        if blocked:
            return fail(f"{file_path} 不允许编辑：{blocked}", ErrorCode.INVALID_INPUT)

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
            _save_json(resolved, updated, pretty_print, operation=operation)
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
            _save_json(resolved, data, pretty_print, operation=operation)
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
            _save_json(resolved, data, pretty_print, operation=operation)
            return ok(data={"removed": count}, message=f"已删除 {count} 处: {json_path}")

        return fail(f"未知操作: {operation}（支持 view/set/add/remove）", ErrorCode.INVALID_INPUT)
    except AdoptionRejected as e:
        # 这次写入会把未打标的条目写成已采纳 ⇒ 落盘没发生。回一句实话，别让模型以为改成了。
        return fail(str(e), ErrorCode.INVALID_INPUT)
    except BaselineUnavailable as e:
        # 改前那一份存不下来 ⇒ 这次落盘根本没发生。回一句实话，别让模型以为改成了。
        return fail(str(e), ErrorCode.INTERNAL)
    except ValueError as e:
        return fail(str(e), ErrorCode.INVALID_INPUT)
    except Exception as e:
        logger.error(f"json_edit 执行失败: {e}")
        return fail(f"json_edit 失败: {e}", ErrorCode.INTERNAL)


json_edit_tool = Tool(
    name="json_edit",
    description=(
        "精准编辑作品自己的 JSON 配置文件（JSONPath 表达式定位）。"
        "操作: view（查看）/ set（改值）/ add（加键或数组元素）/ remove（删除）。"
        "示例: json_edit(operation='set', file_path='.novelai/config/project.json', "
        "json_path='$.metadata.genre', value='\"玄幻\"')。"
        "比 write_file 全量覆盖更安全——只改目标字段，不破坏其他结构。"
        "派生索引（.novelai/indexes/**）与 chapters.json 只可 view，改动了会被拒。"
        "\n" + ASSET_WRITE_NOTE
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
