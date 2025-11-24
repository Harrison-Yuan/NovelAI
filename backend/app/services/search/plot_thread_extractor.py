"""
情节线提取器 - 从章节内容自动提取情节线索引
"""

from typing import Dict, List, Any, Set
from collections import defaultdict
import re

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class PlotThreadExtractor:
    """情节线提取器"""
    
    # 情节线类型关键词映射
    THREAD_KEYWORDS = {
        "复仇线": ["复仇", "报仇", "仇恨", "仇人", "血仇"],
        "感情线": ["爱情", "恋人", "喜欢", "爱慕", "情感", "婚约"],
        "成长线": ["突破", "修炼", "进阶", "提升", "成长", "变强"],
        "探索线": ["探索", "寻找", "发现", "秘密", "宝藏", "遗迹"],
        "权谋线": ["阴谋", "权力", "争夺", "斗争", "联盟", "背叛"],
        "战斗线": ["战斗", "对决", "交手", "厮杀", "大战", "比试"],
        "救赎线": ["救赎", "赎罪", "弥补", "后悔", "改过"],
        "家族线": ["家族", "宗族", "血脉", "传承", "祖先"]
    }
    
    def extract_from_chapters(
        self,
        chapter_indexes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        从章节索引中提取情节线
        
        策略：
        1. 关键词聚类：相同关键词的章节归为一条线
        2. 连续性分析：连续出现的主题
        3. 角色关联：同一角色连续出现
        """
        threads = []
        
        # 策略1: 关键词聚类
        keyword_threads = self._extract_by_keywords(chapter_indexes)
        threads.extend(keyword_threads)
        
        # 策略2: 角色连续性
        character_threads = self._extract_by_characters(chapter_indexes)
        threads.extend(character_threads)
        
        # 策略3: 事件关联
        event_threads = self._extract_by_events(chapter_indexes)
        threads.extend(event_threads)
        
        return threads
    
    def _extract_by_keywords(
        self,
        chapter_indexes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """基于关键词聚类提取情节线"""
        thread_chapters = defaultdict(list)
        
        for ch_idx in chapter_indexes:
            title = ch_idx.get('title', '')
            analysis = ch_idx.get('analysis', {})
            keywords = analysis.get('keywords', [])
            
            # 匹配情节线类型
            for thread_type, type_keywords in self.THREAD_KEYWORDS.items():
                if any(kw in title or kw in keywords for kw in type_keywords):
                    thread_chapters[thread_type].append({
                        'chapter_id': ch_idx['chapter_id'],
                        'order': ch_idx['order'],
                        'title': title
                    })
        
        # 构建情节线索引
        threads = []
        for thread_type, chapters in thread_chapters.items():
            if len(chapters) >= 3:  # 至少3个章节才算一条线
                threads.append({
                    'thread_id': f'keyword_{thread_type}',
                    'thread_name': thread_type,
                    'thread_type': thread_type,
                    'summary': f'{thread_type}的发展',
                    'key_chapters': [ch['chapter_id'] for ch in chapters],
                    'progression': self._analyze_progression(chapters),
                    'total_chapters': len(chapters),
                    'status': 'active'
                })
        
        return threads
    
    def _extract_by_characters(
        self,
        chapter_indexes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """基于角色连续出现提取情节线"""
        character_appearances = defaultdict(list)
        
        for ch_idx in chapter_indexes:
            analysis = ch_idx.get('analysis', {})
            characters = analysis.get('characters', [])
            
            for char_name in characters:
                character_appearances[char_name].append({
                    'chapter_id': ch_idx['chapter_id'],
                    'order': ch_idx['order'],
                    'title': ch_idx.get('title', '')
                })
        
        # 构建角色情节线
        threads = []
        for char_name, chapters in character_appearances.items():
            if len(chapters) >= 5:  # 至少5次出场
                threads.append({
                    'thread_id': f'character_{char_name}',
                    'thread_name': f'{char_name}的故事线',
                    'thread_type': '角色线',
                    'summary': f'{char_name}在作品中的活动',
                    'key_chapters': [ch['chapter_id'] for ch in chapters],
                    'involved_characters': [char_name],
                    'total_chapters': len(chapters),
                    'status': 'active'
                })
        
        return threads[:5]  # 最多5条角色线
    
    def _extract_by_events(
        self,
        chapter_indexes: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """基于事件关联提取情节线"""
        event_clusters = defaultdict(list)
        
        for ch_idx in chapter_indexes:
            analysis = ch_idx.get('analysis', {})
            events = analysis.get('events', [])
            
            for event in events:
                # 提取事件关键词
                event_key = self._extract_event_key(event)
                if event_key:
                    event_clusters[event_key].append({
                        'chapter_id': ch_idx['chapter_id'],
                        'order': ch_idx['order'],
                        'event': event
                    })
        
        # 构建事件情节线
        threads = []
        for event_key, chapters in event_clusters.items():
            if len(chapters) >= 2:  # 至少2个相关章节
                threads.append({
                    'thread_id': f'event_{event_key}',
                    'thread_name': f'{event_key}事件线',
                    'thread_type': '事件线',
                    'summary': f'围绕{event_key}的事件发展',
                    'key_chapters': [ch['chapter_id'] for ch in chapters],
                    'total_chapters': len(chapters),
                    'status': 'active'
                })
        
        return threads[:3]  # 最多3条事件线
    
    def _analyze_progression(self, chapters: List[Dict]) -> List[Dict]:
        """分析情节线的发展阶段"""
        if not chapters:
            return []
        
        total = len(chapters)
        progression = []
        
        # 简单的三阶段划分
        stages = [
            ('开始', 0, int(total * 0.3)),
            ('发展', int(total * 0.3), int(total * 0.7)),
            ('高潮/结局', int(total * 0.7), total)
        ]
        
        for stage_name, start, end in stages:
            stage_chapters = chapters[start:end]
            if stage_chapters:
                progression.append({
                    'stage': stage_name,
                    'chapter_ids': [ch['chapter_id'] for ch in stage_chapters],
                    'chapter_count': len(stage_chapters)
                })
        
        return progression
    
    def _extract_event_key(self, event: str) -> str:
        """提取事件关键词"""
        # 提取动词
        action_words = ['发现', '获得', '遇到', '战斗', '突破', '死亡', '觉醒']
        for word in action_words:
            if word in event:
                return word
        return ""
    
    def extract_from_conflict_system(
        self,
        conflict_system: Any
    ) -> List[Dict[str, Any]]:
        """从矛盾体系提取情节线"""
        threads = []
        
        if not conflict_system:
            return threads
        
        # 核心冲突线
        if conflict_system.core_conflict:
            threads.append({
                'thread_id': 'core_conflict',
                'thread_name': '核心冲突线',
                'thread_type': '主线',
                'summary': conflict_system.core_conflict,
                'status': 'active'
            })
        
        # 主线冲突
        for i, conflict in enumerate(conflict_system.main_plot_conflicts or []):
            if isinstance(conflict, dict):
                desc = conflict.get('description', str(conflict))
            else:
                desc = str(conflict)
            
            threads.append({
                'thread_id': f'main_conflict_{i}',
                'thread_name': f'主线冲突{i+1}',
                'thread_type': '主线冲突',
                'summary': desc,
                'status': 'active'
            })
        
        # 情景冲突
        for i, conflict in enumerate(conflict_system.episodic_conflicts or []):
            if isinstance(conflict, dict):
                desc = conflict.get('description', str(conflict))
            else:
                desc = str(conflict)
            
            threads.append({
                'thread_id': f'episodic_{i}',
                'thread_name': f'情景冲突{i+1}',
                'thread_type': '情景冲突',
                'summary': desc,
                'status': 'active'
            })
        
        return threads
