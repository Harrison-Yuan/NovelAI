"""
Subagent 基础接口和注册表

定义所有 Subagent 必须遵循的接口规范
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from enum import Enum

from app.core.logging_config import get_logger
from app.core.log_utils import summarize_tool_result, truncate_string

logger = get_logger(__name__)


class SubagentType(str, Enum):
    """Subagent 类型枚举 - 四个专家系统"""
    ARCHITECT = "architect"           # 结构与大纲专家
    LORE_KEEPER = "lore_keeper"       # 知识管理专家
    GHOSTWRITER = "ghostwriter"       # 剧情写作专家
    POLISHER = "polisher"             # 风格润色专家


class SubagentResult:
    """Subagent 执行结果"""
    
    def __init__(
        self,
        success: bool,
        result: Any,
        reasoning: str,
        metadata: Optional[Dict[str, Any]] = None,
        error: Optional[str] = None
    ):
        self.success = success
        self.result = result
        self.reasoning = reasoning
        self.metadata = metadata or {}
        self.error = error
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "success": self.success,
            "result": self.result,
            "reasoning": self.reasoning,
            "metadata": self.metadata,
            "error": self.error
        }


class BaseSubagent(ABC):
    """
    Subagent 基类
    
    所有 Subagent 必须继承此类并实现以下方法：
    - execute(): 执行任务
    - can_handle(): 判断是否能处理该类型任务
    """
    
    def __init__(self):
        self.logger = get_logger(self.__class__.__name__)
    
    @abstractmethod
    async def execute(
        self,
        objective: str,
        context: Dict[str, Any]
    ) -> SubagentResult:
        """
        执行任务
        
        Subagent 的核心方法，负责：
        1. 战术规划（How to do）
        2. 具体执行（Do it）
        3. 结果格式化
        
        Args:
            objective: 任务目标（来自 Planner 的战略规划）
            context: 执行上下文，包含：
                - work_id: 作品ID
                - user_id: 用户ID
                - session_id: 会话ID
                - novel_context: 小说上下文
                - step_requirements: 步骤要求的上下文
                - previous_results: 之前步骤的结果
        
        Returns:
            SubagentResult: 执行结果
        """
        pass
    
    @abstractmethod
    def can_handle(self, step_type: str) -> bool:
        """
        判断是否能处理该类型任务
        
        Args:
            step_type: 步骤类型（query/generation/editing/consistency）
        
        Returns:
            bool: 是否能处理
        """
        pass
    
    def get_type(self) -> SubagentType:
        """获取 Subagent 类型"""
        return SubagentType.QUERY  # 子类应重写此方法


class SubagentRegistry:
    """
    Subagent 注册表
    
    管理所有可用的 Subagent，提供路由功能
    """
    
    def __init__(self):
        self._subagents: Dict[str, BaseSubagent] = {}
        self.logger = get_logger(self.__class__.__name__)
    
    def register(self, subagent: BaseSubagent):
        """
        注册 Subagent
        
        Args:
            subagent: Subagent 实例
        """
        subagent_type = subagent.get_type()
        self._subagents[subagent_type] = subagent
        self.logger.info(f"✅ 注册 Subagent: {subagent_type}")
    
    def get(self, step_type: str) -> Optional[BaseSubagent]:
        """
        根据步骤类型获取对应的 Subagent
        
        Args:
            step_type: 步骤类型
        
        Returns:
            BaseSubagent 或 None
        """
        # 精确匹配
        if step_type in self._subagents:
            return self._subagents[step_type]
        
        # 尝试通过 can_handle 匹配
        for subagent in self._subagents.values():
            if subagent.can_handle(step_type):
                return subagent
        
        self.logger.warning(f"⚠️ 未找到处理 '{step_type}' 的 Subagent")
        return None
    
    def list_subagents(self) -> Dict[str, BaseSubagent]:
        """列出所有已注册的 Subagent"""
        return self._subagents.copy()


# 全局注册表实例
_global_registry: Optional[SubagentRegistry] = None


def get_subagent_registry() -> SubagentRegistry:
    """获取全局 Subagent 注册表（单例模式）"""
    global _global_registry
    
    if _global_registry is None:
        _global_registry = SubagentRegistry()
        _initialize_subagents(_global_registry)
    
    return _global_registry


def _initialize_subagents(registry: SubagentRegistry):
    """
    初始化并注册所有 Subagent（四个专家系统）
    
    Args:
        registry: Subagent 注册表
    """
    logger.info("🔧 初始化四个专家 Subagent...")
    
    # 导入并注册四个专家
    from app.langgraph_agent.subagents.lore_keeper_subagent import LoreKeeperSubagent
    from app.langgraph_agent.subagents.architect_subagent import ArchitectSubagent
    from app.langgraph_agent.subagents.ghostwriter_subagent import GhostwriterSubagent
    from app.langgraph_agent.subagents.polisher_subagent import PolisherSubagent
    
    # 注册所有 Subagent
    registry.register(LoreKeeperSubagent())
    registry.register(ArchitectSubagent())
    registry.register(GhostwriterSubagent())
    registry.register(PolisherSubagent())
    
    logger.info(f"✅ Subagent 初始化完成，共注册 {len(registry.list_subagents())} 个")

