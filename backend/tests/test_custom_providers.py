"""用户自建模型服务（OpenAI 兼容端点）：配置形状、别名解析、默认模型与请求形状。

这一组钉的是"接进来之后真的能用"这条链上的四个断点：

1. **配置能往返**：`base_url` / 模型列表 / 能力声明 / 兼容开关写进盘再从盘读回来，
   一个字段都不许在往返里掉（掉了的表现是"保存成功、生成时按默认发"）。
2. **别名解析只有一处**：`{provider}/{model}` 能不能用由 `LLMConfig.get_model_static`
   回答；catalog、factory、默认模型都走它，不各自拼一套。
3. **默认模型可以被选中**：agent 的每一步都读它，所以"设了但没生效"必须在这里红。
4. **请求形状跟着兼容开关走**：`max_completion_tokens`、`developer` 角色、`thinking`
   这三格发错一个，多数网关会直接 400——而它在本地测试里最不容易被发现。
5. **地址不安全要说得出是哪一家**：http 且不在本机 = 那把 key 在明文裸奔，
   提醒挂在**那一家的卡片**上（本机的 Ollama 不算这件事，内网地址也不该拦）。
"""

import json
import os
import threading
import time

import pytest

from app.api.endpoints import model_config as setup_endpoint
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
        # 撞内置名：`deepseek` 形状上合法（小写字母），但它是一把 key 的家，
        # 让自建的那家顶上去会把作者配好的内置 key 整条冲掉（见 `_normalize_provider_id`）
        {"provider": "deepseek"},
        {"provider": "openai"},
        {"base_url": "ftp://gateway.example"},
        {"models": []},
        # 仍然不合法的模型 id：**开头**带 `/`（别名前缀会被拆成一个空 provider）。
        # ⚠️ 这里以前钉的是 `bad/id`——那个用例本身是错的：别名只用 `partition("/")`
        # 切第一个 `/`，命名空间 id（`openai/gpt-4o-mini`）在数据层是自洽的，
        # 拦下来等于把界面宣称支持的 OpenRouter 整家关在门外。放开的边界见
        # `test_a_namespaced_model_id_round_trips_through_the_alias`。
        {"models": [{"id": "/leading"}]},
        {"models": [{"id": "has space"}]},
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


def test_a_namespaced_model_id_round_trips_through_the_alias():
    """`openai/gpt-4o-mini` 这种带命名空间的 id 必须存得下、也拆得回来。

    这不是"顺手放宽一条正则"。表单第一行就写着支持 OpenRouter，而那一家的模型 id
    **本身就带前缀**（`anthropic/claude-3.5-sonnet`、`deepseek/deepseek-r1`）——
    拦住 `/` 的净效果是那一家的每一个模型都报"不合法"，一个都加不上：
    界面宣称支持，实现拒绝，作者照着做必失败。

    为什么放开是安全的（这里连着钉一遍，因为"两种读法"正是当初拦住它的理由）：
    别名只按**第一个** `/` 拆（`llm_config._custom_static` 用的是 `partition`），
    前半段是 provider id（那里仍然不许有 `/`），余下整段拿去和 `model.id` **精确相等**比对。
    所以 `my-gw` 底下的 `openai/gpt-4o-mini` 与 provider 名叫 `openai` 的那家
    （别名 `openai/gpt-4o-mini`）是两个不同的字符串，不会互相顶。
    """
    model_config.save_provider(
        "or-gw",
        api_key=KEY,
        base_url="https://openrouter.example/api/v1",
        models=[{"id": "openai/gpt-4o-mini"}, {"id": "anthropic/claude-3.5-sonnet"}],
    )

    alias = "or-gw/openai/gpt-4o-mini"
    static = LLMConfig.get_model_static(alias)
    assert static["model"] == "openai/gpt-4o-mini", "命名空间被从中间切断了"
    assert static["key_provider"] == "or-gw"
    assert static["base_url"] == "https://openrouter.example/api/v1"
    # 同一家底下第二个带前缀的 id 也认（不是只有第一条碰巧能用）
    assert LLMConfig.get_model_static("or-gw/anthropic/claude-3.5-sonnet")["model"] == (
        "anthropic/claude-3.5-sonnet"
    )
    # 清单里出现的别名与解析器认的别名是同一串字符串（不是一处拼另一处拆）
    assert alias in LLMConfig.known_aliases()


def test_a_custom_provider_cannot_take_a_builtin_names_key_home():
    """自建 provider 撞内置名 ⇒ 当场拒绝，且**内置那把 key 一个字都不动**。

    这条不是防"两个卡片长一样"。内置与自定义共用同一个 `providers` 映射，
    自定义条目带着 `base_url` 写进去之后，`_write_config` 里那句
    `if name not in providers` 会让内置那条 key 没了位置 —— 作者配好的 DeepSeek key
    就这么在一次"加个自建网关"的操作里消失了，而界面上只写着"保存成功"。
    """
    model_config.set_api_key("deepseek", "sk-the-authors-real-key")

    with pytest.raises(ValueError, match="内置"):
        model_config.save_provider(
            "deepseek", api_key="", base_url="http://my-vllm:8000/v1", models=[{"id": "m"}]
        )

    # 拒绝之后盘上那把还在，而且没有多出一条同名的自定义定义
    assert model_config.api_keys()["deepseek"] == "sk-the-authors-real-key"
    assert "deepseek" not in model_config.custom_providers()


def test_the_settings_page_can_save_a_key_for_a_custom_provider():
    """自定义那家卡片的 key 输入框走的是 `PUT /model-config`——那道闸必须认它。

    表单文案明写"可先留空，之后再填"，所以"回来补 key"是设计里的一步；
    而那一步打的正是内置那几家的门。闸只认 `known_providers()`（内置开放设置的那几家）时，
    作者照文案做回来只会得到「这个应用目前只支持在设置页里给出的那几家的 key」——
    那家是他刚亲手加的，这句话在这里是假的，而且没有第二条路（只能删了重建整张表）。
    """
    from app.api.endpoints import model_config as endpoints

    model_config.save_provider(
        "my-gw", api_key="", base_url="https://gateway.example/v1", models=[{"id": "kimi-k2"}]
    )

    assert "my-gw" not in endpoints.known_providers(), "内置那几家不该被自定义影响"
    assert "my-gw" in endpoints.keyable_providers()

    # 补 key 落得下去，且两处（keys 与自定义定义里的 key）一致
    model_config.set_api_key("my-gw", KEY)
    assert model_config.api_keys()["my-gw"] == KEY
    assert model_config.custom_providers()["my-gw"].api_key == KEY


def test_the_defaults_are_the_highest_tier():
    """只填一个模型 id 时：窗口与输出上限取内置 DeepSeek V4 的同一档。

    这两个默认值都是**声明**，不是探测。窗口按小算的代价是压缩比实际更早触发（悄悄丢前文），
    比"报大了被厂商 400"更难发现——所以默认取最高那一档，错了好改也看得见。
    """
    model_config.save_provider(
        "my-gw", api_key=KEY, base_url="https://gateway.example/v1", models=[{"id": "m"}]
    )

    model = model_config.custom_providers()["my-gw"].models[0]
    assert model.context_length == 1_000_000
    assert model.max_output_tokens == 384_000
    assert model.supports_tools is True
    # 要不要发 thinking 字段只有一个产地：`compat.thinking_format`（这里没填 = 不额外发）
    assert model.compat == {}


def test_the_same_model_id_cannot_be_listed_twice_under_one_provider():
    """同一家里填两行同名 = 第二行是死配置，而界面上看不出哪一行算数。

    别名 `{provider}/{model}` 认的是第一个 id 相等的模型：作者改的是下面那行的窗口，
    生效的是上面那行 —— 保存还会成功，于是没人能发现这一格从来没被读过。
    """
    with pytest.raises(ValueError, match="填了不止一次"):
        model_config.save_provider(
            "my-gw",
            api_key=KEY,
            base_url="https://gateway.example/v1",
            models=[
                {"id": "m", "context_length": 200_000},
                {"id": "m", "context_length": 32_000},
            ],
        )

    assert "my-gw" not in model_config.custom_providers(), "拒绝就不该留下半份定义"


def test_an_obsolete_capability_flag_on_disk_is_not_fatal():
    """盘上旧的 `supports_reasoning` 那一格：多出来的键不许让这家读不出来。

    它被撤掉是因为全仓没有一处读它（`reasoning_content` 一律照收），而"要不要发思考"
    已由 `compat.thinking_format` 说了一遍 —— 两格同义就是两个产地管同一件事。
    撤的是写侧与界面，读侧必须继续容忍已经躺在作者机器上的那份文件，并在下次整份
    重写时把它带走（否则同一件事在盘上还有两个答案）。
    """
    _save()
    path = model_config.config_path()
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["providers"]["my-gw"]["models"][0]["supports_reasoning"] = False
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    assert model_config.custom_providers()["my-gw"].models[0].id == "kimi-k2"
    assert not hasattr(model_config.custom_providers()["my-gw"].models[0], "supports_reasoning")

    model_config.set_default_model("my-gw/kimi-k2")  # 触发一次整份重写
    assert "supports_reasoning" not in path.read_text(encoding="utf-8")


# ═══════════════════ 明文把 key 送出本机 ═══════════════════


@pytest.mark.parametrize(
    ("url", "warns"),
    [
        ("http://192.168.1.20:11434/v1", True),   # 放在家里 NAS 上的 Ollama
        ("http://gateway.example.com/v1", True),
        ("http://localhost:11434/v1", False),      # 本机：key 根本没出过这台机器
        ("http://127.0.0.1:11434/v1", False),
        ("http://[::1]:8080/v1", False),
        ("http://localhost.:11434/v1", False),     # 带尾点是同一个主机的 FQDN 写法
        ("http://0.0.0.0:1234/v1", False),         # 当目的地讲就是本机（LM Studio 的默认）
        ("http://ollama.localhost:11434/v1", False),
        ("http://127.evil.com/v1", True),          # 域名恰好以 127. 开头：它不是环回
        ("http://127.0.0.1.nip.io:11434/v1", True),
        ("https://gateway.example.com/v1", False),
        ("", False),
    ],
)
def test_only_cleartext_leaving_the_machine_is_worth_a_sentence(url, warns):
    """提醒只该管"明文 + 不在本机"这两件事同时成立。

    为什么不拦内网地址：桌面端是单机单用户，能填这个地址的人本来就能改这部作品任何
    一篇稿子，拦它拦不到攻击者，只拦住了把模型放在 NAS 上的作者。
    """
    note = model_config.insecure_transport_verdict(url)

    assert bool(note) is warns, f"{url} → {note!r}"
    if warns:
        assert "http" in note and "key" in note, "那句提醒得说清哪一段在裸奔"


def test_the_card_carries_the_sentence_next_to_the_address_it_warns_about():
    """提醒挂在那一家的卡片上，不是全局一条横幅：作者改的就是这一行的地址。"""
    _save(base_url="http://192.168.1.20:11434/v1")

    card = next(
        view for view in setup_endpoint._provider_views(model_config.load())
        if view.provider == "my-gw"
    )
    assert card.transport_note and "http" in card.transport_note

    _save(base_url="https://gateway.example.com/v1")
    card = next(
        view for view in setup_endpoint._provider_views(model_config.load())
        if view.provider == "my-gw"
    )
    assert card.transport_note == "", "https 不该被念一句"


def test_concurrent_saves_do_not_resurrect_each_other():
    """两个线程各写各的一家，谁都不许把谁的改动盖掉。

    每一次保存都是"读整份 → 改一格 → 写整份"，而调用它的端点有一半是同步 `def`
    （FastAPI 丢进线程池）—— 没有罩住整段的那把锁，作者在设置页连着点两下就会
    按各自手里那份旧读数互相覆盖，而两次请求都回"成功"。
    """
    def make(index: int) -> None:
        model_config.save_provider(
            f"gw{index}",
            api_key=f"sk-{index}-0000",
            base_url=f"https://g{index}.example/v1",
            models=[{"id": f"m{index}"}],
        )

    threads = [threading.Thread(target=make, args=(i,)) for i in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    saved = model_config.custom_providers()
    assert len(saved) == 16, f"16 次并发保存只剩 {len(saved)} 家：读-改-写没被一把锁罩住"
    assert {f"gw{i}" for i in range(16)} == set(saved)


def test_a_killed_write_leaves_no_plaintext_copy_behind():
    """被硬杀留下的那份临时副本里是**全部 key 的明文**，攒着不删就是漏。

    正常失败路径自己会清（`_write_config` 的 except），SIGKILL / 断电 / 后端被
    Electron 停掉那些情况没人来清 —— 而 `mkstemp` 的名字是随机的，没人再引用它。
    "满一天才动"这一半也要钉住：另一个线程**正在写**的那一份不是垃圾。
    """
    _save()
    path = model_config.config_path()
    stale = path.with_name(f"{path.name}.OLDdead.tmp")
    stale.write_text('{"providers": {"deepseek": {"api_key": "sk-LEAK"}}}', encoding="utf-8")
    long_ago = time.time() - 3 * 86400
    os.utime(stale, (long_ago, long_ago))
    fresh = path.with_name(f"{path.name}.NEWcafe.tmp")
    fresh.write_text("{}", encoding="utf-8")

    model_config.set_default_model("my-gw/kimi-k2")  # 一次普通保存，顺手回收

    assert not stale.exists(), "三天前崩出来的 key 副本还躺在配置目录里"
    assert fresh.exists(), "正在写的那一份不该被当成垃圾扫掉"
    fresh.unlink()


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
