"""
工具注册表（增强版）

新增功能：
1. 基于角色的权限控制（RBAC）
2. 自动生成 Function Calling Schema
3. 工具执行追踪和统计
"""

from typing import Dict, List, Optional
from app.tools.base import Tool, ToolResult
from app.core.logging_config import get_logger

# 🔥 [Harness] 章节路径安全校验
# 防御策略已下移至工具层（chapter_tools._safe_chapter_path），
# 通过 Path.resolve() 做沙盒边界校验，不依赖 ID 格式正则。
# 此处无需在 registry 层做格式层面的预检查。

logger = get_logger(__name__)


class ToolRegistry:
    """工具注册表（增强版）"""
    
    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._categories: Dict[str, List[str]] = {}
    
    def register(self, tool: Tool):
        """注册工具"""
        if tool.name in self._tools:
            logger.debug(f"Tool '{tool.name}' already registered, overwriting")
        
        self._tools[tool.name] = tool
        
        # 添加到分类
        if tool.category not in self._categories:
            self._categories[tool.category] = []
        if tool.name not in self._categories[tool.category]:
            self._categories[tool.category].append(tool.name)
        
        logger.debug(f"✅ 注册工具: {tool.name} (category: {tool.category})")
    
    def get(self, tool_name: str) -> Optional[Tool]:
        """获取工具"""
        return self._tools.get(tool_name)
    
    def list_tools(self, category: Optional[str] = None) -> List[Tool]:
        """列出所有工具"""
        if category:
            tool_names = self._categories.get(category, [])
            return [self._tools[name] for name in tool_names]
        return list(self._tools.values())
    
    def list_categories(self) -> List[str]:
        """列出所有分类"""
        return list(self._categories.keys())
    
    async def execute(
        self, 
        tool_name: str, 
        parameters: Dict,
    ) -> ToolResult:
        """执行工具
        
        Args:
            tool_name: 工具名称
            parameters: 工具参数
        
        Returns:
            ToolResult
        """
        import time
        
        tool = self.get(tool_name)
        
        if not tool:
            return ToolResult(success=False, error=f"Tool not found: {tool_name}")
        
        try:
            start_time = time.time()
            logger.info(f"🔧 执行工具: {tool_name}")
            
            result = await tool.execute(**parameters)
            
            duration_ms = (time.time() - start_time) * 1000
            
            if result.success:
                logger.info(f"✅ 工具执行成功: {tool_name} ({duration_ms:.2f}ms)")
            else:
                logger.warning(f"⚠️ 工具执行失败: {tool_name}, error: {result.error}")
            
            # 记录执行追踪
            try:
                from app.tools.tracing import get_tool_tracer
                tracer = get_tool_tracer()
                tracer.record_execution(tool_name, "Agent", parameters, result, duration_ms)
            except ImportError:
                pass
            
            return result
        except Exception as e:
            logger.error(f"❌ 工具执行异常: {tool_name}, error: {str(e)}", exc_info=True)
            return ToolResult(success=False, error=f"Tool execution failed: {str(e)}")


# 全局工具注册表实例
_global_registry: Optional[ToolRegistry] = None


def get_tool_registry() -> ToolRegistry:
    """获取全局工具注册表实例"""
    global _global_registry
    if _global_registry is None:
        _global_registry = ToolRegistry()
        logger.info("Initialized global tool registry")
    return _global_registry

