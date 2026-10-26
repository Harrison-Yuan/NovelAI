"""
统一索引提取器

一次LLM调用，同时提取图数据和摘要数据
"""

import json
import asyncio
from typing import Dict, List
from datetime import datetime
from pathlib import Path

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import parse_id
from app.services.chapter.chapter_text import count_words
from app.services.project.project_manager import ProjectManager
from app.services.summary.unified_extraction_prompts import build_unified_extraction_prompt
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.esm_graph_builder import ESMGraphBuilder  # ✅ 使用新的存储类
from app.services.summary.extraction_models import L1ExtractionResult
from pydantic import ValidationError

logger = get_logger(__name__)


def prefix_ids_with_chapter(chapter_id: str, result: Dict) -> Dict:
    """把 LLM 吐出的本章局部 id 统一加上一章前缀，就地改写 result。

    前缀一律用 chapter_id（不可变身份），不用 chapter_order：
    用显示序号拼出来的主键会在插一章之后全体漂移，同一章重新提取一次，
    事件主键就从 chapter_00003_evt_001 变成 chapter_00004_evt_001 ——
    旧图谱靠 MERGE 去重，漂移一次就多出一份历史事件；现在图谱是 L1 的投影，
    漂移的主键会让跨章引用指向一个不存在的事件节点。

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

    # 4. Relations —— 它们的 event_id 是**指向事件的引用**，而事件刚刚全换了主键。
    #    漏改这一处的后果不是报错：图谱按 event_id 归章、跨章引用按它寻址，
    #    留着 `evt_002` 就是让一条关系挂在一个不存在的事件上（本函数 docstring 警告的
    #    正是这件事，而它此前只改了 events/open_loops/conflicts，因为 relations 根本到不了这里）。
    for relation in result.get("relations", []):
        ref = relation.get("event_id")
        if not ref:
            continue
        if ref in event_id_map:
            relation["event_id"] = event_id_map[ref]
        elif not str(ref).startswith("chapter_"):
            relation["event_id"] = f"{chapter_id}_{ref}"

    return result


class UnifiedIndexExtractor:
    """统一索引提取器（一次LLM调用）"""
    
    def __init__(self, project_path: Path, max_concurrency: int = 50):
        self.project_path = project_path
        
        # 从项目配置获取 work_id
        self.work_id = ProjectManager.get_work_id(project_path)
        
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
        #
        # ⚠️ 这份返回值是一份**白名单**，白名单漏掉的东西等于没提取。
        # entities/relations 曾经就不在这里：下游 extract_chapter_l1 拿它们判空，
        # 于是每次都走 `_auto_construct_*`，而那条分支的日志写着
        # "⚠️ LLM未返回relations，Python自动构造" —— 假话：LLM 每次都返回了，
        # 是这里在看之前先扔了。代价实测：全部 2 个作品、14 份 L1、69 条人物关系边
        # 的 sentiment 无一例外是 0，关系图的线宽因此恒定（`_strength(0)` 恒 5）。
        #
        # 第二次同族失效是 `emotional_engine`（`docs/harness-alignment.md` §E6）：提示词第 7 节
        # 一直在要它，schema 却长了一年没认过它 —— 于是 `model_dump()` 先丢一道、这道白名单
        # 再丢一道、下面 `atomic_unit` 那道又丢一道，三道都丢得**不报错**。实测 11 份 L1 里
        # 0 份有这一格，而 `analyze_structure` 拿它算"高强度章节数"，把"从没测到"印成"测到 0"。
        # ⇒ 这四道手（提示词 / schema / 这里的白名单 / 下面的落盘）现在由
        #   `tests/test_l1_extraction_contract.py` 逐字对账，不再靠人记得改。
        return {
            "chapter_id": chapter_id,
            "chapter_order": chapter_order,
            "chapter_title": chapter_title,
            "events": result.get("events", []),
            "entities": result.get("entities", []),
            "relations": result.get("relations", []),
            "open_loops": result.get("open_loops", []),
            "conflicts": result.get("conflicts", []),
            "concepts": result.get("concepts", []),
            "summary": result.get("summary", {}),
            "style_features": result.get("style_features"),  # 🔥 新增：文风特征
            "emotional_engine": result.get("emotional_engine"),  # 🔥 §E6：情绪引擎（曾被三道白名单吞掉）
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
        - style_features / emotional_engine / story_state: 文风特征、情绪引擎与账本区块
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

                # 🎭 情绪引擎（§E6：跨章节奏与情绪曲线的唯一数据源，曾被这三道白名单吞掉）
                "emotional_engine": l1_data.get("emotional_engine"),

                # 🔥 故事状态账本区块（一次提取两处消费：L1 检索 + 长篇一致性引擎）
                "story_state": l1_data.get("story_state"),
            }
            
            # 6. 🔥 2026 最佳实践：后处理 write-last
            #    L1 文件在所有副作用成功后才落盘，避免"索引说有一套、正文是另一套"的脏数据。
            #    以前这里还并行一路"实体向量索引"：它喂给索引器的是 atomic_unit，
            #    而索引器读的是顶层 events/entities/relations —— 键不存在，added 恒为 0，
            #    于是那套 faiss 实体库从来没被写过一条，却挂着 search_entities_events 这个工具名。
            #    整条向量通道（含两级 embedding 服务）已摘除，详见 app/services/search/__init__.py。
            #
            #    再往前还有一路"图谱骨架构写 KuzuDB"：同一份事实存两处、两处不对账，
            #    结果一句写错的 Cypher 让那条链整体停摆很久，而 L1 照旧落盘、
            #    图谱 API 照旧返回"成功 + 空图"。图谱现在是 L1 的只读投影，
            #    提取阶段写完 L1 就算写完图（app/services/graph/projection.py）。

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
    
    # 关系类型 → 情感倾向。⚠️ 键必须是 `_infer_relation_type` **真正会返回的那些中文值**：
    # 这里此前比的是 'FIGHTS' / 'TALKS_TO' 等英文枚举（提示词另一处曾经教过的那套），
    # 一个分支都命中不了，于是永远落到 else 返回 0.0 —— 实测两个作品、14 份 L1、
    # 69 条关系边的 sentiment 无一例外是 0，关系图的线宽因此恒定（`_strength(0)` 恒 5）。
    # 兜底构造这条路一旦生效，情感维度就必须是真的有值，否则它等于没实现。
    _SENTIMENT_BY_TYPE = {
        "战斗": -0.7,
        "冲突": -0.6,
        "帮助": 0.8,
        "指导": 0.8,
        "爱慕": 0.9,
        "对话": 0.5,
        "相遇": 0.3,
        "互动": 0.0,
    }

    def _infer_sentiment(self, event: Dict, relation_type: str) -> float:
        """推导情感倾向（取自关系类型；未知类型按中性 0 处理）"""
        return self._SENTIMENT_BY_TYPE.get(relation_type, 0.0)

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
