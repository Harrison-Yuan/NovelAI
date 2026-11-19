"""
Prompt Registry — 统一 Prompt 治理

将散落在各模块中的 prompt 和上下文段收敛到统一注册中心。

使用方式：
    from app.prompt_registry import get_prompt_registry
    registry = get_prompt_registry()
    result = registry.render("agent.system", state)

架构：
    types.py          — 类型定义
    registry.py       — 注册中心（register / get / render / load）
    renderer.py       — Jinja2 渲染引擎
    capabilities.py   — 能力表（L1 目录 + resident 正文的编译与校验）
    providers/        — 可插拔的上下文段提供者
    prompts/          — Prompt 模板（JSON frontmatter + Jinja2 body）
      agent/          — 主 Agent 的模板
      capabilities/   — 一条垂直能力一个文件（frontmatter 是 L1，body 是 L2）
"""

from app.prompt_registry.registry import get_prompt_registry, reset_prompt_registry, PromptRegistry
from app.prompt_registry.types import (
    PromptAsset,
    ContextPolicy,
    RenderResult,
    TemplateContext,
    PromptSummary,
)
from app.prompt_registry.renderer import validate_template, render_jinja_template
from app.prompt_registry.providers import BUILTIN_SECTIONS, build_context_sections
from app.prompt_registry.capabilities import (
    Capability,
    CapabilityError,
    check_tool_surface,
    load_capabilities,
    reset_capability_index,
    validate_capability_surface,
)

__all__ = [
    "get_prompt_registry",
    "reset_prompt_registry",
    "PromptRegistry",
    "PromptAsset",
    "ContextPolicy",
    "RenderResult",
    "TemplateContext",
    "PromptSummary",
    "validate_template",
    "render_jinja_template",
    "BUILTIN_SECTIONS",
    "build_context_sections",
    "Capability",
    "CapabilityError",
    "check_tool_surface",
    "load_capabilities",
    "reset_capability_index",
    "validate_capability_surface",
]
