"""语义搜索服务 - 纯业务逻辑，无IO操作"""

from pathlib import Path
from typing import Dict, Optional
from app.novel_services.data.vector_reader import VectorIndexReader
from app.novel_services.data.l1_reader import L1IndexReader
from app.services.chapter.chapter_identity import parse_id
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
            章节数据字典。id / chapter_no / order / title 全部来自章节索引，
            这里只补摘要与分数——标题和顺序的第二份拷贝正是过去漂移的来源。
        """
        try:
            metadata = search_result.get("metadata", {})
            chapter_id = metadata.get("chapter_id")
            chapter_no = parse_id(chapter_id) if chapter_id else None

            if chapter_no is None:
                return None

            from app.novel_services import chapter_utils

            entry = chapter_utils.get_chapter(self.project_path, chapter_no)
            if entry is None:
                # 向量命中的章节已经不在盘上：宁可不返回，也不编一个标题出来
                return None

            l1_data = self.l1_reader.read_l1(entry.chapter_id)
            summary = ""
            if l1_data:
                summary = l1_data.get("tree_data", {}).get("core_conflict", "")
            if not summary:
                summary = metadata.get("summary", "")

            return {
                "chapter_id": entry.chapter_id,
                "chapter_no": chapter_no,
                "order": entry.order,
                "title": entry.title,
                "summary": summary,
                "score": search_result.get("score", 0.0),
                "source": "l1_index" if l1_data else "vector_metadata",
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

        # 简单的文本搜索：遍历全部章节正文，命中了才计数到 limit。
        # 以前先 [:limit] 截断章节列表再匹配——那等于只在前几章里找，
        # 第 200 章的关键词永远搜不到，却对外声称是"语义搜索"。
        from app.novel_services import chapter_utils

        results = []
        for chapter in chapter_utils.list_chapters(self.project_path):
            if len(results) >= limit:
                break
            content = chapter_utils.read_chapter(self.project_path, chapter.chapter_no)
            if not content or query.lower() not in content.lower():
                continue

            results.append({
                "chapter_id": chapter.chapter_id,
                "chapter_no": chapter.chapter_no,
                "order": chapter.order,
                "title": chapter.title,
                "summary": content[:100],
                "score": 0.5,  # 固定分数
                "source": "text_search",
            })
        
        return {
            "source": "text_search",
            "results": results,
            "total": len(results)
        }
