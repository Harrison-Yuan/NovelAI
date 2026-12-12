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
from app.prompt_registry.capabilities import (
    build_capability_sections,
    check_tool_surface,
    context_capability_ids,
    render_resident_bodies,
    reset_capability_index,
    select_context_sections,
)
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
          "version": "v3",
          "assembles_capabilities": true,
          ...
        }

        {% if delegated %}…{% else %}…{% endif %}
        [核心准则] …
        {{ capability_catalog }}
        {{ capability_bodies }}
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
            )

        return PromptAsset(
            id=str(meta.get("id", file_path.stem)),
            version=str(meta.get("version", "v1")),
            task_type=str(meta.get("task_type", "general")),
            template=template,
            context_policy=context_policy,
            assembles_capabilities=bool(meta.get("assembles_capabilities", False)),
            output_schema=meta.get("output_schema"),
            metadata=meta.get("metadata", {}),
        )

    # ═══════════════════════════════════════════════════════
    # 渲染 — 核心方法
    # ═══════════════════════════════════════════════════════

    def _assemble_capabilities(self):
        """编译能力面：(L1 目录文本, 能力表)。

        与 `_load_asset` 分开的理由：能力表跨资产（它要读所有 `task_type=capability`
        的资产），而 render 只面对单个资产。放在 render 里会让"渲染某条能力的正文"
        这件事看起来像在渲染整张能力表。
        """
        return build_capability_sections(list(self._assets.values()))

    def mounted_context_sections(
        self, active_capability_ids: Optional[List[str]] = None
    ) -> List[str]:
        """本轮该注入哪些上下文段：resident 能力 ∪ 已激活能力 声明的并集。

        这条方法的**存在**就是为了堵一个已经踩过的坑：`_build_dynamic_context` 里
        那份手写的 9 项清单。上下文段的产地是 BUILTIN_SECTIONS，挂载地在这里，
        两处各写一遍就必然出现「注册了没人挂」——`chapter_context` 与 `plot_phase`
        正是那样静默了若干个版本的。清单只能有一条来源。

        ⚠️ 为什么要把 `active_capability_ids` 传进来：能力 frontmatter 的
        `context_sections` 若只被 resident 消费，那非 resident 那几条的声明就是
        **写了没人读的死字段** —— 那正是同一类失效换了个位置。
        今天 resident 那条（长篇创作与修订）恰好声明了全部段，所以激活**事实上**
        不会新增任何一段；这不等于机制可以不经测试：判据本体抽在
        `capabilities.select_context_sections()` 里，用合成能力覆盖。
        """
        _catalog, caps = self._assemble_capabilities()
        return select_context_sections(
            caps,
            active_capability_ids or [],
            [sid for sid, _fn in BUILTIN_SECTIONS],
        )

    def validate_capability_surface(self, known_tools: set) -> None:
        """启动期不变量：能力表声明的工具面 == 真实注册的工具面。

        由 `main.py` 在 `auto_load_tools()` 之后调用。刻意**不**在每次渲染时判：
        那会让 prompt 层依赖一个只有启动路径才会建立的全局状态，
        理由与实测代价写在 `capabilities.compile_capabilities` 的注释里。
        """
        _catalog, caps = self._assemble_capabilities()
        check_tool_surface(caps, known_tools)

    def render_capability_body(
        self,
        capability_id: str,
        delegated: bool = False,
    ) -> Optional[str]:
        """渲染某条能力的 L2 正文（不装进 system —— 它是要**按需递出去**的那份文本）。

        两个调用方：`use_capability` 工具（首次激活，正文当工具结果递）、
        `agent_node._build_dynamic_context`（后续轮，正文续在动态上下文里）。
        两处必须走这同一个方法，否则同一份说明书会有两种渲染 —— 那又是两份副本，
        而副本会漂。

        ⚠️ 不接受 state：能力正文与 system 一样必须逐字静态，随轮变化的信息只有一个
        去处（`_build_dynamic_context` 注入的 user turn）。正文里若要引用它们，写的是
        "去看 ## 当前上下文"，不是把它们渲染进来。

        找不到这条能力返回 None（调用方据实回应模型，不抛异常打断工具循环）。
        """
        _catalog, caps = self._assemble_capabilities()
        for cap in caps:
            if cap.capability_id == capability_id:
                text = self._render_asset_text(
                    cap.asset_id,
                    TemplateContext(extra={"delegated": delegated}),
                )
                return text.strip() or None
        return None

    def known_capability_ids(self) -> List[str]:
        """当前有哪些能力 id 可激活（供工具在模型写错名字时把正确清单回给它）。"""
        _catalog, caps = self._assemble_capabilities()
        return [c.capability_id for c in caps]

    def resident_capability_ids(self) -> List[str]:
        """正文常驻 system 的能力 id —— 它们不需要也不应该被装载。"""
        _catalog, caps = self._assemble_capabilities()
        return [c.capability_id for c in caps if c.resident]

    def continuation_bodies(self, active_ids: List[str]) -> List[str]:
        """已激活能力里、这一轮该由动态上下文续上正文的那些正文。

        一次调用做完两步（挑掉 resident + 渲染），调用方只交出"当前开着哪几条"：
        resident 那半是注册表内部事实，让它穿到 agent_node 去判断就又长出一处判据。
        """
        _catalog, caps = self._assemble_capabilities()
        return [
            text
            for text in (
                self.render_capability_body(cid)
                for cid in context_capability_ids(caps, active_ids)
            )
            if text
        ]

    def bodies_in_view(self, active_ids: Optional[List[str]] = None) -> List[str]:
        """这一轮**正文真的进了模型视野**的能力，形如 `chapter-dialogue@v1`。

        存在的理由只有一件：改动 prompt 之后要说"变好了还是变坏了"，前提是每一次请求
        都留下了"它是哪版 prompt 打的"。这里挑能力走的是与 `render` / `continuation_bodies`
        **同一张编译出来的能力表**，不是第三份清单——`resident` 那半在 system 里，
        已激活那半由动态上下文续上，两者之外只有目录里那一行，正文没进来就不算。

        ⚠️ 它不渲染任何东西（渲染会走 Jinja，而渲染结果必须逐字节不变才是前缀缓存的前提）。
        读不到版本的资产念成 `@no-version`，不是悄悄省掉那一行：省掉的后果是
        "这份能力从没进过视野"与"进了但我不知道它是哪版"读起来一模一样。
        """
        _catalog, caps = self._assemble_capabilities()
        wanted = [c for c in caps if c.resident]
        continued = set(context_capability_ids(caps, list(active_ids or [])))
        wanted += [c for c in caps if c.capability_id in continued]
        stamps: List[str] = []
        for cap in wanted:
            asset = self._assets.get(cap.asset_id)
            version = (getattr(asset, "version", None) or "no-version") if asset else "no-asset"
            stamps.append(f"{cap.capability_id}@{version}")
        return stamps

    def _render_asset_text(self, asset_id: str, template_vars: TemplateContext) -> str:
        """渲染单份资产的正文（用给定的变量集，不再叠加能力装配）。

        resident 能力的正文走这条路：它需要同一套 Jinja 变量（`delegated` 旗标），
        但不需要再套一层目录/正文 —— 那会变成自我引用。
        """
        asset = self._assets.get(asset_id)
        if asset is None:
            raise KeyError(
                f"能力正文引用的资产 '{asset_id}' 未注册；"
                f"已注册: {sorted(self._assets.keys())}"
            )
        return render_jinja_template(asset.template, template_vars)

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

        # 2. 装配能力面（由资产自己的 frontmatter 声明是否装配）
        catalog = ""
        bodies = ""
        if asset.assembles_capabilities:
            catalog, caps = self._assemble_capabilities()
            # 正文用的变量集 = 本次渲染的基线变量（含 delegated 旗标），但不含
            # catalog/bodies 本身：能力正文里再嵌一份目录就是把同一句话说两遍。
            body_vars = TemplateContext(
                context_sections=context_text,
                extra=extra_vars or {},
            )
            bodies = render_resident_bodies(caps, lambda aid: self._render_asset_text(aid, body_vars))

        # 3. 构建模板变量
        #    写作规则从来不是变量注入：它由模型按需 read_file("rules/xxx.json") 拉取
        #    （走 refs/rules 白名单通道），此前挂着的 writing_rules 恒为空串。
        template_vars = TemplateContext(
            capability_catalog=catalog,
            capability_bodies=bodies,
            context_sections=context_text,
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
    reset_capability_index()
    logger.info("🔄 Prompt Registry 已重置")
