"""
工具调用 Mixin

为 Subagent 提供统一的工具调用能力

使用方法：
    class MyAgentNodes(ToolCallingMixin):
        async def my_node(self, state):
            # 获取可用工具
            tools = self.get_available_tools("MyAgent")
            
            # 执行工具
            result = await self.execute_tool(
                tool_name="my_tool",
                parameters={"param": "value"},
                worker_name="MyAgent"
            )
"""

from typing import List, Dict, Any
from app.tools.registry import get_tool_registry
from app.tools.base import ToolResult
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ToolCallingMixin:
    """工具调用 Mixin
    
    为 Subagent 提供统一的工具调用能力
    """
    
    def get_available_tools(self, worker_name: str) -> List[Dict]:
        """获取可用工具的 Function Calling Schema
        
        Args:
            worker_name: Worker 名称（如 "LoreKeeper"）
        
        Returns:
            Function Calling Schema 列表
        """
        registry = get_tool_registry()
        return registry.get_function_schemas_for_worker(worker_name)
    
    def get_available_tool_names(self, worker_name: str) -> List[str]:
        """获取可用工具的名称列表
        
        Args:
            worker_name: Worker 名称
        
        Returns:
            工具名称列表
        """
        registry = get_tool_registry()
        tools = registry.get_tools_for_worker(worker_name)
        return [tool.name for tool in tools]
    
    async def execute_tool(
        self, 
        tool_name: str, 
        parameters: Dict[str, Any],
        worker_name: str
    ) -> ToolResult:
        """执行工具（带权限检查）
        
        Args:
            tool_name: 工具名称
            parameters: 工具参数
            worker_name: Worker 名称
        
        Returns:
            ToolResult
        """
        registry = get_tool_registry()
        return await registry.execute(tool_name, parameters, worker=worker_name)
    
    async def execute_tools_batch(
        self,
        tool_calls: List[Dict[str, Any]],
        worker_name: str
    ) -> List[ToolResult]:
        """批量执行工具（并发）
        
        Args:
            tool_calls: 工具调用列表，格式：[{"name": "tool1", "arguments": {...}}, ...]
            worker_name: Worker 名称
        
        Returns:
            ToolResult 列表
        """
        import asyncio
        
        tasks = [
            self.execute_tool(
                tool_call["name"],
                tool_call["arguments"],
                worker_name
            )
            for tool_call in tool_calls
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理异常
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"工具执行异常: {tool_calls[i]['name']}, error: {result}")
                processed_results.append(
                    ToolResult(success=False, error=f"Execution exception: {str(result)}")
                )
            else:
                processed_results.append(result)
        
        return processed_results
    
    def format_tool_results_for_llm(self, results: List[ToolResult]) -> str:
        """格式化工具结果为 LLM 可读的文本
        
        Args:
            results: ToolResult 列表
        
        Returns:
            格式化的文本
        """
        parts = []
        for i, result in enumerate(results, 1):
            if result.success:
                # 优先使用 message，其次 data
                content = result.message or str(result.data)
                parts.append(f"**工具 {i} 执行成功**:\n{content}")
            else:
                parts.append(f"**工具 {i} 执行失败**: {result.error}")
        
        return "\n\n".join(parts)
    
    def format_tool_result_compact(self, result: ToolResult, max_length: int = 500) -> str:
        """格式化单个工具结果为紧凑格式
        
        Args:
            result: ToolResult
            max_length: 最大长度
        
        Returns:
            紧凑格式的文本
        """
        if result.success:
            content = result.message or str(result.data)
            if len(content) > max_length:
                content = content[:max_length] + "..."
            return f"✅ {content}"
        else:
            error = result.error or "Unknown error"
            if len(error) > max_length:
                error = error[:max_length] + "..."
            return f"❌ {error}"

