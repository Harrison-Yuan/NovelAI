"""prompt 指纹（Step 0）：每一发 LLM 请求都留下"它是哪版 prompt 打的"。

判这六件事，每一件都是本仓点名过的失效形状，不是新发明：

1. **`prompt` 键恒在场**：形参存在而调用点不传，字段就恒空，事后什么也问不出来。
   `model` 那一格正是这样躺了很久（判据与教训见 `test_event_log.py:277` 那段注释）。
2. **三条出口都落号**：走硬编码回退的那一发若留着上一轮的号，读数就把
   "渲染失败、发的是回退文案"读成"发的是 agent.system@v3"——那是给一次事故打了保票。
3. **嵌套运行不串号**：子运行用的是模板的另一支（`delegated` 旗标）。号做成独立
   contextvar 而漏一次恢复，父的请求就会被记成子的版本；挂 RunContext 上则由
   `__aexit__` 现成的"捕获—恢复"兜住，这条判据钉的就是它真的兜住了。
4. **空段不算注入**：声明要注入却渲染成空的段，模型一个字都没收到。把它算进注入面，
   "这一发看到了哪些料"就谎报覆盖面（`quality_debt` / `index_coverage` 无债无缺口时是零 token）。
5. **不在任何运行内不许崩、也不许留一个假的号**（HTTP 端点直调模型、后台蒸馏都走这条）。
6. **读者真的把四档 origin 分开数**：`unrecorded`（埋点之前的旧会话）若被并进
   `registry`，"改动前后对比"就把没有指纹的请求算进了改动后那一侧。
"""
import asyncio
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, ".")

from app.langgraph_agent.event_log import EventType, SessionEventLog
from app.langgraph_agent.run_context import (
    AgentRunContext,
    current_prompt_stamp,
    set_prompt_stamp,
)
from app.langgraph_agent.nodes.agent_node import (
    _build_dynamic_context,
    _build_system_prompt,
)
from app.prompt_registry import get_prompt_registry

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "analyze_trajectory.py"


def _response(content="好的", tokens=10):
    return SimpleNamespace(
        content=content,
        finish_reason="stop",
        tool_calls=None,
        reasoning_content=None,
        prompt_tokens=tokens,
        completion_tokens=3,
        cache_hit_tokens=0,
        cache_miss_tokens=tokens,
    )


def _state(chapter_id="chapter_00001"):
    return {"core": {"context_data": {}, "novel_context": {"current_chapter": chapter_id}}}


# ═══════════════ 1 & 6：事件流里那一格 ═══════════════


def test_the_prompt_key_is_never_absent(tmp_path):
    """没指纹时写 `unrecorded`，不是省掉键：省掉的下游会写出一句 `None` 的话。"""
    log = SessionEventLog(tmp_path / "events" / "s_key.jsonl", "s_key")
    log.record_llm_request([{"role": "user", "content": "写第3章"}])
    log.record_llm_request(
        [{"role": "user", "content": "写第4章"}],
        prompt={"origin": "registry", "system": "agent.system@v3", "sections": ["story_so_far"]},
    )

    events = log.read_all()
    assert events[0]["data"]["prompt"] == {"origin": "unrecorded"}
    assert events[1]["data"]["prompt"]["system"] == "agent.system@v3"
    assert events[1]["data"]["prompt"]["sections"] == ["story_so_far"]


def test_trajectory_pairs_the_stamp_with_its_own_request(tmp_path):
    """配对视图必须带上号，且**旧事件**（没有这个字段）念成 unrecorded。

    `analyze_trajectory.py` 读的是这份折叠视图；折叠只搬 `input_messages` 与
    `tools_available` 的话，事件里有号也到不了读者手上。
    """
    log = SessionEventLog(tmp_path / "events" / "s_traj.jsonl", "s_traj")
    log.record_turn_start("续写第3章", model="deepseek-v4")
    log.record_llm_request(
        [{"role": "user", "content": "链A"}],
        prompt={"origin": "delegated", "system": "agent.system@v3"},
    )
    log.record_llm_response(_response("链A的回复"))
    # 一条没有 prompt 字段的旧事件（本次埋点之前存的会话就是这个形状）
    log.append(EventType.LLM_REQUEST, {"model": "deepseek-v4", "messages": [], "tools_available": []})
    log.record_llm_response(_response("链B的回复"))
    log.record_turn_end(status="completed", final_output="完成")

    interactions = log.trajectory()["llm_interactions"]
    assert [it["prompt"]["origin"] for it in interactions] == ["delegated", "unrecorded"]


# ═══════════════ 3：嵌套运行 ═══════════════


def test_nested_runs_do_not_share_a_stamp(tmp_path):
    """号跟着**自己的那次运行**走：既不留在子身上，也不从子漏回父。

    子运行进来时读到 `None` 才是对的——它还没渲染过自己的 system，父的号漏进来
    会让子的第一发请求被记成父那一支模板（而两支模板内容不同，`delegated` 那条
    判据就永远查不出来）。反过来子退出后父必须拿回自己那一份。
    这一条钉的就是"挂在 RunContext 上"这个设计选择，而不是随手可用。
    """

    async def go():
        async with AgentRunContext("parent", tmp_path):
            set_prompt_stamp({"origin": "registry", "system": "agent.system@v3"})
            async with AgentRunContext("child", tmp_path):
                assert current_prompt_stamp() is None, "父的号漏进了子运行"
                set_prompt_stamp({"origin": "delegated", "system": "agent.system@v3"})
                assert current_prompt_stamp()["origin"] == "delegated"
            assert current_prompt_stamp()["origin"] == "registry", \
                "子运行退出后父读到的是子的号：这一发的父请求会被记成 delegated 那一支"
            # 父自己的那一份内容也完好（不是被覆盖后又填了个空壳）
            assert current_prompt_stamp()["system"] == "agent.system@v3"

    asyncio.run(go())


def test_stamping_outside_a_run_is_a_noop():
    """不在任何 Agent 运行内（HTTP 直调模型、后台蒸馏）：不崩、不造一个假号。"""
    assert current_prompt_stamp() is None
    set_prompt_stamp({"origin": "registry"})
    assert current_prompt_stamp() is None


# ═══════════════ 2 & 4：装配处真的落号 ═══════════════


def test_system_prompt_stamp_names_the_asset_and_the_fallback(tmp_path):
    """成功落 `agent.system@<version>`；渲染失败必须改成 `fallback`，不许留旧号。"""

    async def go():
        async with AgentRunContext("s_prompt", tmp_path):
            _build_system_prompt(_state())
            stamp = current_prompt_stamp()
            assert stamp["origin"] == "registry", stamp
            assert stamp["system"] == "agent.system@v3", stamp
            # resident 那条（长篇创作与修订）正文一直在 system 里，必须进指纹
            assert any(item.startswith("chapter-dialogue@") for item in stamp["bodies"]), stamp

            def boom(*_args, **_kwargs):
                raise RuntimeError("模板炸了")

            import app.prompt_registry as pr

            original = pr.PromptRegistry.render
            pr.PromptRegistry.render = boom
            try:
                _build_system_prompt(_state())
                assert current_prompt_stamp() == {
                    "origin": "fallback",
                    "system": "unrendered",
                    "bodies": [],
                }, "渲染失败却留着上一轮的号：读数会把事故念成 v3"
            finally:
                pr.PromptRegistry.render = original

            # 恢复之后再打一发，号必须回到 registry 那一支
            _build_system_prompt(_state())
            assert current_prompt_stamp()["origin"] == "registry"

    asyncio.run(go())


def test_delegated_runs_are_stamped_apart(tmp_path):
    """子运行那一支在指纹里必须是**可分辨**的一档，不能与主 Agent 混成 registry。"""

    state = {"core": {"context_data": {"delegated": True}, "novel_context": {}}}

    async def go():
        async with AgentRunContext("s_delegated", tmp_path):
            _build_system_prompt(state)
            assert current_prompt_stamp()["origin"] == "delegated"

    asyncio.run(go())


def test_only_non_empty_sections_are_recorded(tmp_path, monkeypatch):
    """`sections` 记的是**真的进了视野**的那些段：空段不算，dropped 单独一档。"""
    import app.prompt_registry as pr

    def fake_build(**_kwargs):
        return (
            "## 当前上下文\n骨架……",
            {"story_so_far": "骨架……", "quality_debt": "", "index_coverage": "   "},
            ["foundation"],
        )

    monkeypatch.setattr(pr, "build_context_sections", fake_build)

    async def go():
        async with AgentRunContext("s_sections", tmp_path):
            _build_system_prompt(_state())
            await _build_dynamic_context(_state())
            stamp = current_prompt_stamp()
            assert stamp["sections"] == ["story_so_far"], stamp
            assert stamp["dropped"] == ["foundation"], stamp
            assert stamp["origin"] == "registry"

    asyncio.run(go())


def test_body_versions_come_from_the_same_compiled_table():
    """指纹不许变成第三份能力清单：它与 system 用的是同一张编译出来的表。"""
    registry = get_prompt_registry()
    resident = registry.resident_capability_ids()
    stamped = registry.bodies_in_view()
    assert [item.split("@")[0] for item in stamped] == resident, (
        "bodies_in_view 与 resident 清单不是一份来源——两处各挑一遍就会漂开"
    )
    assert all("@" in item for item in stamped), stamped
    # 激活一条非 resident 能力之后，它的正文进了视野，指纹里就该多一行
    with_extra = registry.bodies_in_view(["cross-chapter-audit"])
    assert any(item.startswith("cross-chapter-audit@") for item in with_extra), with_extra


def test_the_reader_says_what_it_counted_when_there_is_nothing(capsys):
    """零交互时那句必须说清"没有配上响应的请求"，不许念成"这次会话没发请求"。

    真数据跑出来的：一次没写 `llm/response` 的冒烟会话，读者念了一句
    "本次会话没有 LLM 请求记录"——而事件流里明明躺着两条 `llm/request`（都带号）。
    那句话把"视图不收"说成"没有发生过"，正是本仓最恨的那一族（"没有"与"读不到"分两档）。
    """
    script = _load_script()
    script.print_prompt_stamps({"llm_interactions": []})
    out = capsys.readouterr().out
    assert "配上响应的" in out, out
    assert "没有 LLM 请求记录" not in out, "把「视图不收」念成「没有发生过」"


def test_the_reader_counts_a_real_pairing(tmp_path):
    """端到端一发：真的写事件、真的折叠、真的读。判据不靠手摆的 dict。"""
    log = SessionEventLog(tmp_path / "events" / "s_e2e.jsonl", "s_e2e")
    log.record_turn_start("续写第3章", model="deepseek-v4")
    stamp = {"origin": "registry", "system": "agent.system@v3",
             "bodies": ["chapter-dialogue@v1"], "sections": ["story_so_far"], "dropped": []}
    log.record_llm_request([{"role": "user", "content": "链A"}], prompt=stamp)
    log.record_llm_response(_response("链A的回复"))
    log.record_turn_end(status="completed", final_output="好了")

    script = _load_script()
    out = capsys_reader(script, log.trajectory())
    assert "agent.system@v3" in out and "story_so_far×1" in out, out


def capsys_reader(script, traj) -> str:
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        script.print_prompt_stamps(traj)
    return buf.getvalue()


# ═══════════════ 回退那一发要有声音 ═══════════════

AGENT_NODE_SRC = (
    Path(__file__).resolve().parents[1] / "app" / "langgraph_agent" / "nodes" / "agent_node.py"
)


def test_the_fallback_reaches_the_author_not_only_the_log():
    """走硬编码回退的那一发必须**当着作者的面**说一句，不能只留一行日志。

    回退那一发没有能力目录、没有收尾协议细节，模型行为会明显退化——作者的体感是
    "它今天怎么这么笨"，而 `logger.error` 只有翻日志的人才看得见。这条律在仓里
    叫"拦的不是出错，是静默"（§6.5 T5 那道理解闸门同一条）。

    判的是**形状**而不是跑一整轮：整轮要真模型、真会话、真事件流，成本高到没人会维护它，
    这种判据的第二天下场就是被人 `xfail` 掉。行为那半由
    `test_system_prompt_stamp_names_the_asset_and_the_fallback` 保证号是真的落对了。
    """
    src = AGENT_NODE_SRC.read_text(encoding="utf-8")
    at = src.find('get("origin") == "fallback"')
    assert at != -1, "装配处不再区分回退：号落对了也没人替作者说一句"
    window = src[at:at + 600]
    assert "push_notice" in window, (
        "回退只落号不出声：logger.error 只有翻日志的人看得见，作者只会觉得它变笨了"
    )
    assert 'kind="failure"' in window, (
        "notice 的 kind 记的是「这件事是什么」；回退是事故，念成 info 就混进提示噪音里了"
    )
    assert "push_content" not in window, (
        "系统话术不许走正文通道（P8：`❌ 处理失败` 与模型正文长得一模一样）"
    )


# ═══════════════ 6：读者 ═══════════════


def _load_script():
    spec = importlib.util.spec_from_file_location("analyze_trajectory", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_reader_keeps_unrecorded_apart(capsys):
    """`unrecorded` 不许并进正常档：把没有指纹的请求算进"改动后"那一侧，
    结论就从读数退回猜测。"""
    script = _load_script()
    script.print_prompt_stamps({
        "llm_interactions": [
            {"prompt": {"origin": "registry", "system": "agent.system@v3",
                        "bodies": ["chapter-dialogue@v1"],
                        "sections": ["story_so_far"], "dropped": []}},
            {"prompt": {"origin": "fallback", "system": "unrendered", "bodies": []}},
            {"prompt": {"origin": "unrecorded"}},
        ]
    })
    out = capsys.readouterr().out
    assert "registry    ×1" in out, out
    assert "fallback" in out and "unrecorded" in out, out
    assert "story_so_far×1" in out, out
    assert "不能参与" in out, "没指纹的那一发必须被单独提醒，不许被平均进对比里"
