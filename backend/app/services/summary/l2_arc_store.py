"""
L2 剧情弧存储（JSON 文件）

保存 L2 剧情弧数据到统一存储目录
"""

import json
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime
import logging

from app.services.summary.storage_config import StorageConfig

logger = logging.getLogger(__name__)


class L2ArcStore:
    """L2 剧情弧存储（JSON 文件）"""
    
    def __init__(self, project_path: Path):
        """
        初始化 L2 剧情弧存储
        
        Args:
            project_path: 本地项目路径
        """
        self.project_path = project_path
        self.arcs_dir = StorageConfig.get_l2_arcs_dir(project_path)
        
        logger.info(f"✅ L2 剧情弧存储初始化: {self.arcs_dir}")
    
    def _get_arc_file(self, arc_id: str) -> Path:
        """获取剧情弧文件路径"""
        return self.arcs_dir / f"{arc_id}.json"
    
    def save_l2(self, l2_data: Dict):
        """保存 L2 剧情弧数据"""
        try:
            arc_id = l2_data.get("arc_id", "unknown")
            filepath = self._get_arc_file(arc_id)
            
            # 添加时间戳
            if "created_at" not in l2_data:
                l2_data["created_at"] = datetime.now().isoformat()
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(l2_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"✅ L2 剧情弧保存成功: {arc_id}")
            
        except Exception as e:
            logger.error(f"❌ L2 剧情弧保存失败: {e}", exc_info=True)
            raise
    
    def get_l2(self, arc_id: str) -> Optional[Dict]:
        """获取 L2 剧情弧数据"""
        filepath = self._get_arc_file(arc_id)
        
        if not filepath.exists():
            return None
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"❌ 读取 L2 剧情弧失败: {arc_id}, 错误: {e}")
            return None
    
    def get_all_l2(self) -> List[Dict]:
        """获取所有 L2 剧情弧"""
        try:
            arcs = []
            for filepath in sorted(self.arcs_dir.glob("arc_*.json")):
                with open(filepath, 'r', encoding='utf-8') as f:
                    arc_data = json.load(f)
                    arcs.append(arc_data)
            
            logger.info(f"📚 读取了 {len(arcs)} 个 L2 剧情弧")
            return arcs
            
        except Exception as e:
            logger.error(f"❌ 读取 L2 列表失败: {e}")
            return []
    
    def get_indexed_count(self) -> int:
        """获取已索引的剧情弧数量"""
        return len(list(self.arcs_dir.glob("arc_*.json")))
