"""
工作模式管理器

管理三阶段工作模式的切换和状态同步：
- PLANNING: 分析需求、生成计划
- EXECUTION: 执行任务
- REVIEW: 审核结果
"""

from app.langgraph_agent.state import WorkMode
from app.langgraph_agent.sse_helper import push_mode_change
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# 阶段摘要模板
PHASE_SUMMARIES = {
    WorkMode.PLANNING: "📋 正在分析您的需求并制定创作计划...",
    WorkMode.EXECUTION: "✍️ 正在创作中，请稍候...",
    WorkMode.REVIEW: "📖 创作完成，请审核结果",
    WorkMode.IDLE: "",
}


class ModeManager:
    """
    工作模式管理器
    
    职责：
    1. 管理三阶段模式切换
    2. 生成阶段摘要
    3. 推送模式变更事件到前端
    """
    
    @staticmethod
    async def transition_to(
        new_mode: WorkMode,
        reason: str = None
    ) -> None:
        """
        切换工作模式并通知前端
        
        Args:
            new_mode: 新的工作模式
            reason: 切换原因（可选）
        """
        logger.info(f"🔄 模式切换: → {new_mode.value}" + (f" ({reason})" if reason else ""))
        await push_mode_change(new_mode.value, reason)
    
    @staticmethod
    def get_phase_summary(mode: WorkMode, context: dict = None) -> str:
        """
        获取阶段摘要（给用户看的）
        
        Args:
            mode: 当前工作模式
            context: 上下文（可用于自定义摘要）
            
        Returns:
            阶段摘要字符串
        """
        return PHASE_SUMMARIES.get(mode, "")
    
    @staticmethod
    def get_mode_from_string(mode_str: str) -> WorkMode:
        """
        从字符串获取 WorkMode 枚举
        
        Args:
            mode_str: 模式字符串
            
        Returns:
            WorkMode 枚举值
        """
        try:
            return WorkMode(mode_str)
        except ValueError:
            logger.warning(f"⚠️ 未知模式字符串: {mode_str}，默认返回 IDLE")
            return WorkMode.IDLE
