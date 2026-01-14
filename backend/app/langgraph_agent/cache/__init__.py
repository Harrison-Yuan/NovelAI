"""
Agent 中间状态持久化模块

使用方式:
    from app.langgraph_agent.cache.models import TTLPresets, StepIds
    from app.langgraph_agent.cache.manager import IntermediateStateManager
"""

# 延迟导入，避免循环依赖
def get_models():
    from app.langgraph_agent.cache.models import (
        SessionManifest,
        StepMetadata,
        StepOutput,
        TTLPresets,
        StepIds
    )
    return SessionManifest, StepMetadata, StepOutput, TTLPresets, StepIds

def get_manager():
    from app.langgraph_agent.cache.manager import (
        IntermediateStateManager,
        get_intermediate_state_manager,
        clear_manager_cache
    )
    return IntermediateStateManager, get_intermediate_state_manager, clear_manager_cache

__all__ = [
    "get_models",
    "get_manager",
]
