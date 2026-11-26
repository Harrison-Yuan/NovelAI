"""工具 Schema 构建（2026 重构从 agent_node.py 拆分）

职责：注册工具 → OpenAI/DeepSeek function calling schema，带签名缓存。
- 签名纳入 Skill 启用集合：能力包配置变化时缓存自动失效
"""
import hashlib
from typing import Any, Dict

from app.core.logging_config import get_logger

logger = get_logger(__name__)


def tools_to_openai_schema() -> list:
    """将已注册的工具转为 OpenAI function calling schema

    🔥 注册表即事实源：直接遍历 registry.list_tools()，不再硬编码工具白名单。
    新增工具经 loader.auto_load_tools() 注册后自动暴露给 LLM，无需改动本文件。

    🔥 E3 Skill（Consumer）：只暴露启用能力包内的工具（skill_manager.is_tool_enabled）。
    """
    from app.tools.registry import get_tool_registry
    from app.tools.skills import get_skill_manager

    registry = get_tool_registry()
    skill_mgr = get_skill_manager()
    return [
        tool.to_schema()
        for tool in registry.list_tools()
        if tool.function and skill_mgr.is_tool_enabled(tool.name)
    ]


def tools_signature(registry) -> str:
    """工具集签名：工具名/描述/参数/Skill启用状态任一变化都会改变签名（用于缓存失效判断）"""
    parts = [
        f"{t.name}|{t.description}|"
        f"{','.join(f'{p.name}:{p.type.value}:{p.required}' for p in t.parameters)}"
        for t in registry.list_tools()
    ]
    # 🔥 Skill 启用集合纳入签名：能力包配置变化时工具 schema 缓存自动失效
    from app.tools.skills import get_skill_manager
    enabled = sorted(get_skill_manager().enabled_tool_names())
    parts.append("skills=" + ",".join(enabled))
    return hashlib.sha1("\n".join(sorted(parts)).encode("utf-8")).hexdigest()


# 🔥 Prompt Caching: 工具 Schema 预计算（静态时每次请求完全相同，命中前缀缓存）。
# 注册表变化（新增/修改工具）时签名失效自动重建，兼顾缓存收益与动态扩展。
_TOOL_SCHEMA_CACHE: Dict[str, Any] = {"signature": None, "schemas": []}


def get_tool_schemas() -> list:
    """获取工具 Schema（签名缓存：注册表/Skill 配置变化时自动重建）"""
    from app.tools.registry import get_tool_registry

    registry = get_tool_registry()
    sig = tools_signature(registry)
    cache = _TOOL_SCHEMA_CACHE
    if cache["signature"] != sig or not cache["schemas"]:
        cache["signature"] = sig
        cache["schemas"] = tools_to_openai_schema()
        logger.info(f"🔧 工具 Schema 已构建: {len(cache['schemas'])} 个工具")
    return cache["schemas"]
