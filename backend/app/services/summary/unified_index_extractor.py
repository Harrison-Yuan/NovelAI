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
from app.services.chapter.chapter_identity import parse_id
from app.services.chapter.chapter_text import count_words
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.summary.unified_extraction_prompts import build_unified_extraction_prompt
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.esm_graph_builder import ESMGraphBuilder  # ✅ 使用新的存储类
from app.services.summary.extraction_models import L1ExtractionResult
from pydantic import ValidationError

logger = get_logger(__name__)

# 伏笔事件在章内序号（seq）的起点。伏笔不是叙述流里的事件，写成
# LOOP_SEQ_BASE + idx 让它排在同章所有真实事件之后——以前这件事靠
# chronological_order = chapter_no*100 + 900 + idx 的复合数硬凑。
LOOP_SEQ_BASE = 900


def prefix_ids_with_chapter(chapter_id: str, result: Dict) -> Dict:
    """把 LLM 吐出的本章局部 id 统一加上一章前缀，就地改写 result。

    前缀一律用 chapter_id（不可变身份），不用 chapter_order：
    用显示序号拼出来的主键会在插一章之后全体漂移，同一章重新提取一次，
    事件主键就从 chapter_00003_evt_001 变成 chapter_00004_evt_001，
    Kuzu 的 MERGE 认不出它是同一个事件，图谱里于是长出两份历史事件。

    已经带前缀的 id 不再二次加前缀（LLM 会照抄 prompt 里的示例形态，
    二次加前缀会让引用指向一个不存在的节点，且没有任何报错）。
    """
    def _prefixed(raw_id: str) -> bool:
        return raw_id.startswith(f"{chapter_id}_")

    # 1. Events
    events = result.get("events", [])
    event_id_map = {}  # 旧ID → 新ID
    for idx, event in enumerate(events):
        original_id = event.get("id") or f"evt_{idx + 1:04d}"
        new_id = original_id if _prefixed(original_id) else f"{chapter_id}_{original_id}"
        event_id_map[original_id] = new_id
        event["id"] = new_id

        # 参与者归一化：兼容 prompt 示例的 entities.persons 嵌套格式
        # （手动解析路径不走 Pydantic validator，需要在这里统一）
        if not event.get("participants"):
            nested = event.get("entities")
            if isinstance(nested, dict) and isinstance(nested.get("persons"), list):
                event["participants"] = nested["persons"]

        for precond in event.get("preconditions", []):
            ref = precond.get("event_id")
            if ref and ref in event_id_map:
                precond["event_id"] = event_id_map[ref]
            elif ref and not ref.startswith("chapter_"):
                precond["event_id"] = f"{chapter_id}_{ref}"

        for motiv in event.get("motivations", []):
            ref = motiv.get("source_event")
            if ref and ref in event_id_map:
                motiv["source_event"] = event_id_map[ref]
            elif ref and not ref.startswith("chapter_"):
                motiv["source_event"] = f"{chapter_id}_{ref}"

    # 2. Open Loops
    for idx, loop in enumerate(result.get("open_loops", [])):
        original_id = loop.get("id") or f"loop_{idx + 1:04d}"
        if not _prefixed(original_id):
            loop["id"] = f"{chapter_id}_{original_id}"

    # 3. Conflicts
    for idx, conflict in enumerate(result.get("conflicts", [])):
        original_id = conflict.get("id") or f"conflict_{idx + 1:04d}"
        if not _prefixed(original_id):
            conflict["id"] = f"{chapter_id}_{original_id}"

    return result


class UnifiedIndexExtractor:
    """统一索引提取器（一次LLM调用）"""
    
    def __init__(self, project_path: Path, max_concurrency: int = 50):
        self.project_path = project_path
        
        # 从项目配置获取 work_id
        from app.api.endpoints.global_index import _get_work_id_from_project
        self.work_id = _get_work_id_from_project(project_path)
        
        self.kuzu_client = None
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
        
        # 初始化 LLM 服务（统一走 llm.factory 通道，见 _extract_l1_raw）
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
        # 🔥 JSON 提取必须关思考模式：V4 默认 thinking=enabled，reasoning 会
        # 占满输出预算导致 content 为空（官方文档：JSON+思考=空白直到 token 上限）。
        # 统一走 llm.factory 通道（与 Agent 主循环/名字/审计同源，配置单一来源）
        from app.llm.factory import get_llm_provider

        async with self.api_semaphore:
            resp = await get_llm_provider().chat(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=8192,
                thinking={"type": "disabled"},
                response_format={"type": "json_object"},
            )
            response = resp.content or ""
            tokens_used = resp.tokens_used or (resp.prompt_tokens + resp.completion_tokens)
        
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
        prefix_ids_with_chapter(chapter_id, result)

        # 5. 返回原始数据（🔥 包含tokens消耗）
        return {
            "chapter_id": chapter_id,
            "chapter_order": chapter_order,
            "chapter_title": chapter_title,
            "events": result.get("events", []),
            "open_loops": result.get("open_loops", []),
            "conflicts": result.get("conflicts", []),
            "concepts": result.get("concepts", []),
            "summary": result.get("summary", {}),
            "style_features": result.get("style_features"),  # 🔥 新增：文风特征
            "story_state": result.get("story_state"),  # 🔥 账本区块（一次提取两处消费）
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
        - tree_data: 索引树层（摘要 / 统计 / conflicts / open_loops / concepts）
        - graph_data: 知识图谱层（ESMGraphBuilder 生成，nodes + edges）
        - style_features / story_state: 文风特征与账本区块
        注意：没有原文层（chunk_map 已废弃），原文始终从章节文件按需读取
        
        Args:
            chapter_id: 章节ID
            chapter_text: 章节正文
            chapter_title: 章节标题
            chapter_order: 章节显示序号（仅用于展示与提示词，不再参与任何持久化键）

        Returns:
            原子单元格式的数据

        Raises:
            ValueError: chapter_id 不是规范章节标识。持久化主键的入口必须硬失败，
                放进文件名 stem（带标题投影）会造出一批"改一次标题就找不到"的键。
        """
        chapter_no = parse_id(chapter_id)
        if chapter_no is None:
            raise ValueError(f"extract_chapter_l1 需要规范章节标识，收到: {chapter_id!r}")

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
                # unit_id = 不可变身份。它同时是 Ln 聚合、worldbuilding 的引用键，
                # 用顺序拼会导致插章后全体错位。
                "unit_id": chapter_id,
                "metadata": {
                    "chapter_no": chapter_no,  # 整数身份：跨章引用一律用它
                    "chapter_id": chapter_id,
                    "chapter_title": chapter_title,
                    "word_count": count_words(chapter_text),
                    "text_hash": current_hash,  # 用于缓存检查
                    "extracted_at": datetime.now().isoformat()
                },
                
                # 索引树层（摘要 + 统计 + 冲突/伏笔/概念）
                "tree_data": tree_data,
                
                # 知识图谱层（nodes + edges，由 ESMGraphBuilder 构造）
                "graph_data": graph_data,
                
                # 🎨 文风特征（用于续写）
                "style_features": l1_data.get('style_features'),

                # 🔥 故事状态账本区块（一次提取两处消费：L1 检索 + 长篇一致性引擎）
                "story_state": l1_data.get("story_state"),
            }
            
            # 6. 🔥 2026 最佳实践：后处理步骤并行 fan-out + write-last
            #    ① L1 文件在所有副作用成功后才落盘（write-last，避免脏数据）
            #    ② 互不依赖的步骤用 asyncio.gather 并行执行
            #    ③ 每个步骤独立 try/except，单个失败不影响其他步骤
            
            async def _safe_index_entity():
                try:
                    from app.services.search.l1_entity_vector_store import get_l1_entity_store
                    entity_store = await get_l1_entity_store(self.project_path)
                    if entity_store:
                        added = await entity_store.index_single_l1(atomic_unit)
                        if added > 0:
                            logger.info(f"   ✅ L1实体向量索引: +{added} 条")
                except Exception as e:
                    logger.warning(f"⚠️  L1实体向量索引失败: {e}")

            async def _safe_write_kuzu():
                try:
                    await self._write_skeleton_to_kuzu(
                        chapter_id,
                        chapter_no,
                        {
                            "events": l1_data["events"],
                            "open_loops": l1_data["open_loops"],
                            "summary": l1_data["summary"]
                        }
                    )
                    logger.info(f"   ✅ KuzuDB 写入")
                except Exception as e:
                    logger.warning(f"⚠️  KuzuDB 写入失败: {e}")

            # 🔥 并行执行所有后处理步骤
            # （角色状态/账本由自动记账链路消费 L1 后渲染，见 story_state.auto_update_from_chapter）
            await asyncio.gather(
                _safe_index_entity(),
                _safe_write_kuzu(),
            )

            # 🔥 Write-last：所有副作用成功后才保存 L1 文件
            self.l1_store.save_l1(atomic_unit)
            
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
            
            # 🔥 统一格式：Event schema 为顶层 participants（LLM 输出经 Pydantic 验证）
            participants = event.get('participants', [])
            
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
            # 🔥 统一格式：Event schema 为顶层 participants
            participants = event.get('participants', [])
            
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
        chapter_no: int,
        data: Dict
    ):
        """将骨架数据写入 KuzuDB（优化版 + 关系推断）

        chapter_no 是不可变身份：图里所有章节引用都是这个整数，
        事件的叙述顺序写成 (chapter_no, seq) 两个字段。
        过去这里存的是 chapter_id 字符串、再把 chronological_order 拼成
        chapter_no*100+idx —— 同一个编号在一张图里留下三种表示，
        比较走字典序、排序走复合整数，插一章或删一章之后顺序悄悄错位。
        """
        try:
            # 1. 写入事件骨架
            events = data.get("events", [])
            event_id_map = {}
            event_participants = {}  # 记录每个事件的参与者
            
            for idx, event in enumerate(events):
                event_id = event.get("id", f"evt_{chapter_id}_{idx+1:02d}")
                event_id_map[event_id] = event
                
                # 🔥 统一格式：Event schema 为顶层 participants
                # location/time/items 不在 Event schema 中（LLM 输出经 Pydantic 验证即丢弃），不读取
                participants = event.get("participants", [])
                location_text = ""
                time_indicator = ""
                items = []
                
                event_participants[event_id] = participants
                
                await self.kuzu_client.create_event(
                    event_id=event_id,
                    summary=event.get("summary", ""),
                    chapter_no=chapter_no,
                    location_text=location_text,  # 🔥 使用事件中的地点
                    seq=idx,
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
                            chapter_no=chapter_no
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
                                chapter_no=chapter_no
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
                        chapter_no=chapter_no,
                        location_text="",
                        seq=LOOP_SEQ_BASE + idx,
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
