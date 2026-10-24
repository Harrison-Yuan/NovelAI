"""
Prompt Registry 类型定义

分层架构：
- PromptAsset: 单个 Prompt 的定义（id, version, template, context_policy, output_schema）
- ContextSectionProvider: 上下文段提供者协议
- ContextPolicy: 控制渲染时注入哪些上下文段
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol


# ═══════════════════════════════════════════════════════════
# PromptAsset — 单个 Prompt 的定义
# ═══════════════════════════════════════════════════════════

@dataclass
class ContextPolicy:
    """上下文策略：控制 Prompt 渲染时注入哪些上下文段。

    ⚠️ 这里曾有第三个字段 `max_tokens`（"上下文预算上限"），已删。
    它被解析、被存进 dataclass、被 `PromptSummary` 转述，但**全仓没有一个读取方**：
    `build_context_sections` 从头到尾不看它，`agent.system` 又刻意不带 context_policy，
    所以它给了后来人一个"全局预算已经有人管着"的错觉 —— 而真正在管的只有各段自己
    的小帽（`story_so_far` / `foundation` / `outline_context` / `recent_summaries` …）。
    不补一个全局帽而是删掉它，是因为量出来不需要：全部段常驻时最坏约 10K 字 ≈ 1M 窗口的
    1.2%，而这些字节走的是前缀缓存命中价（0.02 元/M）。为一个不存在的问题加一条
    "按优先级丢弃上下文段"的路径，换来的是本仓最贵的那类故障——静默丢上下文。
    """
    required_sections: List[str] = field(default_factory=list)
    """必须注入的上下文段 ID 列表"""

    optional_sections: List[str] = field(default_factory=list)
    """可选注入的上下文段 ID 列表（有数据就注入，没有就跳过）"""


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

    assembles_capabilities: bool = False
    """渲染时是否装配能力面（L1 目录 + resident 能力的 L2 正文）。

    这个开关写在资产自己的 frontmatter 里，而不是让调用方去记：
    「注册了却没人挂载」是本仓反复出现过的失效方式（两段上下文段注册在
    BUILTIN_SECTIONS 里、却不在 agent_node 的清单上，于是每章审计照跑、
    模型一个字都没收到）。能力表同理 —— 谁装配由模板声明，装配就发生在
    这份资产被渲染的时候，两者在同一个文件里，漏一个当场就不一致。
    """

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

    v3 起字段与 `agent.system` 模板的真实变量一一对应 —— 此前这里挂着
    `tool_descriptions` / `workflow_rules` / `data_priority_rules` /
    `best_practice_rules` / `role_definition` 五个模板里根本没有引用的字段，
    它们的值是 registry.py 里硬编码的中文文案：那是"第二份没人读的副本"，
    改提示词的人会改模板而不会改这里，于是两边早就不是同一句话了。
    身份文案现在直接写在模板里，工具用法写在 `Tool.description` 里。
    """
    capability_catalog: str = ""
    """L1 能力目录（非 resident 能力各一行），由 prompt_registry.capabilities 编译"""

    capability_bodies: str = ""
    """resident 能力的 L2 正文拼接，同样由能力表编译，不手写"""

    context_sections: str = ""
    """由 ContextPolicy 决定的上下文段（agent.system 不用它：它刻意无 context_policy）"""

    # 允许动态扩展
    extra: Dict[str, Any] = field(default_factory=dict)

    def __getattr__(self, name: str) -> Any:
        if name == "extra":
            return {}
        return self.extra.get(name, "")
