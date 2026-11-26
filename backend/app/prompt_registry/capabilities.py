"""能力注册表 —— 「垂直能力」的唯一事实源（规格见 `docs/harness-alignment.md` §E4）。

一个能力（capability）= 一个 PromptAsset：

    frontmatter.metadata = {capability_id, name, trigger, resident, tools, context_sections}
    body                 = 该能力的指令正文（L2）

对应 Agent Skills 的三级渐进披露：

| 级 | 内容 | 何时进上下文 | 产地 |
|---|---|---|---|
| L1 | name + trigger（目录，每条约 100 token） | 常驻 system | `render_catalog()` |
| L2 | 指令正文 | resident=True ⇒ 常驻；False ⇒ 激活时 append | 本模块 + agent_system.json |
| L3 | refs/rules 文件 | 正文点名时 read_file | 盘上，不入 prompt_registry |

**这里解决的是一件具体的事**：在 v3 之前，「模型以为自己能干什么」有三份手抄副本
（`agent_system.json` 的 `[工具]` 段、`Tool.description`、`_fallback_system_prompt`），
外加 `ARCHITECTURE.md` 的第四份。抄写必然漂移，而漂移的下游表现就是答非所问——
提示词广告了一个 schema 里没有的工具，模型照着调，被执行层拒了，再吃一条反思注入重试。
实跑探针测到的那一刻就漂了：注册表 28 个工具、定义合计 5218 字，而 `[工具]` 段约 3K 字，
里面既没有 `read_asset_version_diff`（它自己有 374 字定义），又把 `write_short_story`
说成「触发短篇写作流程」（该函数只返回一段指引文本，不调模型、不渲染第二套 prompt）。

所以本模块的纪律是：**工具的用法只在 `Tool.description` 里写一次**，system 里只留
「什么时候走哪条能力」这一层信息——它不是工具定义的副本，而是工具定义之上缺失的那一层
（Anthropic：`description` 说 what/how，路由靠 when）。

两条工具面校验是这次的封条，缺一个这个模块就没有意义（判据在 `check_tool_surface`，
由 `main.py` 在装完工具后跑一次 —— 为什么不在每次渲染时跑，见 `compile_capabilities`）：

- **幽灵工具**：某能力声明了一个注册表里不存在的工具名 ⇒ 打断启动。
  这条挡住「提示词广告了不能调的东西」。
- **孤儿工具**：某工具已注册但没有一条能力认领 ⇒ 打断启动。
  这条挡住「注册了却没人引导它被调用」——那次实测是 189 条请求里 129 条带着某个
  工具、调用 0 次（`docs/harness-alignment.md` E3 一节）。新增一个工具却忘了挂进
  任何能力，正是那个故障的复发形态。

渲染路径上另有两条只依赖 prompt_registry 内部事实的校验（`_check_identity_and_sections`）：
`capability_id` 不许重复、`context_sections` 里的段必须真注册过。

刻意**不**做的两件事，各有理由：

- 不做能力级工具裁剪（每次请求只递某能力的工具子集）。DeepSeek 的前缀缓存按**整条
  请求前缀的字节**自动匹配，`tools` 序列化后位于最前，动它就等于废掉其后全部缓存
  ——而命中价是未命中价的 1/50（`llm_config` 里 0.02 vs 1.0 元/M）。而我们的工具数
  是 28，远低于「挑对工具的能力开始退化」的 30–50 阈值，也远低于按需检索回本的
  数百量级。结论：工具数组全量常驻、逐字节稳定，能力面只体现在 prompt 的目录层。
- 不做 `io_contract` / `delegatable` 字段。那是 P5 的事，且它的内容是**写作工作量**
  而不是代码工作量（对照实验的结论是：包里有清晰输入输出契约时子代理才赢，没有时
  上下文内执行在所有模型上都不逊色）。今天填进去只会是一个恒假的旗标。

**记在这里的一个已知缺口**（P1 不解决，但它是个洞，不能因为它没人说话就当它不在）：
目录不过滤「能力包被禁用」的工具。`tool_schemas.tools_to_openai_schema()` 会按
`skill_mgr.is_tool_enabled()` 裁掉 tools 数组，而目录里的 `用到：xxx` 不会跟着裁——
于是关掉某个能力包之后，目录仍可能广告一个调不动的能力。今天这条路是死的
（`skills.py` 在没配置时 `_enabled is None` ⇒ 一律启用，且全仓没有配置入口），
但一旦真开了能力包开关 UI，目录必须同样按 `enabled_tool_names()` 过滤。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from app.core.logging_config import get_logger
from app.prompt_registry.types import PromptAsset

logger = get_logger(__name__)

# frontmatter 里 `trigger` 的硬上限。依据：Agent Skills 对 description 字段的同款限制
# （≤250 字符 / ≤1024 字符两种口径里更严的那个），以及"目录总预算 ≤ 窗口 1%"这条——
# 单条不封顶，五条就能悄悄吃掉整段预算，而预算只在总量上校验。
TRIGGER_MAX_CHARS = 250

# L1 目录占用的 token 上限 = 上下文窗口的 1%。依据：Claude Code 对 skills 目录的
# 同档预算（"总预算严格控制在上下文窗口的 1% 以内"）。目录超预算 ⇒ 加载即抛，
# 而不是静默截断：截断会让某条能力**看起来不存在**，那是比超预算更坏的失效方式。
CATALOG_WINDOW_RATIO = 0.01

# 中文 token/字 的换算下限。压力估算器实测 tiktoken 就绪时约 1.22 token/字
# （见 agent_node.py 顶部 MAX_OVERFLOW_RECOVERIES 那段注释的同一份依据）。
# 这里取 1.0 作为**宽松**换算：目录几乎全是中文，1 字 ≤ 1.22 token，
# 按 1.0 算会让预算帽显得更宽——所以真正的护栏是下面那条"超了就抛"，
# 而这个常数只要别把合格配置误判成不合格就行。
_CHARS_PER_TOKEN = 1.0


class CapabilityError(RuntimeError):
    """能力表配置错误（幽灵工具 / 孤儿工具 / 缺字段 / 目录超预算）。

    加载期抛，不在请求期静默降级：这类错误的全部后果都是"模型看见的能力面
    和真的能调的能力面不一致"，而那正是本次要消灭的故障本身。
    """


@dataclass(frozen=True)
class Capability:
    """一条垂直能力（L1 元数据部分）。"""

    capability_id: str
    name: str
    trigger: str
    resident: bool
    tools: Tuple[str, ...]
    context_sections: Tuple[str, ...]
    asset_id: str

    @property
    def is_declared(self) -> bool:
        """是否应当出现在 L1 目录里。

        resident 能力不出现在目录：它的正文已经在 system 里了，目录那一行只会让
        模型把同一件事读两遍。目录的意义是「还有一扇门，什么时候该推开」。
        """
        return not self.resident


def _asset_to_capability(asset: PromptAsset) -> Capability:
    meta = asset.metadata or {}
    cid = str(meta.get("capability_id", "")).strip()
    if not cid:
        raise CapabilityError(
            f"PromptAsset '{asset.id}' 标了 task_type=capability，"
            "但 metadata.capability_id 为空"
        )
    trigger = str(meta.get("trigger", "")).strip()
    if not trigger:
        raise CapabilityError(f"能力 '{cid}' 没有 trigger：目录里那一行就是它的唯一入口")
    if len(trigger) > TRIGGER_MAX_CHARS:
        raise CapabilityError(
            f"能力 '{cid}' 的 trigger 长 {len(trigger)} 字，超上限 {TRIGGER_MAX_CHARS}：{trigger[:60]}…"
        )
    return Capability(
        capability_id=cid,
        name=str(meta.get("name", cid)).strip(),
        trigger=trigger,
        resident=bool(meta.get("resident", False)),
        tools=tuple(str(t).strip() for t in meta.get("tools", []) if str(t).strip()),
        context_sections=tuple(
            str(s).strip() for s in meta.get("context_sections", []) if str(s).strip()
        ),
        asset_id=asset.id,
    )


def _catalog_token_cap() -> int:
    from app.core.llm_config import llm_config

    window = int(llm_config.get_context_length(llm_config.get_worker_model()))
    return int(window * CATALOG_WINDOW_RATIO / _CHARS_PER_TOKEN)


def _check_identity_and_sections(
    capabilities: List[Capability],
    known_sections: set,
) -> None:
    """渲染期能自己判的两条：capability_id 不重复、上下文段确实注册过。

    这两条都只依赖 prompt_registry 内部的事实，所以可以留在每次渲染的路径上；
    工具面那两条要看 `app.tools`，见 `check_tool_surface`。
    """
    seen_ids: Dict[str, str] = {}

    for cap in capabilities:
        if cap.capability_id in seen_ids:
            raise CapabilityError(
                f"capability_id 重复：'{cap.capability_id}' 同时来自 "
                f"{seen_ids[cap.capability_id]} 与 {cap.asset_id}"
            )
        seen_ids[cap.capability_id] = cap.asset_id

        ghost_sections = [s for s in cap.context_sections if s not in known_sections]
        if ghost_sections:
            raise CapabilityError(
                f"能力 '{cap.capability_id}' 声明了未注册的上下文段 {ghost_sections}。"
                "段的产地是 prompt_registry.providers.BUILTIN_SECTIONS。"
            )


def check_tool_surface(
    capabilities: List[Capability],
    known_tools: set,
) -> None:
    """工具面两条：幽灵工具（声明了调不动的）、孤儿工具（注册了没人引导的）。

    这是**启动期不变量**，不在每次渲染时判 —— 理由见 `compile_capabilities` 的注释。
    它的代价是"跑一次脚本没走启动路径就不会响"，所以 `tests/test_capability_registry.py`
    里有一条直接对着真实注册表跑它，把这条不变量钉在 CI 上。
    """
    if not known_tools:
        raise CapabilityError(
            "递进来的工具名集合是空的 —— 那是 `auto_load_tools()` 没跑或跑崩了，"
            "不是「这里没有工具」。拿空集合去校验，幽灵与孤儿两条都恒真，"
            "能力表看起来通过了检查，实际一毫米都没量过。"
        )
    claimed: set = set()

    for cap in capabilities:
        ghosts = [t for t in cap.tools if t not in known_tools]
        if ghosts:
            raise CapabilityError(
                f"能力 '{cap.capability_id}' 声明了注册表里不存在的工具 {ghosts}。"
                "工具名只能来自 app/tools/**/xxx_tool = Tool(name=...)；"
                "把不存在的东西广告给模型 = 模型照着调、执行层拒、再吃一条反思注入重试。"
            )
        claimed.update(cap.tools)

    orphans = sorted(known_tools - claimed)
    if orphans:
        raise CapabilityError(
            f"这些工具已注册但没有一条能力认领：{orphans}。"
            "要么把它挂进某条能力的 tools，要么删掉这个工具——"
            "「注册了却没人引导它被调用」的实测代价是 189 条请求里 129 条带着它、调用 0 次。"
        )


def render_catalog(capabilities: List[Capability]) -> str:
    """L1 目录：非 resident 的能力各一行（名称 + 什么时候用 + 它会动到什么）。

    resident 能力不在这里（见 `Capability.is_declared`）。
    排序按 capability_id 而非文件顺序：目录进 system 前缀，顺序必须与「谁先被加载」无关。
    """
    declared = [c for c in capabilities if c.is_declared]
    lines = []
    for cap in sorted(declared, key=lambda c: c.capability_id):
        tools = "、".join(sorted(cap.tools))
        lines.append(f"- {cap.capability_id}（{cap.name}）：{cap.trigger} 用到：{tools}")
    text = "\n".join(lines)

    cap_tokens = _catalog_token_cap()
    if len(text) > cap_tokens:
        raise CapabilityError(
            f"能力目录占用 {len(text)} 字，超过窗口 1% 的预算 {cap_tokens}：{len(declared)} 条能力。"
            "要么合并能力，要么收紧 trigger——这里不做静默截断，"
            "被截掉的能力在模型眼里就是不存在的。"
        )
    return text


def load_capabilities(
    assets: List[PromptAsset],
    known_sections: set,
) -> Tuple[Capability, ...]:
    """从 PromptAsset 里编译出能力表并校验（不碰工具注册表）。"""
    caps = [
        _asset_to_capability(a)
        for a in assets
        if a.task_type == "capability"
    ]
    if not caps:
        raise CapabilityError(
            "一条能力都没加载到。prompts/capabilities/*.json 是能力面的唯一产地；"
            "空表意味着 system 里既没有目录、resident 正文也全丢了。"
        )
    _check_identity_and_sections(caps, known_sections)
    caps.sort(key=lambda c: (not c.resident, c.capability_id))
    logger.info(
        f"🧬 能力表: {len(caps)} 条（resident="
        f"{','.join(c.capability_id for c in caps if c.resident) or '—'}）"
    )
    return tuple(caps)


# ═══════════════════════════════════════════════════════════
# 编译缓存
# ═══════════════════════════════════════════════════════════
#
# 与 `tool_schemas.py` 的签名缓存同构：签名覆盖所有会影响前缀字节的字段，
# 配置一变就重建，不变就逐字节复用 —— system 的稳定性是前缀缓存的前提，不是愿望。
#
# ⚠️ 刻意做成**模块级函数 + 专属名字**，而不是一个带 `get()` / `reset()` 的类。
# 理由不在风格里，在一张测试图上：`tests/test_asset_baseline.py` 判"哪些端点能撞上
# 作者资产的 409"用的是**按函数名近似**的调用图（`Name.id` 与 `Attribute.attr` 都算，
# 它自己的 docstring 写着"可能多算而不会漏算"）。在这种图上，一个名叫 `get` 的新函数
# 会把全仓几千处 `.get(` 都变成它的调用者；同理，一条从 prompt 层伸向 loader 的调用边
# 会把 `render → _build_dynamic_context → agent_node → ws_agent` 整条链灌进可达集。
# 实测就撞过一次：本模块加进来之后"能撞上 409 的端点"从 30 变 49，其中 6 条是
# broad-catch 假阳性（`import_txt_file`、`get_chat_history`、`create_payment` 这些
# 根本写不到作者资产的端点被算成能写到），那条封条当场从"手术刀"变成噪音。
# 所以这个模块里既没有通用方法名，也没有跨层调用 —— 两样都是给那张图添放大器。

_compiled_signature: Optional[str] = None
_compiled_capabilities: Tuple[Capability, ...] = ()
_compiled_catalog: str = ""


def _signature_of(assets: List[PromptAsset]) -> str:
    """能力表的可变面签名：任何一个进 system 的字段变了就重建。"""
    parts = []
    for a in assets:
        if a.task_type != "capability":
            continue
        meta = a.metadata or {}
        parts.append(
            f"{a.id}|{meta.get('capability_id')}|{meta.get('name')}|"
            f"{meta.get('trigger')}|{meta.get('resident')}|"
            f"{','.join(str(t) for t in meta.get('tools', []))}|"
            f"{','.join(str(s) for s in meta.get('context_sections', []))}"
        )
    return "\n".join(sorted(parts))


def compile_capabilities(
    assets: List[PromptAsset],
    known_sections: set,
) -> Tuple[Tuple[Capability, ...], str]:
    """带缓存地编译 (能力表, L1 目录)。

    ⚠️ 这里**不看工具注册表**。校验"声明的工具存不存在"要跨到 `app.tools`，
    而那一层是启动期装配出来的 —— 于是 prompt 渲染就依赖上了一个它不该依赖的全局状态。
    实踩的代价有两只：
    ① 测试里多个模块会 `reset_tool_registry()` 建自己那份合成注册表、用完留一个空单例，
       "渲染一次 system"就开始取决于前一条测试跑过什么；
    ② 为了自愈而去调 `auto_load_tools()`，会给 `test_asset_baseline.py` 那张
       **按函数名**连边的可达性图添一条 prompt→loader 的边，实测一次就把"能撞上 409
       的端点"从 30 灌到 49（含 6 条 broad-catch 假阳性）。
    工具面的一致性因此改成**启动期不变量**（`PromptRegistry.validate_capability_surface()`，
    由 `main.py` 在装完工具后调用），和"作者资产只有一个写入口"那条封条同一档。
    """
    global _compiled_signature, _compiled_capabilities, _compiled_catalog

    sig = _signature_of(assets)
    if sig != _compiled_signature or not _compiled_capabilities:
        caps = load_capabilities(assets, known_sections)
        _compiled_capabilities = caps
        _compiled_catalog = render_catalog(list(caps))
        _compiled_signature = sig
    return _compiled_capabilities, _compiled_catalog


def reset_capability_index() -> None:
    """清空编译缓存（跟随 `reset_prompt_registry()`）。

    缓存按资产签名失效，理论上不需要手动清；但它跟着注册中心一起重置，
    是为了别让"重置了注册中心、缓存还留着上一批资产"成为一种可观测状态。
    """
    global _compiled_signature, _compiled_capabilities, _compiled_catalog
    _compiled_signature = None
    _compiled_capabilities = ()
    _compiled_catalog = ""


def build_capability_sections(
    assets: List[PromptAsset],
) -> Tuple[str, List[Capability]]:
    """编译 (L1 目录文本, 能力表)。

    由 `PromptRegistry.render()` 自动调用，调用方不需要知道能力表的存在——
    否则「谁渲染 system 谁就要记得带目录」又是一处会被忘记的第二份责任。

    这里**不回传上下文段清单**：那份清单要并入"本轮开着哪几条能力"，
    判据在 `PromptRegistry.mounted_context_sections()`（它才同时看得见能力表和
    BUILTIN_SECTIONS 的注册顺序）。在这里再算一遍就是两处各说一件事。

    本函数不 import `app.tools`：工具名由调用方递进来（见 `check_tool_surface`）。
    跨层的不是校验，是这条 import 本身 —— prompt 层一旦能伸手去装工具，
    渲染就依赖了一个只有启动路径才会建立的全局状态。
    """
    from app.prompt_registry.providers import BUILTIN_SECTIONS

    caps, catalog = compile_capabilities(
        assets, {sid for sid, _ in BUILTIN_SECTIONS}
    )
    return catalog, list(caps)


def validate_capability_surface(known_tools: set) -> None:
    """启动期不变量：能力声明的工具面必须与真实注册的工具面严丝合缝。

    薄封装 —— 判据本体在 `check_tool_surface`，取资产走注册中心自己。
    由 `main.py` 在 `auto_load_tools()` 之后调用一次；参数是那边数出来的工具名集合，
    所以本模块从头到尾不需要认识 `app.tools`。

    为什么放在启动期而不是每次渲染：见 `compile_capabilities` 的注释。
    为什么不能省：省掉它，`prompts/capabilities/*.json` 里写错一个工具名就再也没有
    任何东西会发现 —— 而它的表现恰好是「模型照着提示词去调一个调不动的东西」。
    """
    from app.prompt_registry.registry import get_prompt_registry

    get_prompt_registry().validate_capability_surface(known_tools)


def render_resident_bodies(capabilities: List[Capability], render_body) -> str:
    """把 resident 能力的正文拼进 system。

    render_body 由 registry 提供（它才有那套 Jinja 变量）——这里不自己开环境，
    否则正文明天就会用一套和主模板不同的语法。
    """
    out = []
    for cap in capabilities:
        if not cap.resident:
            continue
        text = render_body(cap.asset_id).strip()
        if text:
            out.append(text)
    return "\n\n".join(out)


# ═══════════════════════════════════════════════════════════
# 激活态（非 resident 能力的 L2 按需装载）
# ═══════════════════════════════════════════════════════════
#
# 一条能力被用 `use_capability` 打开之后，它的正文要对**后续每一轮**继续生效。
# 但工具结果不进跨轮历史（`_build_conversation_history` 把工具轮折成一行摘要，
# 那是当年"根治工具结果污染对话历史"的解），所以正文必须换个地方续上：
# 动态上下文。于是这一节只做两件事——
#   ① 从事件流 fold 出"当前开着哪几条"（纯函数，无第二份可变状态，与 goal 同构）；
#   ② 挑出其中该由上下文续上正文的那些。
# 接收 `events` 而不 import 事件流模块：prompt 层因此不认识 langgraph_agent。


def fold_active_capabilities(events: List[dict]) -> List[str]:
    """当前处于激活态的能力 id（按 id 排序，结果确定）。release 把它摘掉。"""
    active: set = set()
    for e in events:
        if e.get("type") != "capability/change":
            continue
        data = e.get("data") or {}
        cid = str(data.get("capability_id", "")).strip()
        if not cid:
            continue
        if data.get("op") == "activate":
            active.add(cid)
        elif data.get("op") == "release":
            active.discard(cid)
    return sorted(active)


def select_context_sections(
    capabilities: List[Capability],
    active_ids: List[str],
    ordered_ids: List[str],
) -> List[str]:
    """挂载清单 = resident 能力 ∪ 已激活能力 声明的并集，按 `ordered_ids` 出。

    抽成纯函数的理由：判据要能被**合成数据**测到。现实是 resident 那条
    （`chapter-dialogue` = 长篇创作与修订）声明了全部段，所以今天激活任何非 resident
    能力都不会新增一段 —— 如果只在真实能力表上断言"激活会改变清单"，那条断言
    会静默不跑（写成 `if extra is not None` 就是自欺）。真要有一个人测的判据是
    "并集与顺序"，那就得能为它造一条声明了额外段的能力。

    顺序取 `ordered_ids`（= BUILTIN_SECTIONS 的注册顺序）而不是能力声明顺序：
    注入段是要进请求字节的，同一份状态不该因为"作者先点了哪条能力"折出两种字节。
    """
    wanted = {
        sid
        for cap in capabilities
        if cap.resident or cap.capability_id in (active_ids or [])
        for sid in cap.context_sections
    }
    return [sid for sid in ordered_ids if sid in wanted]


def context_capability_ids(
    capabilities: List[Capability],
    active: List[str],
) -> List[str]:
    """该由动态上下文续上正文的能力 id。

    只排 resident —— 它们的正文已经在 system 里，再发一遍就是同一句话两个位置。

    这里**不需要**判断"是不是本轮刚激活"：`_build_dynamic_context` 每轮只在循环开始前
    算一次（`agent_node` 里唯一那处调用），所以它看到的激活集合天然只含**以往各轮**的
    激活；本轮刚打开的那条，正文此刻正在它的工具结果里，两条路径不会撞在同一份请求上。
    反过来，本轮激活的那条在**下一轮**必须从这里续上 —— 因为工具轮次的中间消息
    不进跨轮历史，不接手的话模型会在下一轮忘掉自己正在写短篇。
    """
    by_id = {c.capability_id: c for c in capabilities}
    out = []
    for cid in sorted(active):
        cap = by_id.get(cid)
        if cap is None or cap.resident:
            continue
        out.append(cid)
    return out
