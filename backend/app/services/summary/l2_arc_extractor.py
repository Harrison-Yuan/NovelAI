"""
L2剧情弧提取器

使用LLM从L1数据中智能提取核心信息
"""

import json
from typing import List, Dict
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.deepseek_service import DeepSeekService
from app.services.summary.l1_index_store import L1IndexStore
from app.services.knowledge_graph.kuzu_client import get_kuzu_client

logger = get_logger(__name__)


class L2ArcExtractor:
    """L2剧情弧提取器（LLM驱动）"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.deepseek = None  # 延迟初始化
        self.l1_store = L1IndexStore(work_id)
        self.kuzu_client = None
    
    async def _ensure_initialized(self):
        """确保服务已初始化"""
        if self.deepseek is None:
            from app.db.session import SessionLocal
            db = SessionLocal()
            self.deepseek = DeepSeekService(db)
    
    async def extract_arc_summary(
        self,
        chapter_ids: List[str],
        arc_id: str
    ) -> Dict:
        """
        从L1数据中提取L2剧情弧摘要
        
        Args:
            chapter_ids: 章节ID列表（通常10章）
            arc_id: 剧情弧ID
            
        Returns:
            L2剧情弧数据
        """
        try:
            # 确保初始化
            await self._ensure_initialized()
            
            logger.info(f"🔄 L2提取: {arc_id} ({len(chapter_ids)}章)")
            
            # 1. 收集L1数据
            l1_data = await self._collect_l1_data(chapter_ids)
            
            # 2. 准备提取材料
            material = await self._prepare_material(l1_data, chapter_ids)
            
            # 3. 构建Prompt
            prompt = self._build_prompt(material, arc_id)
            
            # 4. 调用LLM
            response = await self.deepseek.call_deepseek_async(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3
            )
            
            # 5. 解析结果
            arc_data = self._parse_response(response, arc_id, chapter_ids)
            
            logger.info(f"✅ L2提取完成: {arc_id}")
            logger.info(f"   核心事件: {len(arc_data.get('core_events', []))}")
            logger.info(f"   核心人物: {len(arc_data.get('core_persons', []))}")
            
            return arc_data
            
        except Exception as e:
            logger.error(f"❌ L2提取失败: {arc_id}, {e}", exc_info=True)
            raise
    
    async def _collect_l1_data(self, chapter_ids: List[str]) -> List[Dict]:
        """收集L1数据"""
        l1_data = []
        
        for chapter_id in chapter_ids:
            l1 = self.l1_store.get_l1(chapter_id)
            if l1:
                l1_data.append(l1)
        
        logger.info(f"   收集L1数据: {len(l1_data)}/{len(chapter_ids)}章")
        return l1_data
    
    async def _prepare_material(self, l1_data: List[Dict], chapter_ids: List[str]) -> Dict:
        """准备提取材料（增强版：包含KuzuDB数据）"""
        # 1. 收集L1摘要（修复：使用正确的嵌套结构）
        summaries = []
        for l1 in l1_data:
            summary_data = l1.get('summary_data', {})
            summary = summary_data.get('summary', {})
            core_conflict = summary.get('core_conflict', '')
            summaries.append(core_conflict)
        
        # 2. 收集所有事件
        all_events = []
        for l1 in l1_data:
            summary_data = l1.get('summary_data', {})
            events_str = summary_data.get('key_events_summary', '[]')
            try:
                events = json.loads(events_str) if isinstance(events_str, str) else events_str
                all_events.extend(events)
            except:
                pass
        
        # 3. 从KuzuDB查询图数据
        relationships = await self._query_relationships(chapter_ids)
        causality = await self._query_causality(chapter_ids)
        events_from_graph = await self._query_events(chapter_ids)
        
        # 统计
        material = {
            "chapter_range": f"{chapter_ids[0]}-{chapter_ids[-1]}",
            "chapter_count": len(chapter_ids),
            "summaries": summaries,
            "events": events_from_graph,  # 使用图数据库的事件
            "event_count": len(events_from_graph),
            "relationships": relationships,
            "relationship_count": len(relationships),
            "causality": causality,
            "causality_count": len(causality)
        }
        
        logger.info(f"   准备材料: {len(summaries)}个摘要, {len(events_from_graph)}个事件, {len(relationships)}个关系, {len(causality)}个因果")
        return material
    
    async def _query_events(self, chapter_ids: List[str]) -> List[Dict]:
        """从KuzuDB查询事件"""
        if not self.kuzu_client:
            self.kuzu_client = await get_kuzu_client(self.work_id)
        
        try:
            # 构建章节ID列表
            chapter_ids_str = "['" + "','".join(chapter_ids) + "']"
            
            query = f"""
            MATCH (e:Event)
            WHERE e.chapter_id IN {chapter_ids_str}
            RETURN e.id AS id, e.summary AS summary, 
                   e.importance AS importance, e.temporal_order AS temporal_order,
                   e.conflict_type AS conflict_type, e.conflict_intensity AS conflict_intensity,
                   e.chapter_id AS chapter_id
            ORDER BY e.temporal_order
            """
            
            results = await self.kuzu_client.execute_query(query)
            
            events = [
                {
                    "id": r.get("id"),
                    "summary": r.get("summary"),
                    "importance": r.get("importance", 5),
                    "temporal_order": r.get("temporal_order", 0),
                    "conflict_type": r.get("conflict_type", ""),
                    "conflict_intensity": r.get("conflict_intensity", 0),
                    "chapter_id": r.get("chapter_id")
                }
                for r in results
            ]
            
            return events
            
        except Exception as e:
            logger.warning(f"查询事件失败: {e}")
            return []
    
    async def _query_relationships(self, chapter_ids: List[str]) -> List[Dict]:
        """从KuzuDB查询人物关系"""
        if not self.kuzu_client:
            self.kuzu_client = await get_kuzu_client(self.work_id)
        
        try:
            # 查询这些章节中建立或变化的关系
            chapter_ids_str = "['" + "','".join(chapter_ids) + "']"
            
            query = f"""
            MATCH (p1:Person)-[r:Interact]->(p2:Person)
            WHERE r.start_chapter IN {chapter_ids_str}
            RETURN p1.name AS source, p2.name AS target,
                   r.type AS relation_type, r.intensity AS strength,
                   r.summary AS description
            """
            
            results = await self.kuzu_client.execute_query(query)
            
            relationships = [
                {
                    "source": r.get("source"),
                    "target": r.get("target"),
                    "relation_type": r.get("relation_type"),
                    "strength": r.get("strength", 5),
                    "description": r.get("description", "")
                }
                for r in results
            ]
            
            return relationships
            
        except Exception as e:
            logger.warning(f"查询关系失败: {e}")
            return []
    
    async def _query_causality(self, chapter_ids: List[str]) -> List[Dict]:
        """从KuzuDB查询因果链"""
        if not self.kuzu_client:
            self.kuzu_client = await get_kuzu_client(self.work_id)
        
        try:
            # 查询这些章节中的因果关系
            chapter_ids_str = "['" + "','".join(chapter_ids) + "']"
            
            query = f"""
            MATCH (e1:Event)-[r:CAUSED]->(e2:Event)
            WHERE e1.chapter_id IN {chapter_ids_str} OR e2.chapter_id IN {chapter_ids_str}
            RETURN e1.id AS from_event, e1.summary AS from_summary,
                   e2.id AS to_event, e2.summary AS to_summary,
                   r.causality_type AS causality_type
            """
            
            results = await self.kuzu_client.execute_query(query)
            
            causality = [
                {
                    "from_event": r.get("from_event"),
                    "from_summary": r.get("from_summary"),
                    "to_event": r.get("to_event"),
                    "to_summary": r.get("to_summary"),
                    "causality_type": r.get("causality_type", "")
                }
                for r in results
            ]
            
            return causality
            
        except Exception as e:
            logger.warning(f"查询因果链失败: {e}")
            return []
    
    def _build_prompt(self, material: Dict, arc_id: str) -> str:
        """构建L2提取Prompt（优化版）"""
        
        # 格式化事件列表（带更多信息）
        events_text = ""
        for i, evt in enumerate(material['events'][:60], 1):  # 增加到60个
            importance = evt.get('importance', 5)
            conflict_type = evt.get('conflict_type', 'Unknown')
            summary = evt.get('summary', str(evt))
            evt_id = evt.get('id', f'evt_{i}')
            events_text += f"{i}. [{evt_id}] {summary} (重要性:{importance}, 类型:{conflict_type})\n"
        
        # 格式化章节摘要
        summaries_text = "\n".join([f"第{i+1}章: {s}" for i, s in enumerate(material['summaries'])])
        
        # 格式化人物关系
        relationships_text = ""
        for i, rel in enumerate(material['relationships'][:20], 1):
            relationships_text += f"{i}. {rel['source']} → {rel['target']}: {rel['relation_type']} (强度:{rel.get('strength', 5)})\n"
        
        # 格式化因果链
        causality_text = ""
        for i, caus in enumerate(material['causality'][:15], 1):
            causality_text += f"{i}. {caus['from_summary']} → {caus['to_summary']} ({caus.get('causality_type', 'unknown')})\n"
        
        prompt = f"""你是专业的小说剧情分析师。任务：从{material['chapter_count']}章的详细数据中，提取**核心剧情信息**用于索引。

# 输入数据

## 章节范围
{material['chapter_range']}

## 各章核心冲突
{summaries_text}

## 所有事件 ({material['event_count']}个)
{events_text}

## 人物关系 ({material['relationship_count']}个)
{relationships_text if relationships_text else "(无)"}

## 因果链 ({material['causality_count']}个)
{causality_text if causality_text else "(无)"}

---

# 任务要求

从上述数据中，智能提取：

1. **核心事件ID列表** (5-8个)
   - 选择真正推动主线剧情的事件
   - 优先选择：Climax类型、高重要性(8-10)、有因果关系的事件
   - 排除：Setup类型的低重要性事件

2. **核心人物关系** (3-5个)
   - 选择对剧情有重大影响的关系
   - 优先选择：高强度关系、涉及主要角色的关系

3. **关键因果链** (2-4个)
   - 选择主线剧情的因果关系
   - 体现剧情发展的逻辑

4. **剧情弧摘要**
   - 核心冲突：这{material['chapter_count']}章的主要矛盾（30字内）
   - 剧情发展：从开始到结束的变化（100字内）

# 输出格式

严格JSON格式，不要任何markdown标记或解释：

{{
  "arc_summary": {{
    "arc_conflict": "核心冲突描述",
    "plot_progression": "剧情发展脉络",
    "chapter_range": "{material['chapter_range']}"
  }},
  "core_events": ["evt_001", "evt_005", "evt_007"],
  "core_relationships": [
    {{"source": "人物A", "target": "人物B", "significance": "为什么重要"}}
  ],
  "key_causality": [
    {{"from": "evt_001", "to": "evt_005", "significance": "因果意义"}}
  ]
}}

请输出JSON："""
        
        return prompt
    
    def _parse_response(self, response: str, arc_id: str, chapter_ids: List[str]) -> Dict:
        """解析LLM响应（增强版）"""
        try:
            # 提取JSON
            json_start = response.find('{')
            json_end = response.rfind('}') + 1
            
            if json_start == -1 or json_end == 0:
                raise ValueError("响应中没有JSON")
            
            json_str = response[json_start:json_end]
            data = json.loads(json_str)
            
            # 验证必需字段
            if "arc_summary" not in data:
                logger.warning("响应缺少arc_summary字段")
                data["arc_summary"] = {
                    "arc_conflict": "未提取",
                    "plot_progression": "未提取",
                    "chapter_range": f"{chapter_ids[0]}-{chapter_ids[-1]}"
                }
            
            # 构建完整的L2数据
            arc_data = {
                "arc_id": arc_id,
                "chapter_ids": chapter_ids,
                "chapter_range": (chapter_ids[0], chapter_ids[-1]),
                "chapter_count": len(chapter_ids),
                "arc_summary": data.get("arc_summary", {}),
                "core_events": data.get("core_events", []),  # 事件ID列表
                "core_relationships": data.get("core_relationships", []),  # 核心关系
                "key_causality": data.get("key_causality", []),  # 关键因果
                "extracted_at": datetime.now().isoformat(),
                "extraction_method": "llm"  # 标识使用LLM提取
            }
            
            return arc_data
            
        except Exception as e:
            logger.error(f"解析响应失败: {e}")
            logger.error(f"响应内容: {response[:500]}")
            raise
