"""
统一索引提取器

一次LLM调用，同时提取图数据和摘要数据
"""

import json
import asyncio
import uuid
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path

from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal
from app.services.summary.unified_extraction_prompts import build_unified_extraction_prompt
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.esm_graph_builder import ESMGraphBuilder  # ✅ 使用新的存储类
from app.services.summary.extraction_models import L1ExtractionResult
from pydantic import ValidationError

logger = get_logger(__name__)


class UnifiedIndexExtractor:
    """统一索引提取器（一次LLM调用）"""
    
    def __init__(self, project_path: Path, max_concurrency: int = 50):
        self.project_path = project_path
        
        # 从项目配置获取 work_id
        from app.api.endpoints.global_index import _get_work_id_from_project
        self.work_id = _get_work_id_from_project(project_path)
        
        self.kuzu_client = None
        self.llm_service = None
        self.l1_store = L1IndexStore(project_path)
        
        # 🔥 使用自适应并发控制器
        from app.core.adaptive_concurrency import get_concurrency_controller
        self._concurrency_controller = get_concurrency_controller(
            max_concurrency=max_concurrency,
            min_concurrency=5,
            recovery_delay_seconds=60
        )
    
    @property
    def api_semaphore(self) -> asyncio.Semaphore:
        """获取当前的API信号量（自适应）"""
        return self._concurrency_controller.semaphore
        
    async def initialize(self):
        """初始化（连接 Kuzu）"""
        try:
            self.kuzu_client = await get_kuzu_client()
            logger.info("✅ Kuzu 客户端初始化成功")
        except Exception as e:
            logger.error(f"❌ Kuzu 客户端初始化失败: {e}")
            self.kuzu_client = None
        
        # 初始化 LLM 服务
        db = SessionLocal()
        self.llm_service = DeepSeekService(db)
        
        logger.info(f"✅ 统一索引提取器初始化完成")
    
    async def _extract_l1_raw(
        self,
        chapter_id: str,
        chapter_text: str,
        chapter_title: str,
        chapter_order: int
    ) -> Dict:
        """
        核心L1提取逻辑（只调用LLM，不保存）
        
        Returns:
            原始L1数据（未保存）
        """
        # 确保初始化
        if not self.kuzu_client or not self.llm_service:
            await self.initialize()
        
        # 1. 构建Prompt
        prompt = build_unified_extraction_prompt(chapter_text, chapter_title)
        
        # 2. 计算文本哈希
        import hashlib
        text_hash = hashlib.md5(chapter_text.encode()).hexdigest()
        
        # 3. 调用LLM（唯一一次调用，🔥 获取tokens消耗）
        async with self.api_semaphore:
            response, tokens_used = await self.llm_service.call_deepseek_async(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                return_tokens=True  # 🔥 获取tokens消耗
            )
        
        # 4. 使用Pydantic验证和补全
        try:
            # 尝试解析为Pydantic模型
            validated_result = L1ExtractionResult.model_validate_json(response)
            
            logger.info(f"✅ Pydantic验证成功: {chapter_id}")
            logger.info(f"   - Events: {len(validated_result.events)}")
            logger.info(f"   - Entities: {len(validated_result.entities)}")
            logger.info(f"   - Relations: {len(validated_result.relations)}")
            
            # 转换为dict
            result = validated_result.model_dump()
            
        except ValidationError as e:
            logger.warning(f"⚠️  Pydantic验证失败，尝试手动解析: {e}")
            
            # 降级：手动解析JSON
            result = self._parse_json_response(response)
            
            if not result:
                logger.error(f"❌ 提取结果为空: {chapter_id}")
                raise ValueError("提取结果为空")
            
            # 手动补全缺失字段
            if "events" not in result or not result["events"]:
                raise ValueError("events字段缺失或为空")
            
            if "summary" not in result:
                result["summary"] = {"core_conflict": "", "plot_flow": "", "keywords": []}
            
            if "entities" not in result:
                result["entities"] = []
            
            if "relations" not in result:
                result["relations"] = []
            
            if "state_changes" not in result:
                result["state_changes"] = []
            
            if "open_loops" not in result:
                result["open_loops"] = []
            
            if "conflicts" not in result:
                result["conflicts"] = []
            
            if "concepts" not in result:
                result["concepts"] = []
        
        # 🔥 为所有 ID 生成全局唯一格式（避免跨章节 ID 冲突）
        
        # 1. Events: evt_001 → chapter_001_evt_001
        events = result.get("events", [])
        event_id_map = {}  # 旧ID → 新ID 的映射
        for idx, event in enumerate(events):
            original_id = event.get("id", f"evt_{idx+1:04d}")
            new_id = f"chapter_{chapter_order:05d}_{original_id}"
            event_id_map[original_id] = new_id
            event["id"] = new_id
            
            # 更新 preconditions 中引用的事件 ID
            for precond in event.get("preconditions", []):
                old_ref = precond.get("event_id")
                if old_ref and old_ref in event_id_map:
                    precond["event_id"] = event_id_map[old_ref]
                elif old_ref and not old_ref.startswith("chapter_"):
                    # 引用的是本章其他事件
                    precond["event_id"] = f"chapter_{chapter_order:05d}_{old_ref}"
            
            # 更新 motivations 中引用的事件 ID
            for motiv in event.get("motivations", []):
                old_ref = motiv.get("source_event")
                if old_ref and old_ref in event_id_map:
                    motiv["source_event"] = event_id_map[old_ref]
                elif old_ref and not old_ref.startswith("chapter_"):
                    motiv["source_event"] = f"chapter_{chapter_order:05d}_{old_ref}"
        
        # 2. Open Loops: loop_001 → chapter_001_loop_001
        open_loops = result.get("open_loops", [])
        for idx, loop in enumerate(open_loops):
            original_id = loop.get("id", f"loop_{idx+1:04d}")
            loop["id"] = f"chapter_{chapter_order:05d}_{original_id}"
        
        # 3. Conflicts: conflict_001 → chapter_001_conflict_001
        conflicts = result.get("conflicts", [])
        for idx, conflict in enumerate(conflicts):
            original_id = conflict.get("id", f"conflict_{idx+1:04d}")
            conflict["id"] = f"chapter_{chapter_order:05d}_{original_id}"
        
        # 5. 返回原始数据（🔥 包含tokens消耗）
        return {
            "chapter_id": chapter_id,
            "chapter_order": chapter_order,
            "chapter_title": chapter_title,
            "events": events,  # 🔥 使用修改后的 ID
            "open_loops": open_loops,  # 🔥 使用修改后的 ID
            "conflicts": conflicts,    # 🔥 使用修改后的 ID
            "concepts": result.get("concepts", []),
            "summary": result.get("summary", {}),
            "style_features": result.get("style_features"),  # 🔥 新增：文风特征
            "text_hash": text_hash,
            "extracted_at": datetime.now().isoformat(),
            "tokens_used": tokens_used  # 🔥 记录tokens消耗
        }
    
    async def extract_chapter_l1(
        self,
        chapter_id: str,
        chapter_text: str,
        chapter_title: str,
        chapter_order: int
    ) -> Dict:
        """
        提取L1层数据（原子单元格式）
        
        一次LLM调用，返回原子单元格式：
        - tree_data: 索引树层（包含events）
        - graph_data: 知识图谱层（包含entities/relations/open_loops）
        - chunk_map: 原文层
        
        Args:
            chapter_id: 章节ID
            chapter_text: 章节正文
            chapter_title: 章节标题
            chapter_order: 章节顺序
            
        Returns:
            原子单元格式的数据
        """
        try:
            # 🔥 0. 缓存检查（基于 text_hash）
            import hashlib
            current_hash = hashlib.md5(chapter_text.encode()).hexdigest()
            
            # 尝试读取现有 L1
            existing_l1 = self.l1_store.get_l1(chapter_id)
            
            if existing_l1:
                # 检查 text_hash 是否匹配
                stored_hash = existing_l1.get('metadata', {}).get('text_hash')
                if stored_hash == current_hash:
                    logger.info(f"✅ L1 缓存命中: {chapter_id} (hash={current_hash[:8]})")
                    return existing_l1
                else:
                    logger.info(f"🔄 文本已变化，重新提取: {chapter_id}")
                    logger.debug(f"   旧hash: {stored_hash[:8] if stored_hash else 'None'}")
                    logger.debug(f"   新hash: {current_hash[:8]}")
            
            # 1. 调用核心提取逻辑（一次LLM调用）
            l1_data = await self._extract_l1_raw(
                chapter_id, chapter_text, chapter_title, chapter_order
            )
            
            # 2. Python构造tree_data（索引树层）
            events = l1_data.get('events', [])
            summary = l1_data.get('summary', {})
            
            tree_data = {
                # 📚 摘要层
                "detailed_summary": summary.get('plot_flow', ''),  # 详细摘要（剧情流程）
                
                # 📊 统计信息
                "event_count": len(events),
                "climax_count": len([e for e in events if e.get('type') == 'Climax']),
                
                # ⚡ 冲突和伏笔（L1 记录，L2/L3 聚合分析）
                "conflicts": l1_data.get('conflicts', []),  # 冲突列表
                "open_loops": l1_data.get('open_loops', []),  # 伏笔列表
                
                # 🌍 概念和规则设定
                "concepts": l1_data.get('concepts', [])  # 概念列表（规则设定）
            }
            
            # 3. 优先使用Pydantic返回的entities/relations
            # 如果LLM返回了，就用LLM的；否则Python自动构造
            entities = l1_data.get('entities', [])
            relations = l1_data.get('relations', [])
            
            if not entities:
                logger.info("   ⚠️  LLM未返回entities，Python自动构造")
                entities = self._auto_construct_entities(events)
            
            if not relations:
                logger.info("   ⚠️  LLM未返回relations，Python自动构造")
                relations = self._auto_construct_relations(events)
            
            # 4. 使用 ESM Graph Builder 构造 graph_data
            # 准备 tree_data（临时）- 🔥 已移除 state_changes
            temp_tree_data = {
                "events": events,
                "entities": entities,
                "relations": relations
            }
            
            # 使用 ESM Graph Builder 生成 Graph
            graph_data = ESMGraphBuilder.build_graph(temp_tree_data)
            
            # 5. 构建原子单元
            atomic_unit = {
                "unit_id": f"chapter_{chapter_order:05d}",
                "metadata": {
                    "chapter_num": chapter_order,
                    "chapter_id": chapter_id,
                    "chapter_title": chapter_title,
                    "word_count": len(chapter_text),
                    "text_hash": current_hash,  # 用于缓存检查
                    "extracted_at": datetime.now().isoformat()
                },
                
                # 索引树层（包含events）
                "tree_data": tree_data,
                
                # 知识图谱层（包含open_loops）
                "graph_data": graph_data,
                
                # 🎨 文风特征（用于续写）
                "style_features": l1_data.get('style_features'),
            }
            
            # 6. 保存原子单元到项目目录
            self.l1_store.save_l1(atomic_unit)

            # 🔥 6.1 WB 派生数据同步已废弃（改由 NovelContextService 直读 L1）
            # 仅保留文风统计同步（style.json 仍由 WB 持有）
            try:
                from app.services.world_bible import WorldBibleSyncService
                wb_sync = WorldBibleSyncService(str(self.project_path))
                l1_for_style = {
                    "style_features": l1_data.get("style_features", {}),
                }
                wb_sync.sync_style_only(l1_for_style, chapter_order)
                logger.info(f"   ✅ WB style 同步: 第{chapter_order}章")
            except Exception as wb_error:
                logger.warning(f"   ⚠️ WB style 同步失败（不影响提取）: {wb_error}")

            # 🔥 7. 写入 LnVectorIndex（L1/Ln 统一向量索引，替换旧 WB 向量）
            try:
                from app.services.summary.ln_vector_index import LnVectorIndex
                ln_vec = LnVectorIndex(self.project_path)
                await ln_vec.index_l1(atomic_unit)
            except Exception as vec_error:
                logger.warning(f"⚠️  LnVectorIndex 写入失败（不影响提取）: {vec_error}")

            # 🔥 8. 写入 L1实体向量索引（events/entities/relations 细粒度检索）
            try:
                from app.services.search.l1_entity_vector_store import get_l1_entity_store
                entity_store = await get_l1_entity_store(self.project_path)
                if entity_store:
                    added = await entity_store.index_single_l1(atomic_unit)
                    if added > 0:
                        logger.info(f"   ✅ L1实体向量索引: +{added} 条")
            except Exception as entity_vec_error:
                logger.warning(f"⚠️  L1实体向量索引写入失败（不影响提取）: {entity_vec_error}")

            # 🔥 9. 更新角色状态表（滚动融合 entities/events/relations）
            try:
                from app.services.character_state_service import CharacterStateService
                state_service = CharacterStateService(self.project_path)
                updated = await state_service.update_after_chapter(atomic_unit, chapter_order)
                if updated:
                    logger.info(f"   ✅ 角色状态已更新: 第{chapter_order}章")
            except Exception as state_error:
                logger.warning(f"⚠️  角色状态更新失败（不影响提取）: {state_error}")

            # 7.1 旧 WB 向量化（已废弃，保留注释便于回滚）
            # try:
            #     await self._vectorize_l1_summary(
            #         l1_data=atomic_unit,
            #         chapter_id=chapter_id,
            #         chapter_order=chapter_order
            #     )
            # except Exception as vec_error:
            #     logger.warning(f"⚠️  L1向量化失败（不影响提取）: {vec_error}")
            
            # 8. 写入KuzuDB（骨架数据，用于查询）- 🔥 移除 state_changes
            await self._write_skeleton_to_kuzu(
                chapter_id, 
                chapter_order, 
                {
                    "events": l1_data["events"],
                    "open_loops": l1_data["open_loops"],
                    "summary": l1_data["summary"]
                }
            )
            
            logger.info(f"✅ L1提取完成: {chapter_id} (events:{len(events)}, entities:{len(entities)}, relations:{len(relations)})")
            
            # 🔥 添加 tokens_used 到返回值
            atomic_unit["tokens_used"] = l1_data.get("tokens_used", 0)
            
            return atomic_unit
            
        except Exception as e:
            # 🔥 通知自适应并发控制器
            await self._concurrency_controller.on_error(e)
            logger.error(f"❌ L1 提取失败: {chapter_id}, 错误: {e}", exc_info=True)
            raise
    
    def _auto_construct_entities(self, events: List[Dict]) -> List[Dict]:
        """从events自动构造entities（name、type、description三个字段）"""
        entities_dict = {}
        
        for event in events:
            event_summary = event.get('summary', '')
            
            # 🔥 兼容新旧格式：优先从entities.persons获取
            event_entities = event.get('entities', {})
            participants = event_entities.get('persons', event.get('participants', []))
            
            for participant in participants:
                if participant not in entities_dict:
                    entities_dict[participant] = {
                        "name": participant,
                        "type": "Person",
                        "description": f"在事件'{event_summary}'中出现的角色"
                    }
                else:
                    # 累积描述
                    existing_desc = entities_dict[participant]["description"]
                    if event_summary not in existing_desc:
                        entities_dict[participant]["description"] += f"；参与'{event_summary}'"
        
        return list(entities_dict.values())
    
    def _auto_construct_relations(self, events: List[Dict]) -> List[Dict]:
        """从events自动构造relations（去重 + 合并事件ID）"""
        relations_dict = {}  # key: (source, target, relation_type)
        
        for event in events:
            # 只使用新格式 entities.persons
            participants = event.get('entities', {}).get('persons', [])
            
            if len(participants) >= 2:
                source = participants[0]
                for target in participants[1:]:
                    relation_type = self._infer_relation_type(event)
                    sentiment = self._infer_sentiment(event, relation_type)
                    
                    key = (source, target, relation_type)
                    
                    if key not in relations_dict:
                        relations_dict[key] = {
                            "source": source,
                            "target": target,
                            "type": relation_type,
                            "event_id": event.get('id', ''),
                            "sentiment": sentiment,
                            "frequency": 1
                        }
                    else:
                        relations_dict[key]["frequency"] += 1
                        # 更新情感（取平均）
                        old_s = relations_dict[key]["sentiment"]
                        old_f = relations_dict[key]["frequency"] - 1
                        relations_dict[key]["sentiment"] = (old_s * old_f + sentiment) / relations_dict[key]["frequency"]
        
        return list(relations_dict.values())
    
    def _infer_relation_type(self, event: Dict) -> str:
        """从event推导关系类型"""
        summary = event.get('summary', '')
        event_type = event.get('type', '')
        
        # 基于关键词推导
        if any(word in summary for word in ['杀', '击败', '战斗', '对抗']):
            return '战斗'
        elif any(word in summary for word in ['帮助', '救', '支援', '协助']):
            return '帮助'
        elif any(word in summary for word in ['对话', '交谈', '讨论', '说', '谈论']):
            return '对话'
        elif any(word in summary for word in ['遇到', '见面', '相遇', '初遇']):
            return '相遇'
        elif any(word in summary for word in ['爱', '喜欢', '暗恋', '表白']):
            return '爱慕'
        elif any(word in summary for word in ['教', '指导', '传授']):
            return '指导'
        elif any(word in summary for word in ['对峙', '冲突']):
            return '冲突'
        else:
            # 根据事件类型推断
            if event_type == 'Climax':
                return '冲突'
            else:
                return '互动'
    
    def _infer_sentiment(self, event: Dict, relation_type: str) -> float:
        """推导情感倾向"""
        summary = event.get('summary', '')
        
        # 基于关系类型
        if relation_type in ['FIGHTS', 'CONFLICTS_WITH']:
            return -0.6
        elif relation_type in ['HELPS', 'TEACHES']:
            return 0.8
        elif relation_type == 'LOVES':
            return 0.9
        elif relation_type == 'TALKS_TO':
            return 0.5
        else:
            return 0.0
    
    
    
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
                
                # 🔥 兼容新旧格式：优先从entities.persons获取，其次从participants获取
                entities = event.get("entities", {})
                participants = entities.get("persons", event.get("participants", []))
                location_text = entities.get("location", "")
                time_indicator = entities.get("time", "")
                items = entities.get("items", [])
                
                event_participants[event_id] = participants
                
                await self.kuzu_client.create_event(
                    event_id=event_id,
                    summary=event.get("summary", ""),
                    chapter_id=chapter_id,
                    location_text=location_text,  # 🔥 使用事件中的地点
                    chronological_order=chapter_order * 100 + idx,
                    temporal_order=idx + 1,
                    time_indicator=time_indicator,  # 🔥 使用事件中的时间
                    importance=event.get("importance", 5),
                    tags=items,  # 🔥 使用道具作为标签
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
            
            # 🔥 混合策略：L1 只写节点（Events/Persons），关系边由 L2 阶段写入
            # 已移除共现推断关系逻辑
            
            # 3. 从 events 的 effects 中提取状态变更
            state_change_count = 0
            for event in events:
                for effect in event.get("effects", []):
                    entity = effect.get("entity")
                    state_change = effect.get("state_change", {})
                    if entity and state_change:
                        try:
                            attr = state_change.get("attribute", "")
                            new_value = state_change.get("new_value", "")
                            await self.kuzu_client.merge_person(
                                name=entity,
                                gender="未知",
                                description=f"{attr}: {new_value}",
                                chapter_id=chapter_id
                            )
                            state_change_count += 1
                        except Exception as e:
                            logger.warning(f"写入状态变更失败: {e}")
            
            # 4. 写入伏笔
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
            
            logger.info(f"   ✅ L1 节点写入完成: 事件{len(events)}, 因果链{causality_count}, 状态变更{state_change_count}, 伏笔{len(open_loops)}")
            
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
    
    async def _vectorize_l1_summary(
        self,
        l1_data: Dict,
        chapter_id: str,
        chapter_order: int
    ) -> bool:
        """
        L1提取后自动向量化摘要数据
        
        将章节摘要、关键词、主要事件向量化，支持语义搜索
        
        Args:
            l1_data: L1原子单元数据
            chapter_id: 章节ID
            chapter_order: 章节顺序
            
        Returns:
            是否成功
        """
        try:
            # 1. 提取关键字段
            metadata = l1_data.get("metadata", {})
            tree_data = l1_data.get("tree_data", {})
            graph_data = l1_data.get("graph_data", {})
            
            title = metadata.get("chapter_title", "")
            detailed_summary = tree_data.get("detailed_summary", "")
            events = graph_data.get("events", [])  # 从 graph_data 读取
            concepts = tree_data.get("concepts", [])  # 从 tree_data 读取
            
            # 2. 构建向量化内容（结构化文本）
            content_parts = [
                f"章节标题：{title}",
                f"详细摘要：{detailed_summary}",
            ]
            
            # 添加主要事件（只取前5个）
            if events:
                main_events = [
                    e.get('summary', '')  # 使用 summary 而不是 description
                    for e in events[:5] 
                    if e.get('summary')
                ]
                if main_events:
                    content_parts.append(f"主要事件：{'; '.join(main_events)}")
            
            # 添加重要概念（只取前3个）
            if concepts:
                important_concepts = [
                    f"{c.get('name', '')}({c.get('category', '')})"
                    for c in sorted(concepts, key=lambda x: x.get('importance', 0), reverse=True)[:3]
                    if c.get('name')
                ]
                if important_concepts:
                    content_parts.append(f"重要概念：{'; '.join(important_concepts)}")
            
            content = "\n".join(content_parts)
            
            # 验证内容
            if not content or not content.strip():
                logger.warning(f"⚠️  章节内容为空，跳过向量化: {chapter_id}")
                return False
            
            # 3. 调用向量索引引擎
            from app.services.search import get_vector_index
            vector_index = await get_vector_index()
            
            if not vector_index:
                logger.warning("⚠️  向量索引服务未初始化，跳过向量化")
                return False
            
            # 4. 向量化并索引
            success = await vector_index.add_or_update_content(
                chapter_id=chapter_id,
                work_id=self.work_id,
                user_id=1,  # TODO: 从project context获取user_id
                content=content,
                metadata={
                    "type": "chapter_summary",  # 标记为章节摘要类型
                    "chapter_title": title,
                    "chapter_order": chapter_order,
                    "source": "l1_index",
                    "event_count": len(events),
                    "concept_count": len(concepts)  # 概念数量
                }
            )
            
            if success:
                logger.info(f"✅ L1摘要已向量化: {chapter_id} (order={chapter_order})")
            else:
                logger.warning(f"⚠️  L1摘要向量化失败: {chapter_id}")
            
            return success
            
        except Exception as e:
            logger.error(
                f"❌ L1向量化失败: {chapter_id}\n"
                f"   错误类型: {type(e).__name__}\n"
                f"   错误信息: {str(e)}",
                exc_info=True
            )
            return False
