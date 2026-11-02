"""
L1 索引存储（JSON 文件）

保存 L1 索引数据到统一存储目录
"""

import json
from pathlib import Path
from typing import Dict, Optional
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
        """章节索引文件路径。定位规则只有一处：StorageConfig.get_l1_index_file。"""
        return StorageConfig.get_l1_index_file(self.project_path, chapter_id)
    
    def save_l1(self, l1_data: Dict):
        """
        保存 L1 数据为 JSON 文件
        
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
    
    def get_indexed_count(self) -> int:
        """已索引的**章节**数量 —— 数的是在册章的 L1，不是目录里的文件数。

        ⚠️ 这一条是本轮补上的（我上一轮写"五处 glob"时把它漏了，因为**凭记忆列了清单**：
        `git show HEAD` 数出来是 **6 条 `glob("chapter_*.json")` 分布在 5 个文件里**，
        而这个文件一个就占两条；我列的那五处里"覆盖度"其实**不在其中**
        （它当时正向按章节查文件存在与否，根本不 glob），真正在数的这一处反倒没列进来。
        ⇒ 清单要从产地数，不许背。

        为什么这里必须按册面数而不是数文件：这个数是**侧栏"L1 进度"与"是否已建过索引"的分子**。
        实测作者真书只登记了 1 章（`chapters.json=[9]`）而目录里有 2 份 L1
        （`chapter_00007.json` 是删章没清干净的残留）—— 数文件会得到 2，
        于是"1 章的书已索引 2 章"，而 `global_index.py:170` 那句 `> 0` 会把一本**空的**书
        报成 `status="completed"`。**残留不是章节。**
        """
        from app.services.summary.l1_coverage import classify_orphans, live_l1_files

        live, orphans = live_l1_files(self.project_path)
        count = len(live)
        # 分"残留 / ghost"两种说：前者会被开书对账自动清，后者那一章作者还认着，
        # 混成一句"已不在书里"就把一次文件失踪说成一次删除（产地见 classify_orphans）
        residue, ghost = classify_orphans(self.project_path, orphans)

        logger.info(
            f"📊 L1 索引统计: 目录={self.index_dir}, 在册={count}, "
            f"残留={len(residue)}, ghost={len(ghost)}"
        )
        if residue:
            # 说得出"有几个残留"却没说**是哪几章**，作者与模型都无从下手，所以报编号
            logger.warning(
                f"⚠️  {len(residue)} 份 L1 对应的章节已不在书里（不计入进度，开书时自动清）: "
                f"{[o['file'] for o in residue]}"
            )
        if ghost:
            logger.warning(
                f"⚠️  {len(ghost)} 份 L1 的章节仍在清单上、只是正文文件不见了"
                f"（不计入进度，但**不会被清掉**）: {[o['file'] for o in ghost]}"
            )
        if count == 0:
            logger.warning(f"⚠️  在册章节的索引为空或目录不存在: {self.index_dir}")

        return count
    
    def delete_l1(self, chapter_id: str):
        """删除 L1 数据"""
        filepath = self._get_chapter_file(chapter_id)
        
        if filepath.exists():
            filepath.unlink()
            logger.info(f"🗑️  已删除 L1 数据: {chapter_id}")
