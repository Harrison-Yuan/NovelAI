"""
工具注册表（EventBus 瀑布管道版）

对齐 DeepSeek Harness 的 waterfall 事件模型 + Cordis 事件总线：
- **pre-execute 瀑布**（"tools/pre-execute"，serial 模式）：执行前拦截/审批/审计，
  任一钩子返回 ToolResult 即短路（拒绝执行）
- **execute**：工具本体
- **post-execute 瀑布**（"tools/post-execute"，waterfall 模式）：执行后审计/记录/
  改写结果，钩子链式改写 result（不短路，与原语义一致）
- **tools/executed**（emit 模式）：工具执行完成广播（为 watch/notice 等预留）

权限策略可插拔：审批、白名单、限流、审计全部是事件监听器，注册即生效。
新增策略（如 E2B 沙箱前检、配额限制）只需 add_pre_execute_hook()。
"""
import contextvars
from dataclasses import dataclass
from typing import Dict, List, Optional, Callable, Awaitable
from app.tools.base import Tool, ToolResult, ToolCategory, RiskLevel, ErrorCode, fail
from app.events.bus import get_event_bus, MODE_SERIAL, MODE_WATERFALL
from app.core.logging_config import get_logger

logger = get_logger(__name__)

#: 正在执行的那一次工具调用的凭据（`call_id`）。
#:
#: 为什么工具本体需要看到它：`spawn_subagent` 要在**派发时刻**就往父的事件流里写一条
#: `subagent/spawn`（父侧那一格得在子还在跑的时候就带上指针），而那条指针必须说得出
#: "属于哪一格" —— 也就是本次调用的 call_id。从参数里传的话，等于每个需要它的工具
#: 都要在模型可见的签名上多一格，而它根本不是模型该填的东西。
#:
#: 用 contextvar 而不是实例属性，是为了并发下的正确归属：同轮的多个工具由
#: `asyncio.gather` 并发执行，而 `await` 会让它们交错。contextvar 在每个
#: `Task` 里是独立副本，所以两个并发调用各看到自己那一个。
_current_call_id: "contextvars.ContextVar[Optional[str]]" = contextvars.ContextVar(
    "current_tool_call_id", default=None
)


def get_current_call_id() -> Optional[str]:
    """本次工具调用的 call_id；不在任何工具执行之内则返回 None。"""
    return _current_call_id.get()


@dataclass(frozen=True)
class ToolCallContext:
    """本次工具调用的请求方身份 —— 策略判"该怎么办"时的依据。

    钩子此前只拿到 (tool_name, parameters)，等于假定"同一个工具不分谁在调，
    策略都一样"。这个假定的覆盖面正在收窄：工具层需要按调用者区分审批要求、
    限流额度与审计归属，而这些信息在 (tool_name, parameters) 里一个都没有。

    - `session_id`：发起本次调用的会话；None 表示不在任何 Agent 运行内
      （HTTP 端点、后台任务直接调工具）。
    - `tool`：注册表里的工具本体，`approval_required` / `risk_level` / `skill`
      都从这里读——策略要看的正是"这个工具声明了什么"，而声明只有注册表知道。
    """

    session_id: Optional[str]
    tool: Tool


# 钩子签名：
#   PreExecuteHook  (tool_name, parameters, ctx) -> Optional[ToolResult]
#     返回非 None → 短路拦截（拒绝执行），返回结果直接作为 execute() 返回值
#   PostExecuteHook (tool_name, parameters, result) -> Optional[ToolResult]
#     返回非 None → 替换最终结果（供审计改写/兜底纠错）

PreExecuteHook = Callable[[str, Dict, "ToolCallContext"], Awaitable[Optional[ToolResult]]]
PostExecuteHook = Callable[[str, Dict, ToolResult], Awaitable[Optional[ToolResult]]]

# 事件名（与 harness 命名一致，供外部监听）
EVENT_PRE_EXECUTE = "tools/pre-execute"
EVENT_POST_EXECUTE = "tools/post-execute"
EVENT_EXECUTED = "tools/executed"


def _current_session_id() -> Optional[str]:
    """发起本次工具调用的会话 id；不在任何 Agent 运行内时为 None。

    惰性 import：工具层是底座，运行上下文建在它之上，模块级互相引用会成环。
    """
    try:
        from app.langgraph_agent.run_context import get_run_context
        ctx = get_run_context()
        return ctx.session_id if ctx is not None else None
    except Exception:  # noqa: BLE001
        return None


def audit_approval_declarations() -> PreExecuteHook:
    """声明了 approval_required 的工具：记一笔，放行。

    这个监听器存在的理由是消除"接缝有、生产无策略"：Tool.approval_required
    此前全仓零读取方，它既不是开关也不产生拦截，而 web_fetch 的描述与系统提示词
    都写着「需审批」。现在的口径是**审计放行** —— 高风险调用留下带会话归属的
    日志行，但不中断用户手上正在跑的活儿。

    为什么不是"真的停下来等人确认"：那需要一条 SSE → 前端确认 → 回执端点 → 挂起
    等待的往返通道，是一个独立特性，不是本策略的一个开关。等它落地时改这里
    返回 fail(PERMISSION_DENIED) 或返回一个待确认结果即可，接缝与签名都已就位。

    为什么不再往会话事件流里加一个 approval 字段：record_tool_result 处就写着
    前车之鉴 —— 曾经塞进去的 meta.diffs 因全仓零读者被整体拆除。声明了却没人读
    的字段就是第二份事实，迟早和真相不一致。工具"被调过"这件事本来就有
    tool/call 事件承载，不需要再记一遍。
    """
    async def _audit(
        tool_name: str, parameters: Dict, ctx: "ToolCallContext"
    ) -> Optional[ToolResult]:
        if ctx.tool.approval_required:
            logger.warning(
                f"🔍 审批策略=审计放行: {tool_name} "
                f"risk={ctx.tool.risk_level.value} "
                f"session={ctx.session_id or '（不在 Agent 运行内）'}"
            )
        return None

    return _audit


class ToolRegistry:
    """工具注册表（EventBus 瀑布管道版）"""

    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._categories: Dict[str, List[str]] = {}
        # 🔥 瀑布钩子管道托管到全局 EventBus（统一扩展点，注册即生效）
        self._bus = get_event_bus()
        self._disposers: List[Callable[[], None]] = []
        self._policies_installed = False

    # ═══════════════════════ 内建策略 ═══════════════════════

    def install_builtin_policies(self) -> None:
        """装配内建策略（幂等）。由 tools/loader.auto_load_tools() 在装载工具后调用。

        没有这一步，"审批链"就只是接缝：`add_pre_execute_hook` 挂在 EventBus 上，
        生产环境一个监听器都不注册，`Tool.approval_required` 全仓零读取方 ——
        web_fetch 的文案与系统提示词写着「需审批」，实际直接执行。
        """
        if self._policies_installed:
            return
        self._policies_installed = True
        self.add_pre_execute_hook(audit_approval_declarations())

    # ═══════════════════════ 钩子注册（Seam：注册即扩展） ═══════════════════════

    def add_pre_execute_hook(self, hook: PreExecuteHook) -> None:
        """注册执行前瀑布钩子（审批/拦截/改写参数策略）

        内部转为 "tools/pre-execute" 事件监听器（serial 模式）：
        任一监听器返回 ToolResult 即短路拒绝执行。
        钩子抛异常 → 转为 INTERNAL fail 拦截（策略异常不放行）。
        """
        async def _safe_hook(
            tool_name: str, parameters: Dict, ctx: "ToolCallContext"
        ) -> Optional[ToolResult]:
            try:
                return await hook(tool_name, parameters, ctx)
            except Exception as e:
                logger.error(f"❌ pre-execute 钩子异常: {tool_name}: {e}")
                return fail(f"策略检查失败: {e}", ErrorCode.INTERNAL)

        self._disposers.append(
            self._bus.on(EVENT_PRE_EXECUTE, _safe_hook, mode=MODE_SERIAL)
        )
        logger.debug(f"🔌 注册 pre-execute 钩子: {getattr(hook, '__name__', hook)}")

    def add_post_execute_hook(self, hook: PostExecuteHook) -> None:
        """注册执行后瀑布钩子（审计/记录/结果改写）

        内部转为 "tools/post-execute" 事件监听器（waterfall 模式）：
        链式改写 result——每个监听器可基于前一监听器的结果再次改写。
        钩子抛异常 → 保持当前结果（与原语义一致）。
        """
        async def _wf(current_result: ToolResult, tool_name: str, parameters: Dict) -> Optional[ToolResult]:
            try:
                return await hook(tool_name, parameters, current_result)
            except Exception:
                return None

        self._disposers.append(
            self._bus.on(EVENT_POST_EXECUTE, _wf, mode=MODE_WATERFALL)
        )
        logger.debug(f"🔌 注册 post-execute 钩子: {getattr(hook, '__name__', hook)}")

    def dispose_hooks(self) -> None:
        """解绑本实例挂到 EventBus 上的全部钩子

        🔥 钩子的宿主是全局 EventBus 单例，不是注册表实例本身。
        只丢引用不解绑 → 钩子会跨实例存活，把拦截策略泄漏给"全新"的注册表
        （审批/拦截链路属 fail-closed，泄漏后表现是工具莫名被拒且极难排查）。
        """
        for dispose in self._disposers:
            try:
                dispose()
            except Exception as e:
                logger.warning(f"⚠️ 解绑钩子失败: {e}")
        self._disposers.clear()

    # ═══════════════════════ 工具管理 ═══════════════════════

    def register(self, tool: Tool):
        """注册工具"""
        if tool.name in self._tools:
            logger.debug(f"Tool '{tool.name}' already registered, overwriting")

        self._tools[tool.name] = tool

        # 添加到分类
        cat_value = tool.category.value if hasattr(tool.category, 'value') else str(tool.category)
        if cat_value not in self._categories:
            self._categories[cat_value] = []
        if tool.name not in self._categories[cat_value]:
            self._categories[cat_value].append(tool.name)

        logger.debug(f"✅ 注册工具: {tool.name} (category={cat_value}, risk={tool.risk_level.value})")

    def get(self, tool_name: str) -> Optional[Tool]:
        """获取工具

        先精确匹配，失败后归一化容错（小写 + 去下划线，对齐 trae-agent
        _normalize_name）——LLM 可能把 read_file 写成 readFile / ReadFile。
        """
        tool = self._tools.get(tool_name)
        if tool is not None:
            return tool
        norm = tool_name.lower().replace("_", "")
        for name, t in self._tools.items():
            if name.lower().replace("_", "") == norm:
                return t
        return None

    def list_tools(self, category: Optional[str] = None) -> List[Tool]:
        """列出所有工具"""
        if category:
            tool_names = self._categories.get(category, [])
            return [self._tools[name] for name in tool_names]
        return list(self._tools.values())

    def list_categories(self) -> List[str]:
        """列出所有分类"""
        return list(self._categories.keys())

    # ═══════════════════════ 执行（瀑布管道） ═══════════════════════

    async def execute(
        self,
        tool_name: str,
        parameters: Dict,
        *,
        call_id: Optional[str] = None,
        argument_error: str = "",
    ) -> ToolResult:
        """执行工具，并把这一次调用完整地记进会话事件流。

        Args:
            call_id: 模型铸造的 tool_call id。它决定"哪条 result 配哪条 call"，
                必须一路带到展示层 —— 同轮多工具是 asyncio.gather 并发执行的
                （agent_node.py L1123），靠数组位置配对会错。缺省时本方法自己造一个，
                保证「一条 call 必有一条 result」这个不变式不被破坏。
            argument_error: LLM 侧参数压根没解析成字典时带进来的文案。非空就不跑工具
                本体了（`parameters` 那时是伪造出来的空字典，跑下去只会得到一句指向
                模型身上的"缺少必填参数"），但**派发与结果照旧各记一条** —— 短路的
                出口也必须留在事实源里，否则那一格在界面上永远停在 running。

        轮次坐标（turn / step）**不在这里传**：事件流自己知道现在是第几轮，
        从调用点穿参数过去只会造出第二个来源（详见 event_log.set_round）。

        埋点收口在这里（而不是各调用点各自记），且**任何出口都记 result**：
        工具不存在 / 参数非法 / 重复拦截 / 被策略拒绝 / 抛异常，全都是作者该看见的结果。
        """
        import time
        import uuid

        started = time.time()
        cid = call_id or f"call_{uuid.uuid4().hex[:16]}"

        # 1. 派发即记录 —— 在工具真的跑起来之前。卡死的工具因此也留痕，
        #    而 running / lost 两个状态才能纯靠事件流派生（见 event_log 同注释）。
        self._record_call(tool_name, parameters, cid)

        token = _current_call_id.set(cid)
        try:
            if argument_error:
                logger.warning(f"⚠️ 工具 {tool_name} {argument_error[:200]}")
                result = fail(argument_error, ErrorCode.INVALID_INPUT)
            else:
                result = await self._run_pipeline(tool_name, parameters)
        except Exception as e:  # pragma: no cover - _run_pipeline 内部已兜异常
            logger.error(f"❌ 工具执行异常: {tool_name}, {e}")
            result = fail(str(e), ErrorCode.INTERNAL)
        finally:
            _current_call_id.reset(token)

        # 2. 唯一的结果埋点：覆盖全部出口
        self._record_result(tool_name, result, (time.time() - started) * 1000, cid)
        return result

    # ── 事件流埋点（唯一出口） ──

    @staticmethod
    def _current_event_log():
        try:
            from app.langgraph_agent.event_log import get_current_event_log
            return get_current_event_log()
        except Exception:
            return None

    def _record_call(self, tool_name, parameters, call_id) -> None:
        event_log = self._current_event_log()
        if not event_log:
            return
        try:
            event_log.record_tool_call(
                tool_name, parameters, call_id=call_id,
            )
        except Exception as e:  # 埋点失败绝不改变工具的执行结果
            logger.warning(f"事件流埋点失败(tool/call): {e}")

    def _record_result(self, tool_name, result, duration_ms, call_id) -> None:
        event_log = self._current_event_log()
        if not event_log:
            return
        try:
            event_log.record_tool_result(
                tool_name=tool_name,
                success=result.success,
                # 不做 [:4000] 预截：裁剪与"裁了多少"的申报由 record_tool_result 统一负责
                result=str(result.message or result.data or ""),
                duration_ms=duration_ms,
                error=result.error if not result.success else "",
                call_id=call_id,
                error_code=None if result.success else (
                    result.error_code.value if result.error_code else None
                ),
            )
        except Exception as e:
            logger.warning(f"事件流埋点失败(tool/result): {e}")

    async def _run_pipeline(
        self, tool_name: str, parameters: Dict
    ) -> ToolResult:
        """工具执行管线：pre-execute 瀑布 → 工具本体 → post-execute 瀑布

        事件流埋点不在这里（由 execute() 统一收口），本方法只管出结果。
        """
        import time

        tool = self.get(tool_name)

        if not tool:
            available = ", ".join(sorted(self._tools.keys()))
            return fail(
                f"工具 '{tool_name}' 不存在，可用工具: [{available}]",
                ErrorCode.NOT_FOUND,
            )

        # 🔥 E3 Skill（Consumer）：能力包被禁用时拒绝执行（防绕过注入直接调用）。
        # 从 tool_runner 下沉到这里 —— 拦在埋点之外，等于"模型调了个被禁的工具"
        # 这件事在事实源里根本不存在。
        from app.tools.skills import get_skill_manager
        skill_mgr = get_skill_manager()
        if not skill_mgr.is_tool_enabled(tool_name):
            skill = skill_mgr.tool_skill(tool_name)
            return fail(
                f"工具 '{tool_name}' 属于能力包「{skill}」，该能力包已禁用，无法执行。",
                ErrorCode.PERMISSION_DENIED,
            )

        # 🔥 参数运行时校验（对齐 trae-agent 工具级校验）：
        # 缺必填/类型不匹配/enum 越界 → 返回可操作错误，防工具函数内部 TypeError
        from app.tools.validation import validate_and_coerce
        parameters, param_err = validate_and_coerce(tool, parameters)
        if param_err:
            logger.warning(f"⚠️ 工具 {tool_name} 参数校验失败: {param_err}")
            return fail(param_err, ErrorCode.INVALID_INPUT)

        # 🔥 循环守卫：重复调用检测（防死循环，对齐 2026 业界实践）。
        # 相同「工具 + 参数签名」≥3 次 → 阻止执行并返回错误，
        # 配合 agent_node 的工具失败反思，引导 LLM 换策略而非盲目重试。
        # 只读工具豁免：index_status() 这类无参数工具签名恒定，按旧判据会在
        # 同一会话第 3 次起被永久拦死，而"改完再复验一遍"正是它的正常用法。
        from app.tools.loop_guard import get_current_guard, repeats_are_harmless
        guard = get_current_guard()
        if guard and not repeats_are_harmless(tool):
            dup_err = guard.check_and_record(tool_name, parameters)
            if dup_err:
                logger.warning(f"🔄 重复调用拦截: {tool_name}: {dup_err[:120]}")
                return fail(dup_err, ErrorCode.CONFLICT)

        # 🔥 pre-execute 瀑布（tools/pre-execute，serial 模式）：
        # 审批/白名单/限流等策略在此短路。任一监听器返回 ToolResult → 拒绝执行。
        ctx = ToolCallContext(session_id=_current_session_id(), tool=tool)
        blocked = await self._bus.serial(EVENT_PRE_EXECUTE, tool_name, parameters, ctx)
        if blocked is not None:
            return blocked

        try:
            start_time = time.time()
            logger.info(f"🔧 执行工具: {tool_name}")

            result = await tool.execute(**parameters)

            duration_ms = (time.time() - start_time) * 1000

            if result.success:
                logger.info(f"✅ 工具执行成功: {tool_name} ({duration_ms:.2f}ms)")
            else:
                logger.warning(f"⚠️ 工具执行失败: {tool_name}, code={result.error_code.value}, error={result.error}")

            # 🔥 post-execute 瀑布（tools/post-execute，waterfall 模式）：
            # 审计/记录/结果改写。监听器链式改写 result（不短路，后者基于前者）。
            result = await self._bus.waterfall(EVENT_POST_EXECUTE, result, tool_name, parameters)

            # 记录执行追踪（内存统计）
            try:
                from app.tools.tracing import get_tool_tracer
                tracer = get_tool_tracer()
                tracer.record_execution(tool_name, "Agent", parameters, result, duration_ms)
            except ImportError:
                pass

            # 会话事件流（tool/call + tool/result）不在这里记 —— 由 execute() 收口。
            # 这里曾有一处埋点，它造成两个后果：① 与 execute() 的埋点重复；
            # ② 它写在工具跑完**之后**才记 call，卡死/提前返回的调用在日志里彻底消失，
            # 于是"正在执行"这个状态无从派生。删掉，不要补回来。

            # 🔥 工具执行完成广播（tools/executed，emit 模式）：
            # 供 watch/notice、指标、审计等外部监听器订阅（不依赖返回值）。
            try:
                await self._bus.emit(EVENT_EXECUTED, tool_name, parameters, result)
            except Exception:
                pass

            return result

        except Exception as e:
            logger.error(f"❌ 工具执行异常: {tool_name}, {e}")
            return fail(str(e), ErrorCode.INTERNAL)


# ═══════════════════════════════════════════════════════════
# 全局单例
# ═══════════════════════════════════════════════════════════

_registry: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    """获取全局 ToolRegistry 单例"""
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
    return _registry


def reset_tool_registry() -> None:
    """重置注册表（测试用）

    🔥 必须先解绑钩子：钩子挂在全局 EventBus 上，只置空 _registry 会让它们
    跨实例存活，后续用例会继承上一个用例注册的拦截钩子（曾经静默污染 7 条断言）。
    """
    global _registry
    if _registry is not None:
        _registry.dispose_hooks()
    _registry = None
