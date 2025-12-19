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
import os
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from concurrent.futures import ThreadPoolExecutor

from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.knowledge_graph.faiss_style_store import get_faiss_store
from app.services.knowledge_graph.faiss_chapter_store import get_chapter_store
from app.services.knowledge_graph.prompts import (
    build_unified_extraction_prompt,
    build_style_tagging_prompt
)
from app.services.knowledge_graph.chunk_splitter import split_into_chunks
from app.services.knowledge_graph.entity_merger import merge_entities
from app.services.knowledge_graph.three_stage_prompts import (
    build_entity_extraction_prompt,
    build_relationship_extraction_prompt
)
from app.services.knowledge_graph.oecs_prompts import (
    build_enhanced_event_extraction_prompt,
    build_person_state_extraction_prompt,
    build_item_concept_extraction_prompt
)
from app.services.knowledge_graph.extraction_models import ChapterExtractionResult
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal

logger = get_logger(__name__)


class DualChannelExtractor:
    """双通道章节提取器"""
    
    def __init__(self):
        self.kuzu_client = None
        self.faiss_store = None  # 文风存储
        self.chapter_store = None  # 章节内容存储
        self.llm_service = None
        self.qwen_service = None  # 新增：Qwen 模型服务
        
        # ✅ 添加并发限制，避免占用过多资源导致 Agent 对话阻塞
        # 限制同时进行的 DeepSeek API 调用数量
        self.api_semaphore = None  # 延迟初始化（在 async 上下文中）
        self.max_concurrent_api_calls = 3  # 最多 3 个并发 API 调用
    
    async def initialize(self, work_id: str):
        """初始化提取器"""
        try:
            # 初始化Kuzu客户端
            self.kuzu_client = await get_kuzu_client(work_id)
            
            # 初始化FAISS存储
            self.faiss_store = await get_faiss_store(work_id)
            
            # 初始化章节内容存储
            self.chapter_store = await get_chapter_store()
            
            # ✅ 在线程池中创建数据库连接和LLM服务
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _create_llm_service():
                db = SessionLocal()
                return DeepSeekService(db)
            
            self.llm_service = await loop.run_in_executor(None, _create_llm_service)
            
            # ✅ 初始化 API 并发限制信号量
            self.api_semaphore = asyncio.Semaphore(self.max_concurrent_api_calls)
            logger.info(f"✅ API 并发限制: {self.max_concurrent_api_calls} 个")
            
            logger.info("✅ 双通道提取器初始化完成")
            
        except Exception as e:
            logger.error(f"❌ 双通道提取器初始化失败: {e}", exc_info=True)
            raise
    
    def _split_long_text(self, text: str, max_length: int = 4000, overlap: int = 200) -> List[Dict[str, Any]]:
        """
        将超长文本分割成多个部分，带上下文重叠
        
        Args:
            text: 原始文本
            max_length: 每部分的最大长度（默认4000字）
            overlap: 上下文重叠长度（默认200字）
            
        Returns:
            分割后的文本列表，每个包含 {text, start, end, is_first, is_last, part_index, total_parts}
        """
        if len(text) <= max_length:
            return [{
                'text': text,
                'start': 0,
                'end': len(text),
                'is_first': True,
                'is_last': True,
                'part_index': 0,
                'total_parts': 1
            }]
        
        chunks = []
        start = 0
        part_index = 0
        
        while start < len(text):
            # 计算结束位置
            end = min(start + max_length, len(text))
            
            # 如果不是最后一部分，尝试在句号处断开
            if end < len(text):
                # 向后查找最近的句号
                for i in range(end, max(start + max_length // 2, end - 100), -1):
                    if text[i] in ['。', '！', '？', '\n\n']:
                        end = i + 1
                        break
            
            # 提取文本片段
            chunk_text = text[start:end]
            
            chunks.append({
                'text': chunk_text,
                'start': start,
                'end': end,
                'is_first': (start == 0),
                'is_last': (end >= len(text)),
                'part_index': part_index,
                'total_parts': 0  # 稍后更新
            })
            
            # 下一个起点：当前结束位置 - 重叠长度
            start = end - overlap if end < len(text) else end
            part_index += 1
        
        # 更新 total_parts
        total_parts = len(chunks)
        for chunk in chunks:
            chunk['total_parts'] = total_parts
        
        logger.info(f"   📄 文本长度 {len(text)} 字，分割为 {total_parts} 部分（重叠 {overlap} 字）")
        
        return chunks
    

    async def extract_chapter(
        self,
        chapter_id: str,
        chapter_text: str,
        chapter_order: int,
        chapter_title: str,  # ✅ 新增参数
        work_id: str,
        user_id: int,
        progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict[str, Any]:
        """
        提取单个章节(左右通道并行)
        
        Args:
            chapter_id: 章节ID
            chapter_text: 章节内容
            chapter_order: 章节顺序
            chapter_title: 章节标题  # ✅ 新增
            work_id: 作品ID
            user_id: 用户ID
            progress_callback: 进度回调函数
            
        Returns:
            提取结果统计
        """
        try:
            logger.info(f"📖 开始提取章节: {chapter_id} (第{chapter_order}章)")
            
            if progress_callback:
                await progress_callback(10, "初始化...")
            
            # 确保提取器已初始化
            if not self.kuzu_client or not self.faiss_store:
                await self.initialize(work_id)
            
            # ✅ 清理该章节的旧数据（包括 Location 节点）
            logger.info(f"🗑️ 清理章节 {chapter_id} 的旧数据...")
            await self.kuzu_client.clear_chapter_data(chapter_id)
            
            # 左右通道并行执行
            if progress_callback:
                await progress_callback(20, "左右通道并行提取...")
            
            left_result, right_result = await asyncio.gather(
                self._left_channel_extract(chapter_id, chapter_text, chapter_order, work_id, progress_callback),
                self._right_channel_extract(chapter_id, chapter_text, progress_callback)
            )
            
            # 统计结果
            result = {
                "chapter_id": chapter_id,
                "entities_count": sum(len(v) for v in left_result.get("entities", {}).values()),
                "relationships_count": len(left_result.get("relationships", [])),
                "events_count": len(left_result.get("events", [])),
                "conflicts_count": len(left_result.get("conflicts", [])),
                "settings_count": len(left_result.get("settings", [])),
                "foreshadowing_planted": len(left_result.get("foreshadowing", {}).get("planted", [])),
                "foreshadowing_collected": len(left_result.get("foreshadowing", {}).get("collected", [])),
                "chunks_count": right_result.get("chunks_count", 0)
            }
            
            if progress_callback:
                await progress_callback(100, "提取完成")
            
            logger.info(
                f"✅ 章节提取完成: {chapter_id}\n"
                f"   实体: {result['entities_count']}, "
                f"   关系: {result['relationships_count']}, "
                f"   事件: {result['events_count']}, "
                f"   文风切片: {result['chunks_count']}"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"❌ 章节提取失败: {chapter_id}, 错误: {e}", exc_info=True)
            raise
    
    async def _left_channel_extract(
        self,
        chapter_id: str,
        chapter_text: str,
        chapter_order: int,
        work_id: str,
        progress_callback: Optional[Callable] = None
    ) -> Dict[str, Any]:
        """
        左通道: 简化三步提取（不切割文本）
        1. 实体提取（全文）
        2. 事件+因果+冲突提取
        3. 关系+状态提取
        """
        try:
            logger.info(f"   📊 左通道: 简化三步提取...")
            logger.debug(f"   章节文本长度: {len(chapter_text)} 字符")
            
            # 🗑️ 清理该章节的旧提取结果
            await self._cleanup_old_extraction_results(chapter_id)
            
            # ========== 步骤1: 实体提取（全文）==========
            if progress_callback:
                await progress_callback(20, "步骤1: 实体提取...")
            
            logger.info(f"   👥 步骤1: 实体提取（全文）...")
            
            from .simplified_extraction_prompts import build_entity_extraction_prompt
            
            entity_prompt = build_entity_extraction_prompt(chapter_text)
            
            async with self.api_semaphore:
                entity_response = await self.llm_service.call_deepseek_async(
                    messages=[{"role": "user", "content": entity_prompt}],
                    temperature=0.3,
                    max_tokens=3072
                )
            
            all_entities = self._parse_json_response(entity_response)
            
            logger.info(
                f"   ✅ 实体提取完成: "
                f"人物={len(all_entities.get('persons', []))}, "
                f"地点={len(all_entities.get('locations', []))}, "
                f"物品={len(all_entities.get('items', []))}, "
                f"概念={len(all_entities.get('concepts', []))}"
            )
            
            # 🔍 详细日志
            logger.info(f"   📋 提取的人物: {[p.get('name', '?') for p in all_entities.get('persons', [])]}")
            logger.info(f"   📋 提取的地点: {[l.get('name', '?') for l in all_entities.get('locations', [])]}")
            logger.info(f"   📋 提取的物品: {[i.get('name', '?') for i in all_entities.get('items', [])]}")
            logger.info(f"   📋 提取的概念: {[c.get('name', '?') for c in all_entities.get('concepts', [])]}")
            
            # 💾 导出实体提取结果
            await self._export_stage_result(chapter_id, "步骤1_实体提取", all_entities)
            
            # ========== 步骤2: 事件+因果+冲突提取 ==========
            if progress_callback:
                await progress_callback(50, "步骤2: 事件+因果+冲突提取...")
            
            logger.info(f"   🔗 步骤2: 事件+因果+冲突提取...")
            
            # 准备实体摘要（地点不再作为独立实体）
            persons_names = [p.get('name', '?') for p in all_entities.get('persons', [])]
            items_names = [i.get('name', '?') for i in all_entities.get('items', [])]
            concepts_names = [c.get('name', '?') for c in all_entities.get('concepts', [])]
            
            entities_summary = f"""已提取实体:
人物: {', '.join(persons_names) if persons_names else '无'}
物品: {', '.join(items_names) if items_names else '无'}
概念: {', '.join(concepts_names) if concepts_names else '无'}"""
            
            from .simplified_extraction_prompts import build_event_causality_conflict_extraction_prompt
            
            # ✅ 检查文本长度，决定是否分割
            text_chunks = self._split_long_text(chapter_text, max_length=4000, overlap=200)
            
            all_events = []
            all_causality_chain = []
            all_conflicts = []
            
            # 对每个文本块进行提取
            for chunk in text_chunks:
                chunk_info = f"[{chunk['part_index']+1}/{chunk['total_parts']}]" if chunk['total_parts'] > 1 else ""
                logger.info(f"   📝 提取事件 {chunk_info}...")
                
                event_prompt = build_event_causality_conflict_extraction_prompt(
                    content=chunk['text'],
                    entities_summary=entities_summary,
                    chapter_id=chapter_id
                )
                
                async with self.api_semaphore:
                    event_response = await self.llm_service.call_deepseek_async(
                        messages=[{"role": "user", "content": event_prompt}],
                        temperature=0.3,
                        max_tokens=5120  # 增加以容纳事件+因果+冲突
                    )
                
                event_result = self._parse_json_response(event_response)
                
                # 收集结果
                chunk_events = event_result.get('events', [])
                chunk_causality = event_result.get('causality_chain', [])
                chunk_conflicts = event_result.get('conflicts', [])
                
                # 为事件添加部分索引（用于去重）
                for event in chunk_events:
                    event['_chunk_index'] = chunk['part_index']
                
                all_events.extend(chunk_events)
                all_causality_chain.extend(chunk_causality)
                all_conflicts.extend(chunk_conflicts)
                
                logger.info(f"   ✅ 块 {chunk_info}: 事件={len(chunk_events)}, 因果={len(chunk_causality)}, 冲突={len(chunk_conflicts)}")
            
            # ✅ 合并去重（如果有多个块）
            if len(text_chunks) > 1:
                logger.info(f"   🔄 合并 {len(text_chunks)} 个块的提取结果...")
                
                # 事件去重：基于事件名称
                events_dict = {}
                for event in all_events:
                    event_name = event.get('event_name', '')
                    if event_name not in events_dict:
                        events_dict[event_name] = event
                    # 如果重复，保留来自后面块的（可能更完整）
                    elif event.get('_chunk_index', 0) > events_dict[event_name].get('_chunk_index', 0):
                        events_dict[event_name] = event
                
                events = list(events_dict.values())
                
                # 因果链去重：基于 from_event + to_event
                causality_dict = {}
                for causality in all_causality_chain:
                    key = f"{causality.get('from_event', '')}->{causality.get('to_event', '')}"
                    if key not in causality_dict:
                        causality_dict[key] = causality
                
                causality_chain = list(causality_dict.values())
                
                # 冲突去重：基于冲突类型 + 参与方
                conflicts_dict = {}
                for conflict in all_conflicts:
                    parties = tuple(sorted(conflict.get('parties', [])))
                    key = f"{conflict.get('conflict_type', '')}-{parties}"
                    if key not in conflicts_dict:
                        conflicts_dict[key] = conflict
                
                conflicts = list(conflicts_dict.values())
                
                logger.info(f"   ✅ 合并后: 事件={len(events)}, 因果={len(causality_chain)}, 冲突={len(conflicts)}")
            else:
                events = all_events
                causality_chain = all_causality_chain
                conflicts = all_conflicts
            
            # 清理临时字段
            for event in events:
                event.pop('_chunk_index', None)

            
            logger.info(
                f"   ✅ 事件+因果+冲突提取完成: "
                f"事件={len(events)}, "
                f"因果链={len(causality_chain)}, "
                f"冲突={len(conflicts)}"
            )
            
            # 🔍 详细日志
            logger.info(f"   📋 提取的事件: {len(events)} 个")
            for evt in events[:5]:
                logger.info(
                    f"      - {evt.get('event_name', '?')} "
                    f"(时序:{evt.get('temporal_order', '?')}, "
                    f"冲突:{evt.get('conflict_type', '?')})"
                )
            
            logger.info(f"   📋 因果链: {len(causality_chain)} 条")
            for causal in causality_chain[:5]:
                logger.info(
                    f"      - {causal.get('from_event', '?')} "
                    f"-[{causal.get('causality_type', '?')}]-> "
                    f"{causal.get('to_event', '?')}"
                )
            
            logger.info(f"   📋 矛盾冲突: {len(conflicts)} 个")
            for conflict in conflicts[:3]:
                logger.info(
                    f"      - {conflict.get('conflict_type', '?')}: "
                    f"{conflict.get('description', '?')[:30]}"
                )
            
            # 💾 导出事件+因果+冲突提取结果
            await self._export_stage_result(chapter_id, "步骤2_事件因果冲突", event_result)
            
            # ========== 步骤3: 关系+状态提取 ==========
            if progress_callback:
                await progress_callback(75, "步骤3: 关系+状态提取...")
            
            logger.info(f"   👤 步骤3: 关系+状态提取...")
            
            # 准备事件摘要
            events_summary = f"已提取事件: {', '.join([e.get('event_name', '?') for e in events[:10]])}"
            
            from .simplified_extraction_prompts import build_relationship_state_extraction_prompt
            
            # ✅ 使用相同的文本块进行关系+状态提取
            all_relationships = []
            all_person_states = []
            
            for chunk in text_chunks:
                chunk_info = f"[{chunk['part_index']+1}/{chunk['total_parts']}]" if chunk['total_parts'] > 1 else ""
                logger.info(f"   📝 提取关系+状态 {chunk_info}...")
                
                relationship_prompt = build_relationship_state_extraction_prompt(
                    content=chunk['text'],
                    entities_summary=entities_summary,
                    events_summary=events_summary,
                    persons_names=persons_names,
                    chapter_id=chapter_id
                )
                
                async with self.api_semaphore:
                    relationship_response = await self.llm_service.call_deepseek_async(
                        messages=[{"role": "user", "content": relationship_prompt}],
                        temperature=0.3,
                        max_tokens=3072
                    )
                
                relationship_result = self._parse_json_response(relationship_response)
                
                chunk_relationships = relationship_result.get('relationships', [])
                chunk_states = relationship_result.get('person_states', [])
                
                all_relationships.extend(chunk_relationships)
                all_person_states.extend(chunk_states)
                
                logger.info(f"   ✅ 块 {chunk_info}: 关系={len(chunk_relationships)}, 状态={len(chunk_states)}")
            
            # ✅ 合并去重（如果有多个块）
            if len(text_chunks) > 1:
                logger.info(f"   🔄 合并 {len(text_chunks)} 个块的关系+状态...")
                
                # 关系去重：基于 source + target + relation_type
                relationships_dict = {}
                for rel in all_relationships:
                    key = f"{rel.get('source', '')}-{rel.get('relation_type', '')}-{rel.get('target', '')}"
                    if key not in relationships_dict:
                        relationships_dict[key] = rel
                
                relationships = list(relationships_dict.values())
                
                # 人物状态去重：基于 person_name（保留最后一个，因为可能更完整）
                states_dict = {}
                for state in all_person_states:
                    person_name = state.get('person_name', '')
                    states_dict[person_name] = state  # 后面的覆盖前面的
                
                person_states = list(states_dict.values())
                
                logger.info(f"   ✅ 合并后: 关系={len(relationships)}, 状态={len(person_states)}")
            else:
                relationships = all_relationships
                person_states = all_person_states

            
            logger.info(
                f"   ✅ 关系+状态提取完成: "
                f"关系={len(relationships)}, "
                f"状态={len(person_states)}"
            )
            
            # 🔍 详细日志
            logger.info(f"   📋 提取的关系: {len(relationships)} 条")
            for rel in relationships[:5]:
                logger.info(f"      - {rel.get('source', '?')} -> {rel.get('target', '?')}: {rel.get('relation_type', '?')}")
            
            logger.info(f"   📋 人物状态: {len(person_states)} 个")
            for state in person_states[:3]:
                logger.info(
                    f"      - {state.get('person_name', '?')}: "
                    f"{state.get('level', '?')}, "
                    f"{state.get('personality', '?')}"
                )
            
            # 💾 导出关系+状态提取结果
            await self._export_stage_result(chapter_id, "步骤3_关系状态", relationship_result)
            
            # ========== 合并最终结果 ==========
            result = {
                "entities": all_entities,
                "events": events,
                "causality_chain": causality_chain,
                "conflicts": conflicts,  # ✅ 包含冲突
                "relationships": relationships,
                "person_states": person_states,
                "settings": [],
                "foreshadowing": {},
                "story_arcs": []
            }
            
            # ========== 后续处理 ==========
            if progress_callback:
                await progress_callback(70, "删除旧数据...")
            
            # 删除该章节的旧数据
            logger.info(f"   🗑️  删除章节 {chapter_id} 的旧数据...")
            try:
                await self.kuzu_client.delete_chapter_data(chapter_id)
                logger.info(f"   ✅ 旧数据删除完成")
            except Exception as delete_error:
                logger.warning(f"   ⚠️  删除旧数据失败（可能是首次提取）: {delete_error}")
            
            if progress_callback:
                await progress_callback(80, "验证和写入...")
            
            # 验证和过滤孤立实体
            logger.info(f"   🔍 验证实体关联...")
            result = self._validate_and_filter_entities(result)
            logger.info(f"   ✅ 验证完成: 人物={len(result.get('entities', {}).get('persons', []))}, "
                       f"关系={len(result.get('relationships', []))}, "
                       f"事件={len(result.get('events', []))}")
            
            # 写入Kuzu图数据库和SQLite
            logger.info(f"   💾 写入Kuzu和SQLite...")
            try:
                await self._write_to_kuzu(result, chapter_id, work_id)
                logger.info(f"   ✅ 数据写入成功")
                
                # 💾 步骤5: 导出最终结果
                await self._export_stage_result(chapter_id, "步骤5_最终结果", result)
            except Exception as write_error:
                logger.error(f"   ❌ 数据写入失败: {write_error}", exc_info=True)
                raise
            
            # ========== 新增：向量化章节内容 ==========
            if progress_callback:
                await progress_callback(85, "向量化章节内容...")
            
            logger.info(f"   🔢 开始向量化章节内容...")
            
            try:
                # 1. 生成章节摘要
                chapter_summary = self._generate_chapter_summary(result)
                
                if chapter_summary:
                    # 2. 格式化摘要为文本
                    summary_text = self._format_summary_for_embedding(chapter_summary)
                    
                    if summary_text:
                        # 3. 生成摘要向量
                        summary_embedding = await self._generate_embedding(summary_text)
                        
                        if summary_embedding:
                            # 4. 存储章节摘要向量
                            await self.chapter_store.add_chapter_summary(
                                chapter_id=chapter_id,
                                work_id=work_id,
                                chapter_order=chapter_order,
                                chapter_title=chapter_title,  # ✅ 传递标题
                                summary_data=chapter_summary,
                                embedding=summary_embedding
                            )
                            logger.info(f"   ✅ 章节摘要向量化完成")
                
                # 5. 向量化矛盾信息
                conflicts = result.get("conflicts", [])
                if conflicts:
                    logger.info(f"   🔢 向量化 {len(conflicts)} 个矛盾...")
                    
                    for conflict in conflicts:
                        # 生成矛盾ID
                        conflict_id = conflict.get("id") or str(uuid.uuid4())
                        conflict["id"] = conflict_id
                        
                        # 格式化矛盾文本
                        conflict_text = self._format_conflict_for_embedding(conflict)
                        
                        if conflict_text:
                            # 生成矛盾向量
                            conflict_embedding = await self._generate_embedding(conflict_text)
                            
                            if conflict_embedding:
                                # 存储矛盾向量
                                await self.chapter_store.add_conflict(
                                    conflict_id=conflict_id,
                                    chapter_id=chapter_id,
                                    work_id=work_id,
                                    conflict_data=conflict,
                                    embedding=conflict_embedding
                                )
                    
                    logger.info(f"   ✅ 矛盾向量化完成")
                
            except Exception as vector_error:
                logger.warning(f"   ⚠️  章节内容向量化失败（不影响主流程）: {vector_error}")
            
            if progress_callback:
                await progress_callback(90, "左通道: 完成")
            
            logger.info(f"   ✅ 左通道三阶段提取完成")
            
            return result
            
        except Exception as e:
            logger.error(f"   ❌ 左通道提取失败: {e}", exc_info=True)
            raise
    
    async def _right_channel_extract(
        self,
        chapter_id: str,
        chapter_text: str,
        progress_callback: Optional[Callable] = None
    ) -> Dict[str, Any]:
        """
        右通道: 提取文风切片
        
        注意: 可以并发调用,与其他章节无关
        """
        try:
            logger.info(f"   🎨 右通道: 提取文风切片...")
            
            if progress_callback:
                await progress_callback(30, "右通道: 切分文本...")
            
            # 1. 切分文本
            chunks = self._chunk_text(chapter_text, chapter_id)
            
            if not chunks:
                logger.warning(f"   ⚠️  右通道: 无文本切片")
                return {"chunks_count": 0}
            
            if progress_callback:
                await progress_callback(40, f"右通道: 生成标签({len(chunks)}个切片)...")
            
            # 2. 批量生成标签
            tagged_chunks = await self._batch_generate_tags(chunks)
            
            if progress_callback:
                await progress_callback(70, "右通道: 生成Embedding...")
            
            # 3. 批量生成Embedding
            embeddings = await self._batch_generate_embeddings(tagged_chunks)
            
            if progress_callback:
                await progress_callback(90, "右通道: 写入FAISS...")
            
            # 4. 写入FAISS
            await self.faiss_store.add_chunks(tagged_chunks, embeddings)
            
            if progress_callback:
                await progress_callback(100, "右通道: 完成")
            
            logger.info(f"   ✅ 右通道完成: {len(tagged_chunks)} 个切片")
            
            return {"chunks_count": len(tagged_chunks)}
            
        except Exception as e:
            logger.error(f"   ❌ 右通道提取失败: {e}", exc_info=True)
            return {"chunks_count": 0}
    
    def _chunk_text(self, text: str, chapter_id: str, chunk_size: int = 500) -> List[Dict[str, Any]]:
        """
        切分文本为chunks
        
        策略: 按段落切分,每个chunk约500字
        """
        chunks = []
        
        # 按段落分割
        paragraphs = text.split('\n\n')
        
        current_chunk = ""
        start_pos = 0
        
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            
            if len(current_chunk) + len(para) > chunk_size and current_chunk:
                # 保存当前chunk
                chunks.append({
                    "chunk_id": str(uuid.uuid4()),
                    "source_chapter_id": chapter_id,
                    "text": current_chunk,
                    "start_pos": start_pos,
                    "end_pos": start_pos + len(current_chunk)
                })
                
                # 开始新chunk
                start_pos += len(current_chunk)
                current_chunk = para
            else:
                current_chunk += "\n\n" + para if current_chunk else para
        
        # 保存最后一个chunk
        if current_chunk:
            chunks.append({
                "chunk_id": str(uuid.uuid4()),
                "source_chapter_id": chapter_id,
                "text": current_chunk,
                "start_pos": start_pos,
                "end_pos": start_pos + len(current_chunk)
            })
        
        return chunks
    
    async def _batch_generate_tags(self, chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """批量生成文风标签（并发执行）"""
        import asyncio

        async def _generate_single_tag(chunk: Dict[str, Any]) -> Dict[str, Any]:
            """为单个chunk生成标签"""
            try:
                # 构建Prompt
                prompt = build_style_tagging_prompt(
                    chunk_text=chunk["text"],
                    chapter_id=chunk["source_chapter_id"],
                    start_pos=chunk["start_pos"],
                    end_pos=chunk["end_pos"]
                )
                
                # ✅ 使用信号量限制并发，避免阻塞 Agent 对话
                async with self.api_semaphore:
                    # 调用LLM
                    response = await self.llm_service.call_deepseek_async(
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.3,
                        max_tokens=500
                    )
                
                # 解析标签
                tags = self._parse_json_response(response)
                
                
                # 合并
                return {
                    **chunk,
                    **tags
                }
                
            except Exception as e:
                logger.warning(f"   ⚠️  标签生成失败: {e}")
                # 使用默认标签
                return {
                    **chunk,
                    "chunk_type": "narration",
                    "emotion": "neutral",
                    "scene_type": "other",
                    "characters": [],
                    "style_features": [],
                    "is_highlight": False,
                    "quality_score": 5
                }
        
        # ✅ 并发生成所有标签，避免串行阻塞
        logger.info(f"   🎨 并发生成 {len(chunks)} 个文风标签...")
        tagged_chunks = await asyncio.gather(*[_generate_single_tag(chunk) for chunk in chunks])
        
        return list(tagged_chunks)
    
    
    async def _batch_generate_embeddings(self, chunks: List[Dict[str, Any]]) -> List[List[float]]:
        """批量生成向量（使用 OpenAI Embedding）"""
        try:
            from app.services.search.embedding_service import get_embedding_service
            
            # 获取统一embedding服务（使用 OpenAI）
            embedding_service = await get_embedding_service()
            
            # 提取文本
            texts = [chunk["text"] for chunk in chunks]
            
            logger.info(f"   🔢 生成 {len(texts)} 个向量...")
            
            # 批量生成向量
            embeddings = await embedding_service.get_embeddings_batch(texts, content_type="chapter")
            
            if not embeddings:
                logger.error("   ❌ Embedding生成失败")
                return []
            
            logger.info(f"   ✅ 成功生成 {len(embeddings)} 个向量，维度: {len(embeddings[0])}")
            return embeddings
            
        except Exception as e:
            logger.error(f"   ❌ Embedding生成失败: {e}")
            return []
    
    async def _write_to_kuzu(self, result: Dict[str, Any], chapter_id: str, work_id: str):
        """写入Kuzu图数据库和SQLite数据库（并发优化）"""
        try:
            from app.services.knowledge_graph.sqlite_dao import SettingsDAO, ForeshadowingDAO
            import asyncio # Added for asyncio.gather
            
            entities = result.get("entities", {})
            relationships = result.get("relationships", [])
            events = result.get("events", [])
            conflicts = result.get("conflicts", [])
            settings = result.get("settings", [])
            foreshadowing = result.get("foreshadowing", {})
            
            # ==================== Kuzu: 实体、关系、事件、矛盾 ====================
            
            # ✅ 并发写入所有实体节点
            entity_tasks = []
            
            # 1. 人物实体
            for person in entities.get("persons", []):
                entity_tasks.append(
                    self.kuzu_client.merge_person(
                        name=person["name"],
                        gender=person.get("gender", "未知"),
                        description=person.get("desc", ""),
                        chapter_id=chapter_id
                    )
                )
            
            # 2. 物品实体（地点不再作为独立实体）
            for item in entities.get("items", []):
                entity_tasks.append(
                    self.kuzu_client.merge_item(
                        name=item["name"],
                        item_type=item.get("type", ""),
                        description=""
                    )
                )
            
            # 并发执行所有实体写入
            if entity_tasks:
                logger.info(f"   💾 并发写入 {len(entity_tasks)} 个实体...")
                await asyncio.gather(*entity_tasks, return_exceptions=True)
            
            # ✅ 并发写入所有关系
            relationship_tasks = []
            for rel in relationships:
                relationship_tasks.append(
                    self.kuzu_client.update_relationship(
                        from_person=rel["source"],
                        to_person=rel["target"],
                        rel_type=rel["relation_type"],
                        summary=rel.get("description", ""),
                        chapter_id=chapter_id,
                        is_new=rel.get("is_new", False),
                        is_changed=rel.get("is_changed", False),
                        old_type=rel.get("old_type"),
                        intensity=rel.get("intensity", 5)
                    )
                )
            
            if relationship_tasks:
                logger.info(f"   💾 并发写入 {len(relationship_tasks)} 个关系...")
                await asyncio.gather(*relationship_tasks, return_exceptions=True)
            
            # ✅ 并发写入所有事件（包括参与者和地点）
            event_name_to_id = {}  # 建立事件名称到ID的映射
            
            async def _write_single_event(event):
                """写入单个事件及其关系"""
                try:
                    event_name = event.get("event_name", "未命名事件")
                    event_description = event.get("description", "")
                    event_id = str(uuid.uuid4())
                    
                    # ✅ 保存事件名称到ID的映射
                    event_name_to_id[event_name] = event_id
                    
                    # 创建事件节点
                    await self.kuzu_client.create_event(
                        event_id=event_id,
                        summary=event_description or event_name,
                        chapter_id=chapter_id,
                        chronological_order=event.get("temporal_order", 0),
                        importance=event.get("importance", 5) if isinstance(event.get("importance"), int) else 5,
                        tags=event.get("tags", []),
                        conflict_type=event.get("conflict_type", ""),
                        conflict_intensity=event.get("conflict_intensity", 0)
                    )
                    
                    # 并发添加参与者和地点
                    sub_tasks = []
                    
                    # 添加参与者
                    participants = event.get("participants", [])
                    for participant in participants:
                        if isinstance(participant, str):
                            person_name = participant
                            role = "participant"
                        elif isinstance(participant, dict):
                            person_name = participant.get("name")  # ✅ 修复：改为 "name" 字段
                            role = participant.get("role", "witness")
                        else:
                            continue
                        
                        if person_name:
                            sub_tasks.append(
                                self.kuzu_client.add_event_participant(
                                    event_id=event_id,
                                    person_name=person_name,
                                    role=role
                                )
                            )
                    
                    # 添加地点（地点只作为事件属性，不再创建独立节点）
                    # location_name = event.get("location")
                    # 地点信息已经保存在事件的location字段中，不需要额外处理

                    
                    # 并发执行所有子任务
                    if sub_tasks:
                        await asyncio.gather(*sub_tasks, return_exceptions=True)
                    
                    return event_id  # ✅ 返回事件ID
                    
                except Exception as e:
                    logger.warning(f"   ⚠️  写入事件失败: {event.get('event_name', '未知')}, {e}")
                    return None
            
            # 并发写入所有事件
            if events:
                logger.info(f"   💾 并发写入 {len(events)} 个事件...")
                await asyncio.gather(*[_write_single_event(event) for event in events], return_exceptions=True)
                logger.info(f"   ✅ 事件写入完成，建立了 {len(event_name_to_id)} 个事件映射")

            
            # ✅ 并发写入矛盾（并保存ID映射）
            conflict_type_to_id = {}  # 冲突类型到ID的映射
            conflict_tasks = []
            for conflict in conflicts:
                if conflict.get("is_new", True):
                    conflict_id = str(uuid.uuid4())
                    conflict_type = conflict.get("conflict_type", "未知冲突")
                    conflict_name = f"{conflict_type}_{conflict_id[:8]}"
                    
                    # 保存冲突类型到ID的映射
                    conflict_type_to_id[conflict_type] = conflict_id
                    
                    conflict_tasks.append(
                        self.kuzu_client.create_conflict(
                            conflict_id=conflict_id,
                            name=conflict_name,
                            conflict_type=conflict_type,
                            description=conflict.get("description", ""),
                            start_chapter=chapter_id,
                            current_status=conflict.get("status", "萌芽"),
                            importance=conflict.get("importance", 5)
                        )
                    )
            
            if conflict_tasks:
                logger.info(f"   💾 并发写入 {len(conflict_tasks)} 个矛盾...")
                await asyncio.gather(*conflict_tasks, return_exceptions=True)
            
            # ✅ 新增：创建Event-Conflict关系
            if conflict_type_to_id and events:
                logger.info(f"   🔗 创建Event-Conflict关系...")
                link_tasks = []
                for event in events:
                    event_conflict_type = event.get("conflict_type", "")
                    if event_conflict_type and event_conflict_type in conflict_type_to_id:
                        event_id = event_name_to_id.get(event.get("event_name"))
                        conflict_id = conflict_type_to_id[event_conflict_type]
                        if event_id and conflict_id:
                            link_tasks.append(
                                self.kuzu_client.link_event_to_conflict(
                                    event_id=event_id,
                                    conflict_id=conflict_id,
                                    intensity=event.get("conflict_intensity", 5)
                                )
                            )
                
                if link_tasks:
                    await asyncio.gather(*link_tasks, return_exceptions=True)
                    logger.info(f"   ✅ Event-Conflict关系创建完成: {len(link_tasks)}个")
            

            # ========== ✅ 新增：人物状态写入 ==========
            person_states = result.get("person_states", [])
            if person_states:
                logger.info(f"   💾 写入 {len(person_states)} 个人物状态...")
                state_tasks = []
                
                for state in person_states:
                    try:
                        person_name = state.get("person_name")
                        if not person_name:
                            continue
                        
                        state_id = f"state_{person_name}_{chapter_id}"
                        
                        # 创建 PersonState 节点
                        create_state_query = """
                        MERGE (ps:PersonState {id: $state_id})
                        SET ps.person_name = $person_name,
                            ps.chapter_id = $chapter_id,
                            ps.level = $level,
                            ps.personality = $personality,
                            ps.abilities = $abilities,
                            ps.changes = $changes,
                            ps.importance = $importance
                        """
                        
                        state_tasks.append(
                            self.kuzu_client.execute_query(create_state_query, {
                                "state_id": state_id,
                                "person_name": person_name,
                                "chapter_id": chapter_id,
                                "level": state.get("level", ""),
                                "personality": state.get("personality", ""),
                                "abilities": json.dumps(state.get("abilities", [])),
                                "changes": state.get("changes", ""),
                                "importance": 5
                            })
                        )
                        
                        # 创建 Person -> PersonState 关系
                        create_has_state_query = """
                        MATCH (p:Person {name: $person_name})
                        MATCH (ps:PersonState {id: $state_id})
                        MERGE (p)-[r:HasState]->(ps)
                        SET r.chapter_id = $chapter_id,
                            r.is_current = true
                        """
                        
                        state_tasks.append(
                            self.kuzu_client.execute_query(create_has_state_query, {
                                "person_name": person_name,
                                "state_id": state_id,
                                "chapter_id": chapter_id
                            })
                        )
                    except Exception as e:
                        logger.warning(f"   ⚠️  写入人物状态失败: {person_name}, {e}")
                
                if state_tasks:
                    await asyncio.gather(*state_tasks, return_exceptions=True)
                    logger.info(f"   ✅ 人物状态写入完成")
            
            # ========== ✅ 新增：因果链写入 ==========
            causality_chain = result.get("causality_chain", [])
            if causality_chain:
                logger.info(f"   💾 写入 {len(causality_chain)} 条因果链...")
                causality_tasks = []
                
                for causal in causality_chain:
                    try:
                        from_event_name = causal.get("from_event")
                        to_event_name = causal.get("to_event")
                        
                        if not from_event_name or not to_event_name:
                            continue
                        
                        # ✅ 使用事件名称到ID的映射
                        from_event_id = event_name_to_id.get(from_event_name)
                        to_event_id = event_name_to_id.get(to_event_name)
                        
                        if not from_event_id or not to_event_id:
                            logger.warning(f"   ⚠️  找不到事件ID: {from_event_name} -> {to_event_name}")
                            continue
                        
                        # ✅ 使用精确的事件ID匹配
                        create_causal_query = """
                        MATCH (e1:Event {id: $from_event_id})
                        MATCH (e2:Event {id: $to_event_id})
                        MERGE (e1)-[r:CAUSED]->(e2)
                        SET r.causality_type = $causality_type
                        """
                        
                        causality_tasks.append(
                            self.kuzu_client.execute_query(create_causal_query, {
                                "from_event_id": from_event_id,
                                "to_event_id": to_event_id,
                                "causality_type": causal.get("causality_type", "导致")
                            })
                        )
                        
                        logger.debug(f"   🔗 因果链: {from_event_name} -> {to_event_name}")
                        
                    except Exception as e:
                        logger.warning(f"   ⚠️  写入因果链失败: {from_event_name} -> {to_event_name}, {e}")
                
                if causality_tasks:
                    await asyncio.gather(*causality_tasks, return_exceptions=True)
                    logger.info(f"   ✅ 因果链写入完成")
            

            # ==================== SQLite: 设定、伏笔 ====================
            
            # ✅ 并发写入设定和伏笔
            sqlite_tasks = []
            
            # 5. 写入设定
            for setting in settings:
                if setting.get("is_first_appearance", False):
                    sqlite_tasks.append(
                        SettingsDAO.create_setting(
                            work_id=work_id,
                            name=setting["name"],
                            category=setting["category"],
                            subcategory=setting.get("subcategory", ""),
                            description=setting.get("description", ""),
                            level=setting.get("level", ""),
                            chapter_id=chapter_id
                        )
                    )
            
            # 6. 埋下的伏笔
            for planted in foreshadowing.get("planted", []):
                sqlite_tasks.append(
                    ForeshadowingDAO.plant_foreshadowing(
                        work_id=work_id,
                        name=planted["name"],
                        chapter_id=chapter_id,
                        content=planted["content"],
                        foreshadowing_type=planted.get("type", ""),
                        importance=planted.get("importance", "中"),
                        expected_impact=planted.get("expected_impact", "")
                    )
                )
            
            # 7. 回收的伏笔
            for collected in foreshadowing.get("collected", []):
                sqlite_tasks.append(
                    ForeshadowingDAO.collect_foreshadowing(
                        work_id=work_id,
                        foreshadowing_name=collected["name"],
                        chapter_id=chapter_id,
                        content=collected["content"],
                        payoff_type=collected.get("payoff_type", "完全回收")
                    )
                )
            
            # 并发执行所有 SQLite 写入
            if sqlite_tasks:
                logger.info(f"   💾 并发写入 {len(sqlite_tasks)} 个设定/伏笔...")
                await asyncio.gather(*sqlite_tasks, return_exceptions=True)
            
            
            logger.debug(f"   ✅ 数据写入完成")
            
        except Exception as e:
            logger.error(f"   ❌ 数据写入失败: {e}")
    
    def _parse_json_response(self, response: str) -> Dict[str, Any]:
        """解析LLM返回的JSON"""
        import re
        
        # 策略1: 尝试直接解析
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass
        
        # 策略2: 提取JSON代码块（修复正则表达式）
        # 匹配 ```json 或 ``` 后跟 JSON 内容
        match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', response, re.DOTALL)
        if match:
            json_content = match.group(1).strip()
            logger.debug(f"   提取到代码块内容: {json_content[:200]}...")
            try:
                return json.loads(json_content)
            except json.JSONDecodeError as e:
                logger.warning(f"   ⚠️  JSON代码块解析失败: {e}")
                logger.debug(f"   代码块内容: {json_content}")
        
        # 策略3: 提取{}内容
        match = re.search(r'\{.*\}', response, re.DOTALL)
        if match:
            json_str = match.group(0)
            try:
                return json.loads(json_str)
            except json.JSONDecodeError as e:
                logger.warning(f"   ⚠️  JSON对象解析失败: {e}")
                
                # 策略4: 尝试修复常见的JSON问题
                try:
                    # 移除注释
                    json_str = re.sub(r'//.*?\n', '\n', json_str)
                    json_str = re.sub(r'/\*.*?\*/', '', json_str, flags=re.DOTALL)
                    
                    # 修复尾随逗号
                    json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)
                    
                    # 修复单引号
                    json_str = json_str.replace("'", '"')
                    
                    return json.loads(json_str)
                except json.JSONDecodeError as e2:
                    logger.error(f"   ❌ JSON修复后仍然失败: {e2}")
                    logger.error(f"   原始响应: {response[:500]}...")
        
        # 所有策略都失败，返回空结果
        logger.warning(f"   ⚠️  所有JSON解析策略都失败,返回空结果")
        logger.warning(f"   响应内容: {response[:1000]}...")
        return {
            "entities": {"persons": [], "locations": [], "items": [], "concepts": []},
            "relationships": [],
            "events": [],
            "conflicts": [],
            "settings": [],
            "foreshadowing": {"planted": [], "collected": []}
        }
    
    def _infer_relationship_type(self, role1: str, role2: str, event_summary: str) -> str:
        """
        根据角色和事件推断关系类型
        """
        # protagonist vs antagonist = 对抗关系
        if (role1 == "protagonist" and role2 == "antagonist") or \
           (role1 == "antagonist" and role2 == "protagonist"):
            # 根据事件内容推断
            if any(word in event_summary for word in ["追踪", "跟踪", "发现"]):
                return "Tracker"  # 追踪者
            elif any(word in event_summary for word in ["对抗", "战斗", "冲突"]):
                return "Enemy"
            else:
                return "Encounter"  # 遭遇
        
        # protagonist vs witness = 协作关系
        elif (role1 == "protagonist" and role2 == "witness") or \
             (role1 == "witness" and role2 == "protagonist"):
            return "Witness"  # 见证者
        
        # antagonist vs witness = 观察关系
        elif (role1 == "antagonist" and role2 == "witness") or \
             (role1 == "witness" and role2 == "antagonist"):
            return "Observer"
        
        # 同角色 = 协作关系
        else:
            return "Colleague"
    
    def _validate_and_filter_entities(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """
        验证并过滤孤立实体
        
        规则：
        1. Person 必须参与事件或有关系
        2. Location 必须是事件发生地
        """
        entities = result.get("entities", {})
        events = result.get("events", [])
        relationships = result.get("relationships", [])
        
        # 收集有关联的实体
        connected_persons = set()
        connected_locations = set()
        
        # 从事件中收集
        for event in events:
            # 收集参与者（participants 是字符串列表）
            participants = event.get("participants", [])
            if isinstance(participants, list):
                for participant in participants:
                    if isinstance(participant, str):
                        connected_persons.add(participant)
                    elif isinstance(participant, dict):
                        # 兼容旧格式
                        person_name = participant.get("person")
                        if person_name:
                            connected_persons.add(person_name)
            
            # 收集地点
            location_name = event.get("location")
            if location_name:
                connected_locations.add(location_name)
        
        # 从关系中收集
        for rel in relationships:
            connected_persons.add(rel.get("source", ""))
            connected_persons.add(rel.get("target", ""))
        
        # 过滤 Person
        original_persons = entities.get("persons", [])
        filtered_persons = [
            p for p in original_persons 
            if p.get("name") in connected_persons
        ]
        
        # 过滤 Location
        original_locations = entities.get("locations", [])
        filtered_locations = [
            l for l in original_locations 
            if l.get("name") in connected_locations
        ]
        
        # 记录过滤结果
        removed_persons = len(original_persons) - len(filtered_persons)
        removed_locations = len(original_locations) - len(filtered_locations)
        
        if removed_persons > 0 or removed_locations > 0:
            logger.info(f"   🗑️  过滤孤立实体: 人物 {removed_persons} 个, 地点 {removed_locations} 个")
        
        # 更新结果
        result["entities"]["persons"] = filtered_persons
        result["entities"]["locations"] = filtered_locations
        
        return result


    def _extract_context(self, text: str, size: int) -> str:
        """从文本末尾提取指定大小的上下文"""
        if len(text) <= size:
            return text
        
        tail = text[-size:]
        sentence_ends = ['。', '！', '？', '."', '!"', '?"', '\n\n']
        
        for end_mark in sentence_ends:
            pos = tail.find(end_mark)
            if pos != -1:
                return tail[pos + len(end_mark):].lstrip()
        
        # 如果找不到句子边界，直接返回
        return tail

    
    async def _extract_entities_micro_chunked(
        self, 
        text: str, 
        summary: str, 
        location: Optional[str]
    ) -> Dict[str, Any]:
        """
        微切割策略：将文本切成50-100字的小片段，每个片段带上下文
        """
        CHUNK_SIZE = 80  # 目标片段大小
        CONTEXT_SIZE = 30  # 上下文大小
        
        # 统一换行符
        normalized_text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        # 按句子分割（中文句号、问号、感叹号）
        import re
        sentences = re.split(r'([。！？\n])', normalized_text)
        
        # 重新组合句子（保留分隔符）
        full_sentences = []
        for i in range(0, len(sentences) - 1, 2):
            if i + 1 < len(sentences):
                full_sentences.append(sentences[i] + sentences[i + 1])
        
        # 构建带上下文的小片段
        chunks = []
        current_chunk = ""
        previous_context = ""
        
        for sentence in full_sentences:
            if len(current_chunk) + len(sentence) > CHUNK_SIZE and current_chunk:
                # 保存当前片段
                chunk_with_context = (previous_context + current_chunk).strip()
                if chunk_with_context:
                    chunks.append(chunk_with_context)
                
                # 提取上下文
                previous_context = current_chunk[-CONTEXT_SIZE:] if len(current_chunk) > CONTEXT_SIZE else current_chunk
                current_chunk = sentence
            else:
                current_chunk += sentence
        
        # 添加最后一个片段
        if current_chunk.strip():
            chunk_with_context = (previous_context + current_chunk).strip()
            chunks.append(chunk_with_context)
        
        logger.info(f"   ✂️  切割为 {len(chunks)} 个微片段（每个约 {CHUNK_SIZE} 字）")
        
        # 对每个微片段提取实体
        all_entities = {
            "persons": [],
            "locations": [],
            "items": [],
            "concepts": []
        }
        
        for i, chunk in enumerate(chunks):
            logger.debug(f"   处理微片段 {i+1}/{len(chunks)}: {len(chunk)} 字")
            
            try:
                chunk_entities = await self._extract_entities_from_text(
                    chunk, f"{summary} - 片段{i+1}", location
                )
                
                # 合并实体
                self._merge_entities(all_entities, chunk_entities)
                
            except Exception as e:
                logger.warning(f"   ⚠️  微片段 {i+1} 提取失败: {e}")
                continue
        
        logger.info(f"   ✅ 微切割提取完成: {len(all_entities['persons'])} 人物, "
                   f"{len(all_entities['locations'])} 地点, "
                   f"{len(all_entities['items'])} 物品")
        
        return all_entities
    
    async def _extract_entities_from_text(
        self,
        text: str,
        summary: str,
        location: Optional[str]
    ) -> Dict[str, Any]:
        """从单个文本片段提取实体"""
        from app.services.knowledge_graph.entity_prompts import build_entity_extraction_prompt
        
        try:
            prompt = build_entity_extraction_prompt(text, summary, location)
            
            response = await self.qwen_service.generate(
                prompt=prompt,
                temperature=0.3,
                max_new_tokens=800
            )
            
            logger.debug(f"   Qwen 实体提取响应: {response[:200]}...")
            
            result_dict = self._parse_json_response(response)
            
            if not result_dict:
                logger.warning("   ⚠️  实体提取返回空结果")
                return {"persons": [], "locations": [], "items": [], "concepts": []}
            
            # 直接返回字典，确保包含所有必需字段
            return {
                "persons": result_dict.get("persons", []),
                "locations": result_dict.get("locations", []),
                "items": result_dict.get("items", []),
                "concepts": result_dict.get("concepts", [])
            }
            
        except Exception as e:
            logger.error(f"   ❌ 实体提取失败: {e}")
            logger.debug(f"   错误详情", exc_info=True)
            return {"persons": [], "locations": [], "items": [], "concepts": []}

    

    async def _export_stage_result(self, chapter_id: str, stage_name: str, data: Dict[str, Any]):
        """导出阶段结果到JSON文件（异步）"""
        try:
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _export():
                export_dir = os.path.join(os.getcwd(), "extraction_results")
                os.makedirs(export_dir, exist_ok=True)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"{chapter_id[:8]}_{stage_name}_{timestamp}.json"
                filepath = os.path.join(export_dir, filename)
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                return filename
            
            # ✅ 在线程池中执行文件写入
            filename = await loop.run_in_executor(None, _export)
            logger.info(f"   💾 已导出: {filename}")
        except Exception as e:
            logger.warning(f"   ⚠️  导出结果失败: {e}")
    
    async def _cleanup_old_extraction_results(self, chapter_id: str):
        """清理所有旧提取结果文件，只保留当前章节（异步）"""
        try:
            import asyncio
            loop = asyncio.get_running_loop()
            
            def _cleanup():
                export_dir = os.path.join(os.getcwd(), "extraction_results")
                if not os.path.exists(export_dir):
                    return 0
                
                # ✅ 清理所有 JSON 文件（不只是当前章节）
                old_files = []
                for filename in os.listdir(export_dir):
                    if filename.endswith(".json"):
                        old_files.append(os.path.join(export_dir, filename))
                
                # 删除所有旧文件
                for filepath in old_files:
                    try:
                        os.remove(filepath)
                        logger.debug(f"   🗑️  删除旧结果: {os.path.basename(filepath)}")
                    except Exception as e:
                        logger.warning(f"   ⚠️  删除文件失败: {filepath}, {e}")
                
                return len(old_files)
            
            # ✅ 在线程池中执行文件清理
            count = await loop.run_in_executor(None, _cleanup)
            if count > 0:
                logger.info(f"   🧹 清理了 {count} 个旧提取结果文件，只保留当前章节")
        except Exception as e:
            logger.warning(f"   ⚠️  清理旧结果失败: {e}")

    async def _extract_entities_from_chunk(self, chunk_text: str, chunk_index: int) -> Dict[str, Any]:
        """从单个文本片段提取实体（使用DeepSeek）"""
        try:
            logger.debug(f"   提取片段 {chunk_index} 的实体...")
            entity_prompt = build_entity_extraction_prompt(chunk_text)
            
            # ✅ 使用信号量限制并发，避免阻塞 Agent 对话
            async with self.api_semaphore:
                response = await self.llm_service.call_deepseek_async(
                    messages=[{"role": "user", "content": entity_prompt}],
                    temperature=0.3,
                    max_tokens=2000
                )
            
            result_dict = self._parse_json_response(response)
            logger.debug(f"   ✅ 片段 {chunk_index} 实体提取完成")
            
            return {
                "persons": result_dict.get("persons", []),
                "locations": result_dict.get("locations", []),
                "items": result_dict.get("items", []),
                "concepts": result_dict.get("concepts", [])
            }
            
        except Exception as e:
            logger.error(f"   ❌ 片段 {chunk_index} 实体提取失败: {e}")
            return {"persons": [], "locations": [], "items": [], "concepts": []}
    
    def _generate_chapter_summary(self, extraction_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        生成章节摘要
        
        Args:
            extraction_result: 左通道提取结果
            
        Returns:
            章节摘要数据
        """
        try:
            entities = extraction_result.get("entities", {})
            events = extraction_result.get("events", [])
            conflicts = extraction_result.get("conflicts", [])
            relationships = extraction_result.get("relationships", [])
            settings = extraction_result.get("settings", [])
            
            # 提取主要事件（前5个）
            main_events = [
                event.get("event_name", event.get("description", ""))[:50]
                for event in events[:5]
            ]
            
            # 提取关键人物（前10个）
            key_characters = [
                person.get("name", "")
                for person in entities.get("persons", [])[:10]
            ]
            
            # 提取矛盾摘要
            conflict_summaries = [
                f"{c.get('conflict_type', '未知')}: {c.get('description', '')[:30]}"
                for c in conflicts[:3]
            ]
            
            # 提取关键关系（前5个）
            key_relationships = [
                {
                    "source": rel.get("source", ""),
                    "target": rel.get("target", ""),
                    "type": rel.get("relation_type", "")
                }
                for rel in relationships[:5]
            ]
            
            # 提取设定（前3个）
            key_settings = [
                setting.get("name", "")
                for setting in settings[:3]
            ]
            
            summary = {
                "main_events": main_events,
                "key_characters": key_characters,
                "conflicts": conflict_summaries,
                "key_relationships": key_relationships,
                "settings": key_settings,
                "stats": {
                    "total_events": len(events),
                    "total_characters": len(entities.get("persons", [])),
                    "total_conflicts": len(conflicts),
                    "total_relationships": len(relationships)
                }
            }
            
            return summary
            
        except Exception as e:
            logger.error(f"   ❌ 生成章节摘要失败: {e}")
            return {}
    
    def _format_summary_for_embedding(self, summary: Dict[str, Any]) -> str:
        """
        将章节摘要格式化为适合向量化的文本
        
        Args:
            summary: 章节摘要数据
            
        Returns:
            格式化的文本
        """
        try:
            parts = []
            
            # 主要事件
            if summary.get("main_events"):
                events_text = "、".join(summary["main_events"])
                parts.append(f"主要事件：{events_text}")
            
            # 关键人物
            if summary.get("key_characters"):
                characters_text = "、".join(summary["key_characters"])
                parts.append(f"关键人物：{characters_text}")
            
            # 矛盾
            if summary.get("conflicts"):
                conflicts_text = "；".join(summary["conflicts"])
                parts.append(f"矛盾：{conflicts_text}")
            
            # 关系
            if summary.get("key_relationships"):
                rel_texts = [
                    f"{r['source']}-{r['type']}-{r['target']}"
                    for r in summary["key_relationships"]
                ]
                parts.append(f"关系：{'; '.join(rel_texts)}")
            
            # 设定
            if summary.get("settings"):
                settings_text = "、".join(summary["settings"])
                parts.append(f"设定：{settings_text}")
            
            return "。".join(parts)
            
        except Exception as e:
            logger.error(f"   ❌ 格式化摘要失败: {e}")
            return ""
    
    def _format_conflict_for_embedding(self, conflict: Dict[str, Any]) -> str:
        """
        将矛盾数据格式化为适合向量化的文本
        
        Args:
            conflict: 矛盾数据
            
        Returns:
            格式化的文本
        """
        try:
            parts = []
            
            # 矛盾类型
            conflict_type = conflict.get("conflict_type", "未知矛盾")
            parts.append(f"{conflict_type}")
            
            # 描述
            description = conflict.get("description", "")
            if description:
                parts.append(description)
            
            # 涉及方
            parties = conflict.get("parties", [])
            if parties:
                parties_text = "、".join(parties)
                parts.append(f"涉及：{parties_text}")
            
            # 状态
            status = conflict.get("status", "")
            if status:
                parts.append(f"状态：{status}")
            
            return "。".join(parts)
            
        except Exception as e:
            logger.error(f"   ❌ 格式化矛盾失败: {e}")
            return ""
    
    async def _batch_generate_embeddings(self, chunks: List[Dict[str, Any]]) -> List[List[float]]:
        """批量生成向量（使用 OpenAI text-embedding-3-small）"""
        try:
            # 提取文本
            texts = [chunk["text"] for chunk in chunks]
            
            # ✅ 使用 OpenAI 向量模型（替代本地 BGE-M3）
            from app.services.openai_embedding_service import get_openai_embedding_service
            embedding_service = await get_openai_embedding_service()
            
            logger.info(f"   🎨 使用 OpenAI 生成 {len(texts)} 个向量...")
            embeddings = await embedding_service.get_embeddings_batch(texts, content_type="chapter")
            
            logger.info(f"   ✅ 向量生成完成: {len(embeddings)} 个")
            return embeddings
            
        except Exception as e:
            logger.error(f"   ❌ Embedding生成失败: {e}")
            return []
    

# ==================== 单例工厂函数 ====================
_extractor_instance = None

async def get_dual_channel_extractor() -> 'DualChannelExtractor':
    """获取 DualChannelExtractor 单例"""
    global _extractor_instance
    if _extractor_instance is None:
        _extractor_instance = DualChannelExtractor()
    return _extractor_instance
