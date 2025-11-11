"""
工具注册表
"""

from typing import Dict, List, Optional
from app.tools.base import Tool, ToolResult
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ToolRegistry:
    """工具注册表"""
    
    def __init__(self):
        self._tools: Dict[str, Tool] = {}
        self._categories: Dict[str, List[str]] = {}
    
    def register(self, tool: Tool):
        """注册工具"""
        if tool.name in self._tools:
            logger.warning(f"Tool '{tool.name}' already registered, overwriting")
        
        self._tools[tool.name] = tool
        
        # 添加到分类
        if tool.category not in self._categories:
            self._categories[tool.category] = []
        if tool.name not in self._categories[tool.category]:
            self._categories[tool.category].append(tool.name)
        
        logger.debug(f"Registered tool: {tool.name} (category: {tool.category})")
    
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
    
    async def execute(self, tool_name: str, parameters: Dict) -> ToolResult:
        """执行工具"""
        tool = self.get(tool_name)
        
        if not tool:
            return ToolResult(success=False, error=f"Tool not found: {tool_name}")
        
        try:
            logger.info(f"Executing tool: {tool_name}")
            result = await tool.execute(**parameters)
            logger.info(f"Tool {tool_name} executed: {result.success}")
            return result
        except Exception as e:
            logger.error(f"Tool execution failed: {tool_name}, error: {str(e)}")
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

