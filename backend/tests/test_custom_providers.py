"""用户自建模型服务（OpenAI 兼容端点）：配置形状、别名解析、默认模型与请求形状。

这一组钉的是"接进来之后真的能用"这条链上的四个断点：

1. **配置能往返**：`base_url` / 模型列表 / 能力声明 / 兼容开关写进盘再从盘读回来，
   一个字段都不许在往返里掉（掉了的表现是"保存成功、生成时按默认发"）。
2. **别名解析只有一处**：`{provider}/{model}` 能不能用由 `LLMConfig.get_model_static`
   回答；catalog、factory、默认模型都走它，不各自拼一套。
3. **默认模型可以被选中**：agent 的每一步都读它，所以"设了但没生效"必须在这里红。
4. **请求形状跟着兼容开关走**：`max_completion_tokens`、`developer` 角色、`thinking`
   这三格发错一个，多数网关会直接 400——而它在本地测试里最不容易被发现。
"""

import json

import pytest

from app.core import model_config
from app.core.llm_config import LLMConfig, resolve_wire_config
from app.llm.openai_compatible import OpenAICompatibleProvider

KEY = "sk-custom-99887766554433"

MODELS = [
    {
        "id": "kimi-k2",
        "label": "Kimi K2",
        "context_length": 256_000,
        "max_output_tokens": 32_000,
        "supports_tools": True,
        "supports_reasoning": True,
        "compat": {"max_tokens_field": "max_completion_tokens", "system_role": "developer"},
    }
]


def _save(**overrides):
    payload = {
        "api_key": KEY,
        "base_url": "https://gateway.example/v1",
        "label": "我的网关",
        "models": MODELS,
    }
    payload.update(overrides)
    return model_config.save_provider("my-gw", **payload)


# ═══════════════════════ 配置往返 ═══════════════════════


def test_a_custom_provider_survives_a_write_and_read():
    """写进去的每一格都读得回来：掉一格就是"保存成功、按默认发"。"""
    _save()

    entry = model_config.custom_providers()["my-gw"]
    assert entry.base_url == "https://gateway.example/v1"
    assert entry.label == "我的网关"
    assert model_config.api_keys()["my-gw"] == KEY

    model = entry.models[0]
    assert (model.id, model.context_length, model.max_output_tokens) == (
        "kimi-k2",
        256_000,
        32_000,
    )
    assert model.supports_tools is True
    assert model.supports_reasoning is True
    assert model.compat["max_tokens_field"] == "max_completion_tokens"
    assert model.compat["system_role"] == "developer"


def test_the_written_file_keeps_the_definition_next_to_the_key():
    """盘上的形状：这家 provider 的 key 与定义住在**同一条**里。

    分成两处（key 一处、定义一处）就会在"清除 key"时把定义一起丢掉，
    而作者的本意往往是换一把 key。
    """
    _save()

    payload = json.loads(model_config.config_path().read_text(encoding="utf-8"))
    entry = payload["providers"]["my-gw"]
    assert entry["api_key"] == KEY
    assert entry["base_url"] == "https://gateway.example/v1"
    assert [model["id"] for model in entry["models"]] == ["kimi-k2"]


def test_clearing_the_key_keeps_the_provider_definition():
    """清除 key 只撤凭据，`base_url` 与模型列表还在——换 key 比重新填整张表常见得多。"""
    _save()
    model_config.clear_api_key("my-gw")

    assert "my-gw" not in model_config.api_keys()
    entry = model_config.custom_providers()["my-gw"]
    assert entry.base_url == "https://gateway.example/v1"
    assert [model.id for model in entry.models] == ["kimi-k2"]


def test_removing_the_provider_removes_both_definition_and_key():
    _save()
    model_config.remove_provider("my-gw")

    assert "my-gw" not in model_config.custom_providers()
    assert "my-gw" not in model_config.api_keys()


@pytest.mark.parametrize(
    "overrides",
    [
        {"provider": "My Gateway"},
        {"base_url": "ftp://gateway.example"},
        {"models": []},
        {"models": [{"id": "bad/id"}]},
    ],
)
def test_a_bad_definition_is_refused_without_touching_the_disk(overrides):
    """校验失败必须**一个字节都不写**：半截定义会让界面上出现一张点不动的卡。"""
    before = model_config.config_path().exists()
    provider = overrides.pop("provider", "my-gw")

    with pytest.raises(ValueError):
        model_config.save_provider(
            provider,
            api_key=KEY,
            base_url=overrides.get("base_url", "https://gateway.example/v1"),
            models=overrides.get("models", MODELS),
        )

    assert model_config.config_path().exists() is before


def test_the_defaults_are_the_highest_tier_and_thinking_on():
    """只填一个模型 id 时：窗口与输出上限取内置 DeepSeek V4 的同一档，思考默认开着。

    这三个默认值都是**声明**，不是探测。窗口按小算的代价是压缩比实际更早触发（悄悄丢前文），
    比"报大了被厂商 400"更难发现——所以默认取最高那一档，错了好改也看得见。
    """
    model_config.save_provider(
        "my-gw", api_key=KEY, base_url="https://gateway.example/v1", models=[{"id": "m"}]
    )

    model = model_config.custom_providers()["my-gw"].models[0]
    assert model.context_length == 1_000_000
    assert model.max_output_tokens == 384_000
    assert model.supports_tools is True
    assert model.supports_reasoning is True
    # 不额外发 thinking 字段——与内置 DeepSeek 的做法一致（它靠模型默认思考）
    assert model.compat == {}


# ═══════════════════════ 别名与默认模型 ═══════════════════════


def test_a_custom_alias_resolves_to_the_driver_its_key_home_and_its_facts():
    """`{provider}/{model}` 的解析：驱动是 openai，key 的家是用户起的 id。"""
    _save()

    static = LLMConfig.get_model_static("my-gw/kimi-k2")
    assert static["provider"] == "openai"
    assert static["key_provider"] == "my-gw"
    assert static["model"] == "kimi-k2"
    assert static["base_url"] == "https://gateway.example/v1"
    assert static["context_length"] == 256_000

    wire = resolve_wire_config("my-gw/kimi-k2", static, "desktop", model_config.api_keys())
    assert wire["api_key"] == KEY
    assert wire["model"] == "kimi-k2"


def test_the_default_model_can_be_a_custom_alias_and_reaches_the_agent():
    """设了默认模型之后，`get_worker_model` 必须跟着走——它才是 agent 真正读的那一格。"""
    _save()
    model_config.set_default_model("my-gw/kimi-k2")

    assert LLMConfig.get_default_model() == "my-gw/kimi-k2"
    assert LLMConfig.get_worker_model() == "my-gw/kimi-k2"


def test_deleting_the_chosen_provider_falls_back_instead_of_breaking_startup():
    """选中的 provider 被删了：静默退回内置默认，不让"打开应用"这一步失败。"""
    _save()
    model_config.set_default_model("my-gw/kimi-k2")
    model_config.remove_provider("my-gw")

    assert LLMConfig.get_default_model() == LLMConfig.DEFAULT_MODEL
    assert LLMConfig.get_worker_model() == LLMConfig.WORKER_MODEL


# ═══════════════════════ 请求形状 ═══════════════════════


def _payload(**kwargs):
    provider = OpenAICompatibleProvider(
        api_key=KEY,
        model="kimi-k2",
        base_url="https://gateway.example/v1",
        capabilities=kwargs.pop("capabilities", {"supports_tools": True}),
        compat=kwargs.pop("compat", {}),
    )
    return provider._payload(
        [{"role": "system", "content": "你是编辑"}, {"role": "user", "content": "写"}],
        tools=kwargs.pop("tools", None),
        temperature=0.7,
        max_tokens=1234,
        stream=True,
        **kwargs,
    )


def test_the_output_cap_field_follows_the_declared_name():
    """新式端点只认 `max_completion_tokens`；发错字段名时很多网关直接 400。"""
    payload = _payload(compat={"max_tokens_field": "max_completion_tokens"})

    assert payload["max_completion_tokens"] == 1234
    assert "max_tokens" not in payload


def test_the_system_role_can_be_sent_as_developer():
    """思考型模型要把 system 提示写成 `developer`；这一格不发，网关拒的是整条请求。"""
    payload = _payload(compat={"system_role": "developer"})

    assert payload["messages"][0]["role"] == "developer"


def test_the_default_shape_is_still_plain_max_tokens_and_system():
    """没声明兼容开关时，发的就是最朴素的那一套——接进来别比接之前更怪。"""
    payload = _payload()

    assert payload["max_tokens"] == 1234
    assert payload["messages"][0]["role"] == "system"
    assert "thinking" not in payload


def test_declaring_the_deepseek_thinking_format_sends_a_thinking_object():
    payload = _payload(compat={"thinking_format": "deepseek"})

    assert payload["thinking"] == {"type": "enabled"}


def test_tools_are_only_attached_when_the_model_declares_support():
    """能力声明关掉工具时，schema 一个字都不许发——那正是"能聊天但不能写稿"。"""
    with_tools = _payload(tools=[{"type": "function", "function": {"name": "x"}}])
    without = _payload(
        capabilities={"supports_tools": False},
        tools=[{"type": "function", "function": {"name": "x"}}],
    )

    assert with_tools["tools"], "声明支持工具却没发 schema，写作链会整条失效"
    assert "tools" not in without
