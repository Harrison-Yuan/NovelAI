"""AgentRunContext — 会话级运行上下文（统一生命周期）

对齐 DeepSeek Harness 的 Context 抽象：一次 Agent 执行 = 一个 RunContext，
统一注册/释放会话级 contextvar：

| 组件 | contextvar | 读取方 |
|---|---|---|
| event_log   | get_current_event_log | LLM 客户端层 / 工具注册表 |
| loop_guard  | get_current_guard     | 工具注册表（重复调用检测） |
| token_session| get_current_session  | LLM 统一后处理（token 记账） |
| sse_queue   | get_sse_queue         | push_content / push_thought 等 |
| compactor   | current_compactor_state | 上下文压缩三阶流水线 |

生命周期：`async with AgentRunContext(...)` 进入时先捕获外层绑定再绑定本运行的组件，
退出时**原样恢复外层**——Agent 的任意出口（正常/异常/取消）都不泄漏，也不误伤外层。

这条"捕获—恢复"是嵌套运行的前提：退出时一律置 None 会让子运行的退出把父运行的
绑定一起清掉，父的后续轮次读到 None 且不报错（SSE 队列丢失时 push_content 只 warn）。

对齐 dsh 的价值：
- 单一访问点：get_run_context() 一次拿全会话级组件
- 为 subagent / 权限策略 / 沙箱等能力提供统一挂载点
- 纯重构，无行为变更（消息构建、缓存优化均不受影响）
"""
from __future__ import annotations

import asyncio
import contextvars
from pathlib import Path
from typing import Any, Optional

from app.core.logging_config import get_logger
from app.langgraph_agent.message_compactor import CompactorState
from app.tools.loop_guard import LoopGuardState

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# contextvar 注册（RunContext 是当前会话的唯一入口）
# ═══════════════════════════════════════════════════════════

_current_run_context: "contextvars.ContextVar[Optional['AgentRunContext']]" = contextvars.ContextVar(
    "agent_run_context", default=None
)


def get_run_context() -> Optional["AgentRunContext"]:
    """获取当前 Agent 运行上下文（未在 Agent 执行中时返回 None）"""
    return _current_run_context.get()


def current_project_path() -> Optional[Path]:
    """本次运行正在操作的作品路径。

    在 Agent 运行中，权威是 RunContext 带进来的那一份；不在运行中（HTTP 端点、
    后台任务、脚本）没有"本次运行"这回事，回落到系统当前打开的作品。

    工具层与运行时内部一律经此取路径，不再各自现读全局单例：全局单例只表示
    「用户界面上开着哪本书」，不表示「这一次 Agent 执行在哪本书上工作」。两者
    在单核顺序执行下恰好重合，一旦并发就会分叉 —— 子运行在另一本书上工作，
    却读到用户刚切换过去的那本。
    """
    ctx = _current_run_context.get()
    if ctx is not None:
        return ctx.project_path
    from app.services.project.project_context import project_context
    return project_context.get_project_path()


def current_attribution() -> "tuple[Optional[str], Optional[int]]":
    """这一次工具调用属于「哪条会话的第几轮」，返回 `(session_id, turn_seq)`。

    不在任何 Agent 运行内（HTTP 端点、后台任务、脚本）返回 `(None, None)` ——
    那是真话，不是缺省值：**作者手动保存的正文本来就不属于任何一轮 AI 任务**，
    把它折成 0 或 1 会让"这版是谁改的"重新变成猜。

    为什么要单独一个入口，而不是让调用方一路 `get_run_context().event_log.current_turn`：
    归属这件事会同时被提案层、版本层、撤回端点需要，抄三遍就会长出三种口径
    （"轮次"到底从 0 起还是从 1 起、子运行算父的轮还是自己的轮，都是这类）。

    轮次权威只有一处：`SessionEventLog.current_turn`（1 起，`record_turn_start`
    先自增再落事件，所以轮内读到的就是当前轮）。`run_context.py` 文件头那条纪律
    在这里同样成立——轮号由事件流持有，工具层只读不搬。

    ⚠️ 不要在采纳提案的 HTTP 端点里调它：那一刻不在任何轮次之内，读到的要么是
    (None, None)，要么更糟 —— 撞上另一个正在跑的 Agent 的轮次，把作者的点击记到
    别人头上。正确做法是从提案身上读**产生它时**记下的归属（见 chapter_proposal.Proposal）。
    """
    ctx = _current_run_context.get()
    if ctx is None:
        return None, None
    try:
        return ctx.session_id, ctx.event_log.current_turn
    except Exception as e:  # noqa: BLE001
        # 归属拿不到只是少一份元数据，不该让一次正常的工具调用失败
        logger.debug(f"归属读取失败（按无归属处理）: {e}")
        return ctx.session_id, None


# ═══════════════════════════════════════════════════════════
# 这一发请求是哪版 prompt 打的（Step 0：让"改了 prompt 之后有没有变好"可比）
# ═══════════════════════════════════════════════════════════


def set_prompt_stamp(stamp: Optional[dict]) -> None:
    """把本轮渲染出来的 prompt 指纹挂到**本次运行**上（None = 清掉）。

    为什么挂在 RunContext 上而不是一个独立的 contextvar：运行是可以嵌套的
    （`spawn_subagent` 在同一条协程链上开自己的 RunContext）。独立 contextvar 要自己
    管 push/pop，漏一次 pop 的结果是**子运行的号串到父运行头上**——而父的那一发请求
    用的是另一支模板（`delegated` 旗标），串了号就等于把两份不同的 prompt 记成同一版。
    挂在这里，`__aexit__` 恢复外层绑定那一步已经把号切回去了，不需要新增一份生命周期。

    不在任何运行内（HTTP 端点直接调模型、后台蒸馏）时是 no-op：那一发请求本来就没有
    "哪版 system prompt"这回事，`current_prompt_stamp()` 会据实念成 `unrecorded`。
    """
    ctx = _current_run_context.get()
    if ctx is None:
        return
    ctx._prompt_stamp = stamp


def current_prompt_stamp() -> Optional[dict]:
    """本次运行的 prompt 指纹；不在运行内 / 还没渲染过 ⇒ None（调用方负责念成 `unrecorded`）。"""
    ctx = _current_run_context.get()
    return None if ctx is None else ctx._prompt_stamp


# ═══════════════════════════════════════════════════════════
# AgentRunContext
# ═══════════════════════════════════════════════════════════

class AgentRunContext:
    """会话级运行上下文（统一生命周期管理）

    用法：
        async with AgentRunContext(session_id="s1") as ctx:
            ctx.event_log.record_turn_start(...)
            # agent_node / LLM / 工具层通过 contextvar 自动访问
    """

    def __init__(self, session_id: str, project_path: Optional[Path] = None,
                 user_id: Optional[int] = None,
                 relay_queue: Optional["asyncio.Queue"] = None):
        """
        Args:
            relay_queue: 把本次运行的出流**寄到别人那条队列**上（子运行用）。
                默认 None = 自己建一份。为什么要能寄：子运行不在任何 HTTP 请求里，
                它自己那份队列没有读者 —— patch 推进去就是丢进黑洞，于是"作者实时
                看到子在写什么"这件事没法成立。谁的流有人在读，就借谁的走。
                借道不改归属：每一帧仍带着**本次运行**的 session_id
                （见 `sse.service.wire_session_id`），前端据此分桶，
                不会把子的第 3 轮画到父的第 3 轮上。
        """
        self.session_id = session_id
        self.project_path = project_path
        self.user_id = user_id
        self._event_log = None
        self._loop_guard = None
        # 给了 relay 就等于"这份队列已经有了"，下面的懒建因此不会触发
        self._sse_queue = relay_queue
        self._compactor_state = None
        # 本轮 prompt 的指纹（哪版 system 资产、哪几份能力正文、注入了哪几段）。
        # 它跟着运行走而不是做成独立 contextvar，理由见文件里 `set_prompt_stamp` 那段。
        self._prompt_stamp: Optional[dict] = None
        # 投影出流的摘钩函数（__aenter__ 装、__aexit__ 卸），见下方说明
        self._detach_projection: Optional[Any] = None
        # 进入前各 contextvar 的原值；退出时据此恢复（None 表示进入前就没有绑定）
        self._outer: Optional[dict] = None

    # ── 组件访问 ──

    @property
    def event_log(self):
        """会话事件流（唯一事实源）"""
        if self._event_log is None:
            from app.langgraph_agent.event_log import open_session_event_log
            if self.project_path:
                try:
                    self._event_log = open_session_event_log(self.project_path, self.session_id)
                except Exception as e:
                    logger.debug(f"事件流创建失败: {e}")
            if self._event_log is None:
                # 无项目时用内存临时文件，保证不崩溃（Agent 执行仍可记录）
                import tempfile
                tmp = Path(tempfile.mkdtemp(prefix="runctx_"))
                self._event_log = open_session_event_log(tmp, self.session_id)
        return self._event_log

    @property
    def loop_guard(self) -> LoopGuardState:
        """循环守卫（重复工具调用检测）"""
        if self._loop_guard is None:
            self._loop_guard = LoopGuardState()
        return self._loop_guard

    @property
    def sse_queue(self) -> "asyncio.Queue":
        """per-run 流式队列"""
        if self._sse_queue is None:
            self._sse_queue = asyncio.Queue()
        return self._sse_queue

    @property
    def compactor_state(self) -> CompactorState:
        """上下文压缩器状态（L1 滑出 / L2 压缩池 / 交接计数）"""
        if self._compactor_state is None:
            self._compactor_state = CompactorState()
        return self._compactor_state

    # ── 生命周期 ──

    async def __aenter__(self) -> "AgentRunContext":
        """进入：记住外层绑定，再绑定本运行的全部会话级 contextvar"""
        from app.langgraph_agent.event_log import (
            get_current_event_log,
            set_current_event_log,
        )
        from app.tools.loop_guard import get_current_guard, set_current_guard
        from app.langgraph_agent.sse.service import (
            get_sse_queue,
            set_sse_queue,
        )
        from app.llm.token_tracker import get_current_session, set_current_session
        from app.langgraph_agent.message_compactor import (
            current_compactor_state,
            set_current_compactor_state,
        )

        # 外层原值必须逐条记住。运行上下文是可以嵌套的（子运行在同一条协程链上
        # 开自己的 RunContext），进入时如实捕获、退出时原样恢复，嵌套才成立。
        self._outer = {
            "run_context": get_run_context(),
            "event_log": get_current_event_log(),
            "guard": get_current_guard(),
            "sse_queue": get_sse_queue(),
            "session": get_current_session(),
            "compactor": current_compactor_state(),
        }

        _current_run_context.set(self)
        set_current_event_log(self.event_log)
        set_current_guard(self.loop_guard)
        set_sse_queue(self.sse_queue)
        set_current_session(self.session_id)
        set_current_compactor_state(self.compactor_state)

        # 🔥 投影出流：本次运行的事件流每落地一条事件，就往本 run 的 SSE 队列
        # 推一份投影补丁。装在这里而不是装在 runtime 里，是因为**生命周期与运行
        # 完全重合**的东西就该由运行的进出管：runtime 里任何一条提前 return 或
        # 异常路径忘了摘钩，下一位读者就会收到上一位的 patch。
        # 子运行因此自动也有投影可看 —— §8 那条"子与父必须是同一个 Transcript
        # 类型"的反向验证，靠的是这里装的是同一个钩子，而不是父运行替它转述。
        from app.langgraph_agent.sse.service import install_projection_sink

        self._detach_projection = install_projection_sink(
            self.event_log, self.session_id
        )

        logger.debug(f"🟢 RunContext 进入: session={self.session_id}")
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """退出：恢复到进入前的绑定（正常/异常/取消均走此路径）

        此前的实现是一律置 None。嵌套运行下那等于子的退出把父的绑定清空：
        父的后续轮次读到 event_log=None、sse_queue=None，push_content 因
        「无绑定队列」直接丢事件且不报错（sse/service.py 只 warn）。
        """
        from app.langgraph_agent.event_log import set_current_event_log
        from app.tools.loop_guard import set_current_guard
        from app.langgraph_agent.sse.service import set_sse_queue
        from app.llm.token_tracker import set_current_session
        from app.langgraph_agent.message_compactor import (
            set_current_compactor_state,
        )

        outer = self._outer or {}
        # 🔥 必须先摘投影钩：detach 会往**本 run 的队列**补最后一条 flush patch，
        # 而它靠 contextvar 找队列。等下面把 sse_queue 恢复成外层的，这条就跑到
        # 别人的流里去了（或者因为外层已关闭而静默丢掉）—— 后者正是最难查的那种丢法。
        if self._detach_projection is not None:
            try:
                self._detach_projection()
            except Exception as e:
                logger.warning(f"⚠️ 摘除投影钩失败（不影响运行收尾）: {e}")
            self._detach_projection = None

        _current_run_context.set(outer.get("run_context"))
        set_current_event_log(outer.get("event_log"))
        set_current_guard(outer.get("guard"))
        set_sse_queue(outer.get("sse_queue"))
        set_current_session(outer.get("session"))
        set_current_compactor_state(outer.get("compactor"))
        self._outer = None

        logger.debug(f"🔴 RunContext 退出: session={self.session_id}")
