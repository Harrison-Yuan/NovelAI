"""章节查询服务 - 纯业务逻辑，无IO操作"""

from pathlib import Path
from typing import Dict, Optional
import re
from app.novel_tools.data.chapter_reader import ChapterFileReader
from app.novel_tools.data.l1_reader import L1IndexReader
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ChapterQueryService:
    """章节查询服务
    
    职责：
    - 组合 data 层的数据
    - 实现业务逻辑（如降级策略）
    - 不直接进行IO操作
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        self.project_path = project_path
        self.file_reader = ChapterFileReader()
        self.l1_reader = L1IndexReader(project_path)
    
    def get_chapter_detail(
        self,
        chapter_id: str,
        work_name: str = "",
        work_id: str = ""
    ) -> Dict:
        """获取章节详情
        
        业务逻辑：
        1. 读取章节文件
        2. 尝试读取L1索引
        3. 如果L1存在，返回L1数据
        4. 如果L1不存在，降级返回原文摘要
        
        Args:
            chapter_id: 章节ID
            work_name: 作品名称
            work_id: 作品ID
            
        Returns:
            {
                "source": "l1_index" or "raw_file",
                "title": str,
                "content": str,
                ...
            }
            
        Raises:
            FileNotFoundError: 章节文件不存在
        """
        # 1. 读取章节文件
        content = self.file_reader.read_chapter(self.project_path, chapter_id)
        if not content:
            raise FileNotFoundError(f"章节文件不存在: {chapter_id}")
        
        # 提取基本信息
        title = self.file_reader.extract_title(content)
        word_count = len(content)
        chapter_num = self._extract_chapter_num(chapter_id)
        
        # 2. 尝试读取L1索引
        l1_data = self.l1_reader.read_l1(chapter_id)
        
        # 3. 根据L1是否存在返回不同数据
        if l1_data:
            logger.info(f"✅ 使用L1索引数据: {chapter_id}")
            return self._build_l1_result(
                l1_data, chapter_id, title, word_count, work_name, work_id
            )
        else:
            logger.warning(f"⚠️ L1索引不存在，尝试自动提取: {chapter_id}")
            
            # 🔥 尝试自动提取 L1 索引
            try:
                # 使用全局索引提取器
                from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
                
                logger.info(f"🔄 开始自动提取 L1 索引: {chapter_id}")
                
                # 创建提取器
                extractor = UnifiedIndexExtractor(project_path=self.project_path)
                
                # 执行提取（同步调用）
                import asyncio
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                
                # 调用 L1 提取方法
                l1_result = loop.run_until_complete(
                    extractor.extract_chapter_l1(
                        chapter_id=chapter_id,
                        chapter_text=content,
                        chapter_title=title,
                        chapter_order=chapter_num or 0
                    )
                )
                
                if l1_result:
                    logger.info(f"✅ L1索引自动提取成功: {chapter_id}")
                    
                    # 重新读取 L1 数据
                    l1_data = self.l1_reader.read_l1(chapter_id)
                    if l1_data:
                        return self._build_l1_result(
                            l1_data, chapter_id, title, word_count, work_name, work_id
                        )
                
                logger.warning(f"⚠️ L1索引自动提取失败，降级返回原文摘要: {chapter_id}")
            
            except Exception as e:
                logger.error(f"❌ L1索引自动提取出错: {e}", exc_info=True)
            
            # 降级返回原文摘要
            return self._build_raw_result(
                content, chapter_id, title, word_count, chapter_num, work_name, work_id
            )
    
    def _build_l1_result(
        self,
        l1_data: Dict,
        chapter_id: str,
        title: str,
        word_count: int,
        work_name: str,
        work_id: str
    ) -> Dict:
        """构建L1索引数据结果
        
        Args:
            l1_data: L1索引数据
            chapter_id: 章节ID
            title: 章节标题
            word_count: 字数
            work_name: 作品名称
            work_id: 作品ID
            
        Returns:
            结果字典
        """
        metadata = l1_data.get("metadata", {})
        tree_data = l1_data.get("tree_data", {})
        graph_data = l1_data.get("graph_data", {})
        
        return {
            "source": "l1_index",  # 数据来源
            "work_name": work_name,
            "work_id": work_id,
            "chapter_id": chapter_id,
            "title": title or metadata.get("chapter_title", ""),
            "word_count": word_count,
            "chapter_num": metadata.get("chapter_num"),
            "one_line_summary": tree_data.get("one_line_summary"),
            "detailed_summary": tree_data.get("detailed_summary"),
            "keywords": tree_data.get("keywords", []),
            "events": tree_data.get("events", []),
            "entities": graph_data.get("entities", []),
            "relations": graph_data.get("relations", [])
        }
    
    def _build_raw_result(
        self,
        content: str,
        chapter_id: str,
        title: str,
        word_count: int,
        chapter_num: Optional[int],
        work_name: str,
        work_id: str
    ) -> Dict:
        """构建原文摘要结果（降级方案）
        
        Args:
            content: 章节内容
            chapter_id: 章节ID
            title: 章节标题
            word_count: 字数
            chapter_num: 章节序号
            work_name: 作品名称
            work_id: 作品ID
            
        Returns:
            结果字典
        """
        # 返回原文摘要（前500字）
        content_preview = content[:500] + ("..." if len(content) > 500 else "")
        
        return {
            "source": "raw_file",  # 数据来源：原文件
            "work_name": work_name,
            "work_id": work_id,
            "chapter_id": chapter_id,
            "title": title,
            "word_count": word_count,
            "chapter_num": chapter_num,
            "content_preview": content_preview,
            "note": "L1索引不存在，显示原文摘要"
        }
    
    def _extract_chapter_num(self, chapter_id: str) -> Optional[int]:
        """从章节ID中提取章节序号
        
        Args:
            chapter_id: 章节ID（如 chapter_001）
            
        Returns:
            章节序号，提取失败返回 None
        """
        match = re.search(r'chapter_(\d+)', chapter_id)
        return int(match.group(1)) if match else None
