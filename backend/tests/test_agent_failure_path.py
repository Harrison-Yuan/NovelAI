"""Agent 失败路径回归测试

对应 2026-08-31 线上事故：agent 在第 3 轮推送「【阶段结论】…开始精准修复。」之后
整个任务静默结束——没有报错、没有结果、看不出修没修完。日志里那次运行真实执行了
edit_file（修复开始了），随后一轮 LLM 请求被 DeepSeek 拒 400，而三层故障把这件事
伪装成了正常收尾。逐环上锁：

1. provider 层：流式请求撞 4xx 时必须先 aread() 再 raise_for_status()。
   stream=True 的响应体是惰性的，交出去的 response 读不出正文，
   而 DeepSeek 只把失败原因写在那段正文里——唯一的根因证据就此销毁。
2. 节点层：取证失败不得带走故障处理。agent_node 必须仍然推送失败提示、
   记录 turn 收尾、返回 status=failed，异常不许冒泡。
3. 消息链层：工具失败反思注入为 user。曾用 assistant，会把链尾留成
   assistant 预填轮次；两次 400 的样本与此严格同构
   （有工具失败 → 注入 N 条 assistant → 下一轮 400；无失败的对照样本无反思、无 400）。
"""
import sys
import asyncio
from types import SimpleNamespace

sys.path.insert(0, '.')

import httpx
import pytest
from httpx._content import AsyncIteratorByteStream

from app.langgraph_agent.run_context import AgentRunContext
from app.langgraph_agent.sse.service import get_sse_queue
from app.langgraph_agent.state import create_initial_state, NovelContext
from app.llm.deepseek import DeepSeekProvider

# nodes/__init__ 里 `from .agent_node import agent_node` 把包属性重绑成了函数，
# 于是 `import ... .agent_node as an` 和 `from ... import agent_node` 都拿不到模块。
# monkeypatch 需要模块对象本身，只能走 sys.modules。
import importlib

an = importlib.import_module("app.langgraph_agent.nodes.agent_node")


ERROR_BODY = '{"error":{"message":"Invalid request: prefill not allowed"}}'


def _unreadable_400(request=None):
    """真实形状的流式 4xx 响应：未 aread() 前取 .text 抛 ResponseNotRead"""
    async def gen():
        yield ERROR_BODY.encode("utf-8")

    return httpx.Response(400, stream=AsyncIteratorByteStream(gen()))


def _status_error():
    req = httpx.Request("POST", "https://api.deepseek.com/v1/chat/completions")
    return httpx.HTTPStatusError(
        "Client error '400 Bad Request'", request=req, response=_unreadable_400(req)
    )


def _resp(content="", tool_calls=None):
    return SimpleNamespace(
        content=content,
        finish_reason="stop",
        tool_calls=tool_calls,
        reasoning_content="",
    )


def _state(text):
    return create_initial_state(
        user_input=text, user_id="u", session_id="sess_fail",
        context=NovelContext(user_id="u"),
    )


def _drain(queue):
    out = []
    while queue is not None and not queue.empty():
        out.append(queue.get_nowait())
    return "".join(out)


# ═════════════ 1. 流式 4xx 的响应体必须可读（provider 层） ═════════════

def test_stream_4xx_error_body_is_readable(monkeypatch):
    """400 抛出时 response.text 要能取出错误体（修复前这里自己抛 ResponseNotRead）"""
    real_client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: _unreadable_400(request))

    def _factory(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _factory)
    provider = DeepSeekProvider(api_key="k")

    async def drain():
        async for _ in provider.stream_chat_with_tools(
            messages=[{"role": "user", "content": "写"}], tools=None
        ):
            pass

    with pytest.raises(httpx.HTTPStatusError) as ei:
        asyncio.run(drain())

    assert "prefill not allowed" in ei.value.response.text


# ═════════════ 2. 取证失败不得带走故障处理（节点层） ═════════════

class _RaisingLLM:
    """stream_chat_with_tools 建立流时就收到 400"""

    def __init__(self, exc):
        self._exc = exc

    async def stream_chat_with_tools(self, messages=None, tools=None, **kwargs):
        raise self._exc
        yield  # pragma: no cover —— 使本函数成为 async generator

    async def chat(self, *args, **kwargs):  # 兜底：任何补总结调用都不产出
        return SimpleNamespace(content="")


def test_agent_node_reports_failure_even_when_error_body_unreadable(monkeypatch, tmp_path):
    """响应体读不出来时，仍必须推送失败提示并返回 status=failed

    修复前的行为：logger.error 里取 e.response.text 抛 ResponseNotRead，
    把整个 except 打断——提示没推、turn 没收尾、异常冒泡，用户只看到停住。
    """
    monkeypatch.setattr(an, "get_llm_provider", lambda model: _RaisingLLM(_status_error()))

    async def run_once():
        async with AgentRunContext(session_id="sess_fail", project_path=tmp_path):
            result = await an.agent_node(_state("继续修第3章"), None)
            return result, _drain(get_sse_queue())

    result, pushed = asyncio.run(run_once())

    assert result["core"]["status"] == "failed", "异常必须被收敛成 failed 返回"
    assert "处理失败" in pushed, "用户必须看到失败提示（事故现场是静默结束）"


# ═════════════ 3. 工具失败反思的角色（消息链层） ═════════════

class _ScriptedLLM:
    """按脚本逐轮返回响应，并记录每次收到的消息链（用于断言链尾）"""

    def __init__(self, script):
        self._script = list(script)
        self.calls = []

    async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kwargs):
        self.calls.append(list(messages or []))
        resp = self._script.pop(0) if self._script else _resp(content="收尾")
        if result is not None:
            result.fill(resp)
        if resp.content:
            yield "#content" + resp.content

    async def chat(self, *args, **kwargs):
        return SimpleNamespace(content="")


def test_tool_failure_reflection_is_not_appended_as_assistant(monkeypatch, tmp_path):
    """失败反思不能把消息链尾留成 assistant（DeepSeek 视作预填轮次 → 400）

    用一个必然失败的工具调用触发反思：不存在的工具名 → execute_tool 返回
    "错误: 工具 ... 不存在" → 命中失败分支 → 注入反思。
    """
    llm = _ScriptedLLM([
        _resp("【阶段结论】探测一轮", [
            SimpleNamespace(id="call_1", name="__no_such_tool__", arguments={})
        ]),
        _resp("收尾"),
    ])
    monkeypatch.setattr(an, "get_llm_provider", lambda model: llm)

    async def run_once():
        async with AgentRunContext(session_id="sess_fail", project_path=tmp_path):
            await an.agent_node(_state("继续修第3章"), None)

    asyncio.run(run_once())

    assert len(llm.calls) == 2, "脚本应恰好驱动两轮 LLM 调用"
    tail = llm.calls[1][-1]
    assert tail["role"] != "assistant", "链尾是 assistant 会被 DeepSeek 当预填轮次拒绝"
    assert tail["role"] == "user"
    assert tail["content"].startswith("⚠️[reflection]"), "反思信号形态保持不变（便于日志识别）"


# ═════════════ 4. 错误事件必须真的流出（runtime 层） ═════════════

class _BoomRuntimeLLM:
    """agent_node 冒牌货：先推一句正常内容，再抛异常（复现 400 冒泡到 runtime）"""

    async def _fake_agent_node(self, state, runtime):  # noqa: ARG002
        from app.langgraph_agent.sse import push_content

        # 不传轮次坐标：那由事件流自己盖章（push_content 已不接受调用方转述）
        await push_content("已经开始修了")
        raise RuntimeError("Client error '400 Bad Request'")


def test_runtime_emits_error_event_after_consumer_stopped(monkeypatch):
    """排空循环已经 break 时，push_error 之后必须再排空一次

    修复前：runtime 的消费循环在 agent_task 完成那刻就 break，随后的 push_error
    只进队列不出流，前端拿到的是"最后一条正常内容 + 结束"，看不到任何失败原因。
    """
    import app.langgraph_agent.runtime as rt

    boom = _BoomRuntimeLLM()
    monkeypatch.setattr(rt, "agent_node", boom._fake_agent_node)

    async def collect():
        out = []
        async for msg in rt.AgentRuntime().run(
            user_input="继续修第3章",
            session_id="sess_runtime_fail",
            context_data={},
            user_id="u",
        ):
            out.append(msg)
        return "".join(out)

    stream = asyncio.run(collect())

    assert "已经开始修了" in stream
    assert "执行失败" in stream, "失败原因必须出现在流里（事故现场是静默结束）"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
