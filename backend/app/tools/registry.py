"""
工具注册表（增强版）

新增：
- ToolCategory 枚举化，支持按分类做并发/审批策略
- approval_required 自动检测，Mutation 操作自动标记
"""

from typing import Dict, List, Optional, Callable
from app.tools.base import Tool, ToolResult, ToolCategory, RiskLevel, ErrorCode, fail
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ToolRegistry:
    """工具注册表（增强版）"""
    
    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._categories: Dict[str, List[str]] = {}
        self._approval_hook: Optional[Callable] = None
    
    def set_approval_hook(self, hook: Callable):
        """设置审批钩子（由 agent_node 注入 interrupt()）"""
        self._approval_hook = hook
    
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
    
    async def execute(
        self, 
        tool_name: str, 
        parameters: Dict,
    ) -> ToolResult:
        """执行工具（含审批检查 + 追踪）
        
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

        # 🔥 审批检查
        if self.check_approval_required(tool_name) and self._approval_hook:
            logger.info(f"🔐 高风险操作，需要审批: {tool_name}")
            try:
                await self._approval_hook(tool_name, parameters)
            except Exception:
                return fail(f"用户拒绝了 {tool_name} 操作", ErrorCode.PERMISSION_DENIED)
        
        try:
            start_time = time.time()
            logger.info(f"🔧 执行工具: {tool_name}")
            
            result = await tool.execute(**parameters)
            
            duration_ms = (time.time() - start_time) * 1000
            
            if result.success:
                logger.info(f"✅ 工具执行成功: {tool_name} ({duration_ms:.2f}ms)")
            else:
                logger.warning(f"⚠️ 工具执行失败: {tool_name}, code={result.error_code.value}, error={result.error}")
            
            # 记录执行追踪（内存统计）
            try:
                from app.tools.tracing import get_tool_tracer
                tracer = get_tool_tracer()
                tracer.record_execution(tool_name, "Agent", parameters, result, duration_ms)
            except ImportError:
                pass

            # 🔥 轨迹埋点（下沉到工具系统层，对齐 trae-agent record_agent_step）：
            # 工具执行在此统一记录，覆盖所有调用入口（agent / 未来其他 worker），
            # 不再依赖 agent 循环埋点。会话上下文由 agent_node 通过
            # set_current_recorder() 注册（contextvars 任务隔离，多会话并发安全）。
            try:
                from app.langgraph_agent.trajectory_recorder import get_current_recorder
                recorder = get_current_recorder()
                if recorder:
                    recorder.record_agent_step(
                        state="calling_tool",  # 对齐 trae-agent 状态机词汇（THINKING→CALLING_TOOL→REFLECTING）
                        tool_calls=[{"name": tool_name, "arguments": parameters}],
                        tool_results=[{
                            "name": tool_name,
                            "success": result.success,
                            "result": str(result.message or result.data or "")[:1500],
                            "duration_ms": round(duration_ms, 2),
                        }],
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
