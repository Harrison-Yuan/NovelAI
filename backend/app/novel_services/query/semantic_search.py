"""语义搜索服务 - 纯业务逻辑，无IO操作"""

from pathlib import Path
from typing import Dict, Optional
from app.novel_services.data.vector_reader import VectorIndexReader
from app.novel_services.data.chapter_reader import ChapterFileReader
from app.novel_services.data.l1_reader import L1IndexReader
from app.core.logging_config import get_logger
from app.services.search.search_common import SearchError

logger = get_logger(__name__)


class SemanticSearchService:
    """语义搜索服务
    
    职责：
    - 组合向量搜索和章节数据
    - 实现搜索策略（降级等）
    - 不直接进行IO操作
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        self.project_path = project_path
        self.vector_reader = VectorIndexReader()
        self.chapter_reader = ChapterFileReader()
        self.l1_reader = L1IndexReader(project_path)
        self.index_loaded = False
    
    async def initialize(self) -> bool:
        """初始化服务（加载向量索引）
        
        Returns:
            是否初始化成功
        """
        self.index_loaded = await self.vector_reader.load_index()
        return self.index_loaded
    
    async def search_chapters(
        self,
        query: str,
        limit: int = 5,
        score_threshold: float = 0.0
    ) -> Dict:
        """搜索章节
        
        业务逻辑：
        1. 使用向量索引搜索
        2. 如果向量索引不可用，降级为文本搜索
        3. 组合章节数据
        
        Args:
            query: 搜索查询
            limit: 返回数量
            score_threshold: 相似度阈值
            
        Returns:
            {
                "source": "vector_index" or "text_search",
                "results": [章节列表],
                "total": int
            }
        """
        # 检查向量索引是否可用
        if not self.index_loaded or not self.vector_reader.is_available():
            logger.warning("向量索引不可用，降级为文本搜索")
            return await self._text_search_fallback(query, limit)

        # 执行向量搜索（环境失败时降级为文本搜索，而非返回空结果）
        try:
            search_results = await self.vector_reader.search_similar(
                query=query,
                limit=limit,
                score_threshold=score_threshold
            )
        except SearchError as e:
            logger.warning(f"向量搜索环境失败 [{e.code.value}]，降级为文本搜索: {e}")
            return await self._text_search_fallback(query, limit)
        
        if not search_results:
            logger.info("向量搜索无结果")
            return {
                "source": "vector_index",
                "results": [],
                "total": 0
            }
        
        # 组合章节数据
        chapters = []
        for result in search_results:
            chapter_data = self._build_chapter_result(result)
            if chapter_data:
                chapters.append(chapter_data)
        
        logger.info(f"✅ 向量搜索返回 {len(chapters)} 个结果")
        
        return {
            "source": "vector_index",
            "results": chapters,
            "total": len(chapters)
        }
    
    def _build_chapter_result(self, search_result: Dict) -> Optional[Dict]:
        """构建章节搜索结果
        
        Args:
            search_result: 向量搜索结果
            
        Returns:
            章节数据字典
        """
        try:
            metadata = search_result.get("metadata", {})
            chapter_id = metadata.get("chapter_id")
            
            if not chapter_id:
                return None
            
            # 尝试读取L1数据获取更多信息
            l1_data = self.l1_reader.read_l1(chapter_id)
            
            if l1_data:
                # 使用L1数据
                l1_metadata = l1_data.get("metadata", {})
                tree_data = l1_data.get("tree_data", {})
                
                return {
                    "chapter_id": chapter_id,
                    "chapter_num": l1_metadata.get("chapter_num"),
                    "title": l1_metadata.get("chapter_title", metadata.get("title", "")),
                    "summary": tree_data.get("core_conflict", ""),
                    "score": search_result.get("score", 0.0),
                    "source": "l1_index"
                }
            else:
                # 使用向量索引的元数据
                return {
                    "chapter_id": chapter_id,
                    "chapter_num": metadata.get("chapter_num"),
                    "title": metadata.get("title", ""),
                    "summary": metadata.get("summary", ""),
                    "score": search_result.get("score", 0.0),
                    "source": "vector_metadata"
                }
        
        except Exception as e:
            logger.error(f"构建章节结果失败: {e}")
            return None
    
    async def _text_search_fallback(self, query: str, limit: int) -> Dict:
        """文本搜索降级方案
        
        Args:
            query: 搜索查询
            limit: 返回数量
            
        Returns:
            搜索结果
        """
        logger.info("使用文本搜索降级方案")
        
        # 简单的文本搜索：遍历所有章节文件
        chapters = self.chapter_reader.list_chapters(self.project_path)
        
        results = []
        for chapter_info in chapters[:limit]:  # 简单限制数量
            chapter_id = chapter_info["chapter_id"]
            
            # 读取章节内容
            content = self.chapter_reader.read_chapter(self.project_path, chapter_id)
            if not content:
                continue
            
            # 简单的文本匹配
            if query.lower() in content.lower():
                title = self.chapter_reader.extract_title(content)
                results.append({
                    "chapter_id": chapter_id,
                    "title": title,
                    "summary": content[:100],  # 前100字
                    "score": 0.5,  # 固定分数
                    "source": "text_search"
                })
        
        return {
            "source": "text_search",
            "results": results,
            "total": len(results)
        }
