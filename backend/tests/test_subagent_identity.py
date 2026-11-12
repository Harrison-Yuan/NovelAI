"""子运行必须知道自己是谁、在给谁交活。

`spawn_subagent` 派出去的子是**复用主 Agent 那一份 agent.system 模板**跑的
（`subagent.run_subagent_once` 直接调 `agent_node`）。复用是对的 —— 另造一份模板，
那 30 行工具清单立刻开始漂移。但原样复用是错的：模板里那一整段面向作者的对话准则
（确认即执行 / 反馈识别 / 指代绑定 / 提议要具体）加上"续写/新书/大修"那套流程，
对一个**只有一条消息、不会有第二轮、读者是另一个 Agent**的子全是误导 ——
它会等着被确认、会把活推回给一个不在场的"用户"、会以为自己在走新书流程。

所以这里只有一个旗标（`context_data["delegated"]`）和模板里的两个分支。
钉住三件事，按可造成的伤害排序：

1. 子实际发给模型的 system 里，作者准则整段不在、子身份在（端到端，不测旗标测结果）。
2. 主 Agent 那份**逐字不变** —— 这个模板刻意保持静态是为了命中 DeepSeek 前缀缓存，
   加一个分支不能把已有的缓存全刷掉。
3. 委派与后台任务的分工写在模型看得见的地方，且两份文案不许互相抢同一个例子。

规格：docs/harness-alignment.md §「重新评估的结果」（第一版只做 one-shot spawn）。
"""
import asyncio
import importlib
import sys
from types import SimpleNamespace

sys.path.insert(0, '.')


from app.prompt_registry import get_prompt_registry

an = importlib.import_module("app.langgraph_agent.nodes.agent_node")


def _resp(content="", tool_calls=None):
    return SimpleNamespace(content=content, finish_reason="stop",
                           tool_calls=tool_calls, reasoning_content="")


class _RecordingLLM:
    """把每一轮发出的 messages 记下来，尤其是那条 system。"""

    def __init__(self, script):
        self._script = list(script)
        self.system_prompts = []

    async def stream_chat_with_tools(self, messages=None, tools=None, result=None, **kwargs):
        for m in (messages or []):
            if m.get("role") == "system":
                self.system_prompts.append(m["content"])
        resp = self._script.pop(0) if self._script else _resp("")
        if result is not None:
            result.fill(resp)
        # 只有真的有正文时才 yield —— 带 tool_calls 的那一轮正文就该是空的，
        # 硬塞一句会让 agent_node 同时拿到"正文 + 工具调用"，走的是另一条分支。
        if resp.content:
            yield "#content" + resp.content

    async def chat(self, *args, **kwargs):
        return SimpleNamespace(content="")


# 只在作者准则正文里出现的独特句子（子身份文案不会引用它们，措辞不同）
AUTHOR_ONLY = (
    "确认后直接实施该建议，不要重新评估",
    "用户输入是纯正向反馈",
    "用户用指代词回复时",
    "[写作流程]",
)
CHILD_ONLY = (
    "派你来的那个 Agent 是你唯一的读者",
    "不会有第二个人来回你",
)


def _main_state():
    return {"core": {"session_id": "session_1_x", "context_data": {}, "novel_context": {}}}


def _child_state():
    return {"core": {"session_id": "session_1_x_sub_deadbeef", "context_data": {"delegated": True},
                     "novel_context": {}}}


# ═════════════════════ 1. 旗标决定渲染结果 ═════════════════════


def test_main_prompt_keeps_the_author_dialogue_rules():
    text = an._build_system_prompt(_main_state())

    for kw in AUTHOR_ONLY:
        assert kw in text, f"主 Agent 丢了面向作者的准则：{kw}"
    for kw in CHILD_ONLY:
        assert kw not in text, f"主 Agent 混进了子运行的文案：{kw}"


def test_child_prompt_drops_the_author_rules_and_states_its_reader():
    text = an._build_system_prompt(_child_state())

    for kw in AUTHOR_ONLY:
        assert kw not in text, f"子仍被告知「{kw}」—— 它没有对话历史，这条只会把它引偏"
    for kw in CHILD_ONLY:
        assert kw in text


def test_child_still_gets_the_tool_surface_and_the_gates():
    """分支只换对话准则；工具面与闸门必须一模一样地保留。

    ⚠️ 判据的位置变了，这是刻意的：v3 起 system 里不再有 `[工具]` 清单，
    工具的名称/参数/用法只经由 `tools` 数组递达（单一事实源 = `Tool.description`）。
    所以"子的工具箱有没有被裁"要去查**请求**，不是查那条 system 的文本 ——
    查文本会漏掉真正的失效（数组里没有），也会误报无关的改写（散文换了措辞）。
    """
    from app.langgraph_agent.tool_schemas import get_tool_schemas

    child = an._build_system_prompt(_child_state())
    declared = {s["function"]["name"] for s in get_tool_schemas()}

    for name in ("spawn_subagent", "task_done", "create_chapter"):
        assert name in declared, f"子的工具箱被裁了：{name}"
    for kw in ("[能力目录]", "[数据文件]", "create_chapter"):
        assert kw in child, f"子丢了闸门与坐标类准则：{kw}"


def test_a_child_may_still_delegate():
    """子能再派（深度闸 MAX_DELEGATION_DEPTH 在执行侧，不在提示词侧）。"""
    from app.langgraph_agent.event_log import MAX_DELEGATION_DEPTH
    from app.langgraph_agent.tool_schemas import get_tool_schemas

    assert MAX_DELEGATION_DEPTH == 3
    assert "spawn_subagent" in {s["function"]["name"] for s in get_tool_schemas()}


# ═════════════════════ 2. 主 Agent 文本逐字不变（前缀缓存） ═════════════════════


def test_adding_the_branch_did_not_reshuffle_the_main_prompt():
    """分支不能在主 Agent 那一支留下任何痕迹：未渲染的标记、多出来的空行、准则错位。

    这个模板的全部价值在于"逐字静态 ⇒ 命中 DeepSeek 前缀缓存"。
    改动前已用探针逐字比对过 git HEAD 的渲染结果（完全一致），这里钉的是**往后**的回归：
    再有人加条件块，最容易犯的就是把空行或 Jinja 标记漏进主支 —— 那会静默改变前缀。
    """
    state = _main_state()
    default_text = an._build_system_prompt(state)

    registry = get_prompt_registry()
    asset = registry.get("agent.system")
    explicit = registry.render("agent.system", state, extra_vars={"delegated": False}).content

    assert default_text == explicit, "旗标缺省与显式 False 渲染出了两份文本"
    assert asset is not None and asset.id == "agent.system"

    for marker in ("{%", "{{"):
        assert marker not in default_text, f"主 Agent 的文本里漏出了未渲染的模板标记 {marker}"

    rules = default_text.split("[核心准则]")[1].split("[思考]")[0].strip()
    assert rules.startswith("- 确认即执行"), "作者第一条准则被分支挤走了位置"
    assert "\n\n" not in rules, "条件块在主支的准则之间留下了空行 —— 前缀已经不是原来那份"
    assert rules.count("\n- ") == 8, (
        "准则应是 4 条作者 + 5 条共用，共 9 条"
        "（第 4 条共用的是 v1.29 加的「标点形状不归 agent 处理」——"
        "它住在 {% endif %} 之后，主与子拿到的都是同一条，这正是想要的："
        "闸门对两支一视同仁，准则也就不该分两支说；"
        "第 5 条是 v1.30 加的「章号有两套坐标系」，同一个理由：念法对两支是一样管的）"
    )


# ═════════════════════ 3. 端到端：子真的发出那条 system ═════════════════════


def test_the_child_actually_sends_the_delegated_system_prompt(tmp_path, monkeypatch):
    """上面都在测函数，这条测链路：旗标 → state → agent_node → provider。

    中间任何一环丢了旗标（比如 create_initial_state 把 context_data 覆盖掉），
    单元测试照样全绿，而子在实际跑的时候拿着"确认即执行"去写一整章。
    """
    from app.langgraph_agent.event_log import get_current_event_log
    from app.langgraph_agent.run_context import AgentRunContext
    from app.langgraph_agent.subagent import STATE_COMPLETED, run_subagent_once

    llm = _RecordingLLM([
        _resp("先看一眼", [SimpleNamespace(id="sc1", name="__no_such_tool__", arguments={})]),
        _resp("这是子写出来的成品正文。"),
    ])
    monkeypatch.setattr(an, "get_llm_provider", lambda model: llm)

    async def go():
        async with AgentRunContext(session_id="sess_idp", project_path=tmp_path):
            parent_log = get_current_event_log()
            parent_log.record_turn_start("派个子")
            return await run_subagent_once(
                "写一段开场", parent_log=parent_log, project_path=tmp_path,
                call_id="call_idp", model="deepseek-v4-flash",
            )

    outcome = asyncio.run(go())

    assert outcome.state == STATE_COMPLETED, "子没跑完，本用例的前提不成立"
    assert llm.system_prompts, "子一轮都没发过请求，抓不到 system"
    sent = llm.system_prompts[0]
    for kw in CHILD_ONLY:
        assert kw in sent, f"子实际发给模型的 system 里没有「{kw}」—— 旗标在路上丢了"
    for kw in AUTHOR_ONLY:
        assert kw not in sent, f"子实际收到了作者准则「{kw}」"


def test_flag_carrier_is_the_context_data_the_state_actually_keeps(tmp_path, monkeypatch):
    """钉住载体的形状：`create_initial_state` 之后赋值，不能被它自己的 context_data={} 吃掉。

    换成别的载体（比如新建一个 CoreState 字段）这条会红，那正是我们要的信号 ——
    子的身份目前**只**经由 context_data 传递，没有第二处兜底。
    """
    from app.langgraph_agent.event_log import get_current_event_log
    from app.langgraph_agent.run_context import AgentRunContext
    from app.langgraph_agent.subagent import run_subagent_once

    seen = {}

    async def fake_agent_node(state, config):
        seen["state"] = state
        return {"core": {"status": "completed", "final_output": "x"}}

    # ⚠️ 必须用模块对象，不能用 `import a.b.agent_node as m` —— 那个包里的属性名
    # 已被同名函数覆盖，拿到的会是函数本身。上面那行 importlib 取到的才是模块。
    monkeypatch.setattr(an, "agent_node", fake_agent_node)

    async def go():
        async with AgentRunContext(session_id="sess_carry", project_path=tmp_path):
            return await run_subagent_once(
                "任务", parent_log=get_current_event_log(), project_path=tmp_path,
                call_id="call_carry",
            )

    asyncio.run(go())
    assert seen["state"]["core"]["context_data"]["delegated"] is True
    assert seen["state"]["core"]["session_id"].startswith("sess_carry_sub_")


# ═════════════════════ 4. 委派 / 后台任务的分工要在模型看得见的地方 ═════════════════════


def test_the_delegation_vs_job_boundary_is_told_to_the_model():
    """两个工具的用法例子不许抢同一个场景，而分界判据必须**递到模型手上**。

    此前 submit_job 连进清单都没有，模型只看到它的 schema 里写着"适合全篇扫描/一致性检查" ——
    和委派那条推荐的"通读二十章做一致性核对"是同一件事，两个工具抢一件事，
    挑哪个全看运气。

    判据现在写在两侧的 `Tool.description` 里（v3 起 system 不再手抄工具清单，
    分界属于工具语义，属于它自己的定义）。两侧都要指路：只有 submit_job 提 spawn_subagent
    时，模型从委派那侧看不见退路。
    """
    from app.tools.atomic.job_tools import submit_job_tool
    from app.tools.atomic.subagent_tools import spawn_subagent_tool

    for tool in (submit_job_tool, spawn_subagent_tool):
        assert "执行者要不要思考" in tool.description, (
            f"{tool.name} 的定义里没写分界判据"
        )
        other = "spawn_subagent" if tool is submit_job_tool else "submit_job"
        assert other in tool.description, f"{tool.name} 没往另一侧指路"
    assert "[能力目录]" in an._build_system_prompt(_main_state())


def test_job_description_no_longer_claims_the_delegation_example():
    from app.tools.atomic.job_tools import submit_job_tool

    for stolen in ("一致性检查", "全篇扫描"):
        assert stolen not in submit_job_tool.description, (
            f"submit_job 又声称擅长「{stolen}」—— 那正是 spawn_subagent 推荐给模型的例子"
        )
    assert "spawn_subagent" in submit_job_tool.description, "两边要互相指路，模型才挑得出来"
    assert "chapter_audit" in submit_job_tool.description, "只有这一种 job_type，别说成通用批处理"
