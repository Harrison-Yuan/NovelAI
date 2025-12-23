"""
完整的章节拆分逻辑适配器
从原始的 NovelProjectImporter 提取核心拆分算法，适配本地文件系统
保留所有原始功能，不阉割任何逻辑
"""

import asyncio
from typing import Dict, List, Any
from pathlib import Path

from app.core.logging_config import get_logger
from app.services.project.novel_splitter import NovelProjectImporter

logger = get_logger(__name__)


class NovelSplitterAdapter:
    """
    完整章节拆分适配器
    
    功能：
    - 使用原始的 NovelProjectImporter 的完整拆分算法
    - 适配本地文件系统（不依赖数据库）
    - 保留所有原始功能：
      * 智能章节识别
      * 分桶处理
      * 并行拆分
      * 质量验证
      * 自动修复
    """
    
    def __init__(self):
        # 创建一个假的 db session，因为我们只使用拆分逻辑，不使用数据库功能
        self.importer = NovelProjectImporter(db=None)
    
    async def split_content(
        self,
        content: str,
        options: Dict[str, Any] = None
    ) -> List[Dict[str, Any]]:
        """
        使用完整的原始拆分算法
        
        Args:
            content: 文本内容
            options: 拆分选项（可选）
                - target_chapter_length: 目标章节长度（默认3000）
                - min_chapter_length: 最小章节长度（默认1000）
                - auto_extract_characters: 是否自动提取角色（默认False）
                - auto_extract_conflicts: 是否自动识别矛盾（默认False）
        
        Returns:
            章节列表，每个章节包含 title 和 content
        """
        options = options or {}
        
        logger.info("📖 使用完整的原始拆分算法...")
        logger.info(f"   文本总长度: {len(content)} 字")
        
        try:
            # 调用原始的智能分章算法
            split_result = await self.importer._smart_chapter_split(content, options)
            
            # 提取章节数据
            chapters = []
            for volume_data in split_result.get("volumes", []):
                for chapter_data in volume_data.get("chapters", []):
                    chapters.append({
                        "title": chapter_data["title"],
                        "content": chapter_data["content"],
                        "length": len(chapter_data["content"])
                    })
            
            logger.info(f"✅ 拆分完成：共 {len(chapters)} 个章节")
            return chapters
            
        except Exception as e:
            logger.error(f"❌ 拆分失败: {e}", exc_info=True)
            raise


def split_novel_content(
    content: str,
    target_chapter_length: int = 3000,
    min_chapter_length: int = 1000,
    auto_extract_characters: bool = False,
    auto_extract_conflicts: bool = False
) -> List[Dict[str, Any]]:
    """
    同步接口：拆分小说内容
    
    Args:
        content: 文本内容
        target_chapter_length: 目标章节长度
        min_chapter_length: 最小章节长度
        auto_extract_characters: 是否自动提取角色
        auto_extract_conflicts: 是否自动识别矛盾
    
    Returns:
        章节列表
    """
    adapter = NovelSplitterAdapter()
    
    options = {
        "target_chapter_length": target_chapter_length,
        "min_chapter_length": min_chapter_length,
        "auto_extract_characters": auto_extract_characters,
        "auto_extract_conflicts": auto_extract_conflicts
    }
    
    # 运行异步拆分
    # 由于FastAPI使用uvloop，我们需要在新线程中运行asyncio
    import threading
    
    result = None
    error = None
    
    def run_in_thread():
        nonlocal result, error
        try:
            # 在新线程中创建新的事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result = loop.run_until_complete(adapter.split_content(content, options))
            finally:
                loop.close()
        except Exception as e:
            error = e
    
    # 在新线程中运行
    thread = threading.Thread(target=run_in_thread)
    thread.start()
    thread.join()
    
    if error:
        raise error
    
    return result
