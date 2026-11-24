"""LLM Seam 层测试（任务2：Definition/Provider/Consumer 分离）

验证：
1. factory Provider 注册表：register_provider / get_provider_class / 未注册报错
2. get_llm_provider 按注册表创建实例（不再 if-else 硬编码）
3. _finalize_response 统一后处理管道：净化 + token 记账 + 事件流埋点
4. 能力声明（supports_tools / supports_reasoning / supports_prefix_cache）
5. 新 Provider 注册即用（Seam 可扩展性）
"""
import sys
import asyncio
import json
import tempfile
from pathlib import Path

sys.path.insert(0, '.')

from app.llm.base import LLMProvider, LLMResponse
from app.llm import factory
from app.langgraph_agent.event_log import (
    SessionEventLog, EventType, set_current_event_log,
)


# ═══════════════════════ 1. Provider 注册表 ═══════════════════════

def test_register_and_get_provider_class():
    """注册表：register_provider 后可按名称获取类"""
    class _Dummy(LLMProvider):
        async def chat(self, messages, temperature=0.7, max_tokens=1000, **kwargs):
            return LLMResponse(content="ok")
        async def stream_chat(self, messages, temperature=0.7, max_tokens=1000, **kwargs):
            yield "ok"

    factory.register_provider("dummy", _Dummy)
    assert factory.get_provider_class("dummy") is _Dummy


def test_get_unregistered_provider_raises():
    """注册表：未注册的 Provider 抛 ValueError（不再 if-else 静默失败）"""
    try:
        factory.get_provider_class("not-exists-provider")
        assert False, "应抛出 ValueError"
    except ValueError as e:
        assert "未注册" in str(e)


def test_builtin_providers_registered():
    """内建 Provider 启动即注册：deepseek / openai"""
    assert factory.get_provider_class("deepseek").__name__ == "DeepSeekProvider"
    assert factory.get_provider_class("openai").__name__ == "OpenAIProvider"


# ═══════════════════════ 2. 统一后处理管道 ═══════════════════════

def test_finalize_response_cleans_content():
    """统一管道：虚构 XML / 思考标签 / 无意义开头被净化"""
    from app.llm.deepseek import DeepSeekProvider
    provider = DeepSeekProvider(api_key="k", model="deepseek-v4-flash")

    resp = provider._finalize_response(
        messages=[{"role": "user", "content": "hi"}],
        content='好的，让我看看。\n<tool_calls><invoke name="read_file"><parameter name="file_path" string="true">x.md</parameter></invoke></tool_calls>\n<thinking>先读文件</thinking>正文',
        finish_reason="stop",
        tools=[],
    )
    assert "<tool_calls>" not in resp.content
    assert "<thinking>" not in resp.content
    assert not resp.content.startswith("好的")
    assert "正文" in resp.content


def test_finalize_response_records_usage():
    """统一管道：usage 传递给 LLMResponse（token 记账由 token_tracker 处理）"""
    from app.llm.deepseek import DeepSeekProvider
    provider = DeepSeekProvider(api_key="k", model="deepseek-v4-flash")

    resp = provider._finalize_response(
        messages=[{"role": "user", "content": "hi"}],
        content="hello",
        finish_reason="stop",
        prompt_tokens=100,
        completion_tokens=50,
        cache_hit_tokens=60,
        cache_miss_tokens=40,
    )
    assert resp.prompt_tokens == 100
    assert resp.completion_tokens == 50
    assert resp.cache_hit_tokens == 60
    assert resp.tokens_used == 150


def test_finalize_response_writes_event_log():
    """统一管道：事件流埋点（llm/request + llm/response，唯一事实源）"""
    from app.llm.deepseek import DeepSeekProvider
    provider = DeepSeekProvider(api_key="k", model="deepseek-v4-flash")

    with tempfile.TemporaryDirectory() as tmp:
        log = SessionEventLog(Path(tmp) / "events" / "sess_seam.jsonl", "sess_seam")
        set_current_event_log(log)
        try:
            provider._finalize_response(
                messages=[{"role": "user", "content": "hi"}],
                content="hello",
                finish_reason="stop",
                prompt_tokens=10,
                completion_tokens=5,
            )
        finally:
            set_current_event_log(None)

        events = log.read_all()
        types = [e["type"] for e in events]
        assert types == [EventType.LLM_REQUEST, EventType.LLM_RESPONSE]
        assert events[1]["data"]["usage"]["prompt_tokens"] == 10


# ═══════════════════════ 3. 能力声明 ═══════════════════════

def test_provider_capability_declarations():
    """能力声明：DeepSeek 全都有；OpenAI 兼容端点支持工具，但默认不声明思考/前缀缓存。

    ⚠️ 2026-11 改判：OpenAI 那一格从 `supports_tools is False` 翻成 True。旧值是
    "这个类没实现工具调用"的事实陈述，不是设计——而写作链全靠工具，那个 False 等于
    "接进来也不能写稿"。现在它与自定义端点共用同一份完整实现（`openai_compatible.py`）。
    """
    from app.llm.deepseek import DeepSeekProvider
    from app.llm.openai import OpenAIProvider

    ds = DeepSeekProvider(api_key="k", model="deepseek-v4-flash")
    assert ds.supports_tools is True
    assert ds.supports_reasoning is True
    assert ds.supports_prefix_cache is True

    oa = OpenAIProvider(api_key="k", model="gpt-4o")
    assert oa.supports_tools is True
    assert oa.supports_reasoning is False
    assert oa.supports_prefix_cache is False

    # 用户显式声明的能力覆盖类级默认（同一份配置里两个模型可以一个有工具、一个没有）
    declared = OpenAIProvider(
        api_key="k",
        model="some-model",
        capabilities={"supports_tools": False, "supports_reasoning": True},
    )
    assert declared.supports_tools is False
    assert declared.supports_reasoning is True


def test_get_llm_provider_uses_registry(monkeypatch):
    """Consumer：get_llm_provider 按注册表创建实例，并把**按角色解析后**的配置交给它。

    角色在这里显式钉死，key 走它真正的产地（本机那份模型配置，`conftest` 已把它的目录
    隔离到 tmp）：这条测试若依赖开发机的 `.env` 里有没有 key，就会随机器变绿变红。
    工厂不许自己拼出口地址，也不许把 `.env` 里那条 key 塞回去——一律用解析结果。
    """
    from app.core import llm_config as llm_config_module
    from app.core import model_config
    from app.core.settings import DEEPSEEK_API_BASE

    model_config.set_api_key("deepseek", "user-own-key")
    monkeypatch.setattr(llm_config_module, "ROLE", "desktop")
    factory.reset_llm_providers()
    try:
        provider = factory.get_llm_provider("deepseek-v4-flash")
        assert provider.__class__.__name__ == "DeepSeekProvider"
        assert provider.api_key == "user-own-key"
        assert provider.base_url == DEEPSEEK_API_BASE, "出口只用内置的那一个，不再拼网关"
        # 缓存：第二次获取同一实例
        assert factory.get_llm_provider("deepseek-v4-flash") is provider
    finally:
        factory.reset_llm_providers()


# ═══════════════════════ 4. Seam 可扩展性 ═══════════════════════

def test_new_provider_registers_and_usable():
    """Seam：新 Provider 注册即用（模拟 qwen 接入，不改 factory 逻辑）"""
    class QwenProvider(LLMProvider):
        supports_tools = True
        async def chat(self, messages, temperature=0.7, max_tokens=1000, **kwargs):
            return self._finalize_response(
                messages=messages, content="qwen-回复",
                finish_reason="stop", tools=None,
            )
        async def stream_chat(self, messages, temperature=0.7, max_tokens=1000, **kwargs):
            yield "qwen-流式"

    factory.register_provider("qwen", QwenProvider)
    instance = QwenProvider(api_key="k", model="qwen-max")
    # 注册表就是"实现"的产地：注册过的名字必须取得到类
    assert factory.get_provider_class("qwen") is QwenProvider
    # 新 Provider 也能用统一后处理（净化 + 事件流）
    resp = asyncio.run(instance.chat([{"role": "user", "content": "hi"}]))
    assert resp.content == "qwen-回复"
    # "有哪些模型可用"**不在工厂**：那里从来只有实现名 ↔ 类的映射。
    # 以前这里还断过一次 `factory.get_available_models()`，而那个薄壳生产代码零读者、
    # 又在替桌面端编一个上游事实（答案属于网关清单）——整对删掉了，见 test_gateway_inference 的 E 段。
    assert not hasattr(factory, "get_available_models")


# ═══════════════════ 5. 流式结果的隔离粒度 = 一次调用 ═══════════════════

def test_stream_results_isolated_per_call():
    """并发流式调用不得互踩结果

    Provider 实例按模型名缓存复用（factory.get_llm_provider），所以"同模型的两次
    并发调用"共享同一个实例是常态而非边角：agent 循环已用 asyncio.gather 并行执行
    同轮工具，任一工具内部再调一次 LLM 即撞上。修复前结果挂在实例的 _stream_result
    上，后填入的覆盖先填入的，调用方读到别人的响应。
    """
    from app.llm.base import StreamResult

    class _EchoProvider(LLMProvider):
        supports_tools = True

        async def chat(self, messages, temperature=0.7, max_tokens=1000, **kwargs):
            return LLMResponse(content="")

        async def stream_chat(
            self, messages, temperature=0.7, max_tokens=1000, result=None, **kwargs
        ):
            tag = messages[-1]["content"]
            # 交替让出控制权：两次调用的 chunk 互相穿插
            for i in range(3):
                await asyncio.sleep(0)
                yield f"{tag}#{i}"

    provider = _EchoProvider(api_key="k", model="echo")  # 同一个实例

    async def once(tag):
        slot = StreamResult()
        chunks = []
        async for c in provider.stream_chat_with_tools(
            messages=[{"role": "user", "content": tag}], tools=None, result=slot
        ):
            chunks.append(c)
        return "".join(chunks), slot.response

    async def run():
        return await asyncio.gather(once("A"), once("B"))

    (a_chunks, a_resp), (b_chunks, b_resp) = asyncio.run(run())

    assert "A#0" in a_chunks and "B#1" not in a_chunks, "A 不得读到 B 的 chunk"
    assert "B#0" in b_chunks and "A#1" not in b_chunks, "B 不得读到 A 的 chunk"
    assert a_resp.content == "A#0A#1A#2", f"A 的结果槽位被写脏: {a_resp.content!r}"
    assert b_resp.content == "B#0B#1B#2", f"B 的结果槽位被写脏: {b_resp.content!r}"


def test_provider_has_no_cross_call_mutable_state():
    """契约：Provider 实例不得再持有跨调用的可变结果位

    结构约束而非行为约束 —— 只要结果挂在实例上，并发调用的互踩就只能靠调用方
    自觉规避。测试替身里再出现 _stream_result 同样应当被 this 断言拦下。
    """
    from app.llm.deepseek import DeepSeekProvider
    from app.llm.openai import OpenAIProvider

    for cls in (DeepSeekProvider, OpenAIProvider):
        instance = cls(api_key="k")
        assert "_stream_result" not in vars(instance), f"{cls.__name__} 又长出了跨调用状态位"
        assert not hasattr(cls, "_stream_result"), f"{cls.__name__} 仍暴露 _stream_result"


# ═══════════════ 工具参数解析失败：不许伪造成空参数 ═══════════════

def test_truncated_tool_arguments_are_not_forged_into_empty_dict():
    """参数断在半路时，解析层必须留下"收到多少字符"这句话。

    现场是一条 `update_story_state` 的告警：`缺少必填参数 'updates'`。翻事件流发现
    那一轮模型并行发了 5 个调用，最后那个的 `arguments` 落成 `{}`，而它 22 秒后自己
    补发的版本是 3484 字符 —— 于是"模型真发了空对象"与"我们没接住那 3484 字符"
    在事实源里长得一模一样，事后无从分辨（旧的 `except JSONDecodeError: args = {}`
    把证据直接抹掉了）。这条测试守的就是那个区别必须留痕。
    """
    from app.llm.deepseek import parse_tool_arguments

    raw = '{"updates": {"chapter_no": 5, "characters": [{"name": "季杳"'  # 断在字符串中间
    args, err = parse_tool_arguments(raw)
    assert args == {}
    assert err, "解析失败必须留下文案：静默伪造 {} 时，下游只会回一句「缺少必填参数」"
    assert f"{len(raw)} 字符" in err


def test_empty_arguments_are_a_legal_call_for_no_arg_tools():
    """空参数是合法的（无参工具就这么调），不许报"解析失败"。

    不区分这两件事的话，`index_status()` 这类工具每次调用都会被记成一次故障。
    """
    from app.llm.deepseek import parse_tool_arguments

    for raw in ("", "   ", None):
        args, err = parse_tool_arguments(raw)
        assert args == {} and err == ""
    args, err = parse_tool_arguments("{}")
    assert args == {} and err == ""


def test_registry_short_circuits_argument_error_but_still_records_both_events():
    """参数坏在解析层：不进工具本体，但 call / result 两条事件照记。

    后半句才是重点 —— 短路一旦绕开埋点，那一格在界面上就永远停在 running，
    而"派发即记录、任何出口都记结果"正是这套事件流立起来的不变式。
    """
    from app.tools.base import Tool
    from app.tools.registry import get_tool_registry

    ran = []

    async def _body(**kwargs):
        ran.append(kwargs)
        raise AssertionError("参数解析失败时根本不该走到工具本体")

    registry = get_tool_registry()
    name = "_probe_arg_error"
    registry._tools[name] = Tool(name=name, description="测短路", function=_body, parameters=[])
    err_text = "参数 JSON 解析失败：收到 3484 字符"

    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events" / "sess_argerr.jsonl"
            log = SessionEventLog(path, "sess_argerr")
            set_current_event_log(log)
            try:
                result = asyncio.run(registry.execute(
                    name, {}, call_id="call_04_probe", argument_error=err_text
                ))
            finally:
                set_current_event_log(None)
            events = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    finally:
        registry._tools.pop(name, None)  # 合成工具留在单例里会污染后面的用例

    assert ran == [], "参数没解析成功就把空字典喂进本体，等于让工具替解析层撒谎"
    assert not result.success and err_text in (result.error or "")
    assert [e["type"] for e in events] == ["tool/call", "tool/result"], "短路的出口也必须成对"
    assert {e["data"]["call_id"] for e in events} == {"call_04_probe"}


if __name__ == "__main__":
    tests = [
        test_register_and_get_provider_class,
        test_get_unregistered_provider_raises,
        test_builtin_providers_registered,
        test_finalize_response_cleans_content,
        test_finalize_response_records_usage,
        test_finalize_response_writes_event_log,
        test_provider_capability_declarations,
        test_get_llm_provider_uses_registry,
        test_new_provider_registers_and_usable,
        test_stream_results_isolated_per_call,
        test_provider_has_no_cross_call_mutable_state,
        test_truncated_tool_arguments_are_not_forged_into_empty_dict,
        test_empty_arguments_are_a_legal_call_for_no_arg_tools,
        test_registry_short_circuits_argument_error_but_still_records_both_events,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 LLM Seam 层测试全部通过！")
