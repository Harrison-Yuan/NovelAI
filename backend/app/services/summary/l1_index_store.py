"""
L1 索引存储（JSON 文件）

保存 L1 索引数据到统一存储目录
"""

import json
from pathlib import Path
from typing import Dict, Optional, List
from datetime import datetime
import logging

from app.services.summary.storage_config import StorageConfig

logger = logging.getLogger(__name__)


class L1IndexStore:
    """L1 索引存储（JSON 文件）"""
    
    def __init__(self, project_path: Path):
        """
        初始化 L1 索引存储
        
        Args:
            project_path: 本地项目路径
        """
        self.project_path = project_path
        self.index_dir = StorageConfig.get_l1_index_dir(project_path)
        
        logger.info(f"✅ L1 索引存储初始化: {self.index_dir}")
    
    def _get_chapter_file(self, chapter_id: str) -> Path:
        """获取章节索引文件路径"""
        return self.index_dir / f"{chapter_id}.json"
    
    def save_l1(self, l1_data: Dict):
        """
        保存 L1 数据为 JSON 文件，并同步 registry 缓存
        
        Args:
            l1_data: L1 数据（原子单元格式或优化后的骨架结构）
        """
        try:
            # 🔥 统一新格式：chapter_id 在 metadata 中（存量数据已全部为新格式）
            try:
                chapter_id = l1_data["metadata"]["chapter_id"]
            except (KeyError, TypeError):
                raise ValueError("L1 数据缺少 metadata.chapter_id")
            
            filepath = self._get_chapter_file(chapter_id)
            
            # 添加时间戳
            if "extracted_at" not in l1_data:
                l1_data["extracted_at"] = datetime.now().isoformat()
            
            # 保存为 JSON 文件
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(l1_data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"✅ L1 数据保存成功: {chapter_id}")
            
            # 🔥 清除 registry 缓存，确保后续查询拿到最新数据
            try:
                from app.novel_services.chapter_utils import clear_cache
                clear_cache(self.project_path)
                logger.debug(f"✅ registry 缓存已清除: {chapter_id}")
            except Exception:
                pass

        except Exception as e:
            logger.error(f"❌ L1 数据保存失败: {e}", exc_info=True)
            raise
    
    def needs_reindex(self, chapter_id: str, text_hash: str) -> bool:
        """
        判断章节是否需要重新索引（增量对账）
        
        章节内容变更检测：无索引文件，或已存 L1 的 text_hash 与当前章节
        内容哈希不一致（章节被改写）时，需要重新提取。
        
        Args:
            chapter_id: 章节 ID
            text_hash: 当前章节内容的哈希（与 extract 阶段一致，md5）
            
        Returns:
            True 需要重新索引，False 内容未变可直接复用
        """
        filepath = self._get_chapter_file(chapter_id)
        if not filepath.exists():
            return True
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                stored = json.load(f)
            stored_hash = stored.get("metadata", {}).get("text_hash", "")
            return stored_hash != text_hash
        except Exception as e:
            logger.error(f"❌ L1 读取失败（视为需重建）: {chapter_id}, 错误: {e}")
            return True
    
    def get_l1(self, chapter_id: str) -> Optional[Dict]:
        """获取 L1 数据"""
        filepath = self._get_chapter_file(chapter_id)
        
        if not filepath.exists():
            return None
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"❌ 读取 L1 数据失败: {chapter_id}, 错误: {e}")
            return None
    
    def get_all_l1(self) -> List[Dict]:
        """获取所有 L1 数据"""
        try:
            l1_list = []
            for filepath in sorted(self.index_dir.glob("chapter_*.json")):
                with open(filepath, 'r', encoding='utf-8') as f:
                    l1_data = json.load(f)
                    l1_list.append(l1_data)
            
            logger.info(f"📚 读取了 {len(l1_list)} 个 L1 索引")
            return l1_list
            
        except Exception as e:
            logger.error(f"❌ 读取 L1 列表失败: {e}")
            return []
    
    def get_indexed_count(self) -> int:
        """获取已索引的章节数量"""
        files = list(self.index_dir.glob("chapter_*.json"))
        count = len(files)
        
        # 调试日志
        logger.info(f"📊 L1 索引统计: 目录={self.index_dir}, 文件数={count}")
        if count == 0:
            logger.warning(f"⚠️  索引目录为空或不存在: {self.index_dir}")
            logger.warning(f"   目录是否存在: {self.index_dir.exists()}")
            if self.index_dir.exists():
                all_files = list(self.index_dir.glob("*"))
                logger.warning(f"   目录中的所有文件: {[f.name for f in all_files]}")
        
        return count
    
    def delete_l1(self, chapter_id: str):
        """删除 L1 数据"""
        filepath = self._get_chapter_file(chapter_id)
        
        if filepath.exists():
            filepath.unlink()
            logger.info(f"🗑️  已删除 L1 数据: {chapter_id}")
