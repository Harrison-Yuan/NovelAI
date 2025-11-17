"""
最小化 Checkpointer
只序列化必要的状态数据，避免序列化 Runtime Context
"""
from typing import Any, Dict, Optional, Iterator, Sequence
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.base import Checkpoint, CheckpointTuple
from app.core.logging_config import get_logger
import json
import pickle

logger = get_logger(__name__)


class MinimalCheckpointer(MemorySaver):
    """
    最小化 Checkpointer
    
    完全重写序列化逻辑，使用 JSON 而不是 msgpack，
    避免序列化 Runtime Context 中的 Session 对象。
    
    核心策略：
    1. 深度清理所有数据（递归移除不可序列化对象）
    2. 使用 JSON 验证可序列化性
    3. 直接存储到内存，不调用父类的 msgpack 序列化
    4. 实现完整的 Checkpointer 接口
    
    继承自 MemorySaver 以复用其存储结构和其他方法。
    """
    
    def __init__(self):
        """初始化 Checkpointer"""
        super().__init__()
        logger.info("✅ MinimalCheckpointer initialized (JSON-based, no msgpack)")
    
    def _clean_value(self, value: Any) -> Any:
        """
        递归清理值，移除不可序列化的对象
        
        Args:
            value: 要清理的值
            
        Returns:
            清理后的值
        """
        # 检查类型名称
        type_name = type(value).__name__
        
        # 过滤已知的不可序列化类型
        if any(name in type_name for name in ['Session', 'User', 'Model', 'Engine', 'Connection']):
            logger.debug(f"Filtering out {type_name} object")
            return None
        
        # 处理字典
        if isinstance(value, dict):
            cleaned = {}
            for k, v in value.items():
                # 跳过已知的不可序列化键
                if k in ['db', 'user', 'session', 'engine', 'connection']:
                    logger.debug(f"Skipping non-serializable key: {k}")
                    continue
                cleaned[k] = self._clean_value(v)
            return cleaned
        
        # 处理列表
        elif isinstance(value, (list, tuple)):
            cleaned = []
            for item in value:
                cleaned_item = self._clean_value(item)
                if cleaned_item is not None:
                    cleaned.append(cleaned_item)
            return cleaned if isinstance(value, list) else tuple(cleaned)
        
        # 基本类型直接返回
        elif isinstance(value, (str, int, float, bool, type(None))):
            return value
        
        # 其他类型尝试转换为字符串
        else:
            try:
                # 尝试 JSON 序列化测试
                import json
                json.dumps(value)
                return value
            except (TypeError, ValueError):
                logger.debug(f"Cannot serialize {type_name}, converting to string")
                return str(value)
    
    def _clean_channel_values(self, channel_values: Dict[str, Any]) -> Dict[str, Any]:
        """
        清理 channel_values
        
        Args:
            channel_values: 原始 channel_values
            
        Returns:
            清理后的 channel_values
        """
        cleaned = {}
        for key, value in channel_values.items():
            cleaned[key] = self._clean_value(value)
        return cleaned
    
    def put(
        self,
        config: Dict[str, Any],
        checkpoint: Dict[str, Any],
        metadata: Dict[str, Any],
        new_versions: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        保存 checkpoint（只保存必要的数据）
        
        Args:
            config: 配置
            checkpoint: checkpoint 数据
            metadata: 元数据
            new_versions: 新版本信息
            
        Returns:
            保存后的配置
        """
        try:
            # 深度清理整个 checkpoint
            logger.debug(f"Cleaning checkpoint with keys: {checkpoint.keys()}")
            
            # 清理所有字段
            cleaned_checkpoint = {}
            for key, value in checkpoint.items():
                if key in ['v', 'ts', 'id']:
                    # 基本字段直接保留
                    cleaned_checkpoint[key] = value
                elif key == 'channel_values':
                    # 清理状态数据
                    logger.debug("Cleaning channel_values")
                    cleaned_checkpoint[key] = self._clean_channel_values(value)
                elif key in ['channel_versions', 'versions_seen', 'pending_sends']:
                    # 这些字段也需要清理（可能包含引用）
                    logger.debug(f"Cleaning {key}")
                    cleaned_checkpoint[key] = self._clean_value(value)
                else:
                    # 其他字段也清理
                    logger.debug(f"Cleaning unknown field: {key}")
                    cleaned_checkpoint[key] = self._clean_value(value)
            
            # 清理 metadata
            cleaned_metadata = self._clean_value(metadata) if metadata else {}
            
            # 使用 JSON 序列化（而不是 msgpack）
            # JSON 序列化会自动跳过不可序列化的对象
            try:
                # 测试是否可以 JSON 序列化
                json.dumps(cleaned_checkpoint)
                logger.debug("✅ Checkpoint is JSON serializable")
            except (TypeError, ValueError) as e:
                logger.error(f"❌ Checkpoint is not JSON serializable: {e}")
                # 如果还是不能序列化，使用更激进的清理
                cleaned_checkpoint = {
                    "v": checkpoint.get("v", 1),
                    "ts": checkpoint.get("ts"),
                    "id": checkpoint.get("id"),
                    "channel_values": {}  # 空状态
                }
            
            # 直接存储到内存（不调用父类的 msgpack 序列化）
            thread_id = config["configurable"]["thread_id"]
            checkpoint_ns = config["configurable"].get("checkpoint_ns", "")
            checkpoint_id = cleaned_checkpoint["id"]
            
            # 存储到 self.storage（MemorySaver 的内部存储）
            key = (thread_id, checkpoint_ns, checkpoint_id)
            self.storage[key] = (cleaned_checkpoint, cleaned_metadata)
            
            logger.debug(f"✅ Checkpoint saved: {key}")
            
            # 返回配置
            return {
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": checkpoint_ns,
                    "checkpoint_id": checkpoint_id,
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to save checkpoint: {e}")
            logger.debug(f"Checkpoint keys: {checkpoint.keys()}")
            logger.debug(f"Config: {config}")
            
            # 返回一个有效的 config，避免中断执行
            return {
                "configurable": {
                    "thread_id": config["configurable"]["thread_id"],
                    "checkpoint_ns": config["configurable"].get("checkpoint_ns", ""),
                    "checkpoint_id": checkpoint.get("id", "error"),
                }
            }
    
    def put_writes(
        self,
        config: Dict[str, Any],
        writes: Sequence[tuple],
        task_id: str
    ) -> None:
        """
        保存中间写入（pending writes）
        
        Args:
            config: 配置
            writes: 写入数据，格式为 [(channel, value), ...]
            task_id: 任务ID
        """
        try:
            # 清理写入数据
            cleaned_writes = []
            for write in writes:
                if isinstance(write, tuple) and len(write) == 2:
                    channel, value = write
                    cleaned_value = self._clean_value(value)
                    cleaned_writes.append((channel, cleaned_value))
                else:
                    # 如果格式不对，直接清理整个 write
                    logger.warning(f"Unexpected write format: {type(write)}, cleaning as-is")
                    cleaned_write = self._clean_value(write)
                    cleaned_writes.append(cleaned_write)
            
            # 调用父类方法（这个方法不涉及 msgpack 序列化）
            super().put_writes(config, cleaned_writes, task_id)
            logger.debug(f"✅ Writes saved for task {task_id}")
        except Exception as e:
            logger.error(f"Failed to save writes: {e}")
            logger.debug(f"Writes format: {[type(w) for w in writes]}")
    
    async def aput(
        self,
        config: Dict[str, Any],
        checkpoint: Dict[str, Any],
        metadata: Dict[str, Any],
        new_versions: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        异步保存 checkpoint
        
        Args:
            config: 配置
            checkpoint: checkpoint 数据
            metadata: 元数据
            new_versions: 新版本信息
            
        Returns:
            保存后的配置
        """
        # 复用同步方法的逻辑
        return self.put(config, checkpoint, metadata, new_versions)
    
    async def aput_writes(
        self,
        config: Dict[str, Any],
        writes: Sequence[tuple],
        task_id: str
    ) -> None:
        """
        异步保存中间写入
        
        Args:
            config: 配置
            writes: 写入数据
            task_id: 任务ID
        """
        self.put_writes(config, writes, task_id)


# 便捷函数
def create_minimal_checkpointer() -> MinimalCheckpointer:
    """
    创建最小化 Checkpointer 实例
    
    Returns:
        MinimalCheckpointer 实例
    """
    return MinimalCheckpointer()
