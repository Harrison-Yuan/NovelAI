"""L1索引读取器 - 纯IO，无业务逻辑"""

from pathlib import Path
from typing import Optional, Dict
import json
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class L1IndexReader:
    """L1索引读取器
    
    职责：
    - 读取L1索引JSON文件
    - 不包含任何业务逻辑
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        self.index_dir = project_path / ".novelai" / "l1_index"
    
    def read_l1(self, chapter_id: str) -> Optional[Dict]:
        """读取L1索引数据
        
        Args:
            chapter_id: 章节ID（如 chapter_001 或 kXRYra）
            
        Returns:
            L1索引数据字典，不存在返回 None
        """
        # 移除可能的 .md 后缀
        if chapter_id.endswith('.md'):
            chapter_id = chapter_id[:-3]
        
        index_file = self.index_dir / f"{chapter_id}.json"
        
        if not index_file.exists():
            logger.debug(f"L1索引文件不存在: {index_file.name}")
            return None
        
        try:
            with open(index_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            logger.debug(f"读取L1索引: {index_file.name}")
            return data
        except Exception as e:
            logger.error(f"读取L1索引失败: {e}")
            return None
    
    def exists(self, chapter_id: str) -> bool:
        """检查L1索引是否存在
        
        Args:
            chapter_id: 章节ID
            
        Returns:
            是否存在
        """
        if chapter_id.endswith('.md'):
            chapter_id = chapter_id[:-3]
        
        index_file = self.index_dir / f"{chapter_id}.json"
        return index_file.exists()
