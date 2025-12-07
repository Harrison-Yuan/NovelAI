"""
知识图谱管理服务

❌ 此文件已废弃,现在使用双通道提取系统替代
- Kuzu图数据库: 实体、关系、事件、矛盾
- SQLite: 设定、伏笔
- FAISS: 文风切片

请使用:
- app.services.knowledge_graph.kuzu_client
- app.services.knowledge_graph.sqlite_dao
- app.services.knowledge_graph.dual_channel_extractor
"""

from typing import Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# 全局单例(已废弃)
_kg_manager: Optional[object] = None


class KnowledgeGraphManager:
    """❌ 已废弃的知识图谱管理器"""
    pass


def get_kg_manager():
    """
    获取知识图谱管理器单例
    
    ❌ 此函数已废弃,请使用:
    - get_kuzu_client() - Kuzu图数据库客户端
    - SettingsDAO/ForeshadowingDAO - SQLite数据访问
    - DualChannelExtractor - 双通道提取器
    """
    logger.warning("⚠️ get_kg_manager()已废弃,请使用双通道提取系统")
    return None
