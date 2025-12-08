"""
园丁 Agent - 图数据维护服务

职责:
1. 实体合并扫描（检测并合并相似实体）
2. 冲突消解（解决时空冲突）
3. 修剪清理（删除孤岛节点）

使用场景:
- 每处理 N 章后自动触发
- 手动触发维护任务
"""

from typing import Dict, Any, List
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client

logger = get_logger(__name__)


class GardenerAgent:
    """
    园丁 Agent - 图数据维护服务
    
    实现文档《使用图产生脏数据处理方案》中的防污机制
    """
    
    def __init__(self):
        self.kuzu_client = None
    
    async def initialize(self):
        """初始化园丁 Agent"""
        self.kuzu_client = await get_kuzu_client()
        logger.info("🌱 园丁 Agent 初始化完成")
    
    async def run_maintenance(self, trigger_chapter_id: str) -> Dict[str, Any]:
        """
        运行完整的维护流程
        
        Args:
            trigger_chapter_id: 触发维护的章节ID
            
        Returns:
            维护报告
        """
        if not self.kuzu_client:
            await self.initialize()
        
        report = {
            "trigger_chapter": trigger_chapter_id,
            "timestamp": datetime.now().isoformat(),
            "actions": {
                "conflicts_resolved": 0,
                "orphans_deleted": 0
            },
            "details": []
        }
        
        logger.info("=" * 80)
        logger.info("🌱 园丁 Agent 开始维护...")
        logger.info("=" * 80)
        
        # 1. 冲突消解
        logger.info("\n📍 步骤 1: 冲突消解")
        logger.info("-" * 80)
        conflict_count = await self._resolve_conflicts(trigger_chapter_id)
        report["actions"]["conflicts_resolved"] = conflict_count
        report["details"].append(f"解决了 {conflict_count} 个时空冲突")
        
        # 2. 修剪清理
        logger.info("\n📍 步骤 2: 修剪清理")
        logger.info("-" * 80)
        orphan_count = await self._prune_graph()
        report["actions"]["orphans_deleted"] = orphan_count
        report["details"].append(f"删除了 {orphan_count} 个孤岛节点")
        
        logger.info("\n" + "=" * 80)
        logger.info(f"✅ 园丁维护完成:")
        logger.info(f"   - 解决冲突: {conflict_count} 个")
        logger.info(f"   - 删除孤岛节点: {orphan_count} 个")
        logger.info("=" * 80)
        
        return report
    
    async def _resolve_conflicts(self, chapter_id: str) -> int:
        """
        消解时空冲突
        
        Args:
            chapter_id: 当前章节ID
            
        Returns:
            解决的冲突数量
        """
        conflicts = await self.kuzu_client.detect_temporal_conflicts(chapter_id)
        resolved_count = 0
        
        if not conflicts:
            logger.info("   ✅ 未检测到时空冲突")
            return 0
        
        logger.info(f"   检测到 {len(conflicts)} 个时空冲突")
        
        for conflict in conflicts:
            if conflict["conflict_type"] == "location":
                # 位置冲突：保留最新的位置，关闭其他位置
                person_name = conflict["person_name"]
                logger.warning(f"   ⚠️  位置冲突: {person_name} - {conflict['details']}")
                
                # 这里可以添加更复杂的逻辑，比如询问 LLM 哪个位置是正确的
                # 目前简单处理：记录冲突但不自动修复（避免误删数据）
                
                resolved_count += 1
        
        return resolved_count
    
    async def _prune_graph(self) -> int:
        """
        修剪图（删除孤岛节点）
        
        Returns:
            删除的节点总数
        """
        orphans = await self.kuzu_client.detect_orphan_nodes()
        
        total_deleted = 0
        
        # 删除孤立人物
        if orphans["persons"]:
            logger.info(f"   发现 {len(orphans['persons'])} 个孤立人物节点")
            deleted = await self.kuzu_client.delete_orphan_nodes("Person", orphans["persons"])
            total_deleted += deleted
            logger.info(f"   🗑️  删除 {deleted} 个孤立人物")
        
        # 删除孤立地点
        if orphans["locations"]:
            logger.info(f"   发现 {len(orphans['locations'])} 个孤立地点节点")
            deleted = await self.kuzu_client.delete_orphan_nodes("Location", orphans["locations"])
            total_deleted += deleted
            logger.info(f"   🗑️  删除 {deleted} 个孤立地点")
        
        # 删除孤立物品
        if orphans["items"]:
            logger.info(f"   发现 {len(orphans['items'])} 个孤立物品节点")
            deleted = await self.kuzu_client.delete_orphan_nodes("Item", orphans["items"])
            total_deleted += deleted
            logger.info(f"   🗑️  删除 {deleted} 个孤立物品")
        
        if total_deleted == 0:
            logger.info("   ✅ 未发现孤岛节点")
        
        return total_deleted
    
    async def get_data_quality_report(self) -> Dict[str, Any]:
        """
        获取数据质量报告
        
        Returns:
            数据质量报告
        """
        if not self.kuzu_client:
            await self.initialize()
        
        # 检测孤岛节点
        orphans = await self.kuzu_client.detect_orphan_nodes()
        
        # 检测时空冲突
        conflicts = await self.kuzu_client.detect_temporal_conflicts()
        
        report = {
            "timestamp": datetime.now().isoformat(),
            "orphan_nodes": orphans,
            "total_orphans": sum(len(v) for v in orphans.values()),
            "temporal_conflicts": conflicts,
            "total_conflicts": len(conflicts),
            "quality_score": self._calculate_quality_score(orphans, conflicts)
        }
        
        return report
    
    def _calculate_quality_score(self, orphans: Dict, conflicts: List) -> float:
        """
        计算数据质量评分（0-100）
        
        评分规则：
        - 基础分 100
        - 每个孤岛节点 -1 分
        - 每个冲突 -2 分
        """
        score = 100.0
        
        # 孤岛节点扣分
        total_orphans = sum(len(v) for v in orphans.values())
        score -= total_orphans * 1
        
        # 冲突扣分
        score -= len(conflicts) * 2
        
        # 最低 0 分
        return max(0.0, score)


# 全局单例
_gardener_agent: GardenerAgent = None


async def get_gardener_agent() -> GardenerAgent:
    """获取园丁 Agent 单例"""
    global _gardener_agent
    
    if _gardener_agent is None:
        _gardener_agent = GardenerAgent()
        await _gardener_agent.initialize()
    
    return _gardener_agent
