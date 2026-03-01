"""
工具执行追踪器

功能：
1. 记录所有工具执行历史
2. 统计工具使用情况
3. 性能监控
4. 错误追踪
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
from app.tools.base import ToolResult
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ToolExecutionTracer:
    """工具执行追踪器"""
    
    def __init__(self, max_history: int = 1000):
        """
        Args:
            max_history: 最大历史记录数量
        """
        self._executions: List[Dict] = []
        self._max_history = max_history
    
    def record_execution(
        self,
        tool_name: str,
        worker: str,
        parameters: Dict,
        result: ToolResult,
        duration_ms: float
    ):
        """记录工具执行
        
        Args:
            tool_name: 工具名称
            worker: 调用者
            parameters: 参数
            result: 执行结果
            duration_ms: 执行时长（毫秒）
        """
        execution = {
            "tool_name": tool_name,
            "worker": worker,
            "parameters": parameters,
            "success": result.success,
            "error": result.error if not result.success else None,
            "duration_ms": duration_ms,
            "timestamp": datetime.now().isoformat()
        }
        
        self._executions.append(execution)
        
        # 限制历史记录数量
        if len(self._executions) > self._max_history:
            self._executions = self._executions[-self._max_history:]
        
        logger.debug(f"📊 记录工具执行: {tool_name} by {worker} ({duration_ms:.2f}ms)")
    
    def get_executions(
        self,
        tool_name: Optional[str] = None,
        worker: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict]:
        """获取执行历史
        
        Args:
            tool_name: 过滤工具名称
            worker: 过滤调用者
            limit: 最大返回数量
        
        Returns:
            执行记录列表
        """
        executions = self._executions
        
        if tool_name:
            executions = [e for e in executions if e["tool_name"] == tool_name]
        
        if worker:
            executions = [e for e in executions if e["worker"] == worker]
        
        return executions[-limit:]
    
    def get_stats(
        self,
        tool_name: Optional[str] = None,
        worker: Optional[str] = None
    ) -> Dict[str, Any]:
        """获取统计信息
        
        Args:
            tool_name: 过滤工具名称
            worker: 过滤调用者
        
        Returns:
            统计信息字典
        """
        executions = self._executions
        
        if tool_name:
            executions = [e for e in executions if e["tool_name"] == tool_name]
        
        if worker:
            executions = [e for e in executions if e["worker"] == worker]
        
        if not executions:
            return {
                "total_executions": 0,
                "success_count": 0,
                "failure_count": 0,
                "success_rate": 0.0,
                "avg_duration_ms": 0.0,
                "min_duration_ms": 0.0,
                "max_duration_ms": 0.0
            }
        
        total = len(executions)
        success = sum(1 for e in executions if e["success"])
        durations = [e["duration_ms"] for e in executions]
        
        return {
            "total_executions": total,
            "success_count": success,
            "failure_count": total - success,
            "success_rate": success / total if total > 0 else 0.0,
            "avg_duration_ms": sum(durations) / total if total > 0 else 0.0,
            "min_duration_ms": min(durations) if durations else 0.0,
            "max_duration_ms": max(durations) if durations else 0.0
        }
    
    def get_top_tools(self, limit: int = 10) -> List[Dict[str, Any]]:
        """获取使用最多的工具
        
        Args:
            limit: 返回数量
        
        Returns:
            工具使用统计列表
        """
        tool_counts = {}
        
        for execution in self._executions:
            tool_name = execution["tool_name"]
            if tool_name not in tool_counts:
                tool_counts[tool_name] = {"count": 0, "success": 0, "total_duration": 0.0}
            
            tool_counts[tool_name]["count"] += 1
            if execution["success"]:
                tool_counts[tool_name]["success"] += 1
            tool_counts[tool_name]["total_duration"] += execution["duration_ms"]
        
        # 计算平均时长和成功率
        result = []
        for tool_name, stats in tool_counts.items():
            result.append({
                "tool_name": tool_name,
                "count": stats["count"],
                "success_rate": stats["success"] / stats["count"] if stats["count"] > 0 else 0.0,
                "avg_duration_ms": stats["total_duration"] / stats["count"] if stats["count"] > 0 else 0.0
            })
        
        # 按使用次数排序
        result.sort(key=lambda x: x["count"], reverse=True)
        return result[:limit]
    
    def get_slowest_tools(self, limit: int = 10) -> List[Dict[str, Any]]:
        """获取最慢的工具
        
        Args:
            limit: 返回数量
        
        Returns:
            工具性能统计列表
        """
        tool_durations = {}
        
        for execution in self._executions:
            tool_name = execution["tool_name"]
            if tool_name not in tool_durations:
                tool_durations[tool_name] = []
            tool_durations[tool_name].append(execution["duration_ms"])
        
        result = []
        for tool_name, durations in tool_durations.items():
            result.append({
                "tool_name": tool_name,
                "avg_duration_ms": sum(durations) / len(durations),
                "max_duration_ms": max(durations),
                "count": len(durations)
            })
        
        # 按平均时长排序
        result.sort(key=lambda x: x["avg_duration_ms"], reverse=True)
        return result[:limit]
    
    def get_error_summary(self) -> Dict[str, List[Dict]]:
        """获取错误摘要
        
        Returns:
            {tool_name: [error_records]}
        """
        errors = {}
        
        for execution in self._executions:
            if not execution["success"]:
                tool_name = execution["tool_name"]
                if tool_name not in errors:
                    errors[tool_name] = []
                
                errors[tool_name].append({
                    "worker": execution["worker"],
                    "error": execution["error"],
                    "timestamp": execution["timestamp"]
                })
        
        return errors
    
    def clear_history(self):
        """清空历史记录"""
        self._executions.clear()
        logger.info("🗑️ 清空工具执行历史")


# 全局追踪器实例
_global_tracer: Optional[ToolExecutionTracer] = None


def get_tool_tracer() -> ToolExecutionTracer:
    """获取全局工具追踪器实例"""
    global _global_tracer
    if _global_tracer is None:
        _global_tracer = ToolExecutionTracer()
        logger.info("Initialized global tool tracer")
    return _global_tracer

