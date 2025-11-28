"""
智能索引更新器

核心功能：
1. 检测内容变更程度
2. 智能决策是否需要重新索引
3. 支持增量更新和全量更新

策略：
- 微小变更（<5%）：跳过索引
- 中等变更（5-30%）：增量更新（只更新变更部分的分析）
- 重大变更（>30%）：全量重新索引
"""

import hashlib
import difflib
from typing import Dict, Any, Optional, Tuple
from datetime import datetime

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class SmartIndexUpdater:
    """
    智能索引更新器
    
    判断逻辑：
    1. 内容哈希对比（快速判断是否有变更）
    2. 文本差异分析（计算变更程度）
    3. 语义变更评估（可选，使用 LLM）
    """
    
    def __init__(self):
        # 变更阈值配置
        self.SKIP_THRESHOLD = 0.05      # 5% 以下跳过
        self.INCREMENTAL_THRESHOLD = 0.30  # 30% 以下增量更新
        # 超过 30% 全量重新索引
    
    def should_reindex(
        self,
        old_content: str,
        new_content: str,
        old_metadata: Optional[Dict[str, Any]] = None
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """
        判断是否需要重新索引
        
        Args:
            old_content: 旧内容
            new_content: 新内容
            old_metadata: 旧的元数据（包含之前的分析结果）
        
        Returns:
            (是否需要索引, 更新策略, 变更信息)
            更新策略: 'skip' | 'incremental' | 'full'
        """
        # 1. 快速哈希对比
        old_hash = self._compute_hash(old_content)
        new_hash = self._compute_hash(new_content)
        
        if old_hash == new_hash:
            return False, 'skip', {'reason': '内容未变更', 'change_ratio': 0.0}
        
        # 2. 计算变更程度
        change_info = self._analyze_content_change(old_content, new_content)
        change_ratio = change_info['change_ratio']
        
        # 3. 决策
        if change_ratio < self.SKIP_THRESHOLD:
            # 微小变更，跳过
            return False, 'skip', {
                'reason': f'变更过小（{change_ratio:.1%}），跳过索引',
                **change_info
            }
        
        elif change_ratio < self.INCREMENTAL_THRESHOLD:
            # 中等变更，增量更新
            return True, 'incremental', {
                'reason': f'中等变更（{change_ratio:.1%}），增量更新',
                **change_info
            }
        
        else:
            # 重大变更，全量重新索引
            return True, 'full', {
                'reason': f'重大变更（{change_ratio:.1%}），全量重新索引',
                **change_info
            }
    
    def _compute_hash(self, content: str) -> str:
        """计算内容哈希"""
        return hashlib.sha256(content.encode()).hexdigest()
    
    def _analyze_content_change(
        self,
        old_content: str,
        new_content: str
    ) -> Dict[str, Any]:
        """
        分析内容变更
        
        Returns:
            {
                'change_ratio': 0.15,  # 变更比例
                'added_chars': 100,    # 新增字符数
                'deleted_chars': 50,   # 删除字符数
                'changed_lines': 5,    # 变更行数
                'total_lines': 100,    # 总行数
                'change_type': 'minor' # 变更类型
            }
        """
        # 1. 基础统计
        old_len = len(old_content)
        new_len = len(new_content)
        len_diff = abs(new_len - old_len)
        
        # 2. 行级别差异分析
        old_lines = old_content.splitlines()
        new_lines = new_content.splitlines()
        
        diff = list(difflib.unified_diff(old_lines, new_lines, lineterm=''))
        
        # 统计变更行数（排除 diff 标记行）
        changed_lines = sum(1 for line in diff if line.startswith(('+', '-')) and not line.startswith(('+++', '---')))
        total_lines = max(len(old_lines), len(new_lines))
        
        # 3. 字符级别差异
        matcher = difflib.SequenceMatcher(None, old_content, new_content)
        
        added_chars = 0
        deleted_chars = 0
        
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == 'insert':
                added_chars += (j2 - j1)
            elif tag == 'delete':
                deleted_chars += (i2 - i1)
            elif tag == 'replace':
                deleted_chars += (i2 - i1)
                added_chars += (j2 - j1)
        
        # 4. 计算变更比例
        # 使用多种指标综合评估
        len_change_ratio = len_diff / max(old_len, 1)
        line_change_ratio = changed_lines / max(total_lines, 1)
        char_change_ratio = (added_chars + deleted_chars) / max(old_len, 1)
        
        # 取最大值作为变更比例（更保守）
        change_ratio = max(len_change_ratio, line_change_ratio, char_change_ratio)
        
        # 5. 判断变更类型
        if change_ratio < 0.05:
            change_type = 'typo'  # 错别字修正
        elif change_ratio < 0.15:
            change_type = 'minor'  # 小幅修改
        elif change_ratio < 0.30:
            change_type = 'moderate'  # 中等修改
        else:
            change_type = 'major'  # 重大修改
        
        return {
            'change_ratio': change_ratio,
            'added_chars': added_chars,
            'deleted_chars': deleted_chars,
            'changed_lines': changed_lines,
            'total_lines': total_lines,
            'change_type': change_type,
            'len_change_ratio': len_change_ratio,
            'line_change_ratio': line_change_ratio,
            'char_change_ratio': char_change_ratio
        }
    
    def detect_semantic_change(
        self,
        old_content: str,
        new_content: str,
        old_analysis: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        检测语义级别的变更（可选，使用 LLM）
        
        判断：
        - 角色是否变化
        - 情节是否变化
        - 关键事件是否变化
        
        Returns:
            {
                'characters_changed': False,
                'plot_changed': True,
                'events_changed': False,
                'should_reindex': True
            }
        """
        # 快速启发式检测（不调用 LLM）
        semantic_changes = {
            'characters_changed': False,
            'plot_changed': False,
            'events_changed': False,
            'should_reindex': False
        }
        
        if not old_analysis:
            # 没有旧分析数据，无法判断语义变更
            semantic_changes['should_reindex'] = True
            return semantic_changes
        
        # 提取关键信息
        old_characters = set(old_analysis.get('characters', []))
        old_keywords = set(old_analysis.get('keywords', []))
        
        # 简单检测：新内容中是否包含旧的关键信息
        new_content_lower = new_content.lower()
        
        # 检测角色是否还在
        characters_present = sum(1 for char in old_characters if char in new_content)
        if characters_present < len(old_characters) * 0.8:  # 80% 的角色消失
            semantic_changes['characters_changed'] = True
            semantic_changes['should_reindex'] = True
        
        # 检测关键词是否还在
        keywords_present = sum(1 for kw in old_keywords if kw in new_content_lower)
        if keywords_present < len(old_keywords) * 0.7:  # 70% 的关键词消失
            semantic_changes['plot_changed'] = True
            semantic_changes['should_reindex'] = True
        
        return semantic_changes
    
    def get_incremental_update_fields(
        self,
        change_info: Dict[str, Any]
    ) -> list[str]:
        """
        根据变更信息，决定需要增量更新的字段
        
        Returns:
            需要重新分析的字段列表
            例如：['summary', 'keywords'] 或 ['characters', 'events']
        """
        change_type = change_info.get('change_type', 'major')
        
        if change_type == 'typo':
            # 错别字修正：只更新摘要
            return ['summary']
        
        elif change_type == 'minor':
            # 小幅修改：更新摘要和关键词
            return ['summary', 'keywords']
        
        elif change_type == 'moderate':
            # 中等修改：更新大部分字段，但保留角色和地点
            return ['summary', 'keywords', 'events', 'dialogue_count', 'scene_count']
        
        else:
            # 重大修改：全量更新
            return ['all']


# 全局单例
_smart_updater: Optional[SmartIndexUpdater] = None


def get_smart_index_updater() -> SmartIndexUpdater:
    """获取智能索引更新器单例"""
    global _smart_updater
    if _smart_updater is None:
        _smart_updater = SmartIndexUpdater()
    return _smart_updater
