"""世界观文件读取器 - 纯IO，无业务逻辑"""

from pathlib import Path
from typing import Optional, List, Dict
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class WorldbuildingReader:
    """世界观文件读取器
    
    职责：
    - 读取世界观设定文件
    - 列出所有世界观文件
    - 不包含任何业务逻辑
    """
    
    @staticmethod
    def read_worldbuilding(project_path: Path, file_name: str) -> Optional[str]:
        """读取世界观文件内容
        
        Args:
            project_path: 项目路径
            file_name: 文件名（如 character_settings.md）
            
        Returns:
            文件内容，不存在返回 None
        """
        worldbuilding_file = project_path / "worldbuilding" / file_name
        
        if not worldbuilding_file.exists():
            logger.warning(f"世界观文件不存在: {worldbuilding_file}")
            return None
        
        try:
            with open(worldbuilding_file, 'r', encoding='utf-8') as f:
                content = f.read()
            logger.debug(f"读取世界观文件: {worldbuilding_file.name}, 大小: {len(content)} 字符")
            return content
        except Exception as e:
            logger.error(f"读取世界观文件失败: {e}")
            return None
    
    @staticmethod
    def list_worldbuilding_files(project_path: Path) -> List[Dict]:
        """列出所有世界观文件
        
        Args:
            project_path: 项目路径
            
        Returns:
            [{\"file_name\": \"xxx.md\", \"path\": Path, \"size\": 1234}, ...]
        """
        worldbuilding_dir = project_path / "worldbuilding"
        if not worldbuilding_dir.exists():
            logger.warning(f"世界观目录不存在: {worldbuilding_dir}")
            return []
        
        files = []
        for file in sorted(worldbuilding_dir.glob("*.md")):
            files.append({
                "file_name": file.name,
                "path": file,
                "size": file.stat().st_size
            })
        
        logger.debug(f"找到 {len(files)} 个世界观文件")
        return files
    
    @staticmethod
    def extract_title(content: str) -> str:
        """从内容中提取标题
        
        Args:
            content: 文件内容
            
        Returns:
            标题
        """
        if not content:
            return "未知设定"
        
        first_line = content.split('\n')[0]
        if first_line.startswith('# '):
            return first_line[2:].strip()
        return "未知设定"
