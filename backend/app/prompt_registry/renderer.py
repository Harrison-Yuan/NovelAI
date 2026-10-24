"""
Prompt 渲染引擎 — 基于 Jinja2

将 PromptAsset.template + TemplateContext 渲染为最终文本。
内置上下文段和 Writing Rule 注入在 registry.render() 中已处理，
renderer 只负责模板引擎层面的渲染。
"""


from jinja2 import BaseLoader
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


def build_template_vars(context: TemplateContext) -> dict:
    """显式字段 + extra 合并成**一个**字典。

    以前这里写成 `template.render(role_definition=…, **(context.extra or {}))`：
    调用方只要在 extra_vars 里传进一个同名字段，Python 就抛
    "got multiple values for keyword argument"，而下面那个 except 会把
    **未渲染的原始模板串**当结果返回。后果不是"渲染退化成原文"这么轻——
    模型会看见成片的 `{% if delegated %}` / `{{ capability_catalog }}` 字面标记，
    而 DeepSeek 前缀缓存按字节匹配，那份"模板源码"每次渲染都一样，
    于是这个故障稳定地命中缓存、稳定地喂给模型，日志里还只有一行 ERROR。
    合并成一个 dict 之后，同名键由调用方覆盖显式值（这是 extra_vars 的本意），
    不再抛，也不再需要那个吞掉一切的 except。
    """
    vars = {
        "capability_catalog": context.capability_catalog,
        "capability_bodies": context.capability_bodies,
        "context_sections": context.context_sections,
    }
    vars.update(context.extra or {})
    return vars


def render_jinja_template(template_str: str, context: TemplateContext) -> str:
    """渲染 Jinja2 模板

    Args:
        template_str: Jinja2 模板字符串
        context: 模板上下文变量

    Returns:
        渲染后的文本

    Raises:
        jinja2.TemplateError: 模板语法错误或渲染异常。
            这里**故意不兜底**返回原始模板串：模板坏了对模型的伤害远大于对进程的伤害，
            宁可让调用方（agent_node._build_system_prompt）走它已有的 except 分支落到
            回退 prompt 并记一条 ERROR，也不能把模板源码当提示词发出去。
    """
    return _jinja_env.from_string(template_str).render(**build_template_vars(context))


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
