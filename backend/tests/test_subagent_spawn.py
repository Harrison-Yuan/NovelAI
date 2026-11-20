"""one-shot 委派（subagent）的落地测试。

两块，按依赖顺序：
1. **结算通道**（`harness-alignment.md` 点名的前置 2）：子的钱必须进父的账，
   否则委派就是绕开成本熔断的后门 —— 而且是不报错的那种（数字只是偏小）。
2. **子运行入口** `run_subagent_once`：血缘、独立事件流、结论取自子的投影、
   三种结局（完成 / 失败 / 超时）都要能报出来，并且**不许碰父那条还在跑的轮**。

规格：docs/transcript-projection.md §8、docs/harness-alignment.md §「决策：不引入 subagent」
的「重新评估的结果」节（one-shot only，不做 continuable）。
"""
import asyncio
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, '.')

import pytest

from app.langgraph_agent.event_log import (
    EventType, MAX_DELEGATION_DEPTH, get_current_event_log, open_session_event_log,
)
from app.langgraph_agent.run_context import AgentRunContext
from app.llm.token_tracker import (
    SessionTokenStats, build_turn_metadata, get_token_tracker, settle_child_run,
)


def _stats(prompt=0, completion=0, cache_hit=0, cache_miss=0, reasoning=0):
    s = SessionTokenStats()
    s.add(prompt_tokens=prompt, completion_tokens=completion,
          cache_hit=cache_hit, cache_miss=cache_miss, reasoning_tokens=reasoning)
    return s


# ═════════════════════ 1. 结算通道 ═════════════════════

def test_child_spend_lands_on_the_parents_budget():
    """子的用量必须并进父的账：成本熔断读的是**父会话**的 cost_rmb。"""
    t = get_token_tracker()
    t.start_session("bk_parent")
    t.start_session("bk_child")
    t.add_tokens(session_id="bk_parent", prompt_tokens=1000, completion_tokens=100,
                 cache_hit=800, cache_miss=200)
    t.add_tokens(session_id="bk_child", prompt_tokens=90_000, completion_tokens=9_000,
                 cache_hit=1_000, cache_miss=89_000)

    snap = settle_child_run("bk_child", "bk_parent")

    parent = t.get_stats("bk_parent")
    assert parent.prompt_tokens == 91_000 and parent.completion_tokens == 9_100
    assert parent.cache_miss_tokens == 89_200, "未命中那档最贵，漏并它等于把账记便宜"
    assert snap["tokens"] == 99_000, "返回的是**子**那份账的快照，不是父的累计"
    # 子会话结完就没了：留着它，同一个 session 第二次结算就会并两遍
    assert t.get_stats("bk_child").total_tokens == 0


def test_settlement_does_not_pollute_the_context_baseline():
    """并"花掉的量"，不并"我此刻多大"。

    `last_prompt_tokens` / `context_estimated` 是混合记账与压缩判据的输入。
    用现成的 `add()` 并账就会把子的上下文规模当成父的新基线 —— 于是父下一轮
    以为自己的消息链突然胖了 9 万 token，该不该压缩这件事当场失真。
    """
    t = get_token_tracker()
    t.start_session("bl_parent")
    t.start_session("bl_child")
    t.add_tokens(session_id="bl_parent", prompt_tokens=5_000, completion_tokens=50)
    t.set_context_estimated("bl_parent", 4_800)
    t.add_tokens(session_id="bl_child", prompt_tokens=99_000, completion_tokens=9_000)

    settle_child_run("bl_child", "bl_parent")

    parent = t.get_stats("bl_parent")
    assert parent.prompt_tokens == 104_000, "用量该并"
    assert parent.last_prompt_tokens == 5_000, "基线不该被子顶高"
    assert parent.context_estimated == 4_800, "父的上下文估算与子无关"


def test_parallel_children_each_add_up_exactly_once():
    """并行多个角色就是这个形态：两个子各花一份，父看到的是两份之和。

    并账与取走必须在同一把锁里 —— 分成两步的话，两个子同时结算会有一次落在
    "父的条目还不存在"上被建出来又被覆盖，或者两边基于同一份旧值算和。
    """
    t = get_token_tracker()
    t.start_session("pp_parent")
    for i, sid in enumerate(("pp_c1", "pp_c2")):
        t.start_session(sid)
        t.add_tokens(session_id=sid, prompt_tokens=10_000 + i, completion_tokens=1_000)

    settle_child_run("pp_c1", "pp_parent")
    settle_child_run("pp_c2", "pp_parent")

    parent = t.get_stats("pp_parent")
    assert parent.prompt_tokens == 20_001
    assert parent.completion_tokens == 2_000


def test_settling_the_same_child_twice_does_not_double_count():
    """重复结算必须并 0：子失败重试、或收尾路径跑两遍，都不是再收一次钱的理由。"""
    t = get_token_tracker()
    t.start_session("tw_parent")
    t.start_session("tw_child")
    t.add_tokens(session_id="tw_child", prompt_tokens=7_000, completion_tokens=700)

    first = settle_child_run("tw_child", "tw_parent")
    second = settle_child_run("tw_child", "tw_parent")

    assert first["tokens"] == 7_700
    assert second["tokens"] == 0
    assert t.get_stats("tw_parent").prompt_tokens == 7_000


def test_the_snapshot_uses_the_single_existing_conversion():
    """快照不许是第二本账：字段与换算必须出自 `build_turn_metadata`。"""
    t = get_token_tracker()
    t.start_session("sn_parent")
    t.start_session("sn_child")
    t.add_tokens(session_id="sn_child", prompt_tokens=3_000, completion_tokens=300,
                 cache_hit=2_400, cache_miss=600)
    snap = settle_child_run("sn_child", "sn_parent")

    assert set(snap) == set(build_turn_metadata(_stats(prompt=3_000, completion=300,
                                                       cache_hit=2_400, cache_miss=600)))
    assert snap["prompt_tokens"] == 3_000 and snap["completion_tokens"] == 300


# ═════════════════════ 2. 子运行入口 ═════════════════════

an = importlib.import_module("app.langgraph_agent.nodes.agent_node")


def _resp(content="", tool_calls=None):
    return SimpleNamespace(content=content, finish_reason="stop",
                           tool_calls=tool_calls, reasoning_content="")


class _ScriptedLLM:
    """按脚本逐轮出话，并像真的 provider 那样把用量记到**当前会话**上。

    那一句"记到当前会话"是本文件的关键测试点：子运行必须在自己的
    运行上下文里跑，它的账才会落进子自己的簿、再由结算并回父。
    如果子共用父的上下文，钱会直接进父账 —— 数字照样对，但结算那次就是重复计数。
    """

    def __init__(self, script, delay=0.0):
        self._script = list(script)
        self.delay = delay
        self.calls = []

    async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kwargs):
        from app.llm.token_tracker import get_token_tracker

        self.calls.append(list(messages or []))
        if self.delay:
            await asyncio.sleep(self.delay)
        resp = self._script.pop(0) if self._script else _resp("收尾")
        if result is not None:
            result.fill(resp)
        get_token_tracker().add_tokens(prompt_tokens=4_000, completion_tokens=400,
                                       cache_hit=3_000, cache_miss=1_000)
        if resp.content:
            yield "#content" + resp.content

    async def chat(self, *args, **kwargs):
        return SimpleNamespace(content="")


def _spawn_script():
    return [
        _resp("先看一眼", [SimpleNamespace(id="sc1", name="__no_such_tool__", arguments={})]),
        _resp("这是子写出来的成品正文。"),
    ]


def test_one_shot_spawn_runs_in_its_own_session_and_settles(tmp_path, monkeypatch):
    """派一个子：它有自己那条事件流 + 血缘头，父的账里出现子的用量。"""
    from app.langgraph_agent.subagent import STATE_COMPLETED, run_subagent_once

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM(_spawn_script()))
    tracker = get_token_tracker()

    async def run_once():
        async with AgentRunContext(session_id="sess_spawn_p", project_path=tmp_path):
            parent_log = get_current_event_log()
            tracker.add_tokens(session_id="sess_spawn_p", prompt_tokens=100,
                               completion_tokens=10)
            parent_log.record_turn_start("派个子去写")
            # 这次调用正在跑：有 call 无 result（父侧那一格因此是 running）
            parent_log.record_tool_call("spawn_subagent", {"task": "写一段"}, call_id="call_sp")
            return parent_log, await run_subagent_once(
                "写一段开场", parent_log=parent_log, project_path=tmp_path,
                call_id="call_sp", model="deepseek-v4-flash",
            )

    parent_log, out = asyncio.run(run_once())

    assert out.state == STATE_COMPLETED
    assert out.delegation_depth == 1
    assert out.answer.startswith("这是子写出来的成品正文"), "结论取自子的投影，不是模型转述"
    assert out.counts.get("tool_calls", 0) >= 1, "子跑过的工具数要能报出来（父侧那一格显示它）"

    # 指针写在**父**的流里，且带的是发起它那次调用的凭据（父侧那一格据此归位）
    spawn = [e for e in parent_log.iter_events() if e["type"] == EventType.SUBAGENT_SPAWN]
    assert len(spawn) == 1, "一次委派在父的流里就留一条委派事件"
    data = spawn[0]["data"]
    assert set(data) == {"call_id", "turn", "step",
                         "child_session_id", "delegation_depth"}, (
        f"指针的格子不该多也不该少（尤其不该有子的结局）：{sorted(data)}"
    )
    assert data["call_id"] == "call_sp"
    assert data["child_session_id"] == out.child_session_id
    assert data["delegation_depth"] == 1
    assert data["turn"] == 1, "轮次坐标由事件流自持地盖章，不是谁传进来的"

    # 子的事件流：血缘头 + 它自己的那一轮
    child_file = tmp_path / ".novelai" / "agent" / "events" / f"{out.child_session_id}.jsonl"
    assert child_file.exists(), "子的过程必须落在它自己那条事实源里"
    head = next(iter(_lines(child_file)))
    assert head["type"] == EventType.SESSION_CREATED
    assert head["data"]["parent_session"] == "sess_spawn_p"
    assert head["data"]["delegation_depth"] == 1
    assert head["data"]["seed_length"] == 0, "one-shot 不继承父历史（那是 fork 的活）"

    # 钱：一次子运行两次 LLM 调用 = 8000/800，全部并进父会话
    parent = tracker.get_stats("sess_spawn_p")
    assert parent.prompt_tokens == 100 + 8_000
    assert out.metadata["tokens"] == 8_800, "快照是子那一份，不含父原有的"

    # 子**自己**那条 `assistant/message` 上挂的账，必须是子自己的簿（不是父的）。
    # 这一格是"下一轮的记性"：写错会话，子的下一轮看到自己花了父的钱，
    # 而父的面板上这一轮凭空多出两倍 —— 两处数字各自都还"看着合理"。
    from app.langgraph_agent.transcript import fold_session

    kid = fold_session(open_session_event_log(tmp_path, out.child_session_id))
    assert kid.turns[-1].metadata == out.metadata, (
        f"子写在自己流里的那份账与结算快照不是同一本：{kid.turns[-1].metadata}"
    )
    assert kid.turns[-1].metadata["prompt_tokens"] == 8_000


def test_the_child_stream_starts_with_the_task_it_was_given(tmp_path, monkeypatch):
    """子那条流必须以**委派词**开局，而且要赶在它开第一轮之前。

    投影的 `user_text` 只认 `chat/message(user)`（`turn/start` 那格带的话术是给恢复用的）。
    实测过一次真实委派：子那一轮的 `user_text` 是空串 —— 整条流里没有一条用户消息，
    于是"展开看它在做什么"变成"看一段没有上文的独白"，点进子会话更是什么都对不上。
    """
    from app.langgraph_agent.subagent import run_subagent_once
    from app.langgraph_agent.transcript import fold_session

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM(_spawn_script()))
    task = "通读第1到第3章，列出还没收的伏笔"

    async def run_once():
        async with AgentRunContext(session_id="sess_task_p", project_path=tmp_path):
            parent_log = get_current_event_log()
            parent_log.record_turn_start("派个子去列伏笔")
            return parent_log, await run_subagent_once(
                task, parent_log=parent_log, project_path=tmp_path, call_id="c1")

    parent_log, out = asyncio.run(run_once())

    kid_log = open_session_event_log(tmp_path, out.child_session_id)
    kid = fold_session(kid_log)
    assert kid.turns[0].user_text == task, "子那一轮得说得出自己领到了什么活"
    # v5.2 之前这条查的是 `unattached_user_message` 诊断；悬句现在是一等字段，
    # 查它才等价——留着按 kind 找的那句，它就永远为真，等于什么都没查（空转的判据）。
    assert kid.unclaimed_user_messages == (), (
        f"派给子的事排在轮次后面了，那句话没人接住：{kid.unclaimed_user_messages}"
    )

    # 跨轮上下文与 `/history` 吃的是同一份事实源，那边也得有这条消息
    conversation = kid_log.conversation()
    assert conversation[0]["role"] == "user" and conversation[0]["content"] == task

    # 但绝不许落进父的那条流：父子可能在不同的作品上，而父下一轮会看见
    # "自己给自己下了个命令" —— 那是一句假话，作者没说过它
    assert task not in [m["content"] for m in parent_log.conversation()], \
        "委派词写进了父的对话流"


def test_spawn_does_not_close_the_parents_live_turn(tmp_path, monkeypatch):
    """派子**不许**把父还在跑的那一轮关掉。

    这条盯的是一个很容易踩的写法：`open_session_event_log(父)` 打开时会跑崩溃修复，
    而父此刻正处在轮次中间（最后一条事件就是这次 spawn 的 tool/call）—— 修复会给它
    补 closer 并写一条 `turn/end`。父于是"结束"在自己还在跑的时候，
    而这件事在 UI 上表现为"这一轮突然断了"，在现场查不出是谁写的。
    """
    from app.langgraph_agent.subagent import run_subagent_once

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM(_spawn_script()))

    async def run_once():
        async with AgentRunContext(session_id="sess_noclose", project_path=tmp_path):
            log = get_current_event_log()
            log.record_turn_start("派个子")
            log.record_tool_call("spawn_subagent", {"task": "写"}, call_id="c1")
            out = await run_subagent_once("写", parent_log=log, project_path=tmp_path)
            return log.read_all(), out

    events, out = asyncio.run(run_once())
    types = [e["type"] for e in events]
    assert EventType.TURN_END not in types, f"父的活轮被关掉了：{types}"
    assert EventType.TOOL_RESULT not in types, (
        "没跑完的调用不许被合成收尾 —— 那正是这次委派在跑的那一条"
    )
    assert types.count(EventType.TOOL_CALL) == 1, "父的事件流这次只多了一条派发，没有别的"


def test_spawn_child_failure_is_an_outcome_not_an_exception(tmp_path, monkeypatch):
    """子失败是委派的一种**结局**，不是异常 —— 而且判据来自子的 `turn/end`，不靠它抛。

    `agent_node` 自己会吞掉 LLM 异常并写一条 `turn/end(status=failed)`，
    所以子运行"正常返回"了却是失败的。结论必须从子的投影里读（`last.status`），
    而不是从异常或文本前缀猜 —— 后者就是把结论重新变成散文解析。
    """
    from app.langgraph_agent.subagent import STATE_FAILED, run_subagent_once

    class _Boom:
        async def stream_chat_with_tools(self, messages=None, **kwargs):
            raise RuntimeError("上游 400：消息链不合法")
            yield  # pragma: no cover

        async def chat(self, *args, **kwargs):
            return SimpleNamespace(content="")

    monkeypatch.setattr(an, "get_llm_provider", lambda model: _Boom())

    async def run_once():
        async with AgentRunContext(session_id="sess_boom", project_path=tmp_path):
            log = get_current_event_log()
            return await run_subagent_once("写", parent_log=log, project_path=tmp_path)

    out = asyncio.run(run_once())
    assert out.state == STATE_FAILED
    assert out.ok is False
    assert "400" in out.answer, "子自己说出来的失败原因要能带回去（不是父编的）"
    assert "failed" in out.error
    # 子的账仍然走完了结算（这次冒牌 provider 没记用量，所以是 0）——
    # 关键是"失败也要结"，否则每一次失败的委派都在偷偷花钱而父看不见
    assert out.metadata["tokens"] == 0
    assert f"【子运行 {out.child_session_id} · failed】" in out.to_tool_message()


def test_spawn_timeout_cancels_the_child_and_says_so(tmp_path, monkeypatch):
    """时间闸到点：子被取消、状态是 timeout，而不是把父吊死在那里。"""
    from app.langgraph_agent.subagent import STATE_TIMEOUT, run_subagent_once

    monkeypatch.setattr(an, "get_llm_provider",
                        lambda model: _ScriptedLLM(_spawn_script(), delay=30))

    async def run_once():
        async with AgentRunContext(session_id="sess_slow", project_path=tmp_path):
            log = get_current_event_log()
            return await run_subagent_once("写很长", parent_log=log, project_path=tmp_path,
                                           timeout_s=0.2)

    out = asyncio.run(run_once())
    assert out.state == STATE_TIMEOUT
    assert "0.2" in out.error


def test_spawn_refuses_when_the_lineage_gate_says_no(tmp_path):
    """血缘闸在派子这条路上同样有效，而且拒在开文件之前。"""
    from app.langgraph_agent.event_log import SessionEventLog
    from app.langgraph_agent.subagent import run_subagent_once

    deep = SessionEventLog(tmp_path / "events" / "deep.jsonl", "deep")
    deep.record_session_created(parent_session="x", delegation_depth=MAX_DELEGATION_DEPTH)

    async def run_once():
        return await run_subagent_once("写", parent_log=deep, project_path=tmp_path)

    with pytest.raises(ValueError, match="深度"):
        asyncio.run(run_once())
    assert not list((tmp_path / "events").glob("deep_sub_*")), "拒绝之后不留半截子会话"


def test_run_without_a_parent_log_is_refused(tmp_path):
    """不在任何运行上下文里就无法委派：不许去开一个假的父事件流。"""
    from app.langgraph_agent.subagent import run_subagent_once

    async def run_once():
        return await run_subagent_once("写", parent_log=None, project_path=tmp_path)

    with pytest.raises(ValueError, match="事件流"):
        asyncio.run(run_once())


def test_the_outcome_text_points_at_the_child_process(tmp_path):
    """回传给模型的文本只带结论 + 一个可查的坐标。

    当初否决委派的第一条理由是"蒸馏回传丢掉中间步骤"。现在中间步骤在子的
    事实源里完整地留着（聚合读 = 对子会话调同一个 fold），回传的文本因此
    可以只给结论 —— 这条测试钉的就是"丢了体积、没丢依据"这件事仍然成立。
    """
    from app.langgraph_agent.subagent import SubagentOutcome

    out = SubagentOutcome(
        child_session_id="sess_p_sub_abcd1234", delegation_depth=1, state="completed",
        answer="开场写完了，埋了钩子。",
        counts={"tool_calls": 7, "notices": 1},
        metadata={"tokens": 51_000, "cost_rmb": 0.1234},
    )
    msg = out.to_tool_message()
    assert out.child_session_id in msg, "模型/作者要能顺着这个 id 去读子的全程"
    assert "开场写完了" in msg
    assert "7 次工具" in msg and "51000 tokens" in msg
    # 不把子的中间步骤塞进消息链：那正是父上下文会被打下来的地方
    assert "读了" not in msg and "步骤" not in msg.split("次工具")[0]


def test_parent_task_cancelled_stops_the_child_and_still_settles(tmp_path, monkeypatch):
    """直接把父那条协程 cancel 掉（**不**经过取消树）：子要跟着停，账要照结。

    生产路径上取消走 `manager.cancel()`，它会级联到子的 task（`test_cancellation_tree`
    钉着）。但那是"树知道"的那条路；派子这一层自己 `create_task` 出来的东西，
    在父被就地取消时没人替它收尾 —— 于是它继续写完一整章，而结果已经没有一个读者。
    """
    import app.llm.token_tracker as tt
    from app.langgraph_agent.subagent import run_subagent_once

    llm = _ScriptedLLM(_spawn_script(), delay=0.2)
    monkeypatch.setattr(an, "get_llm_provider", lambda model: llm)
    settled = []
    real = tt.settle_child_run
    monkeypatch.setattr(tt, "settle_child_run", lambda c, p, m=None: (
        settled.append((c, p)), real(c, p, m))[1])

    async def run_once():
        async with AgentRunContext(session_id="sess_ptcanc", project_path=tmp_path):
            log = get_current_event_log()
            box = {}

            async def spawn():
                try:
                    box["out"] = await run_subagent_once(
                        "写", parent_log=log, project_path=tmp_path)
                except asyncio.CancelledError:
                    box["cancelled"] = True
                    raise

            task = asyncio.create_task(spawn())
            await asyncio.sleep(0.05)
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            await asyncio.sleep(0.6)     # 给"没被收掉的子"足够时间跑完第二轮
            return box, llm

    box, llm = asyncio.run(run_once())
    assert box.get("cancelled"), "取消要如实上抛，不许吞成一次正常返回"
    assert len(llm.calls) == 1, f"子还在跑：它又发了 {len(llm.calls) - 1} 次请求，结果已无人读"
    assert settled and settled[0][1] == "sess_ptcanc", "钱已经花了，取消这条出口也得结回父账"


def _lines(path: Path):
    return [__import__("json").loads(x) for x in
            path.read_text(encoding="utf-8").splitlines() if x.strip()]
