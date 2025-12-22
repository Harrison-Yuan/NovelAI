"""
全局索引构建器

完整的 L1→L2→L3 构建流程
"""

import asyncio
from typing import List, Dict
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
from app.services.summary.graph_aggregator import (
    GraphAggregator,
    aggregate_summaries_to_arc,
    aggregate_arcs_to_global_summary
)
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.l2_arc_store import L2ArcStore
from app.services.summary.l3_global_store import L3GlobalStore
from app.services.summary.l2_arc_extractor import L2ArcExtractor

logger = get_logger(__name__)


class GlobalIndexBuilder:
    """全局索引构建器"""
    
    def __init__(self, work_id: str, max_concurrency: int = 50):
        self.work_id = work_id
        self.max_concurrency = max_concurrency
        
        # 初始化各层存储
        self.l1_store = L1IndexStore(work_id)
        self.l2_store = L2ArcStore(work_id)
        self.l3_store = L3GlobalStore(work_id)
        
        # 初始化提取器和聚合器
        self.extractor = UnifiedIndexExtractor(work_id, max_concurrency)
        self.graph_aggregator = GraphAggregator(work_id)
        self.l2_extractor = L2ArcExtractor(work_id)  # 新增：L2 LLM提取器
    
    async def build_complete_index(
        self,
        chapters: List[Dict],
        arc_size: int = 10
    ) -> Dict:
        """
        构建完整的全局索引
        
        Args:
            chapters: 章节列表 [{"id": "ch1", "title": "...", "content": "...", "order": 1}]
            arc_size: 每个剧情弧包含的章节数（默认10章）
            
        Returns:
            构建统计信息
        """
        start_time = datetime.now()
        logger.info(f"🚀 开始构建全局索引: work_id={self.work_id}, 章节数={len(chapters)}")
        
        try:
            # 初始化
            await self.extractor.initialize()
            await self.graph_aggregator.initialize()
            
            # Phase 1: 构建 L1 层（并行提取）
            logger.info(f"\n{'='*60}")
            logger.info(f"Phase 1: L1 层提取 ({len(chapters)} 章)")
            logger.info(f"{'='*60}")
            
            l1_data = await self._build_l1_layer(chapters)
            
            # Phase 2: 构建 L2 层（剧情弧）
            logger.info(f"\n{'='*60}")
            logger.info(f"Phase 2: L2 层聚合 (每{arc_size}章→1弧)")
            logger.info(f"{'='*60}")
            
            l2_arcs = await self._build_l2_layer(chapters, arc_size)
            
            # Phase 3: 构建 L3 层（全局大纲）
            logger.info(f"\n{'='*60}")
            logger.info(f"Phase 3: L3 层聚合 (全局大纲)")
            logger.info(f"{'='*60}")
            
            l3_global = await self._build_l3_layer(l2_arcs)
            
            # 统计
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            stats = {
                "work_id": self.work_id,
                "total_chapters": len(chapters),
                "l1_count": len(l1_data),
                "l2_count": len(l2_arcs),
                "l3_created": True,
                "duration_seconds": duration,
                "duration_minutes": duration / 60,
                "llm_calls": len(chapters),  # 只调用了章节数次LLM
                "completed_at": end_time.isoformat()
            }
            
            logger.info(f"\n{'='*60}")
            logger.info(f"🎉 全局索引构建完成!")
            logger.info(f"{'='*60}")
            logger.info(f"  总章节数: {stats['total_chapters']}")
            logger.info(f"  L1 章节: {stats['l1_count']}")
            logger.info(f"  L2 剧情弧: {stats['l2_count']}")
            logger.info(f"  L3 总纲: 已创建")
            logger.info(f"  LLM 调用: {stats['llm_calls']} 次")
            logger.info(f"  总耗时: {stats['duration_minutes']:.2f} 分钟")
            logger.info(f"{'='*60}\n")
            
            return stats
            
        except Exception as e:
            logger.error(f"❌ 全局索引构建失败: {e}", exc_info=True)
            raise
    
    async def _build_l1_layer(self, chapters: List[Dict]) -> List[Dict]:
        """构建 L1 层（并行提取）"""
        
        tasks = [
            self.extractor.extract_chapter_l1(
                chapter_id=ch["id"],
                chapter_text=ch["content"],
                chapter_title=ch["title"],
                chapter_order=ch["order"]
            )
            for ch in chapters
        ]
        
        # 并发执行
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 过滤错误
        l1_data = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"❌ 章节 {chapters[i]['id']} 提取失败: {result}")
            else:
                l1_data.append(result)
        
        logger.info(f"✅ L1 层完成: {len(l1_data)}/{len(chapters)} 成功")
        
        return l1_data
    
    async def _build_l2_layer(
        self,
        chapters: List[Dict],
        arc_size: int
    ) -> List[Dict]:
        """构建 L2 层（剧情弧）- 并发LLM提取"""
        
        # 准备所有剧情弧任务
        tasks = []
        arc_configs = []
        
        for i in range(0, len(chapters), arc_size):
            chunk = chapters[i:i+arc_size]
            chunk_ids = [ch["id"] for ch in chunk]
            arc_id = f"arc_{i//arc_size + 1:03d}"
            
            arc_configs.append({
                "arc_id": arc_id,
                "chunk_ids": chunk_ids,
                "chunk": chunk
            })
            
            logger.info(f"  准备剧情弧: {arc_id} (章节 {chunk[0]['order']}-{chunk[-1]['order']})")
            
            # 创建异步任务
            tasks.append(
                self.l2_extractor.extract_arc_summary(
                    chapter_ids=chunk_ids,
                    arc_id=arc_id
                )
            )
        
        # 并发执行所有L2提取
        logger.info(f"\n🚀 并发提取 {len(tasks)} 个剧情弧...")
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        l2_arcs = []
        for i, (result, config) in enumerate(zip(results, arc_configs)):
            arc_id = config["arc_id"]
            chunk_ids = config["chunk_ids"]
            
            if isinstance(result, Exception):
                logger.error(f"❌ 剧情弧 {arc_id} 提取失败: {result}")
                continue
            
            try:
                arc_data = result
                
                # 保存L2数据到数据库
                l2_arc_for_storage = {
                    "arc_id": arc_id,
                    "chapter_range": (chunk_ids[0], chunk_ids[-1]),
                    "chapter_count": len(chunk_ids),
                    "graph_summary": {
                        "key_events": arc_data.get("core_events", []),
                        "core_persons": arc_data.get("core_persons", []),
                        "relationships": arc_data.get("core_relationships", []),
                        "causality_chain": arc_data.get("key_causality", [])
                    },
                    "text_summary": {
                        "arc_conflict": arc_data.get("arc_summary", {}).get("arc_conflict", ""),
                        "key_events": arc_data.get("core_events", []),
                        "state_updates": arc_data.get("arc_summary", {}).get("state_updates", []),
                        "keywords": arc_data.get("arc_summary", {}).get("keywords", [])
                    }
                }
                
                self.l2_store.save_l2(l2_arc_for_storage)
                l2_arcs.append(l2_arc_for_storage)
                
                logger.info(f"    ✅ {arc_id}: {len(arc_data.get('core_events', []))}个核心事件")
                
            except Exception as e:
                logger.error(f"❌ 剧情弧 {arc_id} 保存失败: {e}", exc_info=True)
        
        logger.info(f"✅ L2 层完成: {len(l2_arcs)}/{len(tasks)} 个剧情弧")
        
        return l2_arcs
    
    async def _build_l3_layer(self, l2_arcs: List[Dict]) -> Dict:
        """构建 L3 层（全局大纲）"""
        
        logger.info(f"  聚合 {len(l2_arcs)} 个剧情弧为全局大纲")
        
        try:
            # 1. 图聚合（纯代码）
            global_graph = await self.graph_aggregator.aggregate_arcs_to_global(
                l2_arcs=l2_arcs,
                importance_threshold=9
            )
            
            # 2. 摘要聚合（纯代码）
            global_summary = aggregate_arcs_to_global_summary(l2_arcs)
            
            # 3. 合并
            l3_global = {
                "work_id": self.work_id,
                "global_graph": global_graph,
                "global_summary": global_summary
            }
            
            # 4. 保存
            self.l3_store.save_l3(l3_global)
            
            logger.info(f"✅ L3 层完成: 全局大纲已创建")
            
            return l3_global
            
        except Exception as e:
            logger.error(f"❌ L3 层构建失败: {e}")
            raise
