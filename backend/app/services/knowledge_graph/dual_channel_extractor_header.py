"""
双通道章节提取器

核心功能:
1. 左通道(串行): 提取实体、关系、事件 → Kuzu图数据库
2. 右通道(并发): 提取文风切片 → FAISS向量库
3. 左右通道并行执行

注意: 左通道必须串行(维护时空连续性),右通道可以并发
"""

import asyncio
import json
import uuid
import re
from typing import Dict, Any, List, Optional, Callable
from concurrent.futures import ThreadPoolExecutor

from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.knowledge_graph.faiss_style_store import get_faiss_store
from app.services.knowledge_graph.prompts import (
    build_unified_extraction_prompt,
    build_style_tagging_prompt
)
from app.services.knowledge_graph.extraction_models import ChapterExtractionResult
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal

logger = get_logger(__name__)

# 全局单例
_extractor_instance = None


async def get_dual_channel_extractor() -> 'DualChannelExtractor':
    """获取双通道提取器单例"""
    global _extractor_instance
    if _extractor_instance is None:
        _extractor_instance = DualChannelExtractor()
        await _extractor_instance.initialize()
    return _extractor_instance


class DualChannelExtractor:
