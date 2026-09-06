"""
SSE 推送服务 — per-run 队列 + 投影出流

两类出口：
- `install_projection_sink`：事件流每落地一条 → 折一份投影 patch 出流。
  "干了什么 / 正在干什么 / 接下来干什么"三条车道都在里面，**不需要任何人记得推**。
  系统提示（notice）也走这一条：`push_notice` 只负责落进事实源。
- `push_content` / `push_thought`：逐字**预览**。
  预览不是事实，事实是随后落地的 `assistant/attempt` 与 `assistant/message`
  （它们经由投影 patch 覆盖同一格）。

这里曾有的一条纪律是"不要在对话中间插入 log / metadata 等独立事件类型，
所有信息要么作为 content 文本自然呈现，要么作为 called_tools/actions 内嵌字段"。
它正是本次要拆的东西：内嵌字段没有自己的身份，于是前端只能猜 ——
called_tools 猜"做了什么"（只拿到前 100 字和 4 个入参键）、
无轮的 content 猜"这是谁在说话"（P3/P8 都从那来）。

🔥 并发安全（架构债修复）：队列不再使用全局单例，而是 per-run 队列，
通过 contextvars 绑定到当前 Agent 运行上下文：
- runtime.run() 调用 initialize_sse_queue() 创建本 run 队列并绑定 contextvar
- agent_node 内部 push_content/push_thought 通过 contextvar 取到本 run 队列
- 多会话并发各自持有独立队列，杜绝跨会话串扰
- 保留 initialize_sse_queue/get_sse_queue/reset_sse_queue API 兼容
"""

import asyncio
import contextvars
from typing import Optional, Dict, Any, List
from app.langgraph_agent.sse.schema import SSEEvent, SSEEventBuilder, format_sse_message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== per-run SSE 队列（contextvar 绑定） ====================

_current_sse_queue: "contextvars.ContextVar[Optional[asyncio.Queue]]" = contextvars.ContextVar(
    "sse_queue", default=None
)


def initialize_sse_queue() -> asyncio.Queue:
    """创建当前 run 的 SSE 队列并绑定到 contextvar

    每次调用创建全新队列——多会话并发各自隔离。
    """
    queue: asyncio.Queue = asyncio.Queue()
    _current_sse_queue.set(queue)
    logger.debug("✅ 本 run SSE 队列已创建并绑定")
    return queue


def get_sse_queue() -> Optional[asyncio.Queue]:
    """获取当前 run 的 SSE 队列（contextvar）"""
    return _current_sse_queue.get()


def reset_sse_queue():
    """重置当前 run 的 SSE 队列绑定（run 结束后清理 contextvar）"""
    _current_sse_queue.set(None)
    logger.debug("🔄 本 run SSE 队列已解除绑定")


# ==================== 推送核心 ====================

async def _push(event: SSEEvent):
    """推送事件到当前 run 队列（contextvar 隔离，跨会话安全）"""
    queue = _current_sse_queue.get()
    if queue is None:
        logger.warning("⚠️ 无绑定 SSE 队列（当前 run 未初始化），事件被丢弃")
        return
    # 每一帧都要说得出自己是**哪条会话**发出来的。父运行借道给子运行之后
    # （`AgentRunContext(relay_queue=…)`），一条 SSE 连接上会同时流着两条会话的
    # 补丁，前端只能按这个字段分桶 —— 缺了它，子的第 3 轮就会长到父的第 3 轮上。
    # 归属由运行盖章，不由调用方转述（与 `_coordinates()` 同一个理由）。
    if event.session_id is None:
        event.session_id = wire_session_id()
    try:
        sse_msg = format_sse_message(event)
        await queue.put(sse_msg)
    except Exception as e:
        logger.error(f"❌ 推送 SSE 事件失败: {e}")


# ==================== 归属（会话 / 轮次坐标，都由运行侧盖章） ====================

def wire_session_id() -> Optional[str]:
    """这一帧属于哪条会话 —— 从运行上下文取，不接受调用方转述。

    与下面的 `_coordinates()` 同一个理由：会话归属是"这一次运行"的事实，
    运行上下文就是它的产地。以前它是 `push_content` / `push_thought` 的一个可选形参，
    而**全仓没有一个调用点传过** —— 于是这个字段一律为 None，等于没有。
    它现在有了读者：子运行的进度寄在父那条流上（`AgentRunContext(relay_queue=…)`），
    一份视图同时收到两条会话的补丁，少了归属就会把子的第 3 轮画到父的第 3 轮上。
    """
    from app.langgraph_agent.run_context import get_run_context
    ctx = get_run_context()
    return ctx.session_id if ctx is not None else None


def _coordinates() -> tuple:
    """(turn, step) —— 从事件流自己读，不接受调用方转述。

    以前这两个数由 `push_content(..., round=round_num + 1)` 一路带进来，
    于是有三种坏法：忘了带（P3：无轮话术被排到最前）、带错（与事件流那份不一致）、
    以及同一个数在协议里叫 `round`、在事件流里叫 `step`（P2 的两套解释）。
    现在只有一个来源：`SessionEventLog` 自持的那份，`set_round` 已经在每轮开头设过。
    """
    try:
        from app.langgraph_agent.event_log import get_current_event_log
        log = get_current_event_log()
        if log is None:
            return None, None
        return log.current_turn or None, log.current_round
    except Exception:
        return None, None


# ==================== 统一推送函数 ====================

async def push_content(
    content: str,
    is_streaming: bool = True,
    is_final: bool = False,
    actions: Optional[List[Dict[str, str]]] = None,
):
    """推送正文**预览**（逐字）。

    这不是事实：事实是收尾那条 `assistant/message`，它经由事件流变成投影 patch
    覆盖回来。所以这里刻意不接受 `round=` 形参 —— 一旦可以传，就有人会传，
    传的就是第二套轮次坐标。会话归属同理（这里曾有一个 `session_id` 形参，
    全仓没有一个调用点传过；现在由 `_push` 从运行上下文盖章）。
    """
    turn, step = _coordinates()
    event = SSEEventBuilder.content(
        content=content,
        is_streaming=is_streaming,
        is_final=is_final,
        actions=actions,
        turn=turn,
        step=step,
    )
    await _push(event)


async def push_thought(
    content: str,
    is_streaming: bool = True,
    is_final: bool = False,
):
    """推送推理**预览**（逐字，独立通道，不混入正文）。

    对齐 Anthropic thinking block / DeepSeek reasoning_content：推理与回复在协议层
    分离。落地后的事实是 `assistant/attempt`，它带着同一个 (turn, step) 覆盖这份预览 ——
    所以"实时看到的思考"与"刷新后看到的思考"是同一格，不是两份。
    """
    turn, step = _coordinates()
    event = SSEEventBuilder.thought(
        content=content,
        is_streaming=is_streaming,
        is_final=is_final,
        turn=turn,
        step=step,
    )
    await _push(event)


async def push_notice(
    text: str,
    kind: str = "info",
):
    """系统提示：写进事件流。**出流由投影钩子负责，不在这里推。**

    取代此前 15 处 `push_content(不带轮次)` 的系统话术。那些话以前挤在正文通道里：
    - 前端按 round 排序，无轮的它们被顶到整条链最前（P3）；
    - `❌ 处理失败` 与模型正文长得一模一样（P8）。

    kind 记的是"这件事是什么"（budget / overflow / handoff / limit / quality /
    failure / info），不是"听起来多严重" —— 语气能从主题派生，主题不能从语气反推。
    见 event_log.record_notice。

    这里曾有一句"记完再 `_push` 一个 notice 帧"，签名里也曾有 `session_id`
    （那是给帧准备的，事件流自己知道是哪个会话）。删掉的理由不是少写一行：
    那样同一条提示有**两种上线形态**（notice 帧 + NoticeNode 补丁），
    前端要么画两遍要么挑一遍 —— 而"挑哪一遍画"就是第二份折叠。
    投影挂在落地点之后，落进事实源的东西结构上不可能不出流。
    """
    from app.langgraph_agent.event_log import get_current_event_log

    event_log = get_current_event_log()
    if event_log is None:
        # 没有事件流就没有投影，也就没有出流 —— 与旧实现（无 SSE 队列绑定 → _push
        # 直接 warn 丢弃）丢的是同一批。留一句响的，别让它静默消失。
        logger.warning(f"⚠️ notice 无处可去（当前不在任何运行上下文内）: {text[:80]}")
        return
    event_log.record_notice(kind, text)


async def push_done(session_id: Optional[str] = None):
    """推送会话结束标记"""
    event = SSEEventBuilder.done(session_id=session_id)
    await _push(event)


# ==================== 投影出流（事件流 → 前端） ====================

def _trailing_user_messages(event_log) -> list:
    """取事件流**末尾连续**的几条 `user/message`（按原始顺序）。

    为什么需要它们：`user/message` 由传输层在拿到会话锁之后、本运行上下文建立
    之前写入（它记录的是"这句话到达过"，写入方该是传输层，不是 agent）。
    那次写入用的是另一个 `SessionEventLog` 实例，且此刻投影还没挂上 ——
    于是实时那条流里唯独缺 `user_text`，刷新后才补上。缺的不是数据，是**喂给投影的时机**。

    修法因此不是"让前端自己补一份"（那会长成第二份折叠），也不是"换个地方写"
    （那会把归属改错），而是装钩之后把这几条已经落盘的事件走**同一条** `_sink`
    喂进去。只取末尾连续的那几条：再往前的每一格客户端都已经看见过了 ——
    把历史上每句话都喂一遍，会折出一堆"没人认领"的假诊断。
    """
    from app.langgraph_agent.event_log import EventType

    try:
        events = list(event_log.iter_events())
    except Exception as e:
        # 种子读不到只是"这一轮暂时看不见作者那句话"，不该把整条投影出流一起关掉
        logger.warning(f"⚠️ 投影种子读取失败（轮次照常出流）: {e}")
        return []
    pending = []
    for record in reversed(events):
        if record.get("type") != EventType.USER_MESSAGE:
            break
        pending.append(record)
    pending.reverse()
    return pending


def install_projection_sink(event_log, session_id: Optional[str] = None):
    """把投影挂在事件流上：每落地一条事件，就推一份 patch。

    返回一个 detach 闭包，运行结束时调用它摘钩并把"流读完才知道的事"
    （`Projector.flush()`，例如没人认领的 user/message）补出去。

    为什么挂 `event_log.append` 而不是挂各个 `push_*`：
    挂在 push_* 上，等于要求每个产生事件的人**另外记得**推一份给前端 ——
    忘一处就是 P12（"刷新后才有"），而这类遗忘是静默的、没人会去补测试。
    挂在落地点之后，"进了事实源"与"出了流"就是同一个动作，结构上不可能只做一半。

    为什么每 run 新建一个 `Projector`：patch 是增量，接收方手里已经有本轮之前的
    全部状态（它刚用 GET /transcript 拉过）。从空折起才对得上"这一轮新发生的事"。
    """
    from app.langgraph_agent.transcript import Projector, patch_to_dict

    projector = Projector()
    # 进来之前的槽要还回去：同一个 SessionEventLog 实例被嵌套运行时，
    # 内层"装上再摘成 None"会把外层的投影一起关掉 —— 而内外可能确实是同一个
    # 实例（同一会话、同一作品），这不该是调用方要小心的事。
    previous_sink = event_log.get_sink()

    def _push_patch(patch) -> None:
        queue = _current_sse_queue.get()
        if queue is None:
            return
        frame = format_sse_message(SSEEventBuilder.process(
            patch_to_dict(patch), session_id=session_id or wire_session_id(),
        ))
        # put_nowait：sink 是同步回调（append 里调的），这里 await 不了。
        # asyncio.Queue 无上限，put_nowait 不会抛 QueueFull。
        queue.put_nowait(frame)

    def _sink(record: Dict[str, Any]) -> None:
        patch = projector.feed(record)
        if patch is not None:
            _push_patch(patch)

    # 种子：本次运行开始前已经落盘、还没被任何轮次认领的那几句用户消息。
    # 走 `_sink` 这同一条路（而不是另开一次 feed 并把返回值丢掉）——
    # "事件 → 补丁 → 出流"必须只有一条路，否则种子里折出来的诊断就会掉队，
    # 而掉队的方式恰好是"测试全绿、线上少一条"。
    for record in _trailing_user_messages(event_log):
        _sink(record)

    event_log.set_sink(_sink)

    def detach() -> None:
        event_log.set_sink(previous_sink)   # 还回上一层，而不是一律清空
        tail = projector.flush()
        if tail is not None:
            _push_patch(tail)

    return detach


async def push_error(
    content: str,
):
    """推送错误 —— 走 notice 车道，不再伪装成正文（P8 解）。

    旧实现把错误包成 `type="content"` + `is_final=True`，前端因此没有任何办法
    区分"这是 Agent 的回答"和"这轮炸了"：红色的失败提示长得像正文，
    而 DONE 之后它还会被当成最终回复存进历史。
    """
    await push_notice(content, kind="failure")
