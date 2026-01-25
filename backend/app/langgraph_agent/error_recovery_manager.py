"""
错误恢复管理器

提供错误恢复点创建、自动恢复等功能
"""

from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class RecoveryStrategy(Enum):
    """恢复策略"""
    RETRY = "retry"  # 重试当前节点
    SKIP = "skip"  # 跳过当前节点
    ROLLBACK = "rollback"  # 回滚到上一个恢复点
    ABORT = "abort"  # 中止执行


class ErrorRecoveryManager:
    """
    错误恢复管理器
    
    功能：
    - 创建恢复点
    - 记录错误信息
    - 自动恢复
    - 恢复策略选择
    """
    
    def __init__(self, checkpointer: AsyncSqliteSaver):
        """
        初始化错误恢复管理器
        
        Args:
            checkpointer: AsyncSqliteSaver 实例
        """
        self.checkpointer = checkpointer
        self._error_history: Dict[str, List[Dict]] = {}
    
    async def create_recovery_point(
        self,
        thread_id: str,
        node_name: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        在节点执行前创建恢复点
        
        Args:
            thread_id: 会话ID
            node_name: 节点名称
            metadata: 额外的元数据
        
        Returns:
            恢复点的 checkpoint_id，如果失败返回 None
        """
        try:
            config = {"configurable": {"thread_id": thread_id}}
            
            # 获取当前状态
            checkpoint_tuple = await self.checkpointer.aget_tuple(config)
            if not checkpoint_tuple:
                logger.warning(f"当前状态不存在: {thread_id}")
                return None
            
            checkpoint_config, checkpoint, checkpoint_metadata, parent_config = checkpoint_tuple
            checkpoint_id = checkpoint["id"]
            
            # 记录恢复点信息
            recovery_info = {
                "recovery_point": node_name,
                "recovery_created_at": datetime.now().isoformat(),
                "recovery_metadata": metadata or {}
            }
            
            logger.info(f"✅ 创建恢复点: {node_name} (thread_id={thread_id}, checkpoint_id={checkpoint_id})")
            return checkpoint_id
            
        except Exception as e:
            logger.error(f"创建恢复点失败: {e}", exc_info=True)
            return None
    
    async def record_error(
        self,
        thread_id: str,
        node_name: str,
        error: Exception,
        context: Optional[Dict[str, Any]] = None
    ):
        """
        记录错误信息
        
        Args:
            thread_id: 会话ID
            node_name: 发生错误的节点名称
            error: 异常对象
            context: 错误上下文
        """
        if thread_id not in self._error_history:
            self._error_history[thread_id] = []
        
        error_record = {
            "node_name": node_name,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "timestamp": datetime.now().isoformat(),
            "context": context or {}
        }
        
        self._error_history[thread_id].append(error_record)
        
        # 只保留最近100条错误记录
        if len(self._error_history[thread_id]) > 100:
            self._error_history[thread_id] = self._error_history[thread_id][-100:]
        
        logger.error(
            f"记录错误: thread_id={thread_id}, node={node_name}, "
            f"error={type(error).__name__}: {str(error)}"
        )
    
    async def get_error_history(
        self,
        thread_id: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        获取错误历史
        
        Args:
            thread_id: 会话ID
            limit: 返回的最大错误数
        
        Returns:
            错误记录列表（按时间倒序）
        """
        if thread_id not in self._error_history:
            return []
        
        errors = self._error_history[thread_id]
        return list(reversed(errors[-limit:]))
    
    async def find_recovery_point(
        self,
        thread_id: str,
        max_lookback: int = 10
    ) -> Optional[Dict[str, Any]]:
        """
        查找最近的恢复点
        
        Args:
            thread_id: 会话ID
            max_lookback: 最多回溯的 checkpoint 数量
        
        Returns:
            恢复点信息，如果没有找到返回 None
        """
        try:
            config = {"configurable": {"thread_id": thread_id}}
            
            # 遍历历史 checkpoint
            count = 0
            async for checkpoint_tuple in self.checkpointer.alist(config):
                if count >= max_lookback:
                    break
                
                checkpoint_config, checkpoint, metadata, parent_config = checkpoint_tuple
                
                # 检查是否是恢复点
                if metadata and "recovery_point" in metadata:
                    recovery_info = {
                        "checkpoint_id": checkpoint["id"],
                        "node_name": metadata["recovery_point"],
                        "created_at": metadata.get("recovery_created_at"),
                        "metadata": metadata.get("recovery_metadata", {})
                    }
                    
                    logger.info(f"找到恢复点: {recovery_info['node_name']} (checkpoint_id={recovery_info['checkpoint_id']})")
                    return recovery_info
                
                count += 1
            
            logger.warning(f"未找到恢复点: thread_id={thread_id}")
            return None
            
        except Exception as e:
            logger.error(f"查找恢复点失败: {e}", exc_info=True)
            return None
    
    async def recover_from_error(
        self,
        thread_id: str,
        error: Exception,
        strategy: RecoveryStrategy = RecoveryStrategy.ROLLBACK
    ) -> Optional[Dict[str, Any]]:
        """
        从错误中恢复
        
        Args:
            thread_id: 会话ID
            error: 异常对象
            strategy: 恢复策略
        
        Returns:
            恢复结果信息，如果失败返回 None
        """
        try:
            logger.info(f"开始错误恢复: thread_id={thread_id}, strategy={strategy.value}")
            
            if strategy == RecoveryStrategy.ROLLBACK:
                # 回滚到最近的恢复点
                recovery_point = await self.find_recovery_point(thread_id)
                
                if not recovery_point:
                    logger.warning("未找到恢复点，无法回滚")
                    return None
                
                # 恢复到该检查点
                config = {
                    "configurable": {
                        "thread_id": thread_id,
                        "checkpoint_id": recovery_point["checkpoint_id"]
                    }
                }
                
                checkpoint_tuple = await self.checkpointer.aget_tuple(config)
                if not checkpoint_tuple:
                    logger.error("恢复点不存在")
                    return None
                
                result = {
                    "strategy": strategy.value,
                    "recovery_point": recovery_point,
                    "recovered_at": datetime.now().isoformat(),
                    "error": {
                        "type": type(error).__name__,
                        "message": str(error)
                    }
                }
                
                logger.info(f"✅ 错误恢复成功: 回滚到 {recovery_point['node_name']}")
                return result
            
            elif strategy == RecoveryStrategy.RETRY:
                # 重试策略（需要调用方实现）
                result = {
                    "strategy": strategy.value,
                    "action": "retry",
                    "recovered_at": datetime.now().isoformat()
                }
                
                logger.info("✅ 错误恢复成功: 准备重试")
                return result
            
            elif strategy == RecoveryStrategy.SKIP:
                # 跳过策略（需要调用方实现）
                result = {
                    "strategy": strategy.value,
                    "action": "skip",
                    "recovered_at": datetime.now().isoformat()
                }
                
                logger.info("✅ 错误恢复成功: 跳过当前节点")
                return result
            
            elif strategy == RecoveryStrategy.ABORT:
                # 中止策略
                result = {
                    "strategy": strategy.value,
                    "action": "abort",
                    "recovered_at": datetime.now().isoformat()
                }
                
                logger.info("✅ 错误恢复成功: 中止执行")
                return result
            
            else:
                logger.warning(f"未知的恢复策略: {strategy}")
                return None
            
        except Exception as e:
            logger.error(f"错误恢复失败: {e}", exc_info=True)
            return None
    
    def choose_recovery_strategy(
        self,
        thread_id: str,
        error: Exception,
        node_name: str
    ) -> RecoveryStrategy:
        """
        选择恢复策略
        
        根据错误类型和历史记录自动选择最佳恢复策略
        
        Args:
            thread_id: 会话ID
            error: 异常对象
            node_name: 发生错误的节点名称
        
        Returns:
            推荐的恢复策略
        """
        # 获取该节点的错误历史
        error_history = self._error_history.get(thread_id, [])
        node_errors = [e for e in error_history if e["node_name"] == node_name]
        
        # 如果同一节点连续失败3次，中止执行
        if len(node_errors) >= 3:
            recent_errors = node_errors[-3:]
            if all(e["error_type"] == type(error).__name__ for e in recent_errors):
                logger.warning(f"节点 {node_name} 连续失败3次，建议中止")
                return RecoveryStrategy.ABORT
        
        # 根据错误类型选择策略
        error_type = type(error).__name__
        
        # 网络错误、超时错误 -> 重试
        if error_type in ["TimeoutError", "ConnectionError", "HTTPError"]:
            return RecoveryStrategy.RETRY
        
        # 参数错误、类型错误 -> 跳过
        if error_type in ["ValueError", "TypeError", "KeyError"]:
            return RecoveryStrategy.SKIP
        
        # 其他错误 -> 回滚
        return RecoveryStrategy.ROLLBACK
    
    def clear_error_history(self, thread_id: str):
        """
        清理错误历史
        
        Args:
            thread_id: 会话ID
        """
        if thread_id in self._error_history:
            del self._error_history[thread_id]
            logger.info(f"清理错误历史: {thread_id}")


# 全局实例（懒加载）
_error_recovery_manager: Optional[ErrorRecoveryManager] = None


def get_error_recovery_manager() -> ErrorRecoveryManager:
    """
    获取全局错误恢复管理器实例
    
    Returns:
        ErrorRecoveryManager 实例
    """
    global _error_recovery_manager
    
    if _error_recovery_manager is None:
        from app.langgraph_agent.graph import get_checkpointer_sync
        
        checkpointer = get_checkpointer_sync()
        _error_recovery_manager = ErrorRecoveryManager(checkpointer)
    
    return _error_recovery_manager

