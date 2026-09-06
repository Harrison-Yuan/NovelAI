"""`spawn_subagent` 工具这一"面向模型的脸"的测试。

真正干活的是 `langgraph_agent/subagent.py`（那边有 13 条），这里只管四件事：
1. 缺前提时**如实失败**（不在运行内 / 没打开作品 / 血缘闸拒），而不是抛出去翻掉整轮；
2. 成功与失败都回一份结构化 data（父侧引用节点要按字段读，不解析散文）；
3. 它在注册表里的身份（RUN + HIGH）意味着**不豁免**重复调用拦截 —— 这是有意的；
4. 一次委落在父的事件流里恰好是 `tool/call` + `tool/result` **一对**（done 车道那一格），
   而子的过程在它自己那条流里 —— 这是 §8"不需要新概念"在事实源层的形状。
"""
import asyncio
import importlib
import sys
from types import SimpleNamespace

sys.path.insert(0, '.')

import pytest

from app.langgraph_agent.event_log import EventType, get_current_event_log
from app.langgraph_agent.run_context import AgentRunContext
from app.llm.token_tracker import get_token_tracker
from app.tools.base import ErrorCode, ToolCategory, RiskLevel
from app.tools.loop_guard import repeats_are_harmless
from app.tools.presentation import KIND_OTHER, present

an = importlib.import_module("app.langgraph_agent.nodes.agent_node")
ta = importlib.import_module("app.tools.atomic.subagent_tools")


def _resp(content="", tool_calls=None):
    return SimpleNamespace(content=content, finish_reason="stop",
                           tool_calls=tool_calls, reasoning_content="")


class _ScriptedLLM:
    def __init__(self, script, delay=0.0):
        self._script = list(script)
        self.delay = delay

    async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kwargs):
        if self.delay:
            await asyncio.sleep(self.delay)
        resp = self._script.pop(0) if self._script else _resp("收尾")
        if result is not None:
            result.fill(resp)
        if resp.content:
            yield "#content" + resp.content

    async def chat(self, *args, **kwargs):
        return SimpleNamespace(content="")


def _child_script():
    return [_resp("子的一轮成品正文。")]


def _execute(task="把第5章改成林念视角", call_id="call_spawn"):
    """走真实的 registry.execute（埋点、校验、守卫都在链上），不直调函数。"""
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry, reset_tool_registry

    reset_tool_registry()
    auto_load_tools()
    try:
        return asyncio.run(get_tool_registry().execute(
            "spawn_subagent", {"task": task}, call_id=call_id))
    finally:
        reset_tool_registry()


@pytest.fixture
def clean_registry():
    from app.tools.registry import reset_tool_registry
    reset_tool_registry()
    yield
    reset_tool_registry()


@pytest.fixture
def in_parent_run(tmp_path):
    """在一个父会话的运行上下文里跑（工具的三个前提都在这里）。"""
    from app.tools.loader import auto_load_tools
    from app.tools.registry import reset_tool_registry

    async def _go(fn):
        async with AgentRunContext(session_id="sess_tool_p", project_path=tmp_path) as rc:
            log = rc.event_log
            log.record_turn_start("派个子")
            reset_tool_registry()
            auto_load_tools()
            try:
                return await fn(log), log
            finally:
                reset_tool_registry()

    return _go


def test_the_tool_is_discovered_and_visible_to_the_model(clean_registry):
    """loader 只认"模块级 `*_tool` 变量 + Tool 实例"这一条约定；注册即对模型可见。"""
    from app.langgraph_agent.tool_schemas import tools_to_openai_schema
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    auto_load_tools()
    tool = get_tool_registry().get("spawn_subagent")
    assert tool is not None, "文件名或变量名不合约定，loader 就看不见它"
    assert tool.category is ToolCategory.RUN and tool.risk_level is RiskLevel.HIGH
    names = [s["function"]["name"] for s in tools_to_openai_schema()]
    assert "spawn_subagent" in names, "注册了却没进模型可见清单 = 作者永远等不到它"


def test_delegation_is_not_exempt_from_the_repeat_guard():
    """RUN + HIGH 意味着同一件活连派三次会被拦 —— 这是设计，不是漏配。

    豁免判据是"只读且低风险"（`repeats_are_harmless`）。一次委派花掉的是真钱与
    一整轮，反复派同一件事就是失控，该拦。别为了"让模型多试几次"去改豁免表。
    """
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    auto_load_tools()
    tool = get_tool_registry().get("spawn_subagent")
    assert repeats_are_harmless(tool) is False


def test_spawn_fails_loudly_outside_a_run(monkeypatch, clean_registry):
    """不在任何运行之内：委派没有父，也没有账本可并 —— 必须拒，且不能崩。"""
    import app.langgraph_agent.event_log as el

    monkeypatch.setattr(el, "get_current_event_log", lambda: None)
    result = _execute()
    assert result.success is False
    assert result.error_code is ErrorCode.INTERNAL
    assert "运行" in result.error


def test_spawn_refuses_without_an_open_book(monkeypatch, clean_registry):
    """没有作品就直接拒。宁可拒，也不能让子落进临时目录"假装跑成功"。"""
    import app.langgraph_agent.run_context as rc

    async def _run():
        async with AgentRunContext(session_id="sess_nobk", project_path=None):
            monkeypatch.setattr(rc, "current_project_path", lambda: None)
            return await ta._spawn_fn(task="写一章")

    result = asyncio.run(_run())
    assert result.success is False
    assert result.error_code is ErrorCode.PROJECT_CLOSED


def test_successful_delegation_returns_structured_data(monkeypatch, in_parent_run):
    """成功：data 里是字段（父侧那一格按字段读），message 里是给模型看的结论。

    顺带钉住"一次委派在父的事实源里就是 done 车道的一格"：一条 call、一条 result，
    没有第三条 —— 子的过程在它自己那条流里，父侧不重复记一遍。
    """
    from app.langgraph_agent.subagent import STATE_COMPLETED
    from app.tools.registry import get_tool_registry

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM(_child_script()))

    async def _call(log):
        return await get_tool_registry().execute(
            "spawn_subagent", {"task": "改成林念视角"}, call_id="c1")

    result, log = asyncio.run(in_parent_run(_call))
    assert result.success is True, result.error
    data = result.data
    assert set(data) == {"child_session_id", "delegation_depth", "state"}, (
        "指针就这三格：子的 counts 与账活在子自己的投影里，抄过来就是第二个事实源"
    )
    assert data["state"] == STATE_COMPLETED and data["delegation_depth"] == 1
    assert data["child_session_id"].startswith("sess_tool_p_sub_")
    assert "子的一轮成品正文" in result.message

    # §10.7 的正身：父侧那一格**按字段**解析得到子的会话 id（不靠正则结果文本）
    from app.langgraph_agent.transcript import ToolNode, fold_session, node_to_dict

    node = [n for n in fold_session(log).turns[-1].nodes if isinstance(n, ToolNode)][0]
    assert node.delegation == data, f"委派指针没进投影：{node.delegation}"
    assert node_to_dict(node)["delegation"]["child_session_id"] == data["child_session_id"]
    # 重放路径的措辞：present() 只能从事件的**结构化那格**读到 state，
    # 结果文本里并没有"completed"这个词可解析（父侧那一行与刚返回时说的是同一句话）
    assert "做完了" in node.headline, f"折叠时那句话说不出来：{node.headline}"
    assert "tokens" not in node.headline and "跑了" not in node.headline, (
        "父侧这一行不复述子的步数与钱 —— 那是展开后子那一格的内容"
    )

    types = [e["type"] for e in log.read_all()]
    pair = [t for t in types if t.startswith("tool/")]
    assert pair == [EventType.TOOL_CALL, EventType.TOOL_RESULT], (
        f"一次调用留下 {len(pair)} 条 tool 事件：过程又被记了一次"
    )
    call = log.read_all()[types.index(EventType.TOOL_CALL)]["data"]
    assert call["call_id"] == "c1" and call["name"] == "spawn_subagent"
    assert call["arguments"]["task"] == "改成林念视角", "入参原样落盘，呈现层才有话可说"

    # 子的过程在它自己那条流里，且父会话一个字节都没混进去
    child_file = log.path.parent / f"{data['child_session_id']}.jsonl"
    assert child_file.exists()
    assert "子的一轮成品正文" in child_file.read_text(encoding="utf-8")
    assert "spawn_subagent" not in child_file.read_text(encoding="utf-8")


def test_lineage_refusal_becomes_a_typed_error(monkeypatch, tmp_path):
    """血缘闸拒了：转成 INVALID_INPUT 让模型知道"这个请求不能做"，而不是抛出去翻轮。

    父会话被写成"已经在最深层"（首事件就是那条血缘头 —— `seed_info()` 只看第一条，
    所以顺序本身就是这个测试的一部分）。
    """
    from app.langgraph_agent.event_log import MAX_DELEGATION_DEPTH
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry, reset_tool_registry

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM(_child_script()))

    async def _run():
        async with AgentRunContext(session_id="sess_deep", project_path=tmp_path) as rc:
            log = rc.event_log
            log.record_session_created(parent_session="x",
                                       delegation_depth=MAX_DELEGATION_DEPTH)
            log.record_turn_start("再派一层")
            assert log.delegation_depth == MAX_DELEGATION_DEPTH
            reset_tool_registry()
            auto_load_tools()
            try:
                return await get_tool_registry().execute(
                    "spawn_subagent", {"task": "再派一层"}, call_id="c9"), log
            finally:
                reset_tool_registry()

    result, log = asyncio.run(_run())
    assert result.success is False and result.error_code is ErrorCode.INVALID_INPUT
    assert "拒绝" in result.error
    # 拒了也要在事实源里留痕：这一格是 error，不是"没发生过"
    types = [e["type"] for e in log.read_all() if e["type"].startswith("tool/")]
    assert types == [EventType.TOOL_CALL, EventType.TOOL_RESULT]
    assert not list(log.path.parent.glob("sess_deep_sub_*")), "拒了就不该留下半截子会话"


def test_timeout_maps_to_a_timeout_error_code(monkeypatch, in_parent_run):
    """超时用 TIMEOUT 码：作者与模型要分得清"它没做完"与"它做砸了"。"""
    import app.langgraph_agent.subagent as sa
    from app.tools.registry import get_tool_registry

    monkeypatch.setattr(an, "get_llm_provider",
                        lambda model: _ScriptedLLM(_child_script(), delay=30))
    real = sa.run_subagent_once

    async def _short(*args, **kw):
        kw["timeout_s"] = 0.2
        return await real(*args, **kw)

    monkeypatch.setattr(sa, "run_subagent_once", _short)

    async def _call(log):
        return await get_tool_registry().execute(
            "spawn_subagent", {"task": "写很长"}, call_id="cT")

    result, _ = asyncio.run(in_parent_run(_call))
    assert result.success is False and result.error_code is ErrorCode.TIMEOUT
    assert result.data["state"] == "timeout"


def test_two_parallel_spawns_stay_separate_and_both_settle(monkeypatch, tmp_path):
    """一轮里并发派两个子（就是"同时产出多个角色"的形状）：两格不许互相串。

    `agent_node` 同轮的多个 tool_calls 是 `asyncio.gather` 并发执行的，所以这条不是
    假想场景，而是并行委派的真实形态。它要住的三件事都是"看起来只错一次"的那类：
    - 两个子的账**各结一次、不漏不重**（并发结算撞同一把锁，也撞同一个父条目）；
    - 父事件流里两条 call 两条 result 按 call_id 各归各的（按名字或顺序配就串了）；
    - 两个委派指针分别指向两个不同的子会话（如果指针是从"最近一次委派"这种全局位
      置捞的，两格会长得一模一样，而看上去完全正常）。
    """
    from app.langgraph_agent.transcript import ToolNode, fold_session
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry, reset_tool_registry

    calls = {"n": 0}

    class _PerChildLLM:
        """每个子各被调一次，回答里带上是哪一个 —— 串了就能看出来。"""

        async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kwargs):
            from app.llm.token_tracker import get_token_tracker

            calls["n"] += 1
            joined = " ".join(str(m.get("content") or "") for m in (messages or []))
            which = "B" if "苏执视角 B" in joined else "A"
            resp = _resp(f"角色 {which} 的稿子")
            if result is not None:
                result.fill(resp)
            get_token_tracker().add_tokens(prompt_tokens=2_000, completion_tokens=200,
                                          cache_hit=1_000, cache_miss=1_000)
            yield "#content" + resp.content

        async def chat(self, *args, **kwargs):
            return SimpleNamespace(content="")

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _PerChildLLM())

    async def _run():
        async with AgentRunContext(session_id="sess_par", project_path=tmp_path) as rc:
            log = rc.event_log
            log.record_turn_start("同时写两个角色")
            log.set_round(1)
            reset_tool_registry()
            auto_load_tools()
            registry = get_tool_registry()
            try:
                return await asyncio.gather(
                    registry.execute("spawn_subagent", {"task": "林念视角 A"}, call_id="cA"),
                    registry.execute("spawn_subagent", {"task": "苏执视角 B"}, call_id="cB"),
                ), log
            finally:
                reset_tool_registry()

    results, log = asyncio.run(_run())
    assert all(r.success for r in results), [r.error for r in results]
    a, b = results
    assert a.data["child_session_id"] != b.data["child_session_id"], "两个子共用了同一条流"
    assert calls["n"] == 2, f"两个子应各发一次模型调用，实得 {calls['n']}"

    parent = get_token_tracker().get_stats("sess_par")
    assert parent.prompt_tokens == 4_000 and parent.completion_tokens == 400, (
        "两个子各 2000/200，父账要正好两份 —— 少一份是后门，多一份是假账"
    )

    cells = [n for n in fold_session(log).turns[-1].nodes if isinstance(n, ToolNode)]
    assert [c.call_id for c in cells] == ["cA", "cB"], "两格按派发顺序，各归各的 call_id"
    by_call = {c.call_id: c for c in cells}
    assert by_call["cA"].delegation["child_session_id"] == a.data["child_session_id"]
    assert by_call["cB"].delegation["child_session_id"] == b.data["child_session_id"]
    assert {c.state for c in cells} == {"ok"}

    # 两个子各自的过程里，只有自己的那份正文
    for res, who in ((a, "A"), (b, "B")):
        body = (log.path.parent / f"{res.data['child_session_id']}.jsonl").read_text("utf-8")
        assert f"角色 {who} 的稿子" in body
        assert f"角色 {'B' if who == 'A' else 'A'} 的稿子" not in body, "两个子写到同一条流里了"


def test_presentation_says_delegation_not_a_job_and_never_crashes():
    """措辞：派的是"一个人"，不是"一个任务"；没结果时也说得出这一格在干什么。"""
    running = present("spawn_subagent", {"task": "通读前十章找伏笔漏洞"}, None)
    assert running.kind == KIND_OTHER
    assert "助手" in running.headline and "通读前十章" in running.headline
    assert "任务" not in running.headline, "与 submit_job 的措辞必须分得开"

    done = present("spawn_subagent", {"task": "通读前十章"},
                   SimpleNamespace(data={"state": "completed"}))
    assert "做完了" in done.headline
    # 不替子复述步数与钱：那是展开后子那一格的内容，两处各说一遍必漂移
    assert "步" not in done.headline and "tokens" not in done.headline
    # 重放路径（投影喂进来的那份）说的是同一句话 —— 措辞只有一份
    assert done.headline == "另派了一个助手去做：「通读前十章」 —— 做完了"

    bad = present("spawn_subagent", {"task": 3}, SimpleNamespace(data="not-a-dict"))
    assert isinstance(bad.headline, str) and bad.headline
    for junk in ({}, {"task": None}, {"task": ""}):
        assert present("spawn_subagent", junk, None).headline
