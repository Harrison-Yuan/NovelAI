"""
NST 统一索引服务

使用 NST 替代 ChapterAnalyzer 的新版索引服务
"""

from typing import Dict, Any, Optional
from datetime import datetime
import logging

from app.nst import (
    NSTCompiler,
    NSTStructure,
    FaissIndexAdapter,
    adapt_nst_to_index
)

logger = logging.getLogger(__name__)


class NSTUnifiedIndex:
    """基于 NST 的统一索引服务"""
    
    def __init__(self, faiss_search, llm_provider=None):
        """
        初始化
        
        Args:
            faiss_search: Faiss 搜索服务
            llm_provider: LLM 提供者函数（可选）
        """
        self.faiss_search = faiss_search
        self.compiler = NSTCompiler(llm_provider)
    
    async def index_chapter(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        word_count: int,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        索引章节（使用 NST + LLM）
        
        Args:
            chapter_id: 章节ID
            work_id: 作品ID
            user_id: 用户ID
            title: 章节标题
            content: 章节内容
            word_count: 字数
            context: 上下文信息（作品信息、前情提要等）
        
        Returns:
            {
                'success': bool,
                'chapter_id': str,
                'nst': NSTStructure,
                'confidence': float
            }
        """
        
        try:
            logger.info(f"开始索引章节 {chapter_id}（使用 LLM + NST Schema）")
            
            # 1. 使用 LLM 按照 NST Schema 分析章节
            nst = await self.compiler.compile(
                content=content,
                title=title,
                context=context
            )
            
            # 2. 构建 metadata
            metadata = FaissIndexAdapter.build_metadata(
                nst=nst,
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                title=title,
                word_count=word_count
            )
            
            # 3. 存储到 Faiss
            success = await self.faiss_search.add_or_update_content(
                content_id=chapter_id,
                content=content,
                metadata=metadata,
                user_id=user_id
            )
            
            if success:
                logger.info(
                    f"✅ 章节 {chapter_id} 索引完成 "
                    f"(方法: {nst.source}, 置信度: {nst.confidence})"
                )
                
                return {
                    'success': True,
                    'chapter_id': chapter_id,
                    'nst': nst,
                    'confidence': nst.confidence
                }
            else:
                logger.error(f"❌ 章节 {chapter_id} Faiss 存储失败")
                return {'success': False, 'error': 'Faiss storage failed'}
        
        except Exception as e:
            logger.error(f"索引章节失败: {e}", exc_info=True)
            return {'success': False, 'error': str(e)}
    
    async def get_chapter_nst(
        self,
        chapter_id: str,
        user_id: int
    ) -> Optional[NSTStructure]:
        """
        获取章节的 NST 结构
        
        Args:
            chapter_id: 章节ID
            user_id: 用户ID
        
        Returns:
            NSTStructure 或 None
        """
        
        try:
            # 从 Faiss 获取 metadata
            results = await self.faiss_search.search(
                query=f"chapter_id:{chapter_id}",
                user_id=user_id,
                limit=1
            )
            
            if not results:
                return None
            
            metadata = results[0].get('metadata', {})
            analysis = metadata.get('analysis', {})
            nst_data = analysis.get('nst', {})
            
            if not nst_data:
                return None
            
            # 重建 NST 结构
            nst = NSTStructure(
                narrative_layer=nst_data['narrative_layer'],
                story_layer=nst_data['story_layer'],
                text_layer=nst_data['text_layer'],
                key_elements=nst_data['key_elements'],
                summary=analysis.get('summary', ''),
                keywords=analysis.get('keywords', []),
                version=analysis.get('nst_version', '1.0'),
                source=analysis.get('nst_source', 'unknown'),
                confidence=analysis.get('nst_confidence')
            )
            
            return nst
        
        except Exception as e:
            logger.error(f"获取章节 NST 失败: {e}")
            return None
    
    async def get_work_nst_list(
        self,
        work_id: str,
        user_id: int
    ) -> list[NSTStructure]:
        """
        获取作品所有章节的 NST 列表
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
        
        Returns:
            NST 结构列表
        """
        
        try:
            # 从 Faiss 获取所有章节
            results = await self.faiss_search.search(
                query=f"work_id:{work_id}",
                user_id=user_id,
                limit=1000  # 假设不超过1000章
            )
            
            nst_list = []
            for result in results:
                metadata = result.get('metadata', {})
                analysis = metadata.get('analysis', {})
                nst_data = analysis.get('nst', {})
                
                if nst_data:
                    try:
                        nst = NSTStructure(
                            narrative_layer=nst_data['narrative_layer'],
                            story_layer=nst_data['story_layer'],
                            text_layer=nst_data['text_layer'],
                            key_elements=nst_data['key_elements'],
                            summary=analysis.get('summary', ''),
                            keywords=analysis.get('keywords', [])
                        )
                        nst_list.append(nst)
                    except Exception as e:
                        logger.warning(f"解析 NST 失败: {e}")
                        continue
            
            return nst_list
        
        except Exception as e:
            logger.error(f"获取作品 NST 列表失败: {e}")
            return []
    
    async def index_chapter_with_nst(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        word_count: int,
        nst: NSTStructure
    ) -> Dict[str, Any]:
        """
        使用预生成的 NST 直接索引章节（跳过 LLM 抽象）
        
        Args:
            nst: 预生成的 NST 结构
        """
        
        try:
            logger.info(f"使用预生成 NST 索引章节 {chapter_id}")
            
            # 构建 metadata
            metadata = FaissIndexAdapter.build_metadata(
                nst=nst,
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                title=title,
                word_count=word_count
            )
            
            # 存储到 Faiss
            success = await self.faiss_search.add_or_update_content(
                content_id=chapter_id,
                content=content,
                metadata=metadata,
                user_id=user_id
            )
            
            if success:
                logger.info(f"✅ 章节 {chapter_id} 使用预生成 NST 索引完成")
                return {
                    'success': True,
                    'chapter_id': chapter_id,
                    'nst': nst,
                    'confidence': nst.confidence
                }
            else:
                logger.error(f"❌ 章节 {chapter_id} Faiss 存储失败")
                return {'success': False, 'error': 'Faiss storage failed'}
        
        except Exception as e:
            logger.error(f"使用预生成 NST 索引失败: {e}", exc_info=True)
            return {'success': False, 'error': str(e)}
    
    async def reindex_chapter(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        word_count: int
    ) -> Dict[str, Any]:
        """
        重新索引章节（使用 LLM + NST Schema）
        """
        
        return await self.index_chapter(
            chapter_id=chapter_id,
            work_id=work_id,
            user_id=user_id,
            title=title,
            content=content,
            word_count=word_count
        )


# 单例模式
_nst_unified_index: Optional[NSTUnifiedIndex] = None


async def get_nst_unified_index(llm_provider=None) -> NSTUnifiedIndex:
    """获取 NST 统一索引服务单例"""
    global _nst_unified_index
    if _nst_unified_index is None:
        from app.services.search.faiss_local_search import get_faiss_search
        faiss_search = await get_faiss_search()
        _nst_unified_index = NSTUnifiedIndex(faiss_search, llm_provider)
    return _nst_unified_index
