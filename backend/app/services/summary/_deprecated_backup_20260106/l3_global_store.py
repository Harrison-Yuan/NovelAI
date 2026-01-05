"""
L3 全局大纲存储（JSON 文件）

保存 L3 全局大纲数据到统一存储目录
"""

import json
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime
import logging

from app.services.summary.storage_config import StorageConfig

logger = logging.getLogger(__name__)


class L3GlobalStore:
    """L3 全局大纲存储（JSON 文件）"""
    
    def __init__(self, project_path: Path):
        """
        初始化 L3 全局大纲存储
        
        Args:
            project_path: 本地项目路径
        """
        self.project_path = project_path
        self.global_dir = StorageConfig.get_l3_global_dir(project_path)
        self.global_file = self.global_dir / "global_outline.json"
        
        logger.info(f"✅ L3 全局大纲存储初始化: {self.global_dir}")
    
    def save_l3(self, l3_data: Dict):
        """保存 L3 全局大纲数据"""
        try:
            # 添加时间戳
            l3_data["updated_at"] = datetime.now().isoformat()
            
            with open(self.global_file, 'w', encoding='utf-8') as f:
                json.dump(l3_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"✅ L3 全局大纲保存成功")
            
        except Exception as e:
            logger.error(f"❌ L3 全局大纲保存失败: {e}", exc_info=True)
            raise
    
    def get_l3(self) -> Optional[Dict]:
        """获取 L3 全局大纲数据"""
        if not self.global_file.exists():
            return None
        
        try:
            with open(self.global_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"❌ 读取 L3 全局大纲失败: {e}")
            return None
    
    def exists(self) -> bool:
        """检查 L3 全局大纲是否存在"""
        return self.global_file.exists()
