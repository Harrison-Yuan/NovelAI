"""能力面必须是**编译出来的**，不是手抄的。

P1 要消灭的是一件具体的事：「模型以为自己能干什么」曾经有四份手写副本 ——
`agent_system.json` 的 `[工具]` 段、`Tool.description`、`_fallback_system_prompt`、
`ARCHITECTURE.md` 的工具清单。抄写必然漂移，而漂移的下游表现就是答非所问：
提示词广告了一个 schema 里没有的工具，模型照着调、执行层拒、吃一条反思注入再试。
漂移不是假想，v2 实测到的就是：注册表 28 个工具（定义合计 5218 字），
`[工具]` 段约 3K 字，里面没有 `read_asset_version_diff`。

所以这里钉五件事，按可造成的伤害排序：

1. **幽灵 / 孤儿**：能力声明的工具必须存在；存在的工具必须被某条能力认领。
2. **system 逐字节静态**：能力目录与正文都不许随"用户打开哪一章"变化，
   否则 DeepSeek 前缀缓存（命中 0.02 vs 未命中 1.0 元/M，差 50 倍）当场失效。
3. **不存在第二份工具清单**：源码里不许再出现手抄的工具列表字面量。
4. **挂载只有一条来源**：要注入哪几段上下文由 resident 能力 ∪ 已激活能力声明，
   `agent_node` 里那份手写 9 项清单必须已经没了（"注册 ≠ 挂载"的老坑）；
   并且每段注册过的上下文都必须被某条能力认领，零欠账。
5. **工具数组不因能力而裁剪**：这是刻意的取舍，不是遗漏 —— 见 `_catalog_token_cap`
   上方模块注释里"刻意不做的两件事"。写成测试是为了往后有人"顺手优化"时能响。

规格：docs 里 P1 那一段（能力单元 + 编译期装配）。
"""
import sys

sys.path.insert(0, '.')

from pathlib import Path

import pytest

from app.prompt_registry import (
    BUILTIN_SECTIONS,
    CapabilityError,
    get_prompt_registry,
)
from app.prompt_registry.capabilities import (
    TRIGGER_MAX_CHARS,
    Capability,
    check_tool_surface,
    select_context_sections,
)
from app.tools.loader import auto_load_tools
from app.tools.registry import get_tool_registry

APP_ROOT = Path(__file__).resolve().parent.parent / "app"

_MAIN_STATE = {"core": {"session_id": "s1", "context_data": {}, "novel_context": {}}}


def _caps_and_catalog():
    registry = get_prompt_registry()
    # render 会触发编译；编译结果由签名缓存持有，这里就取那份缓存
    registry.render("agent.system", _MAIN_STATE, extra_vars={"delegated": False})
    from app.prompt_registry import capabilities as caps_mod

    return list(caps_mod._compiled_capabilities), caps_mod._compiled_catalog


def _registered_tool_names() -> set:
    return {t.name for t in get_tool_registry().list_tools() if t.function}


# ═════════════════ 1. 幽灵与孤儿 ═════════════════

def _ensure_tools_loaded() -> set:
    """把工具注册表恢复到"应用启动之后"的样子，返回真实工具名集合。

    必须有这一步：多个测试模块会 `reset_tool_registry()` 建自己那份合成注册表、
    用完留一个空单例在后头（pytest 按文件名顺序跑，本文件排在它们后面）。
    那条启动路径（`main.py` 装完工具再校验）在这套测试里没人走，所以这里自己走一遍。
    """
    if not get_tool_registry().list_tools():
        auto_load_tools()
    return _registered_tool_names()


def test_the_boot_time_surface_check_passes_on_the_real_tree():
    """启动期那条校验在真实的"注册表 + 能力表"组合上必须过。

    它是孤儿检查的正身：新增一个 `xxx_tool` 而忘了挂进任何能力，`main.py` 就会打断启动。
    实测病例（docs/harness-alignment.md E3）：189 条请求里 129 条带着某个工具、调用 0 次。
    """
    names = _ensure_tools_loaded()
    assert names, "工具注册表装不起来 —— 那这条判据就成了恒真"

    get_prompt_registry().validate_capability_surface(names)


def test_ghost_tool_raises_instead_of_being_advertised():
    """幽灵工具必须炸，不能被静默过滤掉。

    过滤的后果是"提示词广告了一个调不动的东西"——那正是本次重构要消灭的病灶，
    把它做成一条 warning 等于留着病灶只关掉疼痛感。
    """
    caps = [Capability(
        capability_id="ghost", name="幽灵", trigger="测试用",
        resident=False, tools=("definitely_not_a_real_tool",), context_sections=(),
        asset_id="capability.ghost",
    )]
    with pytest.raises(CapabilityError, match="不存在的工具"):
        check_tool_surface(caps, {"read_file"})


def test_orphan_tool_raises():
    caps = [Capability(
        capability_id="hoarder", name="独占", trigger="测试用",
        resident=False, tools=("read_file",), context_sections=(),
        asset_id="capability.hoarder",
    )]
    with pytest.raises(CapabilityError, match="没有一条能力认领"):
        check_tool_surface(caps, {"read_file", "write_file"})


def test_empty_tool_set_is_not_mistaken_for_no_tools():
    """空注册表不能当成"这里没有工具"来校验，否则两条检查一起变成恒真。"""
    with pytest.raises(CapabilityError, match="空的"):
        check_tool_surface([], set())


def test_no_section_is_registered_without_being_claimed():
    """每一段注册过的上下文都必须被某条能力认领 —— 零欠账。

    这段历史值得留在测试里：`quality_debt`、`plot_phase` 都曾注册在 BUILTIN_SECTIONS
    里却不在注入清单上，于是每章的审计照跑、债照记，模型一个字都没收到，
    而**没有任何一条测试会红**。判据从"允许存在已知欠账"改成"欠账为空"，
    是因为往后新增一段时，"先注册、以后再挂"这条路径本身就不该存在。

    `plot_phase` 的最终处置是**删除**而不是挂载：它读的 7 个字段全仓只有
    `create_initial_state` 里的一组常量写入，挂载等于每轮对每本书宣称
    "当前铺垫期、角色好感度 50/100"。判据是同一个——**一段注入必须有一个真的生产者**。
    """
    caps, _ = _caps_and_catalog()
    claimed = {s for cap in caps for s in cap.context_sections}
    registered = {sid for sid, _ in BUILTIN_SECTIONS}

    assert registered - claimed == set(), (
        f"这些段注册了却没被任何能力认领（= 永远不会进上下文）：{sorted(registered - claimed)}"
    )


def test_plot_phase_is_not_coming_back():
    """`plot_phase` 那一族已随其生产者一并删除，别只把段挂回去。

    它比"删掉一段"更容易复活：五套阶段文案写得像真规则，挂载它只是往上下文里
    填常量。这条测试把 7 个字段名钉在源码外。
    """
    src = (APP_ROOT / "prompt_registry" / "providers" / "builtin.py").read_text("utf-8")
    state_src = (APP_ROOT / "langgraph_agent" / "state.py").read_text("utf-8")

    for name in ("plot_phase", "tension_level", "user_affinity", "character_hidden_state",
                 "unresolved_conflict", "current_conflict", "new_foreshadowing"):
        assert name not in src, f"builtin 里又出现了 {name}"
        assert f"{name}: " not in state_src, f"CoreState 又声明了 {name}"


# ═════════════════ 2. 逐字节静态（前缀缓存） ═════════════════

def test_capability_catalog_does_not_change_with_state():
    """目录进的是 system 前缀，它必须与"当前是哪一章/哪本书"无关。

    这条和 `test_dynamic_context.py::test_system_prompt_does_not_change_with_chapter`
    是同一件事的两侧：那边管上下文段不许漏进 system，这边管能力表不许长出状态。
    能力表一旦按章节变化，DeepSeek 前缀缓存就整段失效（命中价是未命中价的 1/50）。
    """
    registry = get_prompt_registry()
    a = registry.render("agent.system", {"core": {"novel_context": {"current_chapter": "chapter_00001"}}},
                        extra_vars={"delegated": False}).content
    b = registry.render("agent.system", {"core": {"novel_context": {"current_chapter": "chapter_00042"}}},
                        extra_vars={"delegated": False}).content
    c = registry.render("agent.system", {"core": {}}, extra_vars={"delegated": False}).content

    assert a == b == c, "system prompt 随当前章节变化，DeepSeek 前缀缓存会失效"


def test_catalog_order_is_independent_of_asset_load_order():
    """目录按 capability_id 排序，不按 rglob 的文件顺序。

    顺序也是一种字节：一次文件系统重排（改名、换打包路径）就会让整份 system
    变成新的前缀，而这件事在任何日志里都看不出来。
    """
    caps, catalog = _caps_and_catalog()
    declared = sorted(c.capability_id for c in caps if not c.resident)

    assert catalog, "能力目录为空：非 resident 能力一条都没进 system"
    positions = [catalog.find(cid) for cid in declared]
    assert all(p >= 0 for p in positions), f"目录里缺能力：{declared}"
    assert positions == sorted(positions), "目录顺序不等于 capability_id 顺序"


def test_catalog_and_trigger_within_budget():
    """L1 目录预算 = 窗口 1%；单条 trigger ≤ 250 字。

    目录超预算时 `render_catalog` 抛而不是截断：被截掉的那条能力在模型眼里
    就是不存在的，那比"这次部署超预算了、响亮地失败一次"坏得多。
    """
    caps, catalog = _caps_and_catalog()

    for cap in caps:
        assert len(cap.trigger) <= TRIGGER_MAX_CHARS, f"{cap.capability_id} 的 trigger 超上限"
    assert len(catalog) < 10_000, f"能力目录 {len(catalog)} 字，已经不像 L1 了"


def test_resident_body_is_the_only_copy_of_the_workflow_prose():
    """`[写作流程]` 只存在于 resident 能力的正文里，模板不再抄一份。

    正文与目录都是编译进同一次 render 的，所以"两处各写一遍、改一处忘另一处"
    在这个结构里没有机会发生 —— 这条测的是**渲染结果里它恰好出现一次**。
    """
    registry = get_prompt_registry()
    text = registry.render("agent.system", _MAIN_STATE, extra_vars={"delegated": False}).content

    assert text.count("[写作流程]") == 1
    assert "create_chapter 建新章" in text


# ═════════════════ 3. 不许有第二份工具清单 ═════════════════

def test_no_hand_copied_tool_list_anywhere_in_the_prompt_layer():
    """源码里不许再出现手抄的工具列表字面量。

    判据取一个只可能来自手抄清单的形态：markdown 列表项以「工具名(」开头。
    合法的工具名引用不会命中 —— 它们藏在句子中间
    （`- 章节 L1 摘要: extract_chapter_l1(chapter_id)` 的列表项头是"章节 L1 摘要"，
    不是工具名），而手抄清单的每一项头就是工具名本身。
    """
    registered = _registered_tool_names()
    offenders = []
    for path in (APP_ROOT / "prompt_registry" / "prompts").rglob("*.json"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.startswith("- "):
                continue
            head = line[2:].split("(")[0].strip()
            if head in registered:
                offenders.append(f"{path.name}: {line[:60]}")

    assert not offenders, f"提示词里出现了手抄的工具清单：{offenders}"


def test_fallback_prompt_declares_no_tools():
    """回退提示词里不许有工具清单：它没有第二份来源，所以它也不会有漂移。"""
    from app.langgraph_agent.nodes.agent_node import _fallback_system_prompt

    text = _fallback_system_prompt(_MAIN_STATE)
    names = {n for n in _registered_tool_names() if f"- {n}(" in text}

    assert not names, f"回退 prompt 又手抄了工具清单：{sorted(names)}"
    assert "task_done" in text, "收尾协议必须留着——它不在 tools 数组里说不了"


# ═════════════════ 4. 挂载只有一条来源 ═════════════════

def _cap(cid, resident, sections) -> Capability:
    return Capability(
        capability_id=cid, name=cid, trigger="测试用",
        resident=resident, tools=("read_file",), context_sections=tuple(sections),
        asset_id=f"capability.{cid}",
    )


_ORDER = [sid for sid, _ in BUILTIN_SECTIONS]


def test_activation_bring_in_sections_the_resident_capability_does_not_claim():
    """激活一条能力，必须把它声明、而 resident 没声明的段请进挂载清单。

    这条判据只能用**合成能力**测。现实里 resident 那条（`chapter-dialogue`）
    恰好声明了全部段，所以在真实能力表上"激活会改变清单"永远选不到样本 ——
    那种断言会静默不跑，写成 `if extra is not None` 是自欺。而"非 resident 的
    `context_sections` 是写了没人读的死字段"正是本轮要消灭的那类失效换了个位置。
    """
    caps = [_cap("resident", True, ["current_context"]), _cap("auditor", False, ["quality_debt"])]

    assert select_context_sections(caps, [], _ORDER) == ["current_context"]
    mounted = select_context_sections(caps, ["auditor"], _ORDER)
    assert "quality_debt" in mounted, "激活 auditor 没有把它要的上下文段请进来：声明是死的"


def test_mounted_order_follows_the_registry_not_the_activation_order():
    """顺序来自 BUILTIN_SECTIONS，与"激活了哪几条、按什么顺序激活"无关。

    注入段是要进请求字节的：同一份状态不该因为作者先点了哪条能力折出两种字节，
    那会让前缀缓存按操作顺序失效。
    """
    caps = [
        _cap("resident", True, ["quality_debt", "current_context"]),
        _cap("a", False, ["story_so_far"]),
        _cap("b", False, ["style_baseline"]),
    ]
    order_a_first = select_context_sections(caps, ["a", "b"], _ORDER)
    order_b_first = select_context_sections(caps, ["b", "a"], _ORDER)

    assert order_a_first == order_b_first == [
        sid for sid in _ORDER if sid in {"current_context", "quality_debt", "story_so_far", "style_baseline"}
    ]


def test_declaring_nothing_mounts_nothing():
    """`context_sections=()` 就是"这条能力不额外要料"，不能退化成"全都要"。

    写成 `if cap.context_sections` 之类的真值判断会把这个语义变成反的。
    """
    caps = [_cap("resident", True, ["current_context"]), _cap("scanner", False, [])]

    assert select_context_sections(caps, ["scanner"], _ORDER) == ["current_context"]


def test_registry_mount_is_a_thin_delegate_over_the_pure_selector():
    """注册表那条挂载路径必须就是把能力表 + 激活态交给纯函数，不含第二份判据。

    真实能力表上的期望值由此而来：不激活 = resident 的并集；
    `market-scan` 声明为空 = 激活它不多带一段。
    """
    registry = get_prompt_registry()
    caps, _ = _caps_and_catalog()

    resident_expected = select_context_sections(caps, [], _ORDER)
    assert registry.mounted_context_sections() == resident_expected
    assert {
        sid for cap in caps if cap.resident for sid in cap.context_sections
    } >= set(resident_expected), "挂载清单里出现了 resident 没声明的段"

    assert registry.mounted_context_sections(["market-scan"]) == resident_expected
    assert registry.mounted_context_sections(["cross-chapter-audit"]) == resident_expected


def test_agent_node_no_longer_hands_the_section_list():
    """`_build_dynamic_context` 里那份手写 9 项清单必须已经删掉。

    留着它就是留着一个"改了 JSON 但没人改这里"的静默失效通道。
    同时调用点必须**带上激活态**：`mounted_context_sections()` 空参调用在语法上完全合法，
    而它会让非 resident 那四条 `context_sections` 悄悄变回死字段。
    """
    src = (APP_ROOT / "langgraph_agent" / "nodes" / "agent_node.py").read_text(encoding="utf-8")
    start = src.index("async def _build_dynamic_context")
    body = src[start:src.index("def _verify_chapter_files", start)]

    for sid in ("current_context", "story_so_far", "quality_debt", "style_baseline", "foundation"):
        assert f'"{sid}"' not in body, f"agent_node 里还手写着上下文段清单：{sid}"
    assert "mounted_context_sections(active)" in body, (
        "动态上下文没把激活态交给挂载判据（或没从能力表取清单）"
    )


# ═════════════════ 5. 刻意的取舍：数组不因能力裁剪 ═════════════════

def test_tool_array_is_not_filtered_by_capability():
    """能力只裁「提示词里怎么说」，不裁 `tools` 数组。

    这不是漏做，是这轮明确否决的一条：DeepSeek 前缀缓存按整条请求前缀的字节自动匹配，
    `tools` 序列化后位于最前，动它就废掉其后全部缓存。而我们的工具数是 28，
    既没到"挑对工具的能力开始退化"的 30–50，也远没到按需检索才回本的数百量级。
    谁要把这行改成"按当前能力只递子集"，这条会红，而它该红。
    """
    from app.langgraph_agent.tool_schemas import get_tool_schemas

    schemas = get_tool_schemas()
    caps, _ = _caps_and_catalog()
    union = {t for cap in caps for t in cap.tools}

    assert len(schemas) == len(_registered_tool_names()), "schema 数量与注册表不一致（Skill 过滤另计）"
    assert union <= {s["function"]["name"] for s in schemas}, "某条能力声明的工具没被递给模型"
