"""
基于规则的 NST 编译器

不依赖 LLM，使用规则和启发式方法编译 NST
质量较低但速度快，可离线使用
"""

import re
from typing import Dict, Any, Optional, List
from .schema import (
    NSTStructure,
    NarrativeLayer,
    StoryLayer,
    TextLayer,
    KeyElements,
    Mood,
    Pace,
    Style,
    POV
)


class RuleBasedCompiler:
    """基于规则的编译器"""
    
    def __init__(self):
        # 情绪关键词映射
        self.mood_keywords = {
            Mood.TENSE: ['紧张', '危险', '惊险', '恐怖', '害怕'],
            Mood.RELAXED: ['轻松', '愉快', '舒适', '平静'],
            Mood.SAD: ['悲伤', '难过', '哭泣', '痛苦', '伤心'],
            Mood.JOYFUL: ['欢乐', '高兴', '开心', '快乐', '喜悦'],
            Mood.MYSTERIOUS: ['神秘', '诡异', '奇怪', '不解'],
            Mood.ROMANTIC: ['浪漫', '温馨', '甜蜜', '爱情'],
            Mood.HORROR: ['恐怖', '惊悚', '可怕', '血腥'],
            Mood.EPIC: ['史诗', '宏大', '壮阔', '磅礴']
        }
        
        # 对话标记
        self.dialogue_markers = ['"', '"', '「', '」', '『', '』', '说', '道', '问', '答']
        
        # 动作词
        self.action_words = ['跑', '跳', '打', '杀', '战', '斗', '攻', '击']
    
    def compile(
        self,
        content: str,
        title: str = "",
        context: Optional[Dict[str, Any]] = None
    ) -> NSTStructure:
        """编译章节内容为 NST 结构"""
        
        # 提取基本信息
        characters = self._extract_characters(content)
        locations = self._extract_locations(content)
        events = self._extract_events(content)
        emotions = self._extract_emotions(content)
        
        # 构建三层结构
        narrative_layer = self._build_narrative_layer(content, title, events)
        story_layer = self._build_story_layer(content, characters, locations)
        text_layer = self._build_text_layer(content)
        
        # 构建关键元素
        key_elements = KeyElements(
            characters=characters[:5],
            locations=locations[:3],
            events=events[:5],
            emotions=emotions[:5],
            objects=[],
            foreshadowing=[],
            themes=[]
        )
        
        # 生成摘要
        summary = self._generate_summary(content, title, events)
        
        # 提取关键词
        keywords = self._extract_keywords(content, characters, locations, events)
        
        return NSTStructure(
            narrative_layer=narrative_layer,
            story_layer=story_layer,
            text_layer=text_layer,
            key_elements=key_elements,
            summary=summary,
            keywords=keywords[:5]
        )
    
    def _build_narrative_layer(
        self,
        content: str,
        title: str,
        events: List[str]
    ) -> NarrativeLayer:
        """构建叙事层"""
        
        # 简单提取情节点（使用标题或第一个事件）
        plot_point = title if title else (events[0] if events else "情节推进")
        
        # 简单冲突检测
        conflict = "人物冲突"
        if any(word in content for word in ['战斗', '对抗', '矛盾']):
            conflict = "激烈对抗"
        elif any(word in content for word in ['犹豫', '纠结', '挣扎']):
            conflict = "内心挣扎"
        
        # 转折点检测
        turning_point = None
        if any(word in content for word in ['突然', '忽然', '没想到', '竟然']):
            turning_point = "情节转折"
        
        # 推进方向
        progression = "情节发展"
        if any(word in content for word in ['决定', '下定决心', '终于']):
            progression = "从犹豫到决断"
        
        return NarrativeLayer(
            plot_point=plot_point,
            conflict=conflict,
            turning_point=turning_point,
            progression=progression
        )
    
    def _build_story_layer(
        self,
        content: str,
        characters: List[str],
        locations: List[str]
    ) -> StoryLayer:
        """构建故事层"""
        
        # 场景描述
        scene = "场景描写"
        if any(word in content for word in ['对话', '交谈', '说话']):
            scene = "对话场景"
        elif any(word in content for word in ['战斗', '打斗']):
            scene = "战斗场景"
        
        # 地点
        location = locations[0] if locations else "未知地点"
        
        # 时间
        time = "未知时间"
        if '早上' in content or '清晨' in content:
            time = "早上"
        elif '中午' in content:
            time = "中午"
        elif '晚上' in content or '夜晚' in content:
            time = "晚上"
        elif '深夜' in content:
            time = "深夜"
        
        # 氛围
        atmosphere = "平静"
        for mood, keywords in self.mood_keywords.items():
            if any(kw in content for kw in keywords):
                atmosphere = mood.value
                break
        
        return StoryLayer(
            scene=scene,
            characters=characters[:5],
            location=location,
            time=time,
            atmosphere=atmosphere
        )
    
    def _build_text_layer(self, content: str) -> TextLayer:
        """构建文本层"""
        
        # 语气
        mood = Mood.RELAXED
        max_count = 0
        for m, keywords in self.mood_keywords.items():
            count = sum(1 for kw in keywords if kw in content)
            if count > max_count:
                max_count = count
                mood = m
        
        # 节奏
        pace = Pace.MEDIUM
        if len(content) < 500:
            pace = Pace.FAST
        elif len(content) > 2000:
            pace = Pace.SLOW
        
        # 风格和对话统计
        dialogue_count = sum(1 for marker in self.dialogue_markers if marker in content)
        action_count = sum(1 for word in self.action_words if word in content)
        
        style = Style.MIXED
        if dialogue_count > 10:
            style = Style.DIALOGUE
        elif action_count > 5:
            style = Style.ACTION
        elif len(content) > 1500:
            style = Style.DESCRIPTION
        
        # 场景统计（简单规则：根据场景转换词）
        scene_markers = ['此时', '这时', '突然', '忽然', '接着', '然后', '随后', '后来', '不久']
        scene_count = 1 + sum(1 for marker in scene_markers if marker in content)
        scene_count = min(scene_count, 10)  # 最多10个场景
        
        # 视角（简单判断）
        pov = POV.THIRD_PERSON_LIMITED
        if '我' in content[:100]:
            pov = POV.FIRST_PERSON
        
        return TextLayer(
            mood=mood,
            pace=pace,
            style=style,
            pov=pov,
            dialogue_count=dialogue_count,
            scene_count=scene_count
        )
    
    def _extract_characters(self, content: str) -> List[str]:
        """提取人物名称"""
        # 简单规则：提取常见称呼词附近的词
        characters = set()
        patterns = [
            r'([^，。！？\s]{2,4})(说|道|问|答|想|看|听)',
            r'(主角|男主|女主|导师|师父|师傅)'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, content)
            for match in matches:
                if isinstance(match, tuple):
                    characters.add(match[0])
                else:
                    characters.add(match)
        
        return list(characters)[:10]
    
    def _extract_locations(self, content: str) -> List[str]:
        """提取地点"""
        locations = set()
        patterns = [
            r'(在|到|去|来到|进入|离开)([^，。！？\s]{2,6})',
            r'([^，。！？\s]{2,6})(里|中|内|外|上|下)'
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, content)
            for match in matches:
                if isinstance(match, tuple):
                    locations.add(match[1] if len(match) > 1 else match[0])
        
        return list(locations)[:5]
    
    def _extract_events(self, content: str) -> List[str]:
        """提取关键事件"""
        events = []
        
        # 提取动词短语
        sentences = re.split(r'[。！？]', content)
        for sentence in sentences[:10]:  # 只看前10句
            if len(sentence) > 10 and len(sentence) < 50:
                events.append(sentence.strip())
        
        return events[:5]
    
    def _extract_emotions(self, content: str) -> List[str]:
        """提取情感"""
        emotions = set()
        emotion_words = [
            '高兴', '开心', '快乐', '喜悦', '兴奋',
            '悲伤', '难过', '伤心', '痛苦',
            '愤怒', '生气', '恼怒',
            '害怕', '恐惧', '担心', '紧张',
            '惊讶', '震惊', '意外',
            '平静', '淡定', '冷静'
        ]
        
        for word in emotion_words:
            if word in content:
                emotions.add(word)
        
        return list(emotions)[:5]
    
    def _generate_summary(
        self,
        content: str,
        title: str,
        events: List[str]
    ) -> str:
        """生成摘要"""
        
        # 简单摘要：标题 + 前100字
        if title:
            summary = f"{title}："
        else:
            summary = ""
        
        # 取前100字
        summary += content[:100].strip()
        
        if len(content) > 100:
            summary += "..."
        
        return summary
    
    def _extract_keywords(
        self,
        content: str,
        characters: List[str],
        locations: List[str],
        events: List[str]
    ) -> List[str]:
        """提取关键词"""
        
        keywords = set()
        
        # 添加人物和地点
        keywords.update(characters[:3])
        keywords.update(locations[:2])
        
        # 添加高频词
        words = re.findall(r'[\u4e00-\u9fa5]{2,4}', content)
        word_freq = {}
        for word in words:
            if len(word) >= 2:
                word_freq[word] = word_freq.get(word, 0) + 1
        
        # 取频率最高的词
        sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
        keywords.update([word for word, _ in sorted_words[:3]])
        
        return list(keywords)[:10]
