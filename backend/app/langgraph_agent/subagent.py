"""one-shot 子运行（委派）—— 形态由 `docs/harness-alignment.md` §「决策：不引入 subagent」
的「重新评估的结果」一节钉死：**只做 one-shot，明确不做 continuable**。

一次委派 = 三件已经在别处实现的东西凑起来，这里不新增任何第四种机制：

| 事实 | 唯一的表示 |
|---|---|
| 子的过程 | 子自己那条 `events/{child}.jsonl`（同一套事件字典） |
| 父 ↔ 子的血缘 | 子文件首事件的 `session/created`（`open_delegated_child_log` 写） |
| 父侧那一格指向子 | 父流里的 `subagent/spawn`（**派发时刻**就有，按 call_id 归格） |
| 子花掉的钱 | `settle_child_run` 并回父会话的账（成本熔断因此看得见子） |
| 子的实时进度 | 子的投影 patch **借父那条队列**出流（`AgentRunContext(relay_queue=…)`），每一帧仍写着子的 session_id |
| 父侧面板上那一格 | 就是那次工具调用的 `ToolNode`（派发即 running，返回即 ok/error） |

刻意**不做**的那一半：continuable（子活着时父怎么办 —— residency、settlement 队列、
FIFO、树级挂起、冷恢复、descriptor 版本化，harness 为它写了 1727 行）。
one-shot 用两个粗粒度替代物顶掉它：一个时间闸 + 一棵已经存在的取消树。

也刻意**不做**上下文继承：one-shot 的价值正是"子从任务描述起笔、带自己的角色"，
把父的消息链复制过来就变成 `fork()`，而 `fork()` 是另一条路径（它服务于"从中间继续"）。
"""
from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 一次委派的默认时间闸（秒）。子跑飞了不该把父吊死 —— 这是 one-shot 形态里
# 顶替"harness 那套子生命周期管理"的那根柱子。设这么大是因为一个子要写完一整章，
# 但它必须是**有限**的：无超时的委派等于把一个不可恢复的挂起交给模型决定。
DEFAULT_SPAWN_TIMEOUT_S = 600

# 结局取值。`timeout` 与 `cancelled` 分开记，是因为它们的读者不同：
# 前者意味着"父该换个做法或调大闸"，后者意味着"用户不要了"——混成一个
# "failed" 就是让面板替作者下一个他没做过的结论。
STATE_COMPLETED = "completed"
STATE_FAILED = "failed"
STATE_TIMEOUT = "timeout"
STATE_CANCELLED = "cancelled"


@dataclass(frozen=True)
class SubagentOutcome:
    """一次委派的结论 —— 父侧引用节点与工具返回值的数据源。

    ⚠️ 这里的 `answer` / `counts` / `metadata` **全部取自子会话的投影**
    （`fold_session`），不是从子的正文里正则出来的。投影是过程的唯一权威表示，
    这一层如果再折一次，就是本次重构拆掉的那第二份折叠换了个地方长回来。
    """
    child_session_id: str
    delegation_depth: int
    state: str
    answer: str = ""
    counts: Dict[str, int] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.state == STATE_COMPLETED

    def to_tool_message(self) -> str:
        """回传给模型的那段文本。

        只给结论 + 一个可查的坐标：中间步骤**没有丢**，它们在子的 jsonl 里，
        聚合读走 `GET /sessions/{child}/transcript`。这正是当初否决 subagent 的
        理由 1（"蒸馏回传会丢掉一致性依据"）如今不再成立的地方。
        """
        head = f"【子运行 {self.child_session_id} · {self.state}】"
        if not self.ok:
            reason = self.error or "子运行未正常完成"
            # 没跑完也把它说出来的那段带上：作者要判断的是"差多远"，
            # 只看一句"失败了"等于把半章稿子藏起来。
            return f"{head} {reason}" + (f"\n\n{self.answer}" if self.answer else "")
        tokens = self.metadata.get("tokens")
        cost = self.metadata.get("cost_rmb")
        tail = []
        if tokens:
            tail.append(f"{tokens} tokens")
        if cost:
            tail.append(f"¥{float(cost):.4f}")
        stat = f"（{self.counts.get('tool_calls', 0)} 次工具 · {'，'.join(tail)}）" if tail else ""
        return f"{head}{stat}\n\n{self.answer}"


def new_child_session_id(parent_session_id: str) -> str:
    """子会话 id：带父前缀 + 一次性随机尾。

    带父前缀不是为了好看 —— 一条被孤立的子会话（父已删）也得能看出它是谁派的，
    而 `session/created` 那行只存在于子文件里，文件本身可能先没了。
    """
    return f"{parent_session_id}_sub_{uuid.uuid4().hex[:8]}"


async def run_subagent_once(
    task: str,
    *,
    parent_log,
    project_path: Path,
    call_id: Optional[str] = None,
    user_id: Optional[int] = None,
    model: Optional[str] = None,
    timeout_s: int = DEFAULT_SPAWN_TIMEOUT_S,
) -> SubagentOutcome:
    """派一个 one-shot 子运行，等它跑完，把账结回父会话。

    Args:
        task: 交给子的任务描述（就是子的第一条用户消息）
        parent_log: 父会话的事件流 —— **用运行上下文里那一份**
            （`get_current_event_log()`），不要在这里 `open_session_event_log(父)`：
            打开一个会话会跑崩溃修复。正在跑的父由取消树里的令牌标着"有活写入方"，
            修复因此会跳过它 —— 但那只是**这条路径**安全，换个不在运行内的父会话 id
            就照着活轮补 `turn/end` 了。同一个句柄还省一次开文件与一遍全量读。
            父会话 id 也从这里取，不另设参数：两处说同一件事就有两处会不一致。
        project_path: 子在**哪本书**上工作 —— 必传，不从全局"当前打开的作品"猜：
            那个单例表示"界面上开着哪本书"，父子并发时它会被人改掉（见
            `run_context.current_project_path` 的同款理由）。缺它就直接拒绝，
            不能让子落进临时目录"假装跑成功"。
        timeout_s: 时间闸，到点取消子并记 `timeout`
        call_id: 发起这次委派的 tool_call id —— 委派指针的**归属凭据**。
            由 `spawn_subagent` 从 `registry.get_current_call_id()` 取来。缺了它
            委派照样跑（子的会话与血缘头都在），但父侧那一格挂不上指针，
            投影会报 `unattached_delegation` —— 响，而不是静默丢掉。

    本函数**会抛** `ValueError`（血缘闸拒绝：成环 / 超深 / 缺参数 / 子会话已存在）——
    那是调用方（spawn 工具）该如实告诉模型的失败，不是运行时故障。
    除此之外一律返回 `SubagentOutcome`，失败也带 state/error 回来：
    子失败是委派的一种结局，不是一种异常。
    """
    from app.langgraph_agent.cancellation_manager import get_cancellation_manager
    from app.langgraph_agent.event_log import (
        open_delegated_child_log, open_session_event_log,
    )
    from app.langgraph_agent.run_context import AgentRunContext
    from app.langgraph_agent.sse.service import get_sse_queue
    from app.langgraph_agent.state import NovelContext, create_initial_state
    from app.langgraph_agent.nodes.agent_node import agent_node
    from app.langgraph_agent.transcript import fold_session
    from app.llm.token_tracker import settle_child_run

    if not (task or "").strip():
        raise ValueError("委派必须带任务描述：子运行的第一条用户消息不能是空串")
    if parent_log is None:
        raise ValueError(
            "委派需要父会话的事件流（血缘与结算都以它为键）；"
            "不在任何运行上下文里就无法委派 —— 不要去开一个假的"
        )

    parent_session_id = parent_log.session_id
    child_session_id = new_child_session_id(parent_session_id)
    # 血缘闸（成环 / 超深）在这里就会拒 —— 拒在**开文件之前**，不留半截子会话
    child_log = open_delegated_child_log(project_path, parent_log, child_session_id)
    depth = child_log.delegation_depth
    # 委派词必须成为子自己那条流的第一条用户消息，而且要赶在子开轮之前。
    # 投影的 `user_text` 只认 `chat/message(user)`（`turn/start` 那格带的话术是给恢复用的），
    # 少这一条，展开委派格看见的是"没有上文的第 1 轮"，点进子会话更是完全看不出
    # 它领到的是什么活 —— 实测过一次真实委派，那一格就是这样空的。
    # 直接写 `child_log` 而不是走 `save_chat_message`：后者按运行上下文解析作品目录，
    # 而此刻还在**父**的上下文里，父子的书不是同一本时消息就落错了盘。
    child_log.record_chat_message("user", task)

    # 指针在**派发时刻**进父的流 —— 作者的"展开看它"要在那一格还转圈时就能点，
    # 而不是等子把一整章写完。这是这条事件存在的全部理由。
    if not call_id:
        logger.warning(
            f"⚠️ 委派没拿到 call_id（{child_session_id}）：父侧那一格挂不上指针，"
            "投影会记 unattached_delegation。经 registry 调用不会有这个问题。"
        )
    parent_log.record_subagent_spawn(
        child_session_id=child_session_id, delegation_depth=depth, call_id=call_id)

    uid = str(user_id if user_id is not None else "")
    state = create_initial_state(
        user_input=task, user_id=uid, session_id=child_session_id,
        context=NovelContext(user_id=uid),
    )
    state["core"]["session_id"] = child_session_id
    # 子吃的是**同一份** agent.system 模板，只换一个旗标：那套面向作者的对话准则
    # （确认即执行 / 反馈识别 / 指代绑定 / 提议要具体）在这里全是误导 —— 子没有对话历史，
    # task 就是它收到的全部指令，也不会有第二条消息。模板按这个旗标走另一支。
    # 不另造一份模板：那 30 行工具清单会立刻开始漂移，而两份引导本来就得说同一件事。
    state["core"]["context_data"] = {**(state["core"].get("context_data") or {}), "delegated": True}

    mgr = get_cancellation_manager()
    mgr.create_token(child_session_id, parent_session_id=parent_session_id)

    # 子的出流**借父那条队列**：子不在任何 HTTP 请求里，它自己那份队列没有读者，
    # patch 推进去就是丢进黑洞 —— 于是"作者实时看到子在写什么"这件事没法成立。
    # 谁的流有人在读，就借谁的走。归属不变：每一帧仍写着子的 session_id
    # （投影钩子按子的运行上下文盖章），前端据此分桶，不会把子的第 3 轮画到父的第 3 轮上。
    # 在这里取（还在父的上下文里），不在 `_body` 里取 —— 那里第一步就要换成子的上下文。
    relay_queue = get_sse_queue()

    async def _body():
        # RunContext 在子里自己开：子的 event_log / token 会话都是它自己的那一份，
        # 退出时恢复外层（嵌套契约已由 run_context 的测试钉住）。
        async with AgentRunContext(
            session_id=child_session_id, project_path=project_path, user_id=user_id,
            relay_queue=relay_queue,
        ):
            return await agent_node(state, None)

    # 独立 Task 跑：contextvar 因此不会外溢到父那条协程链上，
    # 而取消树可以按 session 精确命中它（父被取消 → 级联 cancel → 这里收到 CancelledError）。
    runner = asyncio.ensure_future(_body())
    mgr.register_task(child_session_id, runner)

    error = ""
    try:
        done, _ = await asyncio.wait({runner}, timeout=timeout_s)
        if not done:
            state_name = STATE_TIMEOUT
            error = f"子运行超过 {timeout_s}s 未结束，已取消"
            runner.cancel()
        else:
            state_name = STATE_COMPLETED
        try:
            await runner
        except asyncio.CancelledError:
            state_name = STATE_CANCELLED if state_name != STATE_TIMEOUT else state_name
            error = error or "子运行被取消（父会话取消级联，或用户取消）"
        except Exception as e:  # 子自己炸了：这是委派的一种结局，不上抛
            state_name = STATE_FAILED
            error = str(e)
            logger.warning(f"⚠️ 子运行失败: {child_session_id}: {e}")
    finally:
        # 走到这里 runner 还没结束，只剩一种情况：本协程自己被人取消了
        # （取消树没经过 manager，比如任务被直接 cancel）。必须手动收掉子 ——
        # 不然它留着把一整章写完，而已经没有人在读它的结果了。
        if not runner.done():
            runner.cancel()
        # 结算必须在**任何**出口都跑一遍（包括往上抛的 CancelledError）：
        # 钱已经花了。少结一次，父的预算就少一笔，而这件事没有任何别的信号会暴露。
        try:
            meta = settle_child_run(child_session_id, parent_session_id, model)
        except Exception as e:
            logger.warning(f"⚠️ 子运行结算失败（账没并回父会话）: {e}")
            meta = {}
        mgr.cleanup(child_session_id)

    # 结论取自子的投影（唯一权威），不读 agent_node 的返回 dict：
    # 那个结构是消息链状态，不是"作者看得见的那一份过程"。
    # 这里 open 子会话是安全的，而且必要：子已经没有活的写入方，打开时跑的崩溃修复
    # 正好把超时/砍断那一轮闭合，父侧引用节点看到的因此是一份合法重放，不是半截流。
    answer, counts = "", {}
    try:
        tr = fold_session(open_session_event_log(project_path, child_session_id))
        if tr.turns:
            last = tr.turns[-1]
            answer = last.answer
            counts = dict(last.counts)
            if last.status and last.status != "completed" and state_name == STATE_COMPLETED:
                state_name = STATE_FAILED
                error = f"子运行自身以 {last.status} 收尾"
    except Exception as e:
        logger.warning(f"⚠️ 子运行投影读取失败（结论退化为空）: {e}")

    outcome = SubagentOutcome(
        child_session_id=child_session_id, delegation_depth=depth,
        state=state_name, answer=answer, counts=counts, metadata=meta, error=error,
    )
    logger.info(
        f"🌱 子运行结束: {child_session_id} state={state_name} "
        f"tokens={meta.get('tokens')} cost=¥{meta.get('cost_rmb')}"
    )
    return outcome
