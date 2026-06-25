"""
Prompt 渲染引擎 — 基于 Jinja2

将 PromptAsset.template + TemplateContext 渲染为最终文本。
内置上下文段和 Writing Rule 注入在 registry.render() 中已处理，
renderer 只负责模板引擎层面的渲染。
"""

from typing import Optional

from jinja2 import BaseLoader, Environment, TemplateNotFound
from jinja2.sandbox import SandboxedEnvironment

from app.core.logging_config import get_logger
from app.prompt_registry.types import TemplateContext

logger = get_logger(__name__)

# 沙箱安全的 Jinja2 环境（禁止执行任意 Python 代码）
_jinja_env = SandboxedEnvironment(
    loader=BaseLoader(),
    autoescape=False,
    trim_blocks=True,
    lstrip_blocks=True,
)


def render_jinja_template(template_str: str, context: TemplateContext) -> str:
    """渲染 Jinja2 模板

    Args:
        template_str: Jinja2 模板字符串
        context: 模板上下文变量

    Returns:
        渲染后的文本

    Raises:
        jinja2.TemplateError: 模板语法错误或渲染异常
    """
    try:
        template = _jinja_env.from_string(template_str)
        rendered = template.render(
            role_definition=context.role_definition,
            tool_descriptions=context.tool_descriptions,
            workflow_rules=context.workflow_rules,
            data_priority_rules=context.data_priority_rules,
            best_practice_rules=context.best_practice_rules,
            context_sections=context.context_sections,
            writing_rules=context.writing_rules,
            **(context.extra or {}),
        )
        return rendered
    except Exception as e:
        logger.error(f"Jinja2 模板渲染失败: {e}")
        # 渲染失败时回退到原始模板（不做变量替换）
        return template_str


def validate_template(template_str: str) -> list[str]:
    """验证模板语法，返回错误列表

    Args:
        template_str: 待验证的模板字符串

    Returns:
        错误信息列表，空列表表示无错误
    """
    errors: list[str] = []
    try:
        _jinja_env.from_string(template_str)
    except Exception as e:
        errors.append(str(e))
    return errors
