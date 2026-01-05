"""
混合索引查询

结合图数据（KuzuDB）和树索引（SQLite）的查询接口

⚠️ 注意：L2/L3存储已弃用，使用新的LnRecursiveBuilder
"""

import re
from typing import Dict, List, Optional, Any
from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.summary.l1_index_store import L1IndexStore
# 🔥 旧存储类已弃用
# from app.services.summary.l2_arc_store import L2ArcStore
# from app.services.summary.l3_global_store import L3GlobalStore

logger = get_logger(__name__)


class HybridIndexQuery:
    """混合索引查询（图 + 树）"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.kuzu_client = None
        self.l1_store = L1IndexStore(work_id)
        self.l2_store = L2ArcStore(work_id)
        self.l3_store = L3GlobalStore(work_id)
    
    async def initialize(self):
        """初始化 Kuzu 客户端"""
        try:
            self.kuzu_client = await get_kuzu_client()  # 🔥 移除 work_id 参数
            logger.info(f"✅ HybridIndexQuery Kuzu 客户端初始化成功")
        except Exception as e:
            logger.error(f"❌ HybridIndexQuery Kuzu 客户端初始化失败: {e}")
            self.kuzu_client = None
    
    async def query(
        self,
        question: str,
        context_level: str = "auto"
    ) -> Dict[str, Any]:
        """
        统一查询入口
        
        Args:
            question: 用户问题
            context_level: 上下文级别（macro/meso/micro/relation/auto）
            
        Returns:
            查询结果
        """
        if not self.kuzu_client:
            await self.initialize()
        
        # 1. 分析问题类型
        if context_level == "auto":
            context_level = self._analyze_query_type(question)
        
        logger.info(f"🔍 查询: {question[:50]}... (级别: {context_level})")
        
        # 2. 根据级别选择查询策略
        if context_level == "macro":
            return await self._query_macro(question)
        elif context_level == "meso":
            return await self._query_meso(question)
        elif context_level == "micro":
            return await self._query_micro(question)
        elif context_level == "relation":
            return await self._query_relation(question)
        else:
            return await self._query_hybrid(question)
    
    def _analyze_query_type(self, question: str) -> str:
        """分析问题类型"""
        
        # 宏观关键词
        macro_keywords = ["主线", "全书", "整体", "大纲", "总体", "主要情节", "故事发展"]
        if any(kw in question for kw in macro_keywords):
            return "macro"
        
        # 中观关键词
        meso_keywords = ["剧情弧", "这一段", "这部分", "章到", "这几章"]
        if any(kw in question for kw in meso_keywords):
            return "meso"
        
        # 微观关键词
        micro_keywords = ["这一章", "第", "章", "具体", "详细"]
        if any(kw in question for kw in micro_keywords):
            return "micro"
        
        # 关系关键词
        relation_keywords = ["关系", "和谁", "认识", "朋友", "敌人", "师徒", "之间"]
        if any(kw in question for kw in relation_keywords):
            return "relation"
        
        return "hybrid"
    
    async def _query_macro(self, question: str) -> Dict:
        """宏观查询：查 L3 总纲"""
        
        l3_data = self.l3_store.get_l3()
        
        if not l3_data:
            return {
                "query_type": "macro",
                "found": False,
                "message": "全局大纲尚未创建"
            }
        
        return {
            "query_type": "macro",
            "found": True,
            "data": {
                "main_plotline": l3_data["global_summary"]["main_plotline"],
                "milestone_events": l3_data["global_summary"]["milestone_events"],
                "major_state_changes": l3_data["global_summary"]["major_state_changes"],
                "statistics": l3_data["statistics"]
            },
            "source": "L3 Global Outline"
        }
    
    async def _query_meso(self, question: str) -> Dict:
        """中观查询：查 L2 剧情弧"""
        
        # 尝试提取章节范围
        chapter_range = self._extract_chapter_range(question)
        
        if chapter_range:
            # 查询包含该范围的剧情弧
            # TODO: 实现基于章节范围的查询
            pass
        
        # 返回所有剧情弧概览
        arc_ids = self.l2_store.get_all_arc_ids()
        
        if not arc_ids:
            return {
                "query_type": "meso",
                "found": False,
                "message": "剧情弧尚未创建"
            }
        
        arcs = []
        for arc_id in arc_ids:
            arc_data = self.l2_store.get_l2(arc_id)
            if arc_data:
                arcs.append({
                    "arc_id": arc_data["arc_id"],
                    "chapter_range": arc_data["chapter_range"],
                    "arc_conflict": arc_data["text_summary"]["arc_conflict"],
                    "key_events_count": len(arc_data["text_summary"]["key_events"])
                })
        
        return {
            "query_type": "meso",
            "found": True,
            "data": {
                "total_arcs": len(arcs),
                "arcs": arcs
            },
            "source": "L2 Story Arcs"
        }
    
    async def _query_micro(self, question: str) -> Dict:
        """微观查询：查 L1 图数据"""
        
        # 提取章节ID或章节号
        chapter_id = self._extract_chapter_id(question)
        
        if not chapter_id:
            return {
                "query_type": "micro",
                "found": False,
                "message": "无法识别章节"
            }
        
        # 1. 查询 L1 摘要
        l1_data = self.l1_store.get_l1(chapter_id)
        
        if not l1_data:
            return {
                "query_type": "micro",
                "found": False,
                "message": f"章节 {chapter_id} 索引不存在"
            }
        
        # 2. 查询 KuzuDB 图数据（事件）
        try:
            events = await self.kuzu_client.execute_query(f"""
                MATCH (e:Event {{chapter_id: '{chapter_id}'}})
                RETURN e.id AS id, e.summary AS summary, 
                       e.importance AS importance, e.temporal_order AS temporal_order
                ORDER BY e.temporal_order
            """)
        except Exception as e:
            logger.warning(f"查询事件失败: {e}")
            events = []
        
        return {
            "query_type": "micro",
            "found": True,
            "data": {
                "chapter_id": chapter_id,
                "chapter_title": l1_data["chapter_title"],
                "summary": l1_data["summary_data"]["summary"],
                "key_events": l1_data["summary_data"]["key_events_summary"],
                "state_updates": l1_data["summary_data"]["state_updates"],
                "graph_events": events
            },
            "source": "L1 Chapter + KuzuDB"
        }
    
    async def _query_relation(self, question: str) -> Dict:
        """关系查询：直接查 KuzuDB"""
        
        # 提取人物名
        persons = self._extract_person_names(question)
        
        if not persons:
            return {
                "query_type": "relation",
                "found": False,
                "message": "无法识别人物"
            }
        
        try:
            if len(persons) >= 2:
                # 查询两人关系
                result = await self.kuzu_client.execute_query(f"""
                    MATCH (p1:Person {{name: '{persons[0]}'}})-[r:Interact]->(p2:Person {{name: '{persons[1]}'}})
                    RETURN r.type AS relation_type, r.summary AS summary, 
                           r.strength AS strength, r.start_chapter AS start_chapter
                """)
            else:
                # 查询单人的所有关系
                result = await self.kuzu_client.execute_query(f"""
                    MATCH (p:Person {{name: '{persons[0]}'}})-[r:Interact]->(other:Person)
                    RETURN other.name AS person_name, r.type AS relation_type, 
                           r.summary AS summary, r.strength AS strength
                    ORDER BY r.strength DESC
                    LIMIT 10
                """)
            
            return {
                "query_type": "relation",
                "found": len(result) > 0,
                "data": {
                    "persons": persons,
                    "relationships": result
                },
                "source": "KuzuDB Graph"
            }
            
        except Exception as e:
            logger.error(f"关系查询失败: {e}")
            return {
                "query_type": "relation",
                "found": False,
                "error": str(e)
            }
    
    async def _query_hybrid(self, question: str) -> Dict:
        """混合查询：同时查询多层"""
        
        # 尝试多种查询
        results = {}
        
        # 尝试关系查询
        persons = self._extract_person_names(question)
        if persons:
            relation_result = await self._query_relation(question)
            if relation_result["found"]:
                results["relations"] = relation_result
        
        # 尝试章节查询
        chapter_id = self._extract_chapter_id(question)
        if chapter_id:
            micro_result = await self._query_micro(question)
            if micro_result["found"]:
                results["chapter"] = micro_result
        
        return {
            "query_type": "hybrid",
            "found": len(results) > 0,
            "data": results,
            "source": "Multiple Sources"
        }
    
    def _extract_chapter_range(self, question: str) -> Optional[tuple]:
        """提取章节范围"""
        # 匹配 "第X章到第Y章" 或 "X-Y章"
        pattern = r'第?(\d+)章?[到至\-~]第?(\d+)章?'
        match = re.search(pattern, question)
        
        if match:
            start = int(match.group(1))
            end = int(match.group(2))
            return (start, end)
        
        return None
    
    def _extract_chapter_id(self, question: str) -> Optional[str]:
        """提取章节ID"""
        # 匹配 "第X章" 或 "X章"
        pattern = r'第?(\d+)章'
        match = re.search(pattern, question)
        
        if match:
            chapter_num = int(match.group(1))
            # 假设章节ID格式为 ch_XXX
            return f"ch_{chapter_num:03d}"
        
        return None
    
    def _extract_person_names(self, question: str) -> List[str]:
        """提取人物名"""
        # 简单实现：查找常见人名模式
        # TODO: 使用 NER 或从 KuzuDB 获取所有人物名进行匹配
        
        # 匹配中文人名（2-4个字）
        pattern = r'[\u4e00-\u9fa5]{2,4}'
        matches = re.findall(pattern, question)
        
        # 过滤常见词
        common_words = ["主角", "这一章", "全书", "剧情", "关系", "之间", "什么", "怎么", "如何"]
        persons = [m for m in matches if m not in common_words]
        
        return persons[:2]  # 最多返回2个人名
