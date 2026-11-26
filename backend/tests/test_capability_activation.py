"""能力的 L2 说明书必须**按需装载、跨轮续期、一份不多**。

E4 的三级渐进披露里，L1 目录常驻（P1 已钉），L2 正文过去也是常驻的 —— 那等于
"垂直能力还是写在主 Agent 的提示词里"，只是换了个文件放着。这一轮把它改成命中才进：

| 时机 | 正文在哪 | 谁负责 |
|---|---|---|
| 没装载 | 不在任何地方 | —— |
| 装载那一轮 | 那条工具结果里 | `use_capability` |
| 之后的每一轮 | 动态上下文 `## 已装载的能力说明` | `_build_dynamic_context` |
| 卸下之后 | 不再注入 | `capability/change(release)` |

钉五件事，按可造成的伤害排序：

1. **同一份请求里正文只出现一次**。动态上下文每轮只在循环开始前算一次，
   所以本轮刚激活的那条不会同时出现在上下文与工具结果里 —— 这个"天然不撞"
   依赖调用时机，写成测试是为了往后有人把上下文改成每轮重算时能响。
2. **跨轮不丢**。工具轮的中间消息不进 `conversation_history`（那是当年
   "根治工具结果污染对话历史"的解），不接手的话模型第 2 轮就忘掉自己在写短篇，
   症状是"写着写着调子变了"。
3. **常驻能力不会被重复发**。`chapter-dialogue` 的正文已经在 system 里。
4. **说明书只有一份产地**。`write_short_story` / `scan_market` 过去各自把流程
   当工具返回值吐出来 —— 那是能力正文的第二份副本。现在两处都不许再有。
5. **激活态走事件流**，不是内存字典：进程内可变状态跨不了轮，也修不回来。

规格：docs/harness-alignment.md §E4。
"""
import asyncio
import sys

sys.path.insert(0, '.')

from pathlib import Path

from app.langgraph_agent.event_log import get_current_event_log
from app.langgraph_agent.run_context import AgentRunContext
from app.prompt_registry import get_prompt_registry
from app.prompt_registry.capabilities import (
    context_capability_ids,
    fold_active_capabilities,
)
from app.tools.atomic.capability_tools import _use_capability_fn
from app.tools.loader import auto_load_tools
from app.tools.registry import get_tool_registry

APP_ROOT = Path(__file__).resolve().parent.parent / "app"

_SHORT = "short-story"
_STATE = {"core": {"session_id": "s1", "context_data": {}, "novel_context": {}}}


def _from_log(log):
    """把事件流折成"现在开着哪几条"。"""
    return fold_active_capabilities(list(log.iter_events()))


def _short_body():
    return get_prompt_registry().render_capability_body(_SHORT) or ""


def _ensure_tools() -> set:
    """把工具注册表恢复到"应用启动之后"的样子。

    多个测试模块会 `reset_tool_registry()` 留一个空单例在后头，而本文件按文件名顺序
    排在它们后面 —— 不补装填的话这里断的会是"没有工具"，不是"工具面不一致"。
    """
    if not get_tool_registry().list_tools():
        auto_load_tools()
    return {t.name for t in get_tool_registry().list_tools() if t.function}


async def _dynamic_context(state=None):
    from app.langgraph_agent.nodes.agent_node import _build_dynamic_context

    return await _build_dynamic_context(state or _STATE)


# ═════════════ 1. 同一份请求里只出现一次 ═════════════

def test_body_arrives_in_the_tool_result_not_the_system(tmp_path):
    """激活把正文递进**工具结果**，system 的字节一个都不动。

    system 若因激活而变，DeepSeek 前缀缓存当场整段失效（命中 0.02 vs 未命中 1.0 元/M）。
    """
    from app.langgraph_agent.nodes.agent_node import _build_system_prompt

    async def go():
        async with AgentRunContext(session_id="cap_1", project_path=tmp_path):
            get_current_event_log().record_turn_start("写个短篇")
            before = _build_system_prompt(_STATE)
            res = await _use_capability_fn(_SHORT)
            return before, _build_system_prompt(_STATE), res

    before, after, res = asyncio.run(go())

    assert res.success and "单曲线" in res.message
    assert before == after, "装载能力改写了 system —— 前缀缓存会整段失效"


def test_dynamic_context_built_before_activation_has_no_copy(tmp_path):
    """循环开始前算好的那份动态上下文里不许有正文。

    这条测的是"不撞"的**成因**：`_build_dynamic_context` 每轮只算一次、算在激活之前。
    有人把它挪进循环里（每轮重算）就会在这里撞红 —— 那时同一份请求会带两份说明书，
    而模型会花注意力去猜这两份是不是有区别。
    """
    async def go():
        async with AgentRunContext(session_id="cap_2", project_path=tmp_path):
            log = get_current_event_log()
            log.record_turn_start("写个短篇")
            pre = await _dynamic_context()
            await _use_capability_fn(_SHORT)
            return pre, log

    pre, _log = asyncio.run(go())
    assert "已装载的能力说明" not in pre
    assert "单曲线" not in pre


# ═════════════ 2. 跨轮不丢 ═════════════

def test_body_continues_into_the_next_turn(tmp_path):
    """下一轮的动态上下文必须替它把正文续上。

    工具轮的中间消息不进跨轮历史，不续的话第 2 轮的模型手上一个字都没有，
    而它并不知道少了什么 —— 于是照长篇的调子把短篇写完。
    """
    async def go():
        async with AgentRunContext(session_id="cap_3", project_path=tmp_path):
            log = get_current_event_log()
            log.record_turn_start("第一轮：装载")
            await _use_capability_fn(_SHORT)
            assert _from_log(log) == [_SHORT]

            log.record_turn_start("第二轮：接着写")
            return await _dynamic_context(), _from_log(log)

    text, active = asyncio.run(go())

    assert active == [_SHORT], "激活态没跨轮活着"
    assert "已装载的能力说明" in text
    assert text.count("单曲线") == 1, "续期不该把同一句话发两遍"


def test_release_stops_the_continuation(tmp_path):
    """卸下之后不再注入 —— 否则旧说明书会把新任务的调子带偏（persona bleed）。

    本轮此前的那条工具结果仍然带着正文：事实源不删已发生的事。
    """
    async def go():
        async with AgentRunContext(session_id="cap_4", project_path=tmp_path):
            log = get_current_event_log()
            log.record_turn_start("装载")
            await _use_capability_fn(_SHORT)
            await _use_capability_fn(_SHORT, release=True)
            log.record_turn_start("换任务")
            return await _dynamic_context(), _from_log(log)

    text, active = asyncio.run(go())

    assert active == []
    assert "单曲线" not in text


# ═════════════ 3. 常驻能力与错名字 ═════════════

def test_resident_capability_is_not_re_sent(tmp_path):
    """`chapter-dialogue` 的正文已在 system 里，装载它只回一句"无需装载"。"""
    async def go():
        async with AgentRunContext(session_id="cap_5", project_path=tmp_path):
            get_current_event_log().record_turn_start("续写")
            return await _use_capability_fn("chapter-dialogue")

    res = asyncio.run(go())
    assert res.success and "无需装载" in res.message
    assert get_prompt_registry().continuation_bodies(["chapter-dialogue"]) == []


def test_second_activate_does_not_duplicate_the_body(tmp_path):
    """重复装载回一句指针，而不是把正文再发一遍。"""
    async def go():
        async with AgentRunContext(session_id="cap_6", project_path=tmp_path):
            log = get_current_event_log()
            log.record_turn_start("第一次")
            await _use_capability_fn(_SHORT)
            log.record_turn_start("第二次")
            return await _use_capability_fn(_SHORT)

    res = asyncio.run(go())
    assert res.success and "已经是激活状态" in res.message
    assert "单曲线" not in res.message


def test_unknown_capability_answers_with_the_real_list(tmp_path):
    """写错 id 时把正确清单当场回给它。

    只说"不存在"会换来一次瞎猜；清单是编译出来的，模型照目录抄错时最省的一招
    就是立刻看见自己抄错了哪一位。
    """
    async def go():
        async with AgentRunContext(session_id="cap_7", project_path=tmp_path):
            get_current_event_log().record_turn_start("x")
            return await _use_capability_fn("写短篇")

    res = asyncio.run(go())
    assert not res.success
    assert _SHORT in res.error and "market-scan" in res.error


def test_activating_never_touches_the_tool_array(tmp_path):
    """装载一条能力**不**裁剪 tools 数组。

    与 P1 那条同一立场：动数组等于废掉前缀缓存，而 29 个工具远没到需要检索的量级。
    """
    from app.langgraph_agent.tool_schemas import get_tool_schemas

    _ensure_tools()
    total = len(get_tool_schemas())
    assert total > 0, "工具数组是空的 —— 这条判据会空转"

    async def go():
        async with AgentRunContext(session_id="cap_8", project_path=tmp_path):
            get_current_event_log().record_turn_start("x")
            await _use_capability_fn(_SHORT)
            return len(get_tool_schemas())

    assert total > 0 and asyncio.run(go()) == total


# ═════════════ 4. 说明书只有一份产地 ═════════════

def test_the_two_flow_tools_no_longer_carry_the_guide():
    """`write_short_story` / `scan_market` 不再复述流程 —— 那是能力正文的活。

    判据取两句"只有教程里才有"的话，而不是取工具名：工具名出现在说明书里是对的
    （说明书本来就要指路），教程复述才是错的。
    """
    short_body = _short_body()

    src = (APP_ROOT / "tools" / "knowledge" / "short_story_tool.py").read_text("utf-8")
    for line in short_body.splitlines():
        probe = line.strip().lstrip("- ").strip()
        if len(probe) >= 12 and "refs/" not in probe:
            assert probe not in src, f"短篇说明书在工具源码里又抄了一遍：{probe[:30]}"

    scan_src = (APP_ROOT / "tools" / "knowledge" / "scan_market_tool.py").read_text("utf-8")
    assert "第一步：收集市场数据" not in scan_src
    assert "使用方式：1)" not in scan_src, "两步流程又写进工具描述了"
    # 指路那条写在**工具描述**里（模型手上只有工具描述时就需要知道要先装载），
    # 而不在正文里 —— 正文是被装载之后才出现的，让它教人装载自己是循环论证。
    from app.tools.knowledge.scan_market_tool import scan_market_tool

    assert "use_capability" in scan_market_tool.description


def test_capability_prose_is_not_duplicated_in_the_resident_body():
    """短篇那四份参考只在 short-story 正文里，常驻清单不再列它。

    常驻那份列了「短篇流程」，模型在长篇任务里就会顺手去读短篇结构 ——
    目录串味的一种具体形态。
    """
    resident = get_prompt_registry().render_capability_body("chapter-dialogue") or ""

    assert "short-writing-workflow" not in resident
    assert "short-writing-workflow" in _short_body()


# ═════════════ 5. 激活态的表示形态 ═════════════

def test_activation_state_is_a_pure_fold_of_the_event_log(tmp_path):
    """激活态 = 对事件流的纯函数折叠，没有任何旁路容器。

    与 goal 同构的那一点：**"现在开着哪几条"不是存在某处的一份状态，而是事件流的
    一个派生值**。所以它跨轮天然活着、崩溃后天然能重放，而内存字典那两条都做不到。
    """
    async def go():
        async with AgentRunContext(session_id="cap_9", project_path=tmp_path):
            log = get_current_event_log()
            log.record_turn_start("x")
            await _use_capability_fn(_SHORT)
            await _use_capability_fn("market-scan")
            events = list(log.iter_events())
            return _from_log(log), events

    active, events = asyncio.run(go())
    # 折叠结果按 id 排序，不按激活顺序：注入上下文的顺序必须与"作者先点了哪条"无关
    # —— 否则同一件事在两个会话里折出两种字节，前缀缓存与"逐字节静态"那条封条都会失效
    assert active == ["market-scan", _SHORT]
    # 纯函数 + 确定性：同一份事件流折两次结果一样，重放出来的激活态与实时一致
    assert fold_active_capabilities(events) == fold_active_capabilities(list(events))

    caps = get_prompt_registry()._assemble_capabilities()[1]
    assert context_capability_ids(caps, active) == ["market-scan", _SHORT]

    # 折叠对**其它类型的事件**必须无感：事实流里绝大多数是 tool/llm 事件，
    # 它们不该被读成激活（那会让上下文凭空长出说明书）
    assert fold_active_capabilities([
        {"type": "tool/call", "data": {"capability_id": _SHORT}},
        {"type": "turn/start", "data": {}},
    ]) == []


def test_the_boot_time_surface_check_still_passes_with_the_new_tool():
    """新增 `use_capability` 之后，启动期那条校验仍然过（它必须被某条能力认领）。"""
    names = _ensure_tools()
    assert "use_capability" in names

    get_prompt_registry().validate_capability_surface(names)
