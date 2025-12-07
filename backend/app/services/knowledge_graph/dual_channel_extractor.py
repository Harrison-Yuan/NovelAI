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
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal

logger = get_logger(__name__)


class DualChannelExtractor:
    """双通道章节提取器"""
    
    def __init__(self):
        self.kuzu_client = None
        self.faiss_store = None
        self.llm_service = None
    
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
        左通道: 提取结构化信息(实体、关系、事件)
        
        注意: 必须串行调用,维护时空连续性
        """
        try:
            logger.info(f"   📊 左通道: 提取结构化信息...")
            logger.debug(f"   章节文本长度: {len(chapter_text)} 字符")
            
            if progress_callback:
                await progress_callback(30, "左通道: 调用LLM提取...")
            
            # 构建Prompt
            logger.debug(f"   构建提取Prompt...")
            prompt = build_unified_extraction_prompt(
                chapter_text=chapter_text,
                chapter_id=chapter_id,
                chapter_order=chapter_order
            )
            logger.debug(f"   Prompt长度: {len(prompt)} 字符")
            
            # 调用LLM提取
            logger.info(f"   🤖 调用DeepSeek API...")
            try:
                response = await self.llm_service.call_deepseek_async(
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.1,  # 低温度,提高准确性
                    max_tokens=4000
                )
                logger.info(f"   ✅ LLM响应成功,长度: {len(response) if response else 0} 字符")
                logger.debug(f"   LLM响应内容: {response[:500]}..." if response and len(response) > 500 else f"   LLM响应内容: {response}")
            except Exception as llm_error:
                logger.error(f"   ❌ LLM调用失败: {llm_error}", exc_info=True)
                raise
            
            # 解析JSON结果
            logger.info(f"   📝 解析JSON响应...")
            try:
                result = self._parse_json_response(response)
                logger.info(f"   ✅ JSON解析成功")
                logger.debug(f"   解析结果: {result}")
            except Exception as parse_error:
                logger.error(f"   ❌ JSON解析失败: {parse_error}", exc_info=True)
                logger.error(f"   原始响应: {response}")
                raise
            
            if progress_callback:
                await progress_callback(50, "左通道: 写入Kuzu...")
            
            # 写入Kuzu图数据库和SQLite
            logger.info(f"   💾 写入Kuzu和SQLite...")
            try:
                await self._write_to_kuzu(result, chapter_id, work_id)
                logger.info(f"   ✅ 数据写入成功")
            except Exception as write_error:
                logger.error(f"   ❌ 数据写入失败: {write_error}", exc_info=True)
                raise
            
            if progress_callback:
                await progress_callback(60, "左通道: 完成")
            
            logger.info(f"   ✅ 左通道完成")
            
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
            
            # 3. 写入事件节点
            for event in events:
                event_id = str(uuid.uuid4())
                await self.kuzu_client.create_event(
                    event_id=event_id,
                    summary=event["summary"],
                    chapter_id=chapter_id,
                    chronological_order=0,  # TODO: 实现时间顺序推断
                    importance=event.get("importance", 5)
                )
            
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
        try:
            # 尝试直接解析
            return json.loads(response)
        except:
            # 尝试提取JSON代码块
            match = re.search(r'```json\s*(.*?)\s*```', response, re.DOTALL)
            if match:
                return json.loads(match.group(1))
            
            # 尝试提取{}内容
            match = re.search(r'\{.*\}', response, re.DOTALL)
            if match:
                return json.loads(match.group(0))
            
            logger.warning(f"   ⚠️  JSON解析失败,返回空结果")
            return {}


# 全局单例
_extractor: Optional[DualChannelExtractor] = None


async def get_dual_channel_extractor() -> DualChannelExtractor:
    """获取双通道提取器单例"""
    global _extractor
    
    if _extractor is None:
        _extractor = DualChannelExtractor()
        await _extractor.initialize()
    
    return _extractor
