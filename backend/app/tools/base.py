"""
工具基类定义 — 2026 最佳实践

核心设计：
- 每个工具定义 input_schema + output_schema（Pydantic Model），执行前后双校验
- ToolResult 有类型化错误码，不再靠文本猜
- 结果带 grade 分级标签（fresh/cached/estimated/stale）
- category + risk_level + approval_required 三层安全控制
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Callable, Type, TypeVar
from pydantic import BaseModel
from enum import Enum


# ═══════════════════════════════════════════════════════════
# 枚举与字面量类型
# ═══════════════════════════════════════════════════════════

class ParameterType(str, Enum):
    """参数类型"""
    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    ARRAY = "array"
    OBJECT = "object"


class ToolCategory(str, Enum):
    """工具分类 — 控制并发与审批策略"""
    READ = "read"          # 只读查询，可随意并行
    INSPECT = "inspect"    # 检查/预览，安全但耗时
    MUTATE = "mutate"      # 修改数据，需审批
    RUN = "run"            # 启动流程，高风险
    INTERACT = "interact"  # 人机交互（需用户确认的请求）
    SEARCH = "search"      # 搜索（多源聚合）


class RiskLevel(str, Enum):
    """风险等级"""
    LOW = "low"       # 无副作用
    MEDIUM = "medium"  # 有写入但不影响其他章节
    HIGH = "high"      # 影响多个章节或用户数据


class ErrorCode(str, Enum):
    """类型化错误码 — LLM 可以根据 code 做精确的决策"""
    OK = "OK"
    NOT_FOUND = "NOT_FOUND"          # 资源不存在
    INVALID_INPUT = "INVALID_INPUT"   # 参数错误
    PERMISSION_DENIED = "PERMISSION_DENIED"  # 权限不足
    CONFLICT = "CONFLICT"            # 状态冲突（如章节已存在）
    TIMEOUT = "TIMEOUT"              # 超时
    PROJECT_CLOSED = "PROJECT_CLOSED"  # 未打开项目
    INTERNAL = "INTERNAL"            # 内部错误


class DataGrade(str, Enum):
    """结果分级标签 — 告诉 LLM 数据可信度"""
    FRESH = "fresh"            # 实时生成，最准确
    CACHED = "cached"          # 缓存数据，通常可信
    ESTIMATED = "estimated"    # 估算/推导值
    STALE = "stale"            # 过时数据，需刷新
    EMPTY = "empty"            # 无数据，但不算错误


# ═══════════════════════════════════════════════════════════
# 工具参数定义（输入）
# ═══════════════════════════════════════════════════════════

class ToolParameter(BaseModel):
    """工具参数"""
    name: str
    type: ParameterType
    description: str
    required: bool = False
    default: Optional[Any] = None
    enum: Optional[List[Any]] = None
    items: Optional[Dict[str, Any]] = None  # ARRAY 类型元素的 schema（对齐 trae-agent）


# ═══════════════════════════════════════════════════════════
# 入参口径：章节身份号不是"第几章"（措辞只有一个产地）
# ═══════════════════════════════════════════════════════════
#
# 这一句写给模型看。仓里有两套章号：`chapter_no`/`chapter_id` 是**身份号**
# （`chapters.json` 单调发放、删过的号永不复用），`order` 才是作者嘴里的"第几章"。
# 删过章的书里两者必然错开（实测一本 `chapter_nos: [12,13,14]` = 作者的第 1/2/3 章），
# 于是"把这个参数当位置序号填"就是 v1.30 那次事故的形状。
#
# 三个消费点（l1 / deslop / chapter_diff）各写一遍的话，第三个人只会改自己那一份。
# 判据 `tests/test_chapter_numbering.py` 拿**注册表**逐字比对这两个常量：改一处必改产地，
# 新增一个收身份号的工具却忘了口径也一样红。
CHAPTER_ID_PARAM_DESC = (
    "规范章节标识（形如 chapter_00055，5 位零填充）。"
    "从 index_status / 章节列表 / 其它工具返回里取，不要自己拼。"
    "它是身份号，不是作者说的第几章（要第几章看章节清单里的 order）。"
)
CHAPTER_NO_PARAM_DESC = (
    "章节编号（正整数，与 chapter_id 同一个身份的另一种写法），与 chapter_id 二选一。"
    "这是身份号不是第几章：作者说「第N章」时先查章节清单按 order 找到编号，"
    "别把这里当位置序号填"
)
IDENTITY_PARAM_DESCS = {"chapter_id": CHAPTER_ID_PARAM_DESC, "chapter_no": CHAPTER_NO_PARAM_DESC}


# ═══════════════════════════════════════════════════════════
# 工具执行结果（输出）
# ═══════════════════════════════════════════════════════════

class ToolResult(BaseModel):
    """工具执行结果 — 2026 最佳实践

    关键变化：
    1. error_code 替代纯文本 error，LLM 可根据 code 决策
    2. grade 告知数据可信度
    3. data 由工具各自的 output_schema 约束
    4. message 始终存在，是 LLM 可读的摘要
    """
    success: bool

    # 数据（结构由工具 output_schema 保证）
    data: Optional[Any] = None

    # 类型化错误
    error_code: ErrorCode = ErrorCode.OK
    error: str = ""

    # 数据分级
    grade: DataGrade = DataGrade.FRESH

    # LLM 可读摘要（始终存在）
    message: str = ""

    # 注意：这里曾有 `metadata` 扩展字段，唯一用途是让 write_file/edit_file 夹带
    # unified diff 进会话事件流（无人读取）。差异属于"两份快照的派生值"，
    # 谁需要谁现算（chapter_version_manager.read_diff），不再往结果里塞二等公民。
    # 注意：不要启用 use_enum_values——它会将显式赋值的枚举字段转成
    # 字符串（而默认值字段保持枚举），导致 result.error_code/grade 类型不确定，
    # 下游 .value 访问崩溃（'str' object has no attribute 'value'）。
    # 保持字段为枚举对象，统一用 .value 取值；str, Enum 与字符串比较仍相等。


# ═══════════════════════════════════════════════════════════
# 便捷构造方法
# ═══════════════════════════════════════════════════════════

def ok(data: Any = None, message: str = "", grade: DataGrade = DataGrade.FRESH) -> ToolResult:
    """成功结果（便捷构造）"""
    return ToolResult(
        success=True,
        data=data,
        grade=grade,
        message=message,
    )


def fail(error: str, code: ErrorCode = ErrorCode.INTERNAL) -> ToolResult:
    """失败结果（便捷构造）"""
    return ToolResult(
        success=False,
        error_code=code,
        error=error,
    )


def not_found(what: str = "") -> ToolResult:
    """资源不存在（便捷构造）"""
    msg = f"未找到{what}" if what else "资源不存在"
    return ToolResult(success=False, error_code=ErrorCode.NOT_FOUND, error=msg)


def empty_result(message: str = "") -> ToolResult:
    """无数据（非错误）"""
    return ToolResult(
        success=True,
        data=None,
        grade=DataGrade.EMPTY,
        message=message or "无数据",
    )


# ═══════════════════════════════════════════════════════════
# 工具基类
# ═══════════════════════════════════════════════════════════

_T = TypeVar("_T", bound=BaseModel)


class Tool(BaseModel):
    """工具基类 — 2026 最佳实践

    新增：
    - category: 工具分类（控制并发/审批策略）
    - risk_level: 风险等级
    - approval_required: 是否需审批
    - output_schema: 输出 Pydantic Model（执行后自动 .parse() 校验）
    """
    name: str
    description: str
    category: ToolCategory = ToolCategory.READ
    risk_level: RiskLevel = RiskLevel.LOW
    approval_required: bool = False
    parameters: List[ToolParameter] = []
    function: Optional[Callable] = None
    output_schema: Optional[Type[BaseModel]] = None
    metadata: Dict[str, Any] = {}
    # 🔥 能力包归属（E3 Skill，Definition）：loader 注册时按目录标注，
    # agent 按启用状态过滤注入/执行（对齐 harness 能力三段式 Seam）。
    skill: str = "core"

    class Config:
        arbitrary_types_allowed = True

    async def execute(self, **kwargs) -> ToolResult:
        """执行工具（含输出 Schema 校验）

        流程：
        1. 调用 function
        2. 如果是 ToolResult 直接返回（保留错误码/grade）
        3. 如果是字符串或其他类型，包装为 ToolResult
        4. 如果定义了 output_schema，对 data 做 .model_validate()
        """
        if not self.function:
            return fail("工具未实现", ErrorCode.INTERNAL)

        try:
            result = await self.function(**kwargs)

            # 已经是 ToolResult → 保留原有结构（错误码、grade 等）
            if isinstance(result, ToolResult):
                # 如果有 output_schema，校验 data
                if self.output_schema and result.success and result.data is not None:
                    try:
                        validated = self.output_schema.model_validate(result.data)
                        result.data = validated
                    except Exception as ve:
                        return fail(
                            f"输出 Schema 校验失败: {ve}",
                            ErrorCode.INTERNAL,
                        )
                return result

            # 字符串 → 包装
            if isinstance(result, str):
                validated_result = ok(data=result)

            # 其他 → 包装
            else:
                validated_result = ok(data=result)

            # 校验 output_schema
            if self.output_schema and validated_result.data is not None:
                try:
                    validated = self.output_schema.model_validate(validated_result.data)
                    validated_result.data = validated
                except Exception as ve:
                    return fail(
                        f"输出 Schema 校验失败: {ve}",
                        ErrorCode.INTERNAL,
                    )

            return validated_result

        except Exception as e:
            return fail(str(e), ErrorCode.INTERNAL)

    def to_schema(self) -> Dict[str, Any]:
        """转换为 OpenAI/DeepSeek function calling schema（输入描述）"""
        properties = {}
        required = []

        for param in self.parameters:
            properties[param.name] = {
                "type": param.type.value,
                "description": param.description,
            }
            if param.enum:
                properties[param.name]["enum"] = param.enum
            if param.items:
                properties[param.name]["items"] = param.items
            # 🔥 对齐 trae-agent strict schema：object 参数禁止多余字段，减少 LLM 幻觉参数
            if param.type == ParameterType.OBJECT:
                properties[param.name]["additionalProperties"] = False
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
