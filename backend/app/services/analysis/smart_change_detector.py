"""
智能变更检测器

类比 Cursor 的代码变更检测，但针对小说章节内容的特性进行优化。

核心思想：
1. 快速哈希检测（Cursor 风格）
2. 变更程度分析
3. 智能索引策略
4. 段落级增量更新
"""

import hashlib
import difflib
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class ChangeAnalysis:
    """变更分析结果"""
    change_ratio: float  # 变更比例 0-1
    change_type: str  # minor, moderate, major
    changed_paragraphs: List[int]  # 变更的段落索引
    added_lines: int
    deleted_lines: int
    modified_lines: int
    semantic_impact: Optional[str] = None  # 语义影响（需要 LLM）


class SmartChangeDetector:
    """
    智能变更检测器
    
    类比 Cursor 的代码变更检测：
    - Cursor: 使用 AST diff 检测代码变更
    - 我们: 使用段落 diff + 语义分析检测内容变更
    """
    
    def __init__(self):
        self.paragraph_cache: Dict[str, str] = {}  # chapter_id -> paragraph_hashes
    
    # ==================== 层次1：快速哈希检测（Cursor 风格）====================
    
    def quick_hash_check(self, old_content: str, new_content: str) -> bool:
        """
        快速哈希检测（类比 Cursor 的 Merkle Tree）
        
        Returns:
            True if content changed, False otherwise
        """
        old_hash = hashlib.sha256(old_content.encode()).hexdigest()
        new_hash = hashlib.sha256(new_content.encode()).hexdigest()
        
        return old_hash != new_hash
    
    # ==================== 层次2：变更程度分析 ====================
    
    def analyze_change(
        self,
        old_content: str,
        new_content: str
    ) -> ChangeAnalysis:
        """
        分析变更程度（类比 git diff）
        
        类似于 Cursor 的 AST diff，但针对自然语言
        """
        # 1. 按行分割
        old_lines = old_content.splitlines()
        new_lines = new_content.splitlines()
        
        # 2. 计算 diff
        diff = list(difflib.unified_diff(old_lines, new_lines, lineterm=''))
        
        # 3. 统计变更
        added = sum(1 for line in diff if line.startswith('+') and not line.startswith('+++'))
        deleted = sum(1 for line in diff if line.startswith('-') and not line.startswith('---'))
        
        total_lines = max(len(old_lines), len(new_lines))
        change_ratio = (added + deleted) / max(total_lines, 1)
        
        # 4. 分类变更类型
        if change_ratio < 0.1:
            change_type = "minor"  # 小改动：修正错别字、调整措辞
        elif change_ratio < 0.5:
            change_type = "moderate"  # 中等改动：修改段落、调整情节
        else:
            change_type = "major"  # 大改动：重写章节
        
        # 5. 找出变更的段落
        changed_paragraphs = self._find_changed_paragraphs(old_content, new_content)
        
        return ChangeAnalysis(
            change_ratio=change_ratio,
            change_type=change_type,
            changed_paragraphs=changed_paragraphs,
            added_lines=added,
            deleted_lines=deleted,
            modified_lines=min(added, deleted)
        )
    
    def _find_changed_paragraphs(
        self,
        old_content: str,
        new_content: str
    ) -> List[int]:
        """
        找出变更的段落（类比 Cursor 的函数级变更检测）
        """
        old_paragraphs = self._split_paragraphs(old_content)
        new_paragraphs = self._split_paragraphs(new_content)
        
        changed_indices = []
        
        # 使用 SequenceMatcher 找出变更的段落
        matcher = difflib.SequenceMatcher(None, old_paragraphs, new_paragraphs)
        
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag in ('replace', 'delete', 'insert'):
                # 记录新版本中变更的段落索引
                changed_indices.extend(range(j1, j2))
        
        return changed_indices
    
    def _split_paragraphs(self, content: str) -> List[str]:
        """
        分割段落
        
        类比 Cursor 的 AST 解析，将代码分割成函数
        我们将章节分割成段落
        """
        # 按空行分割段落
        paragraphs = []
        current_para = []
        
        for line in content.splitlines():
            line = line.strip()
            if line:
                current_para.append(line)
            elif current_para:
                paragraphs.append('\n'.join(current_para))
                current_para = []
        
        if current_para:
            paragraphs.append('\n'.join(current_para))
        
        return paragraphs
    
    # ==================== 层次3：智能索引策略 ====================
    
    async def get_index_strategy(
        self,
        change_analysis: ChangeAnalysis
    ) -> Dict[str, bool]:
        """
        根据变更程度决定索引策略
        
        类比 Cursor 的增量索引策略
        """
        strategy = {
            "update_hash": True,  # 总是更新哈希
            "update_vector": False,  # 是否更新向量索引
            "update_structure": False,  # 是否更新结构索引
            "deep_analyze": False,  # 是否触发深度分析
            "incremental_analyze": False,  # 是否增量分析
        }
        
        if change_analysis.change_type == "minor":
            # 小改动：只更新向量索引
            strategy["update_vector"] = True
            logger.info("📝 小改动策略：只更新向量索引")
        
        elif change_analysis.change_type == "moderate":
            # 中等改动：更新索引 + 增量分析
            strategy["update_vector"] = True
            strategy["update_structure"] = True
            strategy["incremental_analyze"] = True
            logger.info("🔄 中等改动策略：更新索引 + 增量分析变更段落")
        
        else:  # major
            # 大改动：完整重新分析
            strategy["update_vector"] = True
            strategy["update_structure"] = True
            strategy["deep_analyze"] = True
            logger.info("🔥 大改动策略：完整重新分析")
        
        return strategy
    
    # ==================== 层次4：段落级缓存（类比 Cursor 的函数缓存）====================
    
    def cache_paragraph_hashes(
        self,
        chapter_id: str,
        content: str
    ) -> List[str]:
        """
        缓存段落哈希（类比 Cursor 的函数哈希缓存）
        
        这样可以快速检测哪些段落变更了
        """
        paragraphs = self._split_paragraphs(content)
        hashes = [
            hashlib.sha256(para.encode()).hexdigest()
            for para in paragraphs
        ]
        
        # 缓存
        self.paragraph_cache[chapter_id] = ','.join(hashes)
        
        return hashes
    
    def get_changed_paragraph_indices(
        self,
        chapter_id: str,
        new_content: str
    ) -> List[int]:
        """
        获取变更的段落索引（类比 Cursor 的函数级变更检测）
        """
        # 获取旧的段落哈希
        old_hashes_str = self.paragraph_cache.get(chapter_id, '')
        old_hashes = old_hashes_str.split(',') if old_hashes_str else []
        
        # 计算新的段落哈希
        new_paragraphs = self._split_paragraphs(new_content)
        new_hashes = [
            hashlib.sha256(para.encode()).hexdigest()
            for para in new_paragraphs
        ]
        
        # 找出变更的段落
        changed_indices = []
        for i, (old_hash, new_hash) in enumerate(zip(old_hashes, new_hashes)):
            if old_hash != new_hash:
                changed_indices.append(i)
        
        # 处理新增的段落
        if len(new_hashes) > len(old_hashes):
            changed_indices.extend(range(len(old_hashes), len(new_hashes)))
        
        return changed_indices
    
    # ==================== 完整流程 ====================
    
    async def detect_and_plan(
        self,
        chapter_id: str,
        old_content: str,
        new_content: str
    ) -> Tuple[ChangeAnalysis, Dict[str, bool]]:
        """
        检测变更并规划索引策略
        
        完整流程：
        1. 快速哈希检测（Cursor 风格）
        2. 变更程度分析
        3. 智能索引策略
        4. 段落级缓存更新
        
        Returns:
            (变更分析, 索引策略)
        """
        # 1. 快速检测
        if not self.quick_hash_check(old_content, new_content):
            logger.info(f"✅ 章节 {chapter_id} 内容未变更，跳过索引")
            return None, {"update_hash": False}
        
        # 2. 分析变更
        change_analysis = self.analyze_change(old_content, new_content)
        
        logger.info(
            f"📊 章节 {chapter_id} 变更分析:\n"
            f"   变更比例: {change_analysis.change_ratio:.2%}\n"
            f"   变更类型: {change_analysis.change_type}\n"
            f"   新增行数: {change_analysis.added_lines}\n"
            f"   删除行数: {change_analysis.deleted_lines}\n"
            f"   变更段落: {len(change_analysis.changed_paragraphs)} 个"
        )
        
        # 3. 规划策略
        strategy = await self.get_index_strategy(change_analysis)
        
        # 4. 更新段落缓存
        self.cache_paragraph_hashes(chapter_id, new_content)
        
        return change_analysis, strategy


# ==================== 全局实例 ====================

_smart_change_detector: Optional[SmartChangeDetector] = None


def get_smart_change_detector() -> SmartChangeDetector:
    """获取智能变更检测器实例"""
    global _smart_change_detector
    
    if _smart_change_detector is None:
        _smart_change_detector = SmartChangeDetector()
    
    return _smart_change_detector
