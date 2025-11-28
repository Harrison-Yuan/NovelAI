"""
世界观设定索引服务
基于 Faiss 本地搜索，专门为世界观设定提供语义搜索功能
"""

import asyncio
import hashlib
from typing import Dict, List, Optional, Any
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.services.search.faiss_local_search import get_faiss_search
from app.models import WorkWorldBuilding

logger = get_logger(__name__)


class WorldBuildingIndexService:
    """世界观设定索引服务"""
    
    def __init__(self):
        self.faiss_search = None
        self.content_hashes: Dict[str, str] = {}  # work_id -> content_hash
        self.last_activity: Dict[str, datetime] = {}  # user_id_work_id -> last_activity
        
    async def initialize(self):
        """初始化世界观索引服务"""
        try:
            self.faiss_search = await get_faiss_search()
            if not self.faiss_search:
                logger.error("❌ Faiss 搜索服务不可用，世界观索引功能将被禁用")
                return False
            
            logger.info("✅ 世界观索引服务初始化完成")
            return True
            
        except Exception as e:
            logger.error(f"❌ 世界观索引服务初始化失败: {e}")
            return False
    
    async def index_worldbuilding(
        self,
        work_id: str,
        user_id: int,
        worldbuilding: WorkWorldBuilding,
        force_reindex: bool = False
    ) -> bool:
        """索引世界观设定"""
        try:
            if not self.faiss_search:
                logger.warning("Faiss 搜索服务不可用，跳过世界观索引")
                return False
            
            # 构建索引内容
            content_parts = []
            
            # 环境设定
            if worldbuilding.environment_setting:
                content_parts.append(f"环境设定: {worldbuilding.environment_setting}")
            
            # 社会结构
            if worldbuilding.social_structure:
                content_parts.append(f"社会结构: {worldbuilding.social_structure}")
            
            # 规则体系
            if worldbuilding.rule_system:
                content_parts.append(f"规则体系: {worldbuilding.rule_system}")
            
            # 历史背景
            if worldbuilding.historical_background:
                content_parts.append(f"历史背景: {worldbuilding.historical_background}")
            
            # 扩展字段
            if worldbuilding.worldbuilding_extra:
                extra_data = worldbuilding.worldbuilding_extra
                if isinstance(extra_data, dict):
                    for key, value in extra_data.items():
                        if key == "simplified_data" and isinstance(value, dict):
                            # 处理简化数据格式
                            if value.get("env"):
                                content_parts.append(f"环境要素: {' '.join(value['env'])}")
                            if value.get("soc"):
                                content_parts.append(f"社会要素: {' '.join(value['soc'])}")
                            if value.get("rules"):
                                content_parts.append(f"规则要素: {' '.join(value['rules'])}")
                            if value.get("history"):
                                content_parts.append(f"历史要素: {' '.join(value['history'])}")
                        else:
                            content_parts.append(f"{key}: {str(value)}")
            
            if not content_parts:
                logger.warning(f"世界观设定为空，跳过索引: {work_id}")
                return False
            
            # 组合所有内容
            full_content = "\n\n".join(content_parts)
            
            # 检查内容是否变更
            content_hash = hashlib.sha256(full_content.encode()).hexdigest()
            if not force_reindex and self.content_hashes.get(work_id) == content_hash:
                logger.debug(f"世界观内容未变更，跳过索引: {work_id}")
                return True
            
            # 构建元数据
            metadata = {
                'type': 'worldbuilding',
                'work_id': work_id,
                'user_id': user_id,
                'title': f"作品世界观设定",
                'word_count': len(full_content),
                'updated_at': datetime.now().isoformat(),
                'worldbuilding_id': worldbuilding.id,
                'has_environment': bool(worldbuilding.environment_setting),
                'has_social': bool(worldbuilding.social_structure),
                'has_rules': bool(worldbuilding.rule_system),
                'has_history': bool(worldbuilding.historical_background),
                'has_extra': bool(worldbuilding.worldbuilding_extra)
            }
            
            # 使用特殊的章节ID来标识世界观设定
            worldbuilding_chapter_id = f"worldbuilding_{work_id}"
            
            # 添加到 Faiss 索引
            success = await self.faiss_search.add_or_update_content(
                chapter_id=worldbuilding_chapter_id,
                work_id=work_id,
                user_id=user_id,
                content=full_content,
                metadata=metadata
            )
            
            if success:
                self.content_hashes[work_id] = content_hash
                self._record_activity(user_id, work_id)
                logger.info(f"✅ 世界观索引成功: {work_id}")
            else:
                logger.error(f"❌ 世界观索引失败: {work_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"世界观索引失败 {work_id}: {e}")
            return False
    
    async def search_worldbuilding(
        self,
        query: str,
        work_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 10,
        score_threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        """搜索世界观设定（混合搜索：BM25 + 向量）"""
        try:
            if not self.faiss_search:
                logger.warning("Faiss 搜索服务不可用")
                return []
            
            # 尝试使用混合搜索
            try:
                from app.services.search.hybrid_search import get_hybrid_search_service
                hybrid_search = await get_hybrid_search_service(
                    faiss_service=self.faiss_search,
                    bm25_weight=0.5,  # 世界观搜索：平衡权重
                    vector_weight=0.5
                )
                
                # 使用混合搜索
                results = await hybrid_search.search(
                    query=query,
                    work_id=work_id,
                    user_id=user_id,
                    limit=limit * 2,
                    bm25_limit=20,
                    vector_limit=20,
                    score_threshold=0.0
                )
                
                logger.info(f"世界观混合搜索: 查询='{query}', 结果={len(results)}")
                
            except Exception as e:
                logger.warning(f"混合搜索失败，回退到纯向量搜索: {e}")
                # 回退到纯 Faiss 搜索
                results = await self.faiss_search.search_similar(
                    query=query,
                    work_id=work_id,
                    user_id=user_id,
                    limit=limit * 2,
                    score_threshold=score_threshold
                )
            
            # 过滤出世界观设定结果
            worldbuilding_results = []
            for result in results:
                metadata = result.get('metadata', {})
                if metadata.get('type') == 'worldbuilding':
                    # 智能内容截取
                    content = result['content']
                    excerpt = self._extract_relevant_excerpt(content, query)
                    
                    worldbuilding_result = {
                        'work_id': result['work_id'],
                        'user_id': result['user_id'],
                        'content': content,
                        'excerpt': excerpt,
                        'similarity': result['similarity'],
                        'metadata': {
                            'worldbuilding_id': metadata.get('worldbuilding_id'),
                            'title': metadata.get('title', '世界观设定'),
                            'word_count': metadata.get('word_count', 0),
                            'updated_at': metadata.get('updated_at'),
                            'has_environment': metadata.get('has_environment', False),
                            'has_social': metadata.get('has_social', False),
                            'has_rules': metadata.get('has_rules', False),
                            'has_history': metadata.get('has_history', False),
                            'has_extra': metadata.get('has_extra', False)
                        }
                    }
                    worldbuilding_results.append(worldbuilding_result)
                    
                    if len(worldbuilding_results) >= limit:
                        break
            
            logger.info(f"世界观搜索完成: 查询='{query}', 结果={len(worldbuilding_results)}")
            return worldbuilding_results
            
        except Exception as e:
            logger.error(f"世界观搜索失败: {e}")
            return []
    
    def _extract_relevant_excerpt(self, content: str, query: str, max_length: int = 300) -> str:
        """提取相关摘要"""
        try:
            # 简单的关键词匹配策略
            query_words = query.lower().split()
            content_lower = content.lower()
            
            # 找到最相关的段落
            paragraphs = content.split('\n\n')
            best_paragraph = ""
            best_score = 0
            
            for paragraph in paragraphs:
                if not paragraph.strip():
                    continue
                
                # 计算段落相关性分数
                score = 0
                paragraph_lower = paragraph.lower()
                for word in query_words:
                    score += paragraph_lower.count(word)
                
                if score > best_score:
                    best_score = score
                    best_paragraph = paragraph
            
            # 如果没找到相关段落，使用开头
            if not best_paragraph:
                best_paragraph = paragraphs[0] if paragraphs else content
            
            # 截取适当长度
            if len(best_paragraph) <= max_length:
                return best_paragraph.strip()
            else:
                return best_paragraph[:max_length].strip() + "..."
                
        except Exception as e:
            logger.error(f"提取摘要失败: {e}")
            return content[:max_length] + "..." if len(content) > max_length else content
    
    async def remove_worldbuilding_index(self, work_id: str) -> bool:
        """删除世界观索引"""
        try:
            if not self.faiss_search:
                return False
            
            worldbuilding_chapter_id = f"worldbuilding_{work_id}"
            success = await self.faiss_search.remove_content(worldbuilding_chapter_id)
            
            if success:
                # 清理缓存
                if work_id in self.content_hashes:
                    del self.content_hashes[work_id]
                logger.info(f"✅ 世界观索引已删除: {work_id}")
            
            return success
            
        except Exception as e:
            logger.error(f"删除世界观索引失败 {work_id}: {e}")
            return False
    
    async def reindex_all_worldbuilding(self, db: Session, user_id: Optional[int] = None):
        """重新索引所有世界观设定"""
        try:
            if not self.faiss_search:
                logger.warning("Faiss 搜索服务不可用")
                return
            
            logger.info("开始重新索引所有世界观设定...")
            
            # 查询所有世界观设定
            query = db.query(WorkWorldBuilding)
            if user_id:
                query = query.filter(WorkWorldBuilding.user_id == user_id)
            
            worldbuildings = query.all()
            
            success_count = 0
            for worldbuilding in worldbuildings:
                try:
                    success = await self.index_worldbuilding(
                        work_id=worldbuilding.work_id,
                        user_id=worldbuilding.user_id,
                        worldbuilding=worldbuilding,
                        force_reindex=True
                    )
                    if success:
                        success_count += 1
                except Exception as e:
                    logger.error(f"重新索引世界观失败 {worldbuilding.work_id}: {e}")
            
            logger.info(f"✅ 世界观重新索引完成: {success_count}/{len(worldbuildings)}")
            
        except Exception as e:
            logger.error(f"重新索引所有世界观失败: {e}")
    
    def _record_activity(self, user_id: int, work_id: str):
        """记录活动时间"""
        key = f"{user_id}_{work_id}"
        self.last_activity[key] = datetime.now()
    
    async def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        try:
            if not self.faiss_search:
                return {"error": "Faiss 搜索服务不可用"}
            
            faiss_stats = await self.faiss_search.get_stats()
            
            return {
                "worldbuilding_indexed": len(self.content_hashes),
                "active_works": len(self.last_activity),
                "faiss_stats": faiss_stats
            }
            
        except Exception as e:
            logger.error(f"获取统计信息失败: {e}")
            return {"error": str(e)}


# 全局实例
_worldbuilding_index_service: Optional[WorldBuildingIndexService] = None


async def get_worldbuilding_index_service() -> Optional[WorldBuildingIndexService]:
    """获取世界观索引服务单例"""
    global _worldbuilding_index_service
    
    if _worldbuilding_index_service is None:
        _worldbuilding_index_service = WorldBuildingIndexService()
        await _worldbuilding_index_service.initialize()
    
    return _worldbuilding_index_service
