"""章节文件读取器 - 纯IO，无业务逻辑"""

from pathlib import Path
from typing import Optional, Dict, List
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ChapterFileReader:
    """章节文件读取器
    
    职责：
    - 读取章节文件内容
    - 列出所有章节文件
    - 不包含任何业务逻辑
    """
    
    @staticmethod
    def read_chapter(project_path: Path, chapter_id: str) -> Optional[str]:
        """读取章节文件内容
        
        Args:
            project_path: 项目路径
            chapter_id: 章节ID（如 chapter_001 或 chapter_001_标题）
            
        Returns:
            章节内容（Markdown格式），不存在返回 None
        """
        chapters_dir = project_path / "chapters"
        
        # 移除 .md 后缀（如果有）
        if chapter_id.endswith('.md'):
            chapter_id = chapter_id[:-3]
        
        # 方法1：精确匹配
        exact_file = chapters_dir / f"{chapter_id}.md"
        if exact_file.exists():
            try:
                with open(exact_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                logger.debug(f"读取章节文件（精确匹配）: {exact_file.name}, 大小: {len(content)} 字符")
                return content
            except Exception as e:
                logger.error(f"读取章节文件失败: {e}")
                return None
        
        # 方法2：模糊匹配（支持 chapter_004_标题.md 格式）
        # 匹配 chapter_004*.md 或 chapter_004_*.md
        pattern = f"{chapter_id}*.md"
        matching_files = list(chapters_dir.glob(pattern))
        
        if matching_files:
            # 如果有多个匹配，选择第一个
            chapter_file = matching_files[0]
            try:
                with open(chapter_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                logger.debug(f"读取章节文件（模糊匹配）: {chapter_file.name}, 大小: {len(content)} 字符")
                return content
            except Exception as e:
                logger.error(f"读取章节文件失败: {e}")
                return None
        
        # 都没找到
        logger.warning(f"章节文件不存在: {chapter_id} (尝试了精确匹配和模糊匹配)")
        return None
    
    @staticmethod
    def list_chapters(project_path: Path) -> List[Dict]:
        """列出所有章节文件
        
        Args:
            project_path: 项目路径
            
        Returns:
            [{"chapter_id": "chapter_001", "order": 1, "path": Path, "size": 1234}, ...]
        """
        chapters_dir = project_path / "chapters"
        if not chapters_dir.exists():
            logger.warning(f"章节目录不存在: {chapters_dir}")
            return []
        
        chapters = []
        for file in sorted(chapters_dir.glob("chapter_*.md")):
            chapter_id = file.stem  # 不带 .md 后缀
            
            # 从 chapter_id 中提取序号
            # 支持格式: chapter_001, chapter_001_标题
            order = None
            try:
                # 分割 chapter_id，获取数字部分
                parts = chapter_id.split("_")
                if len(parts) >= 2:
                    order = int(parts[1])
            except (ValueError, IndexError):
                logger.warning(f"无法从章节ID提取序号: {chapter_id}")
                order = 0  # 默认值
            
            chapters.append({
                "chapter_id": chapter_id,
                "order": order,
                "path": file,
                "size": file.stat().st_size
            })
        
        logger.debug(f"找到 {len(chapters)} 个章节文件")
        return chapters
    
    @staticmethod
    def extract_title(content: str) -> str:
        """从内容中提取标题
        
        Args:
            content: 章节内容
            
        Returns:
            章节标题
        """
        if not content:
            return "未知章节"
        
        first_line = content.split('\n')[0]
        if first_line.startswith('# '):
            return first_line[2:].strip()
        return "未知章节"
