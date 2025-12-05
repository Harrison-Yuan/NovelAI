#!/usr/bin/env python3
"""
测试 Cognee 集成是否正常工作
"""
import asyncio
import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

from app.services.cognee_client import add_memory_entry, search_relevant_memories, ensure_cognee_ready
from app.core.logging_config import get_logger

logger = get_logger(__name__)

async def test_cognee():
    """测试 Cognee 功能"""
    try:
        # 1. 健康检查
        logger.info("=" * 60)
        logger.info("1. 测试 Cognee 健康检查...")
        await ensure_cognee_ready()
        logger.info("✅ Cognee 健康检查通过")
        
        # 2. 写入测试记忆
        logger.info("=" * 60)
        logger.info("2. 测试写入记忆...")
        test_user_id = "testU1"
        test_work_id = "testW1"
        test_text = "这是一个测试记忆：主角叫张三，是一个修仙者，拥有火系灵根。"
        
        await add_memory_entry(
            user_id=test_user_id,
            work_id=test_work_id,
            text=test_text,
            kind="test_worldbuilding"
        )
        logger.info(f"✅ 成功写入测试记忆: {test_text}")
        
        # 3. 检索测试记忆
        logger.info("=" * 60)
        logger.info("3. 测试检索记忆...")
        query = "主角是谁？"
        results = await search_relevant_memories(
            user_id=test_user_id,
            work_id=test_work_id,
            query=query,
            limit=5
        )
        
        logger.info(f"✅ 检索到 {len(results)} 条相关记忆:")
        for i, result in enumerate(results, 1):
            logger.info(f"   {i}. {result}")
        
        logger.info("=" * 60)
        logger.info("🎉 Cognee 集成测试全部通过!")
        return True
        
    except Exception as e:
        logger.error(f"❌ Cognee 测试失败: {e}", exc_info=True)
        return False

if __name__ == "__main__":
    result = asyncio.run(test_cognee())
    sys.exit(0 if result else 1)
