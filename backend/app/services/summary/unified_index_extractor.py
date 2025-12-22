"""
统一索引提取器

一次LLM调用，同时提取图数据和摘要数据
"""

import json
import asyncio
import uuid
from typing import Dict, List, Any, Optional
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal
from app.services.summary.unified_extraction_prompts import build_unified_extraction_prompt
from app.services.summary.l1_index_store import L1IndexStore

logger = get_logger(__name__)


class UnifiedIndexExtractor:
    """统一索引提取器（一次LLM调用）"""
    
    def __init__(self, work_id: str, max_concurrency: int = 50):
        self.work_id = work_id
        self.kuzu_client = None
        self.llm_service = None
        self.l1_store = L1IndexStore(work_id)  # ✅ 添加 L1 存储
        self.api_semaphore = asyncio.Semaphore(max_concurrency)
        
    async def initialize(self):
        """初始化"""
        # 初始化 Kuzu 客户端
        self.kuzu_client = await get_kuzu_client(self.work_id)
        
        # 初始化 LLM 服务
        db = SessionLocal()
        self.llm_service = DeepSeekService(db)
        
        logger.info(f"✅ 统一索引提取器初始化完成: work_id={self.work_id}")
    
    async def extract_chapter_l1(
        self,
        chapter_id: str,
        chapter_text: str,
        chapter_title: str,
        chapter_order: int
    ) -> Dict:
        """
        提取 L1 层数据（一次LLM调用）
        
        Args:
            chapter_id: 章节ID
            chapter_text: 章节正文
            chapter_title: 章节标题
            chapter_order: 章节顺序
            
        Returns:
            {
                "chapter_id": "ch_001",
                "chapter_order": 1,
                "graph_data": {...},      # 写入 KuzuDB
                "summary_data": {...}     # 写入 SQLite
            }
        """
        try:
            logger.info(f"📖 开始提取 L1: {chapter_id} ({chapter_title})")
            
            # 确保初始化
            if not self.kuzu_client or not self.llm_service:
                await self.initialize()
            
            # 1. 构建统一 Prompt（新版：返回prompt和chunk_map）
            prompt, chunk_map = build_unified_extraction_prompt(chapter_text, chapter_title)
            
            # 2. 计算文本哈希（用于缓存验证）
            import hashlib
            text_hash = hashlib.md5(chapter_text.encode()).hexdigest()
            
            # 3. 调用 LLM（唯一一次调用）
            async with self.api_semaphore:
                response = await self.llm_service.call_deepseek_async(
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3
                    # max_tokens 使用 DeepSeek 服务的默认值 8192
                )
            
            # 4. 解析 JSON
            result = self._parse_json_response(response)
            
            # 验证新的简化结构
            if not result:
                logger.error(f"❌ 提取结果为空: {chapter_id}")
                raise ValueError("提取结果为空")
            
            # 新结构：扁平化的events, state_changes, open_loops, summary
            required_keys = ["events", "state_changes", "open_loops", "summary"]
            missing_keys = [k for k in required_keys if k not in result]
            if missing_keys:
                logger.warning(f"⚠️  缺少字段: {missing_keys}，使用默认值")
                for key in missing_keys:
                    if key == "summary":
                        result[key] = {"core_conflict": "", "plot_flow": "", "keywords": []}
                    else:
                        result[key] = []
            
            # 5. 添加元数据
            l1_data = {
                "chapter_id": chapter_id,
                "chapter_order": chapter_order,
                "chapter_title": chapter_title,
                "events": result.get("events", []),
                "state_changes": result.get("state_changes", []),
                "open_loops": result.get("open_loops", []),
                "summary": result.get("summary", {}),
                "chunk_map": chunk_map,  # ← 保存chunk_map
                "text_hash": text_hash,  # ← 保存text_hash
                "extracted_at": datetime.now().isoformat()
            }
            
            # 7. 写入 KuzuDB（骨架数据）
            await self._write_skeleton_to_kuzu(chapter_id, chapter_order, result)
            
            # 8. 保存 L1 数据到 SQLite
            self.l1_store.save_l1(l1_data)
            
            # 9. 保存提取结果为 JSON（用于测试和查阅）
            self._save_extraction_result(l1_data)
            
            logger.info(f"✅ L1 提取完成: {chapter_id}")
            
            return l1_data
            
        except Exception as e:
            logger.error(f"❌ L1 提取失败: {chapter_id}, 错误: {e}", exc_info=True)
            raise
    
    
    def _save_extraction_result(self, l1_data: Dict):
        """保存提取结果为 JSON 文件（用于测试）"""
        try:
            from pathlib import Path
            import json
            from datetime import datetime
            
            # 创建输出目录
            output_dir = Path("extraction_results") / self.work_id
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # 生成文件名（包含时间戳）
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            chapter_id = l1_data["chapter_id"]
            filename = f"{chapter_id}_{timestamp}.json"
            filepath = output_dir / filename
            
            # 保存 JSON
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(l1_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"   💾 提取结果已保存: {filepath}")
            
        except Exception as e:
            logger.warning(f"   ⚠️  保存提取结果失败: {e}")
            # 不抛出异常，避免影响主流程
    
    def _parse_json_response(self, response: str) -> Dict:
        """解析 JSON 响应"""
        try:
            # 尝试直接解析
            return json.loads(response)
        except json.JSONDecodeError:
            # 尝试提取 JSON 代码块
            import re
            json_pattern = r'```(?:json)?\s*\n(.*?)\n```'
            match = re.search(json_pattern, response, re.DOTALL | re.IGNORECASE)
            
            if match:
                json_str = match.group(1).strip()
                return json.loads(json_str)
            
            # 尝试查找第一个 { 和最后一个 }
            start_idx = response.find('{')
            end_idx = response.rfind('}')
            
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                json_str = response[start_idx:end_idx + 1]
                return json.loads(json_str)
            
            raise ValueError(f"无法解析 JSON: {response[:200]}")
    
    
    async def _write_skeleton_to_kuzu(
        self,
        chapter_id: str,
        chapter_order: int,
        data: Dict
    ):
        """将骨架数据写入 KuzuDB（优化版 + 关系推断）"""
        try:
            # 1. 写入事件骨架
            events = data.get("events", [])
            event_id_map = {}
            event_participants = {}  # 记录每个事件的参与者
            
            for idx, event in enumerate(events):
                event_id = event.get("id", f"evt_{chapter_id}_{idx+1:02d}")
                event_id_map[event_id] = event
                
                participants = event.get("participants", [])
                event_participants[event_id] = participants
                
                await self.kuzu_client.create_event(
                    event_id=event_id,
                    summary=event.get("summary", ""),
                    chapter_id=chapter_id,
                    location_text="",
                    chronological_order=chapter_order * 100 + idx,
                    temporal_order=idx + 1,
                    time_indicator="",
                    importance=event.get("importance", 5),
                    tags=[],
                    conflict_type=event.get("type", ""),
                    conflict_intensity=0
                )
                
                # 写入参与关系
                for person_name in participants:
                    try:
                        await self.kuzu_client.merge_person(
                            name=person_name,
                            gender="未知",
                            description="",
                            chapter_id=chapter_id
                        )
                        await self.kuzu_client.add_event_participant(
                            event_id=event_id,
                            person_name=person_name,
                            role="参与者"
                        )
                    except Exception as e:
                        logger.warning(f"添加参与者失败: {person_name}, {e}")
            
            # 2. 写入因果链
            causality_count = 0
            for event in events:
                event_id = event.get("id")
                caused_by = event.get("caused_by")
                
                if caused_by and caused_by in event_id_map:
                    try:
                        await self.kuzu_client.add_event_causality(
                            from_event_id=caused_by,
                            to_event_id=event_id,
                            causality_type="导致"
                        )
                        causality_count += 1
                    except Exception as e:
                        logger.warning(f"添加因果链失败: {caused_by} -> {event_id}, {e}")
            
            # 3. 推断人物关系（基于共同参与事件）
            relationship_count = 0
            person_cooccurrence = {}  # 统计人物共现次数
            
            for event_id, participants in event_participants.items():
                if len(participants) >= 2:
                    # 对于每对共同参与的人物，记录共现
                    for i, p1 in enumerate(participants):
                        for p2 in participants[i+1:]:
                            # 确保顺序一致
                            pair = tuple(sorted([p1, p2]))
                            person_cooccurrence[pair] = person_cooccurrence.get(pair, 0) + 1
            
            # 为共现次数>=2的人物对创建关系
            for (p1, p2), count in person_cooccurrence.items():
                if count >= 2:  # 至少共同参与2个事件
                    try:
                        # 创建双向关系
                        await self.kuzu_client.add_person_relationship(
                            source_name=p1,
                            target_name=p2,
                            relation_type="互动",
                            strength=min(count, 10)  # 强度最高10
                        )
                        relationship_count += 1
                    except Exception as e:
                        logger.warning(f"添加人物关系失败: {p1} <-> {p2}, {e}")
            
            # 4. 写入状态变更
            state_changes = data.get("state_changes", [])
            for change in state_changes:
                entity = change.get("entity")
                if entity:
                    try:
                        await self.kuzu_client.merge_person(
                            name=entity,
                            gender="未知",
                            description=f"{change.get('attr')}: {change.get('new')}",
                            chapter_id=chapter_id
                        )
                    except Exception as e:
                        logger.warning(f"写入状态变更失败: {e}")
            
            # 5. 写入伏笔
            open_loops = data.get("open_loops", [])
            for idx, loop in enumerate(open_loops):
                loop_id = loop.get("id", f"loop_{chapter_id}_{idx+1:02d}")
                try:
                    await self.kuzu_client.create_event(
                        event_id=loop_id,
                        summary=loop.get("desc", ""),
                        chapter_id=chapter_id,
                        location_text="",
                        chronological_order=chapter_order * 100 + 900 + idx,
                        temporal_order=999,
                        time_indicator="",
                        importance=8,
                        tags=["伏笔", loop.get("status", "Active")],
                        conflict_type="OpenLoop",
                        conflict_intensity=0
                    )
                except Exception as e:
                    logger.warning(f"写入伏笔失败: {e}")
            
            logger.info(f"   ✅ 骨架数据写入完成: 事件{len(events)}, 因果链{causality_count}, 关系{relationship_count}, 状态变更{len(state_changes)}, 伏笔{len(open_loops)}")
            
        except Exception as e:
            logger.error(f"   ❌ 写入 KuzuDB 失败: {chapter_id}, {e}", exc_info=True)
            raise
    
    async def _write_graph_to_kuzu(
        self,
        chapter_id: str,
        chapter_order: int,
        graph_data: Dict
    ):
        """将图数据写入 KuzuDB（旧版，保留备用）"""
        try:
            # 1. 写入实体
            entities = graph_data.get("entities", {})
            
            # 人物
            for person in entities.get("persons", []):
                await self.kuzu_client.merge_person(
                    name=person["name"],
                    gender=person.get("gender", "未知"),
                    description=person.get("description", ""),
                    chapter_id=chapter_id
                )
            
            # 物品
            for item in entities.get("items", []):
                await self.kuzu_client.merge_item(
                    name=item["name"],
                    item_type=item.get("type", "其他"),
                    description=""
                )
            
            # 概念
            for concept in entities.get("concepts", []):
                await self.kuzu_client.merge_concept(
                    name=concept["name"],
                    category=concept.get("category", "其他"),
                    description=concept.get("description", "")  # ✅ 使用提取的描述
                )
            
            # 2. 写入事件
            for idx, event in enumerate(graph_data.get("events", [])):
                event_id = f"evt_{chapter_id}_{idx+1:02d}"
                
                await self.kuzu_client.create_event(
                    event_id=event_id,
                    summary=event.get("description", event.get("event_name", "")),
                    chapter_id=chapter_id,
                    location_text=event.get("location", ""),
                    temporal_order=event.get("temporal_order", idx + 1),
                    chronological_order=chapter_order * 100 + idx,
                    importance=event.get("importance", 5),
                    time_indicator=event.get("time_indicator", ""),  # ✅ 新增
                    tags=event.get("tags", []),  # ✅ 新增
                    conflict_type=event.get("conflict_type", ""),
                    conflict_intensity=event.get("conflict_intensity", 0)
                )
                
                # 写入事件参与关系
                for participant in event.get("participants", []):
                    try:
                        await self.kuzu_client.add_event_participant(
                            event_id=event_id,
                            person_name=participant["name"],
                            role=participant.get("role", "参与者")
                        )
                    except Exception as e:
                        logger.warning(f"添加事件参与者失败: {e}")
            
            # 3. 写入关系
            for rel in graph_data.get("relationships", []):
                try:
                    await self.kuzu_client.update_relationship(
                        from_person=rel["source"],
                        to_person=rel["target"],
                        rel_type=rel.get("relation_type", "other"),
                        summary=rel.get("description", ""),
                        chapter_id=chapter_id,
                        is_new=rel.get("is_new", False),
                        is_changed=rel.get("is_changed", False),
                        intensity=rel.get("strength", 5)
                    )
                except Exception as e:
                    logger.warning(f"更新关系失败: {e}")
            
            # 4. 写入因果链
            # 注意：需要先建立事件ID映射
            event_name_to_id = {
                event.get("event_name", ""): f"evt_{chapter_id}_{idx+1:02d}"
                for idx, event in enumerate(graph_data.get("events", []))
            }
            
            for causal in graph_data.get("causality_chain", []):
                from_event_name = causal.get("from_event", "")
                to_event_name = causal.get("to_event", "")
                
                from_event_id = event_name_to_id.get(from_event_name)
                to_event_id = event_name_to_id.get(to_event_name)
                
                if from_event_id and to_event_id:
                    try:
                        await self.kuzu_client.add_event_causality(
                            from_event_id=from_event_id,
                            to_event_id=to_event_id,
                            causality_type=causal.get("causality_type", "影响")
                        )
                    except Exception as e:
                        logger.warning(f"添加因果链失败: {e}")
            
            # 5. 写入冲突
            for idx, conflict in enumerate(graph_data.get("conflicts", [])):
                conflict_id = f"conf_{chapter_id}_{idx+1:02d}"
                
                try:
                    await self.kuzu_client.create_conflict(
                        conflict_id=conflict_id,
                        name=conflict.get("description", ""),
                        conflict_type=conflict.get("conflict_type", "其他"),
                        description=conflict.get("description", ""),
                        start_chapter=chapter_id,
                        importance=conflict.get("intensity", 5)
                    )
                except Exception as e:
                    logger.warning(f"创建冲突失败: {e}")
            
            # 6. 写入人物状态
            for state in graph_data.get("person_states", []):
                state_id = f"state_{chapter_id}_{state['person_name']}"
                
                try:
                    await self.kuzu_client.create_person_state(
                        state_id=state_id,
                        person_name=state["person_name"],
                        chapter_id=chapter_id,
                        level=state.get("level", ""),
                        mental_state=state.get("mental_state", ""),
                        goals=state.get("goals", []),
                        changes=state.get("changes", "")
                    )
                except Exception as e:
                    logger.warning(f"创建人物状态失败: {e}")
            
            logger.info(f"   ✅ 图数据写入 KuzuDB 完成: {chapter_id}")
            
        except Exception as e:
            logger.error(f"   ❌ 写入 KuzuDB 失败: {chapter_id}, 错误: {e}", exc_info=True)
            raise
