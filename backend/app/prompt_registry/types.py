"""
Prompt Registry 类型定义

分层架构：
- PromptAsset: 单个 Prompt 的定义（id, version, template, context_policy, output_schema）
- ContextSectionProvider: 上下文段提供者协议
- ContextPolicy: 控制渲染时注入哪些上下文段
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Type


# ═══════════════════════════════════════════════════════════
# PromptAsset — 单个 Prompt 的定义
# ═══════════════════════════════════════════════════════════

@dataclass
class ContextPolicy:
    """上下文策略：控制 Prompt 渲染时注入哪些上下文段"""
    required_sections: List[str] = field(default_factory=list)
    """必须注入的上下文段 ID 列表"""

    optional_sections: List[str] = field(default_factory=list)
    """可选注入的上下文段 ID 列表（有数据就注入，没有就跳过）"""

    max_tokens: int = 0
    """上下文预算上限（0 表示不限制）"""


@dataclass
class PromptAsset:
    """Prompt 资产定义

    所有通过 Registry 管理的 prompt 都必须符合此结构。
    """
    id: str
    """唯一标识，如 'agent.system'、'audit.chapter.light'"""

    version: str
    """版本号，如 'v1'、'v2'"""

    task_type: str
    """任务类型分类，如 'agent_general'、'audit'、'planner'"""

    template: str
    """Jinja2 模板字符串"""

    context_policy: Optional[ContextPolicy] = None
    """上下文策略（可选），决定渲染时注入哪些上下文段"""

    output_schema: Optional[Dict[str, Any]] = None
    """结构化输出 Schema（可选），用于 LLM structured output"""

    metadata: Dict[str, Any] = field(default_factory=dict)
    """额外元数据，如工具列表、示例等"""


# ═══════════════════════════════════════════════════════════
# ContextSectionProvider — 上下文段提供者协议
# ═══════════════════════════════════════════════════════════

class ContextSectionProvider(Protocol):
    """上下文段提供者协议

    每个提供者负责从 state 中提取一种上下文段，返回格式化的字符串。
    异常时需要返回空字符串，不中断整个渲染流程。
    """

    @property
    def section_id(self) -> str:
        """上下文段唯一标识，与 ContextPolicy 中的 section ID 对应"""
        ...

    def build(self, state: Dict[str, Any]) -> str:
        """从 state 构建上下文段文本

        Args:
            state: AgentState 字典

        Returns:
            格式化的上下文段字符串。异常或无条件时返回空字符串。
        """
        ...


# ═══════════════════════════════════════════════════════════
# RenderResult — 渲染结果
# ═══════════════════════════════════════════════════════════

@dataclass
class RenderResult:
    """Prompt 渲染结果"""
    prompt_id: str
    prompt_version: str
    content: str
    """最终渲染出的文本"""

    context_sections: Dict[str, str] = field(default_factory=dict)
    """实际注入的上下文段（section_id → 文本），用于追踪"""

    dropped_sections: List[str] = field(default_factory=list)
    """因无数据而被跳过的上下文段"""

    warnings: List[str] = field(default_factory=list)
    """渲染过程中的警告信息"""


# ═══════════════════════════════════════════════════════════
# 注册中心查询接口
# ═══════════════════════════════════════════════════════════

@dataclass
class PromptSummary:
    """Prompt 资产摘要（在列表中展示用，不包含完整 template）"""
    id: str
    version: str
    task_type: str
    context_sections: List[str]
    has_output_schema: bool
    metadata_keys: List[str]


# ═══════════════════════════════════════════════════════════
# TemplateContext — 传递给模板的参数
# ═══════════════════════════════════════════════════════════

@dataclass
class TemplateContext:
    """渲染模板时传递的上下文参数

    模板变量直接通过 __getattr__ 访问，如 {{ role_definition }}
    """
    role_definition: str = ""
    tool_descriptions: str = ""
    workflow_rules: str = ""
    data_priority_rules: str = ""
    best_practice_rules: str = ""
    context_sections: str = ""
    writing_rules: str = ""

    # 允许动态扩展
    extra: Dict[str, Any] = field(default_factory=dict)

    def __getattr__(self, name: str) -> Any:
        if name == "extra":
            return {}
        return self.extra.get(name, "")
