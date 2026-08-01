"""
Prompt Registry — 统一注册中心

核心职责：
1. 注册/查询 PromptAsset（id → PromptAsset）
2. 注册/查询 ContextSectionProvider
3. 渲染 Prompt：合并模板 + 上下文段 + WritingRule
4. 提供摘要和诊断信息
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger
from app.prompt_registry.types import (
    ContextPolicy,
    PromptAsset,
    PromptSummary,
    RenderResult,
    TemplateContext,
)
from app.prompt_registry.providers import BUILTIN_SECTIONS, build_context_sections
from app.prompt_registry.renderer import render_jinja_template

logger = get_logger(__name__)

# 提示模板目录
PROMPT_TEMPLATE_DIR = Path(__file__).parent / "prompts"


class PromptRegistry:
    """统一 Prompt 注册中心

    单例模式，通过 get_prompt_registry() 获取全局实例。
    """

    def __init__(self):
        self._assets: dict[str, PromptAsset] = {}
        self._initialized = False

    # ═══════════════════════════════════════════════════════
    # 资产管理
    # ═══════════════════════════════════════════════════════

    def register(self, asset: PromptAsset) -> None:
        """注册一个 PromptAsset"""
        if asset.id in self._assets:
            logger.warning(f"PromptAsset '{asset.id}' 重复注册，版本 {asset.version} 覆盖旧版本")
        self._assets[asset.id] = asset
        logger.debug(f"✅ 注册 PromptAsset: {asset.id}@{asset.version}")

    def get(self, prompt_id: str) -> Optional[PromptAsset]:
        """获取 PromptAsset"""
        return self._assets.get(prompt_id)

    def list_assets(self) -> list[PromptSummary]:
        """列出所有已注册的 PromptAsset 摘要"""
        return [
            PromptSummary(
                id=a.id,
                version=a.version,
                task_type=a.task_type,
                context_sections=(
                    (a.context_policy.required_sections + a.context_policy.optional_sections)
                    if a.context_policy
                    else []
                ),
                has_output_schema=a.output_schema is not None,
                metadata_keys=list(a.metadata.keys()),
            )
            for a in self._assets.values()
        ]

    def has_asset(self, prompt_id: str) -> bool:
        """检查是否已注册"""
        return prompt_id in self._assets

    # ═══════════════════════════════════════════════════════
    # 初始化：从 prompts/ 目录自动加载所有 YAML 模板
    # ═══════════════════════════════════════════════════════

    def load_from_directory(self, directory: Optional[Path] = None) -> int:
        """从 prompts/ 目录加载所有 JSON 模板

        Args:
            directory: 模板目录，默认 PROMPT_TEMPLATE_DIR

        Returns:
            加载的模板数量
        """
        if directory is None:
            directory = PROMPT_TEMPLATE_DIR

        if not directory.exists():
            logger.warning(f"Prompt 模板目录不存在: {directory}")
            return 0

        count = 0
        for json_file in sorted(directory.rglob("*.json")):
            try:
                asset = self._load_asset(json_file)
                if asset:
                    self.register(asset)
                    count += 1
            except Exception as e:
                logger.error(f"加载模板失败 {json_file}: {e}")

        self._initialized = True
        logger.info(f"✅ Prompt Registry 初始化完成: 加载了 {count} 个模板")
        return count

    def _load_asset(self, file_path: Path) -> Optional[PromptAsset]:
        """从 JSON 文件加载 PromptAsset

        文件格式：JSON frontmatter + 空行 + 模板内容

        ```json
        {
          "id": "agent.system",
          "version": "v1",
          ...
        }

        {{ role_definition }}核心原则...
        ```
        """
        content = file_path.read_text(encoding="utf-8").strip()

        # 查找第一个空行作为 frontmatter/body 分界
        blank_line = content.find("\n\n")
        if blank_line == -1:
            logger.warning(f"模板文件缺少 frontmatter（需要 JSON + 空行 + 模板）: {file_path}")
            return None

        meta_json = content[:blank_line].strip()
        template = content[blank_line:].strip()

        if not meta_json or not template:
            logger.warning(f"模板文件内容不完整: {file_path}")
            return None

        try:
            meta = json.loads(meta_json)
        except json.JSONDecodeError as e:
            logger.warning(f"模板文件 JSON 解析失败 {file_path}: {e}")
            return None

        if not isinstance(meta, dict):
            logger.warning(f"模板文件 meta 必须是 JSON 对象: {file_path}")
            return None

        # 构建 ContextPolicy
        cp_data = meta.get("context_policy", {}) or {}
        context_policy = None
        if cp_data.get("required_sections") or cp_data.get("optional_sections"):
            context_policy = ContextPolicy(
                required_sections=list(cp_data.get("required_sections", [])),
                optional_sections=list(cp_data.get("optional_sections", [])),
                max_tokens=int(cp_data.get("max_tokens", 0)),
            )

        return PromptAsset(
            id=str(meta.get("id", file_path.stem)),
            version=str(meta.get("version", "v1")),
            task_type=str(meta.get("task_type", "general")),
            template=template,
            context_policy=context_policy,
            output_schema=meta.get("output_schema"),
            metadata=meta.get("metadata", {}),
        )

    # ═══════════════════════════════════════════════════════
    # 渲染 — 核心方法
    # ═══════════════════════════════════════════════════════

    def render(
        self,
        prompt_id: str,
        state: Dict[str, Any],
        extra_vars: Optional[Dict[str, str]] = None,
    ) -> RenderResult:
        """渲染 Prompt

        Args:
            prompt_id: PromptAsset ID
            state: AgentState 字典（用于上下文段注入）
            extra_vars: 额外的模板变量（用于覆盖默认值）

        Returns:
            RenderResult，包含最终文本和上下文追踪
        """
        asset = self.get(prompt_id)
        if not asset:
            raise KeyError(
                f"PromptAsset '{prompt_id}' 未注册。"
                f" 已注册: {list(self._assets.keys())}"
            )

        warnings: list[str] = []
        context_text = ""
        section_map: dict[str, str] = {}
        dropped: list[str] = []

        # 1. 注入上下文段
        if asset.context_policy:
            context_text, section_map, dropped = build_context_sections(
                state=state,
                required_sections=asset.context_policy.required_sections,
                optional_sections=asset.context_policy.optional_sections,
            )
            if dropped:
                warnings.append(f"必需的上下文段缺失: {', '.join(dropped)}")

        # 2. 注入 Writing Rules
        writing_rules_text = self._get_writing_rules(state)

        # 3. 构建模板变量
        template_vars = TemplateContext(
            role_definition=(
                "你是这本小说的创作 Agent。核心职责：理解用户需求、按需读取项目数据、"
                "创作与修改小说章节。你拥有完整的对话历史，直接理解上下文，"
                "需要更多信息时用工具按需读取文件。"
            ),
            tool_descriptions=extra_vars.get("tool_descriptions", "") if extra_vars else "",
            workflow_rules=(
                "核心原则：每轮工具循环=一次API调用，用最少轮次完成任务。"
            ),
            data_priority_rules=extra_vars.get("data_priority_rules", "") if extra_vars else "",
            best_practice_rules=extra_vars.get("best_practice_rules", "") if extra_vars else "",
            context_sections=context_text,
            writing_rules=writing_rules_text,
            extra=extra_vars or {},
        )

        # 用 Jinja2 渲染
        rendered = render_jinja_template(asset.template, template_vars)

        return RenderResult(
            prompt_id=asset.id,
            prompt_version=asset.version,
            content=rendered,
            context_sections=section_map,
            dropped_sections=dropped,
            warnings=warnings,
        )

    def _get_writing_rules(self, state: dict) -> str:
        """从 Writing Rule Engine 获取激活的写作规则"""
        try:
            from app.langgraph_agent.writing_rule_engine import get_writing_rule_engine
            from app.novel_services.chapter_utils import get_total_chapters
            from app.services.project.project_context import project_context

            core = state.get("core", {})
            novel_context = core.get("novel_context", {}) or {}

            phase = core.get("current_phase", "execution_loop")
            genre = novel_context.get("novel_genre", "")
            tension = core.get("tension_level", 0)

            chapter_num = 0
            try:
                pp = project_context.get_project_path()
                if pp:
                    chapter_num = get_total_chapters(pp) + 1
            except Exception:
                pass

            engine = get_writing_rule_engine()
            return engine.get_active_rules(
                phase=phase,
                chapter_num=chapter_num,
                genre=genre,
                tension_level=tension,
            )
        except Exception as e:
            logger.debug(f"WritingRule 获取失败: {e}")
            return ""


# ═══════════════════════════════════════════════════════════
# 全局单例
# ═══════════════════════════════════════════════════════════

_registry: Optional[PromptRegistry] = None


def get_prompt_registry() -> PromptRegistry:
    """获取全局 PromptRegistry 单例"""
    global _registry

    if _registry is None:
        _registry = PromptRegistry()
        # 首次初始化时自动从 prompts/ 目录加载
        _registry.load_from_directory()

    return _registry


def reset_prompt_registry() -> None:
    """重置注册中心（用于测试或重载）"""
    global _registry
    _registry = None
    logger.info("🔄 Prompt Registry 已重置")
