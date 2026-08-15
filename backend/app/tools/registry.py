"""
工具注册表（瀑布钩子管道版）

对齐 DeepSeek Harness 的 waterfall 事件模型：
- **pre-execute 瀑布**（tools/pre-execute）：执行前拦截/改写/审批/审计，
  任一钩子返回 ToolResult 即短路（拒绝执行）
- **execute**：工具本体
- **post-execute 瀑布**（tools/post-execute）：执行后审计/记录/改写结果，
  任一钩子返回 ToolResult 即替换最终结果

权限策略可插拔：审批、白名单、限流、审计全部是钩子，注册即生效。
- set_approval_hook() 保留向后兼容（内部转为 pre-execute 钩子）
- 新增策略（如 E2B 沙箱前检、配额限制）只需 add_pre_execute_hook()
"""
from typing import Dict, List, Optional, Callable, Awaitable
from app.tools.base import Tool, ToolResult, ToolCategory, RiskLevel, ErrorCode, fail
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 钩子签名：
#   PreExecuteHook  (tool_name, parameters) -> Optional[ToolResult]
#     返回非 None → 短路拦截（拒绝执行），返回结果直接作为 execute() 返回值
#   PostExecuteHook (tool_name, parameters, result) -> Optional[ToolResult]
#     返回非 None → 替换最终结果（供审计改写/兜底纠错）

PreExecuteHook = Callable[[str, Dict], Awaitable[Optional[ToolResult]]]
PostExecuteHook = Callable[[str, Dict, ToolResult], Awaitable[Optional[ToolResult]]]


class ToolRegistry:
    """工具注册表（瀑布钩子管道版）"""

    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._categories: Dict[str, List[str]] = {}
        # 🔥 瀑布钩子管道（替代单一 _approval_hook）
        self._pre_hooks: List[PreExecuteHook] = []
        self._post_hooks: List[PostExecuteHook] = []

    # ═══════════════════════ 钩子注册（Seam：注册即扩展） ═══════════════════════

    def add_pre_execute_hook(self, hook: PreExecuteHook) -> None:
        """注册执行前瀑布钩子（审批/拦截/改写参数策略）"""
        self._pre_hooks.append(hook)
        logger.debug(f"🔌 注册 pre-execute 钩子: {getattr(hook, '__name__', hook)}")

    def add_post_execute_hook(self, hook: PostExecuteHook) -> None:
        """注册执行后瀑布钩子（审计/记录/结果改写）"""
        self._post_hooks.append(hook)
        logger.debug(f"🔌 注册 post-execute 钩子: {getattr(hook, '__name__', hook)}")

    def set_approval_hook(self, hook: Callable) -> None:
        """设置审批钩子（向后兼容：转为 pre-execute 钩子）

        由 agent_node 注入 interrupt() 实现人机审批。
        钩子应抛异常表示拒绝（保持旧语义），返回 None 表示通过。
        """
        async def _approval_pre_hook(tool_name: str, parameters: Dict) -> Optional[ToolResult]:
            if not self.check_approval_required(tool_name):
                return None
            logger.info(f"🔐 高风险操作，需要审批: {tool_name}")
            try:
                await hook(tool_name, parameters)
                return None
            except Exception:
                return fail(f"用户拒绝了 {tool_name} 操作", ErrorCode.PERMISSION_DENIED)

        self.add_pre_execute_hook(_approval_pre_hook)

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

    def check_approval_required(self, tool_name: str) -> bool:
        """检查工具是否需要审批"""
        tool = self.get(tool_name)
        if not tool:
            return False
        return tool.approval_required or tool.risk_level in (RiskLevel.HIGH,)

    # ═══════════════════════ 执行（瀑布管道） ═══════════════════════

    async def execute(
        self,
        tool_name: str,
        parameters: Dict,
    ) -> ToolResult:
        """执行工具（pre-execute 瀑布 → 工具本体 → post-execute 瀑布）

        Args:
            tool_name: 工具名称
            parameters: 工具参数

        Returns:
            ToolResult
        """
        import time

        tool = self.get(tool_name)

        if not tool:
            available = ", ".join(sorted(self._tools.keys()))
            return fail(
                f"工具 '{tool_name}' 不存在，可用工具: [{available}]",
                ErrorCode.NOT_FOUND,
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
        from app.tools.loop_guard import get_current_guard
        guard = get_current_guard()
        if guard:
            dup_err = guard.check_and_record(tool_name, parameters)
            if dup_err:
                logger.warning(f"🔄 重复调用拦截: {tool_name}: {dup_err[:120]}")
                return fail(dup_err, ErrorCode.CONFLICT)

        # 🔥 pre-execute 瀑布（tools/pre-execute，对齐 dsh waterfall）：
        # 审批/白名单/限流等策略在此短路。任一钩子返回 ToolResult → 拒绝执行。
        for hook in self._pre_hooks:
            try:
                blocked = await hook(tool_name, parameters)
            except Exception as e:
                logger.error(f"❌ pre-execute 钩子异常: {tool_name}: {e}")
                blocked = fail(f"策略检查失败: {e}", ErrorCode.INTERNAL)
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

            # 🔥 post-execute 瀑布（tools/post-execute，对齐 dsh waterfall）：
            # 审计/记录/结果改写。任一钩子返回 ToolResult → 替换最终结果。
            for hook in self._post_hooks:
                try:
                    rewritten = await hook(tool_name, parameters, result)
                except Exception as e:
                    logger.error(f"❌ post-execute 钩子异常: {tool_name}: {e}")
                    continue
                if rewritten is not None:
                    result = rewritten

            # 记录执行追踪（内存统计）
            try:
                from app.tools.tracing import get_tool_tracer
                tracer = get_tool_tracer()
                tracer.record_execution(tool_name, "Agent", parameters, result, duration_ms)
            except ImportError:
                pass

            # 🔥 会话事件流（对齐 dsh「模型可见即已记录」）：tool/call + tool/result
            # 追加到会话唯一事实源。工具层统一埋点，覆盖所有调用入口。
            # trajectory 是事件流的派生视图，不再维护独立轨迹文件。
            try:
                from app.langgraph_agent.event_log import get_current_event_log
                event_log = get_current_event_log()
                if event_log:
                    event_log.record_tool_call(tool_name, parameters)
                    event_log.record_tool_result(
                        tool_name=tool_name,
                        success=result.success,
                        result=str(result.message or result.data or "")[:4000],
                        duration_ms=duration_ms,
                        error=result.error if not result.success else "",
                    )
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
    """重置注册表（测试用）"""
    global _registry
    _registry = None
