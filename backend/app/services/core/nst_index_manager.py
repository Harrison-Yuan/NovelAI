"""
NST 索引管理器 - 处理结构化抽象的存储和检索

基于 NST（Narrative Structure Tree）框架的索引管理
"""

from typing import Dict, Any, Optional
from datetime import datetime
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class NSTIndexManager:
    """NST 索引管理器"""
    
    def __init__(self, faiss_search):
        self.faiss_search = faiss_search
    
    async def save_structured_abstract(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        abstract: Dict[str, Any],
        word_count: int
    ) -> Dict[str, Any]:
        """
        保存结构化抽象到索引
        
        Args:
            chapter_id: 章节ID
            work_id: 作品ID
            user_id: 用户ID
            title: 章节标题
            content: 章节内容
            abstract: 结构化抽象（来自 LLM）
            word_count: 字数
        
        Returns:
            索引结果
        """
        
        try:
            # 构建元数据
            metadata = {
                'chapter_id': chapter_id,
                'work_id': work_id,
                'user_id': user_id,
                'title': title,
                'word_count': word_count,
                'updated_at': datetime.now().isoformat(),
                
                # NST 结构化抽象
                'nst_structure': abstract.get('nst_structure', {}),
                'key_elements': abstract.get('key_elements', {}),
                'summary': abstract.get('summary', ''),
                'keywords': abstract.get('keywords', []),
                
                # 标记数据来源
                'abstract_source': 'llm_generated',  # LLM 生成
                'abstract_quality': 'high'  # 高质量
            }
            
            # 存储到 Faiss 索引
            await self.faiss_search.add_or_update_content(
                content_id=chapter_id,
                content=content,
                metadata=metadata,
                user_id=user_id
            )
            
            logger.info(f"✅ NST 结构化抽象已保存: {chapter_id}")
            
            return {
                'success': True,
                'chapter_id': chapter_id,
                'abstract_source': 'llm_generated',
                'nst_layers': {
                    'narrative': bool(abstract.get('nst_structure', {}).get('narrative_layer')),
                    'story': bool(abstract.get('nst_structure', {}).get('story_layer')),
                    'text': bool(abstract.get('nst_structure', {}).get('text_layer'))
                }
            }
            
        except Exception as e:
            logger.error(f"保存 NST 抽象失败: {e}")
            return {
                'success': False,
                'chapter_id': chapter_id,
                'error': str(e)
            }
    
    async def get_nst_abstract(
        self,
        chapter_id: str,
        user_id: int
    ) -> Optional[Dict[str, Any]]:
        """
        获取章节的 NST 抽象
        
        Returns:
            {
                "nst_structure": {...},
                "key_elements": {...},
                "summary": str,
                "keywords": [...]
            }
        """
        
        try:
            # 从 Faiss 索引获取元数据
            results = await self.faiss_search.search(
                query=f"chapter_id:{chapter_id}",
                user_id=user_id,
                limit=1
            )
            
            if not results:
                return None
            
            metadata = results[0].get('metadata', {})
            
            # 提取 NST 抽象
            return {
                'nst_structure': metadata.get('nst_structure', {}),
                'key_elements': metadata.get('key_elements', {}),
                'summary': metadata.get('summary', ''),
                'keywords': metadata.get('keywords', []),
                'abstract_source': metadata.get('abstract_source', 'unknown'),
                'abstract_quality': metadata.get('abstract_quality', 'unknown')
            }
            
        except Exception as e:
            logger.error(f"获取 NST 抽象失败: {e}")
            return None
    
    def build_search_context_from_nst(
        self,
        nst_abstracts: list[Dict[str, Any]]
    ) -> str:
        """
        从 NST 抽象构建搜索上下文
        
        用于 AI 理解全文时提供结构化的上下文
        """
        
        context_parts = []
        
        for i, abstract in enumerate(nst_abstracts, 1):
            nst = abstract.get('nst_structure', {})
            elements = abstract.get('key_elements', {})
            
            # 叙事层信息
            narrative = nst.get('narrative_layer', {})
            if narrative:
                context_parts.append(
                    f"章节{i} 情节：{narrative.get('plot_point', '')} | "
                    f"冲突：{narrative.get('conflict', '')} | "
                    f"转折：{narrative.get('turning_point', '')}"
                )
            
            # 故事层信息
            story = nst.get('story_layer', {})
            if story:
                context_parts.append(
                    f"场景：{story.get('scene', '')} | "
                    f"人物：{', '.join(story.get('characters', []))} | "
                    f"地点：{story.get('location', '')}"
                )
            
            # 关键元素
            if elements:
                context_parts.append(
                    f"关键事件：{', '.join(elements.get('events', []))}"
                )
            
            # 摘要
            summary = abstract.get('summary', '')
            if summary:
                context_parts.append(f"摘要：{summary}")
            
            context_parts.append("---")
        
        return "\n".join(context_parts)


# 单例模式
_nst_manager: Optional[NSTIndexManager] = None


async def get_nst_index_manager() -> NSTIndexManager:
    """获取 NST 索引管理器单例"""
    global _nst_manager
    if _nst_manager is None:
        from app.services.search.faiss_local_search import get_faiss_search
        faiss_search = await get_faiss_search()
        _nst_manager = NSTIndexManager(faiss_search)
    return _nst_manager
