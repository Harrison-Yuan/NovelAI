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
    
    def get_l2_status(self, arc_id: str) -> Dict:
        """
        获取 L2 提取状态
        
        Args:
            arc_id: 剧情弧 ID（如 arc_001）
            
        Returns:
            {
                "arc_exists": bool,  # L2 最终结果是否存在
                "raw_data_exists": bool,  # 原始数据是否存在
                "markdown_exists": bool,  # Markdown 是否存在
                "needs_extraction": bool  # 是否需要提取
            }
        """
        arc_file = self._get_arc_file(arc_id)
        raw_file = StorageConfig.get_l2_raw_data_dir(self.project_path) / f"{arc_id}_raw.json"
        md_file = StorageConfig.get_l2_markdown_dir(self.project_path) / f"{arc_id}.md"
        
        arc_exists = arc_file.exists()
        raw_exists = raw_file.exists()
        md_exists = md_file.exists()
        
        return {
            "arc_exists": arc_exists,
            "raw_data_exists": raw_exists,
            "markdown_exists": md_exists,
            "needs_extraction": not arc_exists
        }
    
    def get_all_l2_status(self, total_chapters: int, arc_size: int = 10) -> Dict:
        """
        获取所有 L2 的提取状态统计
        
        Args:
            total_chapters: 总章节数
            arc_size: 每个剧情弧的章节数（默认 10）
            
        Returns:
            {
                "total_arcs": int,  # 应该有的剧情弧总数
                "extracted_arcs": int,  # 已提取的剧情弧数
                "missing_arcs": List[str],  # 缺失的剧情弧 ID 列表
                "progress": float  # 提取进度（0.0-1.0）
            }
        """
        # 计算应该有多少个剧情弧
        total_arcs = (total_chapters + arc_size - 1) // arc_size
        
        # 检查每个剧情弧的状态
        extracted_arcs = []
        missing_arcs = []
        
        for i in range(total_arcs):
            arc_id = f"arc_{i + 1:03d}"
            status = self.get_l2_status(arc_id)
            
            if status["arc_exists"]:
                extracted_arcs.append(arc_id)
            else:
                missing_arcs.append(arc_id)
        
        progress = len(extracted_arcs) / total_arcs if total_arcs > 0 else 0.0
        
        return {
            "total_arcs": total_arcs,
            "extracted_arcs": len(extracted_arcs),
            "missing_arcs": missing_arcs,
            "progress": progress
        }
