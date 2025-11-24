"""
章节内容分析器 - 为小说场景优化的索引增强
生成章节摘要、提取关键信息
"""

import re
from typing import Dict, List, Optional, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class ChapterAnalyzer:
    """章节内容分析器"""
    
    def __init__(self):
        # 常见的人物称呼词
        self.character_indicators = ['说', '道', '问', '答', '想', '看', '听', '感觉']
        
        # 场景转换标记
        self.scene_markers = ['此时', '这时', '突然', '忽然', '接着', '然后', '随后']
        
        # 对话标记
        self.dialogue_markers = ['"', '"', '「', '」', '『', '』']
    
    async def analyze_chapter(
        self,
        title: str,
        content: str,
        word_count: int = None
    ) -> Dict[str, Any]:
        """
        分析章节内容，生成结构化元数据
        
        Returns:
            {
                'summary': str,           # 章节摘要
                'characters': List[str],  # 出现的人物
                'locations': List[str],   # 出现的地点
                'events': List[str],      # 关键事件
                'keywords': List[str],    # 关键词
                'dialogue_count': int,    # 对话数量
                'scene_count': int,       # 场景数量
                'content_type': str       # 内容类型：action/dialogue/description
            }
        """
        try:
            # 1. 生成简单摘要（基于规则）
            summary = self._generate_simple_summary(title, content, word_count)
            
            # 2. 提取人物名称
            characters = self._extract_characters(content)
            
            # 3. 提取地点
            locations = self._extract_locations(content)
            
            # 4. 提取关键事件
            events = self._extract_events(content)
            
            # 5. 提取关键词
            keywords = self._extract_keywords(content)
            
            # 6. 统计对话数量
            dialogue_count = self._count_dialogues(content)
            
            # 7. 统计场景数量
            scene_count = self._count_scenes(content)
            
            # 8. 判断内容类型
            content_type = self._classify_content_type(content, dialogue_count)
            
            return {
                'summary': summary,
                'characters': characters[:5],  # 最多5个主要人物
                'locations': locations[:3],    # 最多3个地点
                'events': events[:3],          # 最多3个事件
                'keywords': keywords[:10],     # 最多10个关键词
                'dialogue_count': dialogue_count,
                'scene_count': scene_count,
                'content_type': content_type
            }
            
        except Exception as e:
            logger.error(f"章节分析失败: {e}")
            return {
                'summary': f"本章节标题为《{title}》，共{word_count or len(content)}字。",
                'characters': [],
                'locations': [],
                'events': [],
                'keywords': [],
                'dialogue_count': 0,
                'scene_count': 1,
                'content_type': 'unknown'
            }
    
    def _generate_simple_summary(self, title: str, content: str, word_count: int = None) -> str:
        """生成简单摘要（基于规则）"""
        try:
            # 获取前200字作为摘要基础
            preview = content[:200].strip()
            
            # 提取第一句话
            first_sentence = re.split('[。！？]', preview)[0]
            
            # 统计对话比例
            dialogue_count = self._count_dialogues(content)
            total_chars = len(content)
            dialogue_ratio = dialogue_count / max(total_chars, 1)
            
            # 构建摘要
            summary_parts = [f"本章节《{title}》"]
            
            if word_count:
                summary_parts.append(f"共{word_count}字")
            
            # 根据内容特点添加描述
            if dialogue_ratio > 0.3:
                summary_parts.append("以对话为主")
            elif '战斗' in content or '攻击' in content or '防御' in content:
                summary_parts.append("描述了一场战斗")
            elif '发现' in content or '看到' in content or '注意到' in content:
                summary_parts.append("主角有了新的发现")
            
            # 添加开头内容
            if first_sentence and len(first_sentence) > 10:
                summary_parts.append(f"开篇：{first_sentence}")
            
            return "，".join(summary_parts) + "。"
            
        except Exception as e:
            logger.error(f"生成摘要失败: {e}")
            return f"本章节标题为《{title}》。"
    
    def _extract_characters(self, content: str) -> List[str]:
        """提取人物名称"""
        characters = set()
        
        try:
            # 方法1: 查找"XX说"、"XX道"等模式
            for indicator in self.character_indicators:
                pattern = f'([^，。！？\\s]{{2,4}}){indicator}'
                matches = re.findall(pattern, content)
                characters.update(matches)
            
            # 方法2: 查找引号前的人物名
            pattern = r'([^，。！？\\s]{2,4})[：""]'
            matches = re.findall(pattern, content)
            characters.update(matches)
            
            # 过滤常见词
            filtered = [c for c in characters if self._is_likely_character_name(c)]
            
            # 按出现频率排序
            char_counts = {c: content.count(c) for c in filtered}
            sorted_chars = sorted(char_counts.items(), key=lambda x: x[1], reverse=True)
            
            return [c for c, _ in sorted_chars[:5]]
            
        except Exception as e:
            logger.error(f"提取人物失败: {e}")
            return []
    
    def _is_likely_character_name(self, text: str) -> bool:
        """判断是否可能是人物名称"""
        # 排除常见的非人物词
        exclude_words = [
            '这时', '那时', '此时', '现在', '刚才', '突然', '忽然',
            '他们', '我们', '你们', '大家', '众人', '所有',
            '什么', '怎么', '为什么', '哪里', '这里', '那里'
        ]
        return text not in exclude_words and len(text) >= 2
    
    def _extract_locations(self, content: str) -> List[str]:
        """提取地点"""
        locations = set()
        
        try:
            # 查找"在XX"、"到XX"、"来到XX"等模式
            patterns = [
                r'在([^，。！？\s]{2,6})[，。]',
                r'到([^，。！？\s]{2,6})[，。]',
                r'来到([^，。！？\s]{2,6})[，。]',
                r'进入([^，。！？\s]{2,6})[，。]',
                r'走进([^，。！？\s]{2,6})[，。]'
            ]
            
            for pattern in patterns:
                matches = re.findall(pattern, content)
                locations.update(matches)
            
            # 过滤
            filtered = [loc for loc in locations if self._is_likely_location(loc)]
            
            # 按出现频率排序
            loc_counts = {loc: content.count(loc) for loc in filtered}
            sorted_locs = sorted(loc_counts.items(), key=lambda x: x[1], reverse=True)
            
            return [loc for loc, _ in sorted_locs[:3]]
            
        except Exception as e:
            logger.error(f"提取地点失败: {e}")
            return []
    
    def _is_likely_location(self, text: str) -> bool:
        """判断是否可能是地点"""
        location_suffixes = ['山', '河', '湖', '海', '城', '镇', '村', '宫', '殿', '楼', '阁', '院', '室', '林', '森林', '草原', '沙漠']
        return any(text.endswith(suffix) for suffix in location_suffixes) or len(text) >= 3
    
    def _extract_events(self, content: str) -> List[str]:
        """提取关键事件"""
        events = []
        
        try:
            # 按句子分割
            sentences = re.split('[。！？]', content)
            
            # 查找包含动作词的句子
            action_words = ['发现', '得到', '遇到', '战斗', '逃跑', '死亡', '觉醒', '突破', '学会', '获得']
            
            for sentence in sentences[:20]:  # 只看前20句
                sentence = sentence.strip()
                if len(sentence) < 10 or len(sentence) > 50:
                    continue
                
                for action in action_words:
                    if action in sentence:
                        events.append(sentence)
                        break
                
                if len(events) >= 3:
                    break
            
            return events
            
        except Exception as e:
            logger.error(f"提取事件失败: {e}")
            return []
    
    def _extract_keywords(self, content: str) -> List[str]:
        """提取关键词"""
        try:
            # 简单的关键词提取（基于词频）
            # 移除标点符号
            text = re.sub(r'[，。！？；：""''（）《》【】\\s]', ' ', content)
            
            # 分词（简单按空格分）
            words = text.split()
            
            # 统计词频
            word_counts = {}
            for word in words:
                if len(word) >= 2:  # 至少2个字
                    word_counts[word] = word_counts.get(word, 0) + 1
            
            # 排序
            sorted_words = sorted(word_counts.items(), key=lambda x: x[1], reverse=True)
            
            # 过滤常见词
            common_words = ['他', '她', '我', '你', '的', '了', '是', '在', '有', '和', '就', '不', '这', '那']
            keywords = [w for w, _ in sorted_words if w not in common_words]
            
            return keywords[:10]
            
        except Exception as e:
            logger.error(f"提取关键词失败: {e}")
            return []
    
    def _count_dialogues(self, content: str) -> int:
        """统计对话数量"""
        count = 0
        for marker in self.dialogue_markers:
            count += content.count(marker)
        return count // 2  # 每对引号算一次对话
    
    def _count_scenes(self, content: str) -> int:
        """统计场景数量"""
        count = 1  # 至少有一个场景
        for marker in self.scene_markers:
            count += content.count(marker)
        return min(count, 10)  # 最多10个场景
    
    def _classify_content_type(self, content: str, dialogue_count: int) -> str:
        """判断内容类型"""
        total_chars = len(content)
        dialogue_ratio = dialogue_count / max(total_chars, 1)
        
        if dialogue_ratio > 0.3:
            return 'dialogue'  # 对话为主
        elif any(word in content for word in ['战斗', '攻击', '防御', '施展', '招式']):
            return 'action'    # 动作为主
        else:
            return 'description'  # 描述为主
    
    def extract_plot_keywords(self, content: str) -> List[str]:
        """提取情节关键词（用于情节线识别）"""
        plot_keywords = []
        
        # 情节类型关键词
        keyword_patterns = {
            '复仇': ['复仇', '报仇', '仇恨'],
            '感情': ['爱情', '恋人', '喜欢'],
            '成长': ['突破', '修炼', '进阶'],
            '探索': ['探索', '寻找', '发现'],
            '战斗': ['战斗', '对决', '交手']
        }
        
        for plot_type, keywords in keyword_patterns.items():
            if any(kw in content for kw in keywords):
                plot_keywords.append(plot_type)
        
        return plot_keywords


# 全局单例
_chapter_analyzer = None


async def get_chapter_analyzer() -> ChapterAnalyzer:
    """获取章节分析器单例"""
    global _chapter_analyzer
    if _chapter_analyzer is None:
        _chapter_analyzer = ChapterAnalyzer()
    return _chapter_analyzer
