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
from typing import Dict, Any, List, Optional, Callable
from concurrent.futures import ThreadPoolExecutor

from app.core.logging_config import get_logger
from app.services.knowledge_graph.kuzu_client import get_kuzu_client
from app.services.knowledge_graph.faiss_style_store import get_faiss_store
from app.services.knowledge_graph.prompts import (
    build_unified_extraction_prompt,
    build_style_tagging_prompt
)
from app.services.knowledge_graph.extraction_models import ChapterExtractionResult
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal

logger = get_logger(__name__)


class DualChannelExtractor:
    """双通道章节提取器"""
    
    def __init__(self):
        self.kuzu_client = None
        self.faiss_store = None
        self.llm_service = None
        self.qwen_service = None  # 新增：Qwen 模型服务
    
    async def initialize(self):
        """初始化提取器"""
        try:
            # 初始化Kuzu客户端
            self.kuzu_client = await get_kuzu_client()
            
            # 初始化FAISS存储
            self.faiss_store = await get_faiss_store()
            
            # 初始化LLM服务
            db = SessionLocal()
            self.llm_service = DeepSeekService(db)
            
            # 初始化 Qwen 服务
            from app.services.qwen_service import get_qwen_service
            self.qwen_service = await get_qwen_service()
            
            logger.info("✅ 双通道提取器初始化完成")
            
        except Exception as e:
            logger.error(f"❌ 双通道提取器初始化失败: {e}", exc_info=True)
            raise
    
    async def extract_chapter(
        self,
        chapter_id: str,
        chapter_text: str,
        chapter_order: int,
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
                await self.initialize()
            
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
        左通道: 三阶段提取
        1. 场景拆分（Qwen3-1.7B-Base）
        2. 实体提取（Qwen3-1.7B-Base）
        3. 关系提取（DeepSeek）
        """
        try:
            logger.info(f"   📊 左通道: 三阶段提取...")
            logger.debug(f"   章节文本长度: {len(chapter_text)} 字符")
            
            # ========== 第一阶段：场景拆分 ==========
            if progress_callback:
                await progress_callback(20, "第一阶段: 场景拆分...")
            
            logger.info(f"   🎬 第一阶段: 场景拆分...")
            scenes = await self._split_scenes(chapter_text)
            logger.info(f"   ✅ 场景拆分完成: {len(scenes)} 个场景")
            
            # ========== 第二阶段：实体提取 ==========
            if progress_callback:
                await progress_callback(40, "第二阶段: 实体提取...")
            
            logger.info(f"   👥 第二阶段: 实体提取...")
            all_entities = {
                "persons": [],
                "locations": [],
                "items": [],
                "concepts": []
            }
            
            for i, scene in enumerate(scenes):
                progress = 40 + int((i / len(scenes)) * 20)  # 40-60%
                if progress_callback:
                    await progress_callback(
                        progress,
                        f"第二阶段: 提取场景 {i+1}/{len(scenes)} 的实体..."
                    )
                
                scene_entities = await self._extract_scene_entities(scene)
                
                # 合并实体（去重）
                self._merge_entities(all_entities, scene_entities)
            
            logger.info(
                f"   ✅ 实体提取完成: "
                f"人物={len(all_entities['persons'])}, "
                f"地点={len(all_entities['locations'])}, "
                f"物品={len(all_entities['items'])}, "
                f"概念={len(all_entities['concepts'])}"
            )
            
            # ========== 第三阶段：关系提取 ==========
            if progress_callback:
                await progress_callback(60, "第三阶段: 关系提取...")
            
            logger.info(f"   🔗 第三阶段: 关系提取...")
            relationships_result = await self._extract_relationships(
                chapter_text=chapter_text,
                all_entities=all_entities,
                chapter_id=chapter_id,
                chapter_order=chapter_order
            )
            logger.info(
                f"   ✅ 关系提取完成: "
                f"关系={len(relationships_result.get('relationships', []))}, "
                f"事件={len(relationships_result.get('events', []))}"
            )
            
            # ========== 合并最终结果 ==========
            result = {
                "entities": all_entities,
                "relationships": relationships_result.get("relationships", []),
                "events": relationships_result.get("events", []),
                "conflicts": relationships_result.get("conflicts", []),
                "settings": relationships_result.get("settings", []),
                "foreshadowing": relationships_result.get("foreshadowing", {
                    "planted": [],
                    "collected": []
                }),
                "story_arcs": relationships_result.get("story_arcs", [])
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
            except Exception as write_error:
                logger.error(f"   ❌ 数据写入失败: {write_error}", exc_info=True)
                raise
            
            if progress_callback:
                await progress_callback(90, "左通道: 完成")
            
            logger.info(f"   ✅ 左通道三阶段提取完成")
            
            return result
            
        except Exception as e:
            logger.error(f"   ❌ 左通道提取失败: {e}", exc_info=True)
            print(f"❌ 左通道提取失败: {e}")  # 同时打印到stdout
            import traceback
            traceback.print_exc()
            # 重新抛出异常,而不是返回空字典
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
        """批量生成文风标签"""
        tagged_chunks = []
        
        for chunk in chunks:
            try:
                # 构建Prompt
                prompt = build_style_tagging_prompt(
                    chunk_text=chunk["text"],
                    chapter_id=chunk["source_chapter_id"],
                    start_pos=chunk["start_pos"],
                    end_pos=chunk["end_pos"]
                )
                
                # 调用LLM
                response = await self.llm_service.call_deepseek_async(
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3,
                    max_tokens=500
                )
                
                # 解析标签
                tags = self._parse_json_response(response)
                
                # 合并
                tagged_chunk = {
                    **chunk,
                    **tags
                }
                
                tagged_chunks.append(tagged_chunk)
                
            except Exception as e:
                logger.warning(f"   ⚠️  标签生成失败: {e}")
                # 使用默认标签
                tagged_chunks.append({
                    **chunk,
                    "chunk_type": "narration",
                    "emotion": "neutral",
                    "scene_type": "other",
                    "characters": [],
                    "style_features": [],
                    "is_highlight": False,
                    "quality_score": 5
                })
        
        return tagged_chunks
    
    async def _batch_generate_embeddings(self, chunks: List[Dict[str, Any]]) -> List[List[float]]:
        """批量生成Embedding"""
        embeddings = []
        
        # 提取文本
        texts = [chunk["text"] for chunk in chunks]
        
        # 批量调用Embedding API
        try:
            # 使用OpenAI Embedding API
            from openai import AsyncOpenAI
            import os
            
            client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
            
            response = await client.embeddings.create(
                model="text-embedding-3-small",
                input=texts
            )
            
            embeddings = [item.embedding for item in response.data]
            
        except Exception as e:
            logger.error(f"   ❌ Embedding生成失败: {e}")
            # 返回零向量
            embeddings = [[0.0] * 1536 for _ in texts]
        
        return embeddings
    
    async def _write_to_kuzu(self, result: Dict[str, Any], chapter_id: str, work_id: str):
        """写入Kuzu图数据库和SQLite数据库"""
        try:
            from app.services.knowledge_graph.sqlite_dao import SettingsDAO, ForeshadowingDAO
            
            entities = result.get("entities", {})
            relationships = result.get("relationships", [])
            events = result.get("events", [])
            conflicts = result.get("conflicts", [])
            settings = result.get("settings", [])
            foreshadowing = result.get("foreshadowing", {})
            
            # ==================== Kuzu: 实体、关系、事件、矛盾 ====================
            
            # 1. 写入实体节点
            for person in entities.get("persons", []):
                await self.kuzu_client.merge_person(
                    name=person["name"],
                    gender=person.get("gender", "未知"),
                    description=person.get("desc", ""),
                    chapter_id=chapter_id
                )
            
            for location in entities.get("locations", []):
                await self.kuzu_client.merge_location(
                    name=location["name"],
                    location_type=location.get("type", ""),
                    description=""
                )
            
            for item in entities.get("items", []):
                await self.kuzu_client.merge_item(
                    name=item["name"],
                    item_type=item.get("type", ""),
                    description=""
                )
            
            # 2. 写入关系边
            for rel in relationships:
                await self.kuzu_client.update_relationship(
                    from_person=rel["from"],
                    to_person=rel["to"],
                    rel_type=rel["type"],
                    summary=rel.get("summary", ""),
                    chapter_id=chapter_id,
                    is_new=rel.get("is_new", False),
                    is_changed=rel.get("is_changed", False),
                    old_type=rel.get("old_type"),
                    intensity=rel.get("intensity", 5)
                )
            
            # 3. 写入事件节点和关系（事件星型拓扑的核心）
            # 3. 写入事件节点和关系（事件星型拓扑的核心）
            for event in events:
                event_summary = event["summary"]
                logger.info(f"   🔄 处理事件: {event_summary[:20]}...")
                
                event_id = str(uuid.uuid4())
                
                # 创建事件节点
                await self.kuzu_client.create_event(
                    event_id=event_id,
                    summary=event_summary,
                    chapter_id=chapter_id,
                    chronological_order=0,  # TODO: 实现时间顺序推断
                    importance=event.get("importance", 5),
                    story_arc=event.get("story_arc"),
                    sequence_in_arc=event.get("sequence_in_arc")
                )
                
                # 添加参与者关系 (Person -> Event: PARTICIPATED)
                for participant in event.get("participants", []):
                    person_name = participant.get("person")
                    role = participant.get("role", "witness")
                    
                    if person_name:
                        try:
                            await self.kuzu_client.add_event_participant(
                                event_id=event_id,
                                person_name=person_name,
                                role=role
                            )
                        except Exception as e:
                            logger.warning(f"   ⚠️  添加事件参与者失败: {person_name} -> {event_id}, 错误: {e}")
                
                # 添加地点关系 (Event -> Location: HAPPENED_AT)
                location_name = event.get("location")
                if location_name:
                    try:
                        # 确保地点节点存在
                        await self.kuzu_client.add_location(name=location_name, location_type="未知")
                        
                        await self.kuzu_client.add_event_location(
                            event_id=event_id,
                            location_name=location_name
                        )
                        
                        # 关键修复：添加 Person -> Location 关系
                        logger.info(f"   🔗 为事件 {event_summary[:10]}... 建立 Person-Location 关系...")
                        for participant in event.get("participants", []):
                            person_name = participant.get("person")
                            if person_name:
                                try:
                                    logger.info(f"      添加关系: {person_name} -> {location_name}")
                                    success = await self.kuzu_client.add_person_location(
                                        person_name=person_name,
                                        location_name=location_name,
                                        chapter_id=chapter_id
                                    )
                                    if success:
                                        logger.info(f"      ✅ 成功建立: {person_name} -> {location_name}")
                                    else:
                                        logger.error(f"      ❌ 建立失败(返回False): {person_name} -> {location_name}")
                                except Exception as e:
                                    logger.error(f"      ❌ 建立失败(异常): {person_name} -> {location_name}, 错误: {e}", exc_info=True)

                    except Exception as e:
                        logger.warning(f"   ⚠️  添加事件地点/人物地点关系失败: {event_id} -> {location_name}, 错误: {e}")
            
            # 4. 写入矛盾节点和关系
            for conflict in conflicts:
                if conflict.get("is_new", True):
                    conflict_id = str(uuid.uuid4())
                    await self.kuzu_client.create_conflict(
                        conflict_id=conflict_id,
                        name=conflict["name"],
                        conflict_type=conflict["type"],
                        description=conflict.get("description", ""),
                        start_chapter=chapter_id,
                        current_status=conflict.get("status", "萌芽"),
                        importance=conflict.get("importance", 5)
                    )
                    
                    # 添加涉及的人物
                    for person_name in conflict.get("involved_persons", []):
                        await self.kuzu_client.add_conflict_person(
                            conflict_id=conflict_id,
                            person_name=person_name,
                            role="涉及方",
                            stance=""
                        )
            
            # ==================== SQLite: 设定、伏笔 ====================
            
            # 5. 写入设定
            for setting in settings:
                if setting.get("is_first_appearance", False):
                    await SettingsDAO.create_setting(
                        work_id=work_id,
                        name=setting["name"],
                        category=setting["category"],
                        subcategory=setting.get("subcategory", ""),
                        description=setting.get("description", ""),
                        level=setting.get("level", ""),
                        chapter_id=chapter_id
                    )
            
            # 6. 写入伏笔
            # 埋下的伏笔
            for planted in foreshadowing.get("planted", []):
                await ForeshadowingDAO.plant_foreshadowing(
                    work_id=work_id,
                    name=planted["name"],
                    chapter_id=chapter_id,
                    content=planted["content"],
                    foreshadowing_type=planted.get("type", ""),
                    importance=planted.get("importance", "中"),
                    expected_impact=planted.get("expected_impact", "")
                )
            
            # 回收的伏笔
            for collected in foreshadowing.get("collected", []):
                await ForeshadowingDAO.collect_foreshadowing(
                    work_id=work_id,
                    foreshadowing_name=collected["name"],
                    chapter_id=chapter_id,
                    content=collected["content"],
                    payoff_type=collected.get("payoff_type", "完全回收")
                )
            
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
            # 收集参与者
            for participant in event.get("participants", []):
                person_name = participant.get("person")
                if person_name:
                    connected_persons.add(person_name)
            
            # 收集地点
            location_name = event.get("location")
            if location_name:
                connected_locations.add(location_name)
        
        # 从关系中收集
        for rel in relationships:
            connected_persons.add(rel.get("from", ""))
            connected_persons.add(rel.get("to", ""))
        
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


    async def _split_scenes(self, chapter_text: str) -> List[Dict[str, Any]]:
        """第一阶段：直接切割为80字的小片段（带上下文）"""
        
        CHUNK_SIZE = 80  # 目标片段大小
        CONTEXT_SIZE = 30  # 上下文大小
        
        logger.info(f"   ✂️  将文本（{len(chapter_text)} 字符）切割为 {CHUNK_SIZE} 字的小片段")
        
        # 统一换行符
        normalized_text = chapter_text.replace('\r\n', '\n').replace('\r', '\n')
        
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
        scene_id = 1
        current_start = 0
        
        for sentence in full_sentences:
            if len(current_chunk) + len(sentence) > CHUNK_SIZE and current_chunk:
                # 保存当前片段
                chunk_with_context = (previous_context + current_chunk).strip()
                if chunk_with_context:
                    chunks.append({
                        "scene_id": scene_id,
                        "summary": f"片段 {scene_id}",
                        "location": None,
                        "time_period": None,
                        "main_characters": [],
                        "content": chunk_with_context,
                        "start_pos": current_start,
                        "end_pos": current_start + len(current_chunk)
                    })
                    scene_id += 1
                
                # 提取上下文
                previous_context = current_chunk[-CONTEXT_SIZE:] if len(current_chunk) > CONTEXT_SIZE else current_chunk
                current_start += len(current_chunk)
                current_chunk = sentence
            else:
                current_chunk += sentence
        
        # 添加最后一个片段
        if current_chunk.strip():
            chunk_with_context = (previous_context + current_chunk).strip()
            chunks.append({
                "scene_id": scene_id,
                "summary": f"片段 {scene_id}",
                "location": None,
                "time_period": None,
                "main_characters": [],
                "content": chunk_with_context,
                "start_pos": current_start,
                "end_pos": current_start + len(current_chunk)
            })
        
        logger.info(f"   ✅ 切割完成：{len(chunks)} 个片段，每个约 {CHUNK_SIZE} 字 + {CONTEXT_SIZE} 字上下文")
        for i, chunk in enumerate(chunks[:5], 1):  # 只显示前5个
            logger.debug(f"   片段 {i}: {len(chunk['content'])} 字")
        
        return chunks
    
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

    
    async def _split_scenes_chunked(self, chapter_text: str, chunk_size: int) -> List[Dict[str, Any]]:
        """分段处理长文本的场景拆分"""
        logger.info(f"   📝 使用分段策略处理长文本")
        
        # 统一换行符
        normalized_text = chapter_text.replace('\r\n', '\n').replace('\r', '\n')
        
        # 按段落分割（双换行）
        paragraphs = normalized_text.split('\n\n')
        
        chunks = []
        current_chunk = ""
        current_start = 0
        
        for para in paragraphs:
            para_with_break = para + "\n\n"
            if len(current_chunk) + len(para_with_break) > chunk_size and current_chunk:
                # 当前块已满，保存并开始新块
                chunks.append({
                    "text": current_chunk.strip(),
                    "start_pos": current_start,
                    "end_pos": current_start + len(current_chunk)
                })
                current_start += len(current_chunk)
                current_chunk = para_with_break
            else:
                current_chunk += para_with_break
        
        # 添加最后一块
        if current_chunk.strip():
            chunks.append({
                "text": current_chunk.strip(),
                "start_pos": current_start,
                "end_pos": current_start + len(current_chunk)
            })
        
        logger.info(f"   📊 文本分为 {len(chunks)} 个块")
        for i, chunk in enumerate(chunks):
            logger.debug(f"   块 {i+1}: {len(chunk['text'])} 字符")
        
        # 对每个块进行场景拆分
        all_scenes = []
        scene_id_offset = 0
        
        for i, chunk in enumerate(chunks):
            logger.info(f"   处理第 {i+1}/{len(chunks)} 块（{len(chunk['text'])} 字符）...")
            
            try:
                prompt = build_scene_split_prompt(chunk["text"])
                response = await self.qwen_service.generate(
                    prompt=prompt,
                    temperature=0.3,
                    max_new_tokens=2000  # 增加 token 数
                )
                
                logger.debug(f"   Qwen 响应: {response[:200]}...")
                
                result_dict = self._parse_json_response(response)
                
                if result_dict.get("scenes"):
                    from app.services.knowledge_graph.scene_models import SceneSplitResult
                    validated_result = SceneSplitResult(**result_dict)
                    
                    # 调整场景 ID 和位置
                    for scene in validated_result.scenes:
                        scene_dict = scene.model_dump()
                        scene_dict["scene_id"] += scene_id_offset
                        scene_dict["start_pos"] += chunk["start_pos"]
                        scene_dict["end_pos"] += chunk["start_pos"]
                        all_scenes.append(scene_dict)
                    
                    scene_id_offset += len(validated_result.scenes)
                    logger.info(f"   ✅ 块 {i+1} 提取了 {len(validated_result.scenes)} 个场景")
                else:
                    logger.warning(f"   ⚠️  块 {i+1} 未提取到场景")
                    
            except Exception as e:
                logger.error(f"   ❌ 块 {i+1} 处理失败: {e}")
                logger.debug(f"   错误详情", exc_info=True)
                continue
        
        if not all_scenes:
            raise RuntimeError("分段处理后仍未提取到任何场景")
        
        logger.info(f"   ✅ 分段处理完成，共 {len(all_scenes)} 个场景")
        return all_scenes
    
    async def _extract_scene_entities(self, scene: Dict[str, Any]) -> Dict[str, Any]:
        """第二阶段：使用 Qwen3-1.7B-Base 从片段中提取实体"""
        
        scene_content = scene.get("content", "")
        scene_summary = scene.get("summary", "")
        scene_location = scene.get("location")
        
        # 直接提取，不再做微切割
        return await self._extract_entities_from_text(
            scene_content, scene_summary, scene_location
        )

    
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

    
    async def _extract_relationships(
        self,
        chapter_text: str,
        all_entities: Dict[str, Any],
        chapter_id: str,
        chapter_order: int
    ) -> Dict[str, Any]:
        """第三阶段：使用 DeepSeek 提取关系（基于已有实体）"""
        from app.services.knowledge_graph.relationship_prompts import build_relationship_extraction_prompt
        
        try:
            prompt = build_relationship_extraction_prompt(
                chapter_text=chapter_text,
                all_entities=all_entities,
                chapter_order=chapter_order
            )
            
            response = await self.llm_service.call_deepseek_async(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=4000
            )
            
            result_dict = self._parse_json_response(response)
            
            # 只返回关系、事件等，不包含实体
            return {
                "relationships": result_dict.get("relationships", []),
                "events": result_dict.get("events", []),
                "conflicts": result_dict.get("conflicts", []),
                "settings": result_dict.get("settings", []),
                "foreshadowing": result_dict.get("foreshadowing", {
                    "planted": [],
                    "collected": []
                }),
                "story_arcs": result_dict.get("story_arcs", [])
            }
        except Exception as e:
            logger.error(f"   ❌ 关系提取失败: {e}", exc_info=True)
            return {
                "relationships": [],
                "events": [],
                "conflicts": [],
                "settings": [],
                "foreshadowing": {"planted": [], "collected": []},
                "story_arcs": []
            }
    
    def _merge_entities(
        self,
        all_entities: Dict[str, Any],
        scene_entities: Dict[str, Any]
    ) -> None:
        """合并场景实体到总实体列表（去重）"""
        
        for entity_type in ["persons", "locations", "items", "concepts"]:
            existing_names = {e["name"] for e in all_entities[entity_type]}
            
            for entity in scene_entities.get(entity_type, []):
                entity_name = entity.get("name")
                if entity_name and entity_name not in existing_names:
                    all_entities[entity_type].append(entity)
                    existing_names.add(entity_name)


# 全局单例
_extractor: Optional[DualChannelExtractor] = None


async def get_dual_channel_extractor() -> DualChannelExtractor:
    """获取双通道提取器单例"""
    global _extractor
    
    if _extractor is None:
        _extractor = DualChannelExtractor()
        await _extractor.initialize()
    
    return _extractor
