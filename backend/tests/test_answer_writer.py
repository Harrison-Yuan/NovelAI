"""谁写 assistant/message —— 「答案是运行的产物，不是 SSE 帧的副产品」。

重构前这条消息由 `ws_agent.sse_event_generator` 在流结束后**反推**出来：
逐帧解析 SSE，把带 round 的 content chunk 拼成"每轮阶段回复"，再取
"最后一个非空的轮次"当最终回复，顺手把 thought 拼进 logs、把 called_tools 拼进
reasoning_steps。那是全仓第四份过程折叠，也是唯一一份由传输层替业务层记账的 ——
它的正确性依赖推送时机、`round` 缺省值（前端 `?? 0` / 后端 `or 1`，同一个字段
两套解释，就是 P2），以及"模型这轮有没有把话说完"。

现在写入方是产生答案的人：`agent_node`。这组测试钉住切换后的四个约束：
1. 一次运行恰好落一条 `assistant/message`，内容等于本轮交付，且排在 `turn/end` 前；
2. 失败轮同样要落（半段正文 + 失败原因），否则下一轮的模型不记得自己失败过；
3. token / 成本只有一处换算（`build_turn_metadata`），传输层不再手算；
4. 传输层源码里再也折不出第二份过程（源码级封条）。

规格见 docs/transcript-projection.md §9（"删 collected_events 折叠"）。
"""
import asyncio
import ast
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, '.')

import pytest
import importlib

import app.api.endpoints.ws_agent as wa
from app.langgraph_agent.event_log import open_session_event_log
from app.langgraph_agent.run_context import AgentRunContext
from app.langgraph_agent.state import NovelContext, create_initial_state

# nodes/__init__ 把 `agent_node` 这个名字重绑成了函数，只能走 sys.modules 拿模块
an = importlib.import_module("app.langgraph_agent.nodes.agent_node")

SESSION = "sess_answer"
META_KEYS = {"tokens", "prompt_tokens", "completion_tokens", "cache_hit_rate",
             "tokens_saved", "context_estimated", "cost_rmb"}


def _resp(content="", tool_calls=None, finish_reason="stop"):
    return SimpleNamespace(
        content=content,
        finish_reason=finish_reason,
        tool_calls=tool_calls,
        reasoning_content="",
    )


class _ScriptedLLM:
    """按脚本逐轮返回响应；脚本项是 Exception 时该轮直接抛错。"""

    def __init__(self, script):
        self._script = list(script)
        self.calls = []

    async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kwargs):
        self.calls.append(list(messages or []))
        resp = self._script.pop(0) if self._script else _resp(content="收尾")
        if isinstance(resp, Exception):
            raise resp
        if result is not None:
            result.fill(resp)
        if resp.content:
            yield "#content" + resp.content

    async def chat(self, *args, **kwargs):
        return SimpleNamespace(content="")


def _state(text, session=SESSION):
    return create_initial_state(
        user_input=text, user_id="u", session_id=session,
        context=NovelContext(user_id="u"),
    )


def _run_agent(monkeypatch, tmp_path, script, user_text="帮我改第3章", session=SESSION):
    """跑一次真 agent_node（临时作品目录 + 真事件流），返回 (图状态, 事件列表)"""
    monkeypatch.setattr(an, "get_llm_provider", lambda model: _ScriptedLLM(script))

    async def go():
        async with AgentRunContext(session_id=session, project_path=tmp_path) as ctx:
            result = await an.agent_node(_state(user_text, session), None)
            return result, ctx.event_log.read_all()

    return asyncio.run(go())


def _by_type(events, etype):
    return [e for e in events if e["type"] == etype]


# ═════════════ 1. 正常轮：答案由产生它的人写 ═════════════

def test_agent_node_records_the_answer_it_delivered(monkeypatch, tmp_path):
    _events = _run_agent(monkeypatch, tmp_path, [_resp("第3章已改好，节奏收紧了两段。")])[1]

    msgs = _by_type(_events, "assistant/message")
    assert len(msgs) == 1, f"一次运行应恰好交付一条 assistant/message，实得 {len(msgs)}"
    assert msgs[0]["data"]["content"] == "第3章已改好，节奏收紧了两段。"

    ends = _by_type(_events, "turn/end")
    assert len(ends) == 1
    # 顺序有意义：turn/end 是闭合事件，闭合之后再冒出一条本轮消息，
    # 时间线上就成了"轮次结束了 agent 又说话了"。
    assert msgs[0]["seq"] < ends[0]["seq"], "assistant/message 必须落在 turn/end 之前"


def test_assistant_message_carries_the_turn_metadata(monkeypatch, tmp_path):
    events = _run_agent(monkeypatch, tmp_path, [_resp("改好了。")])[1]
    meta = _by_type(events, "assistant/message")[0]["data"].get("metadata")
    assert isinstance(meta, dict), "本轮 token / 成本记账必须跟着答案落盘"
    assert META_KEYS <= set(meta)


def test_answer_lane_is_not_a_transcription_of_the_tool_events(monkeypatch, tmp_path):
    """答案就是模型那段正文，不是"工具跑了什么"的拼贴。

    这条挡的是一个很有诱惑力的"顺手优化"：既然 done 车道已经知道调了哪些工具，
    那让 assistant/message 也写成"我调了 read_file、edit_file"岂不是省事？
    省事不了 —— 那是 §4.2 那条原则的反向违反：模型自己那份叙述必须原样留着，
    它是作者读到的"回答"，工具事实另有车道。
    """
    answer = "第3章的衔接我收紧了两处，其余保持原样。"
    events = _run_agent(monkeypatch, tmp_path, [
        _resp("先看一眼原文", [SimpleNamespace(id="c1", name="__no_such_tool__", arguments={})]),
        _resp(answer),
    ])[1]
    msgs = _by_type(events, "assistant/message")
    assert len(msgs) == 1
    assert msgs[0]["data"]["content"] == answer, (
        "过渡语（" + "先看一眼原文" + "）属于过程车道，不该混进交付的答案里"
    )


# ═════════════ 2. 失败轮：半段正文也不能丢 ═════════════

def test_failed_turn_records_partial_prose_together_with_the_reason(monkeypatch, tmp_path):
    """第一轮说了半句 + 调了个工具，第二轮 LLM 直接炸 —— 本轮答案仍要完整落盘。

    重构前这里落的是"从 SSE 帧里拼出来的最后一段正文"，失败原因只在 notice 车道，
    于是下一轮恢复上下文时，模型只记得自己说过半句，不记得这轮已经失败。
    """
    boom = RuntimeError("Client error '400 Bad Request'")
    events = _run_agent(monkeypatch, tmp_path, [
        _resp("我先看一眼第3章的问题在哪", [
            SimpleNamespace(id="call_1", name="__no_such_tool__", arguments={})
        ]),
        boom,
    ])[1]

    msgs = _by_type(events, "assistant/message")
    assert len(msgs) == 1, "失败轮同样只交付一条答案"
    answer = msgs[0]["data"]["content"]
    assert "我先看一眼第3章" in answer, "已经流出去的半段正文不能凭空消失"
    assert "处理失败" in answer, "失败原因必须进答案 —— 下一轮得知道自己失败过"

    ends = _by_type(events, "turn/end")
    assert ends[0]["data"]["status"] == "failed"
    assert ends[0]["data"]["final_output"] == answer, (
        "turn/end 与 assistant/message 说的是同一件事，不允许两份不同口径"
    )


def test_state_returned_matches_the_recorded_answer(monkeypatch, tmp_path):
    """图状态里的 final_output 与事件流里那条答案必须同源（一处算，两处读）"""
    boom = RuntimeError("Client error '400 Bad Request'")
    result, events = _run_agent(monkeypatch, tmp_path, [
        _resp("先读一章", [SimpleNamespace(id="c1", name="__no_such_tool__", arguments={})]),
        boom,
    ])

    answer = _by_type(events, "assistant/message")[0]["data"]["content"]
    assert result["core"]["final_output"] == answer
    assert result["core"]["status"] == "failed"


def test_cancelled_turn_keeps_what_was_streamed_and_is_not_called_completed(
    monkeypatch, tmp_path
):
    """作者叫停之后：说过的话留在事实源里，而这轮绝不写 completed（P9 的解）。

    两半各对应一种真实的坏法：
    - 不留正文 → 刷新后那段逐字流出去的文字凭空消失，事件流里查无此言；
    - 写 completed → 投影上一切正常，只是没交付，下一轮模型也以为自己说完了。
    """
    from app.langgraph_agent.cancellation_manager import get_cancellation_manager

    mgr = get_cancellation_manager()
    sid = "sess_cancel"
    mgr.create_token(sid)
    mgr.cancel(sid, reason="test")
    try:
        _result, events = _run_agent(
            monkeypatch, tmp_path, [_resp("这一段是叫停前已经流出去的正文")], session=sid
        )
    finally:
        mgr.cleanup(sid)

    ends = _by_type(events, "turn/end")
    assert ends[0]["data"]["status"] == "interrupted"
    msgs = _by_type(events, "assistant/message")
    assert len(msgs) == 1
    assert "已经流出去的正文" in msgs[0]["data"]["content"], (
        "取消前逐字显示给作者的内容必须留在事件流里"
    )


# ═════════════ 3. 记账只有一处换算 ═════════════

def test_build_turn_metadata_is_the_single_conversion():
    from app.llm.token_tracker import SessionTokenStats, build_turn_metadata

    stats = SessionTokenStats()
    stats.add(prompt_tokens=10_000, completion_tokens=2_000, cache_hit=8_000, cache_miss=2_000)
    meta = build_turn_metadata(stats)
    assert meta["tokens"] == 12_000
    assert meta["cache_hit_rate"] == pytest.approx(80.0)
    assert meta["tokens_saved"] == int(8_000 * 0.9)
    assert set(META_KEYS) == set(meta), "记账字段增删要同时过前端 stats 契约，别偷偷改"
    assert meta["cost_rmb"] == stats.cost_rmb(None)


def test_unreported_cache_miss_is_not_billed_as_free():
    """cache_miss 不上报时按 `prompt - cache_hit` 兜底 —— 否则最贵的一档记成免费。

    这段兜底原先只存在于 ws_agent 的手算里，成本闸走的是另一条路，于是
    "面板显示的成本"与"熔断依据的成本"是两本账。合到一处之后这条测试才谈得上成立。
    """
    from app.llm.token_tracker import SessionTokenStats

    stats = SessionTokenStats()
    stats.add(prompt_tokens=10_000, completion_tokens=0, cache_hit=4_000)  # cache_miss 漏报
    assert stats.unhit_input_tokens == 6_000

    reported = SessionTokenStats()
    reported.add(prompt_tokens=10_000, completion_tokens=0,
                 cache_hit=4_000, cache_miss=6_000)
    assert stats.cost_rmb() == reported.cost_rmb(), (
        "漏报时算出的成本必须与如实上报同价 —— 否则面板显示的成本低于实际掏的钱"
    )


# ═════════════ 4. 传输层的源码封条 ═════════════

class _Recorder:
    """替掉模块 logger：本文件要断言"被忽略的东西必须留下声音"。

    为什么不用 caplog：本项目的 logger 来自 `logging_config.get_logger`，
    它不经过 pytest 的 root handler 捕获（caplog.text 恒空），
    而这条测试要钉的恰恰是"有没有喊出声"，那就自己接住。
    """

    def __init__(self):
        self.warnings = []

    def warning(self, msg, *a, **k):
        self.warnings.append(str(msg))

    def debug(self, *a, **k):
        pass

    def info(self, *a, **k):
        pass

    def error(self, *a, **k):
        pass


def _role_of(call: ast.Call):
    """取 `save_chat_message(sid, {"role": ...})` 里那个 role 字面量"""
    if len(call.args) < 2 or not isinstance(call.args[1], ast.Dict):
        return None
    for key, val in zip(call.args[1].keys, call.args[1].values):
        if (isinstance(key, ast.Constant) and key.value == "role"
                and isinstance(val, ast.Constant)):
            return val.value
    return None


def test_transport_layer_no_longer_folds_the_process():
    """ws_agent 里不许再出现"把 SSE 折成过程再落盘"的任何一件工具。

    行为测试挡不住"过两个月再加回去一行"，所以扫源码。走 AST 而不是全文文本：
    注释里出现 `reasoning_steps` 是**讲解**（"这里曾经有过它"），
    文本扫描会把讲解也判成违规 —— 那种测试第一次被人读到就会被改掉，然后失效。
    - 标识符封条：那份折叠的容器、它的产物、手算的记账函数；
    - 写入方封条：传输层只写 user 消息，assistant 那笔归 agent_node。
    """
    tree = ast.parse(Path(wa.__file__).read_text(encoding="utf-8"))
    dump = ast.dump(tree)
    for banned in ("reasoning_steps", "collected_events", "estimate_cost_rmb",
                   "build_turn_metadata"):
        assert banned not in dump, f"传输层又长出了过程折叠：{banned}"

    # 记账也不许从这一层出发：换算只有一处（agent_node 写 assistant/message 时调），
    # 传输层再算一遍就是第二本账 —— 数字对不上时没人能判断哪本是真的。
    stats_kwargs = [
        node.lineno for node in ast.walk(tree)
        if isinstance(node, ast.keyword) and node.arg in ("stats", "stats_data")
    ]
    assert not stats_kwargs, f"传输层又在推记账帧：行 {stats_kwargs}"

    saved_roles = [
        _role_of(node) for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "save_chat_message"
    ]
    assert "assistant" not in saved_roles, "assistant 消息的写入方是 agent_node，不是传输层"
    assert "user" in saved_roles, "user 消息仍由传输层写（它记录的是「这句话到达过」）"


def test_transport_failure_arrives_as_a_diagnostic_not_as_an_answer(monkeypatch):
    """流自己被截断时，前端该听见"这条流断了"，不是"助手答了一句 ❌…"。

    旧实现在这里发的是 `content(is_final=True, content="❌ ...")`：
    作者看见的是助手说了一句报错，而 DONE 之后那句还会被当作最终回复。
    这与 agent_node 里那句 `❌ 处理失败` 走 notice 是同一件事的两侧 ——
    说话人不同（一个是模型，一个是传输层），所以车道也必须不同。
    """
    import json

    class _Boom:
        async def run(self, user_input, session_id, context_data, user_id):
            yield 'event: done\ndata: {"type": "done"}\n\n'
            raise RuntimeError("LLM 400 bad request")

    import app.langgraph_agent.runtime as rt
    monkeypatch.setattr(rt, "get_runtime", lambda: _Boom())
    monkeypatch.setattr(
        wa.project_context, "save_chat_message", lambda sid, msg: None
    )

    async def go():
        return [m async for m in wa.sse_event_generator(
            user_input="会炸的一条", user_id="1", session_id="sess_abort",
            context_data={}, db=None,
        )]

    frames = asyncio.run(go())
    body = "\n".join(frames)
    assert "LLM 400" in body, "失败原因必须到达前端，不能只留在服务端日志里"

    diag_frames = [f for f in frames if f.startswith("event: process")]
    assert diag_frames, "传输层失败该以投影 diagnostic 的形式出流"
    patch = json.loads(diag_frames[0].split("data: ", 1)[1])["patch"]
    assert patch["turn"] is None, "这条讲的是流本身，不属于任何一轮 —— 不该长出空轮卡"
    assert [d["kind"] for d in patch["diagnostics"]] == ["stream_aborted"]

    assert not [f for f in frames if f.startswith("event: content")], (
        "报错不许再从正文通道出来（那是 P8 换个 caller 复发）"
    )
    assert any(f.startswith("event: done") for f in frames[-2:]), (
        "失败收尾仍要 DONE：不发它，界面会一直停在「正在生成」"
    )


def test_save_chat_message_refuses_process_attachments(monkeypatch, tmp_path):
    """`save_chat_message` 的白名单：只认 role/content/timestamp/metadata。

    `logs` 与 `reasoning_steps` 当年就是从"调用方想塞什么就塞什么"那条透传
    一路漏进事实源的；关掉透传之后，再想塞副本必须先过这条测试 —— 而且**不能静默**。
    """
    import app.services.project.project_context as pc_mod

    recorder = _Recorder()
    monkeypatch.setattr(pc_mod, "logger", recorder)
    monkeypatch.setattr(pc_mod.project_context, "_current_project_path", tmp_path)
    pc_mod.project_context.save_chat_message(SESSION, {
        "role": "assistant",
        "content": "正文",
        "logs": [{"log_type": "thought", "content": "偷渡"}],
        "reasoning_steps": [{"round": 1, "thought": "偷渡"}],
    })

    events = open_session_event_log(tmp_path, SESSION).read_all()
    msg = _by_type(events, "assistant/message")[0]["data"]
    assert "logs" not in msg and "reasoning_steps" not in msg
    assert json.dumps(msg, ensure_ascii=False).count("偷渡") == 0
    loud = " ".join(recorder.warnings)
    assert "reasoning_steps" in loud and "logs" in loud, "被忽略的附件必须喊出来"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
