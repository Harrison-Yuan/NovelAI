"""
章节深度分析器 - 系统的基石

这是整个分析系统最核心的部分。
章节级分析的质量直接决定了上层聚合的质量。

分析维度：
1. 角色维度：出场、行为、情感、关系变化
2. 情节维度：事件、转折、因果、节奏
3. 冲突维度：类型、强度、参与者、发展阶段
4. 世界观维度：地点、势力、规则、设定
5. 叙事维度：视角、时间线、伏笔、呼应
6. 情感维度：基调、张力、情绪曲线
7. 主题维度：隐含主题、象征、隐喻
"""

import asyncio
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ConflictType(str, Enum):
    """冲突类型"""
    CHARACTER_VS_CHARACTER = "人物vs人物"  # 人物冲突
    CHARACTER_VS_SELF = "人物vs自我"      # 内心冲突
    CHARACTER_VS_SOCIETY = "人物vs社会"   # 社会冲突
    CHARACTER_VS_NATURE = "人物vs自然"    # 自然冲突
    CHARACTER_VS_FATE = "人物vs命运"      # 命运冲突


class PlotFunction(str, Enum):
    """情节功能"""
    EXPOSITION = "铺垫"      # 背景介绍、世界观展示
    RISING_ACTION = "发展"   # 矛盾发展、情节推进
    CLIMAX = "高潮"         # 冲突爆发、关键转折
    FALLING_ACTION = "回落" # 冲突解决、情节收尾
    RESOLUTION = "结局"     # 最终结局、主题升华
    TRANSITION = "过渡"     # 场景转换、时间跳跃
    FORESHADOWING = "伏笔"  # 埋下伏笔、暗示未来


@dataclass
class CharacterAppearance:
    """角色出场记录"""
    character_name: str
    
    # 行为分析
    actions: List[str] = field(default_factory=list)  # 主要行为
    dialogue_count: int = 0  # 对话次数
    
    # 情感状态
    emotional_state: str = ""  # 情感状态（愤怒/喜悦/悲伤/平静等）
    emotional_change: Optional[Tuple[str, str]] = None  # 情感变化（从X到Y）
    
    # 角色功能
    role_in_chapter: str = ""  # 在本章的角色（主角/配角/工具人）
    
    # 关系变化
    relationship_changes: List[Dict[str, Any]] = field(default_factory=list)  # 与其他角色的关系变化
    
    # 成长变化
    character_growth: Optional[str] = None  # 角色成长/变化


@dataclass
class ConflictPoint:
    """冲突点"""
    conflict_type: ConflictType
    description: str  # 冲突描述
    
    # 参与者
    participants: List[str] = field(default_factory=list)  # 参与冲突的角色
    
    # 强度和阶段
    intensity: int = 0  # 冲突强度（1-10）
    stage: str = ""  # 冲突阶段（萌芽/发展/爆发/解决）
    
    # 因果关系
    caused_by: Optional[str] = None  # 由什么引起
    leads_to: Optional[str] = None  # 导致什么结果
    
    # 位置
    position_in_chapter: float = 0.0  # 在章节中的位置（0.0-1.0）


@dataclass
class KeyEvent:
    """关键事件"""
    event_description: str
    event_type: str  # 事件类型（对话/行动/发现/决定/转折等）
    
    # 参与者
    participants: List[str] = field(default_factory=list)
    
    # 重要性
    importance: int = 0  # 重要性（1-10）
    
    # 因果链
    triggers: List[str] = field(default_factory=list)  # 触发了什么
    triggered_by: List[str] = field(default_factory=list)  # 被什么触发
    
    # 位置
    position: float = 0.0  # 在章节中的位置


@dataclass
class WorldElement:
    """世界观元素"""
    element_type: str  # 类型（地点/势力/规则/物品/能力等）
    name: str
    description: str
    
    # 首次出现还是再次提及
    is_new: bool = True
    
    # 相关角色
    related_characters: List[str] = field(default_factory=list)


@dataclass
class NarrativeStructure:
    """叙事结构"""
    # 视角
    pov: str = ""  # 叙事视角（第一人称/第三人称全知/第三人称限知等）
    pov_character: Optional[str] = None  # 视角角色
    
    # 时间线
    timeline: str = ""  # 时间线（现在/回忆/闪前等）
    time_span: str = ""  # 时间跨度
    
    # 叙事节奏
    pacing: str = ""  # 节奏（快速/中等/缓慢）
    
    # 伏笔和呼应
    foreshadowing: List[str] = field(default_factory=list)  # 埋下的伏笔
    callbacks: List[str] = field(default_factory=list)  # 呼应前文


@dataclass
class EmotionalCurve:
    """情感曲线"""
    overall_tone: str = ""  # 整体基调
    
    # 情感变化点
    emotional_peaks: List[Tuple[float, str, int]] = field(default_factory=list)  # (位置, 情感, 强度)
    
    # 张力曲线
    tension_curve: List[Tuple[float, int]] = field(default_factory=list)  # (位置, 张力值1-10)
    
    # 情绪词统计
    emotion_keywords: Dict[str, int] = field(default_factory=dict)


@dataclass
class DeepChapterAnalysis:
    """深度章节分析结果"""
    chapter_id: str
    chapter_title: str
    order: int
    word_count: int
    
    # ========== 7个核心维度 ==========
    
    # 1. 角色维度
    character_appearances: List[CharacterAppearance] = field(default_factory=list)
    
    # 2. 情节维度
    key_events: List[KeyEvent] = field(default_factory=list)
    plot_function: PlotFunction = PlotFunction.EXPOSITION
    plot_summary: str = ""  # 一句话概括
    plot_details: str = ""  # 详细情节
    
    # 3. 冲突维度
    conflicts: List[ConflictPoint] = field(default_factory=list)
    main_conflict: Optional[ConflictPoint] = None  # 本章主要冲突
    
    # 4. 世界观维度
    world_elements: List[WorldElement] = field(default_factory=list)
    
    # 5. 叙事维度
    narrative: NarrativeStructure = field(default_factory=NarrativeStructure)
    
    # 6. 情感维度
    emotional: EmotionalCurve = field(default_factory=EmotionalCurve)
    
    # 7. 主题维度
    themes: List[str] = field(default_factory=list)  # 本章涉及的主题
    symbols: List[Dict[str, str]] = field(default_factory=list)  # 象征和隐喻
    
    # ========== 关联信息 ==========
    
    # 前后关联
    references_previous: List[str] = field(default_factory=list)  # 引用前文的章节ID
    sets_up_future: List[str] = field(default_factory=list)  # 为后文埋下的伏笔
    
    # 质量评估
    analysis_confidence: float = 0.0  # 分析置信度（0.0-1.0）
    needs_review: bool = False  # 是否需要人工审核


class ChapterDeepAnalyzer:
    """章节深度分析器"""
    
    def __init__(self, llm_service=None):
        self.llm_service = llm_service
        
    async def analyze_chapter(
        self,
        chapter_id: str,
        chapter_title: str,
        chapter_content: str,
        chapter_order: int,
        context: Optional[Dict[str, Any]] = None
    ) -> DeepChapterAnalysis:
        """
        深度分析单个章节
        
        Args:
            chapter_id: 章节ID
            chapter_title: 章节标题
            chapter_content: 章节内容
            chapter_order: 章节顺序
            context: 上下文信息（前面章节的分析结果）
            
        Returns:
            深度分析结果
        """
        logger.info(f"📖 深度分析章节: {chapter_title}")
        
        analysis = DeepChapterAnalysis(
            chapter_id=chapter_id,
            chapter_title=chapter_title,
            order=chapter_order,
            word_count=len(chapter_content)
        )
        
        # 并行执行多个维度的分析
        tasks = [
            self._analyze_characters(chapter_content, context),
            self._analyze_plot(chapter_content, context),
            self._analyze_conflicts(chapter_content, context),
            self._analyze_world(chapter_content, context),
            self._analyze_narrative(chapter_content, context),
            self._analyze_emotion(chapter_content, context),
            self._analyze_themes(chapter_content, context)
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 整合分析结果
        analysis.character_appearances = results[0] if not isinstance(results[0], Exception) else []
        analysis.key_events, analysis.plot_function, analysis.plot_summary = results[1] if not isinstance(results[1], Exception) else ([], PlotFunction.EXPOSITION, "")
        analysis.conflicts, analysis.main_conflict = results[2] if not isinstance(results[2], Exception) else ([], None)
        analysis.world_elements = results[3] if not isinstance(results[3], Exception) else []
        analysis.narrative = results[4] if not isinstance(results[4], Exception) else NarrativeStructure()
        analysis.emotional = results[5] if not isinstance(results[5], Exception) else EmotionalCurve()
        analysis.themes, analysis.symbols = results[6] if not isinstance(results[6], Exception) else ([], [])
        
        # 计算分析置信度
        analysis.analysis_confidence = self._calculate_confidence(analysis)
        
        logger.info(
            f"✅ 章节分析完成: {chapter_title}\n"
            f"   角色: {len(analysis.character_appearances)}\n"
            f"   事件: {len(analysis.key_events)}\n"
            f"   冲突: {len(analysis.conflicts)}\n"
            f"   世界观元素: {len(analysis.world_elements)}\n"
            f"   置信度: {analysis.analysis_confidence:.2f}"
        )
        
        return analysis
    
    async def _analyze_characters(
        self,
        content: str,
        context: Optional[Dict[str, Any]]
    ) -> List[CharacterAppearance]:
        """
        分析角色维度
        
        提取：
        - 出场角色
        - 角色行为
        - 情感状态和变化
        - 关系变化
        - 角色成长
        
        LLM Prompt示例：
        '''
        分析以下章节中的角色：
        
        1. 识别所有出场角色
        2. 对每个角色分析：
           - 主要行为（3-5个动词短语）
           - 对话次数（估算）
           - 情感状态（愤怒/喜悦/悲伤/平静/复杂等）
           - 情感是否有变化（从X到Y）
           - 在本章的角色定位（主角/配角/工具人）
           - 与其他角色的关系变化
           - 是否有成长/变化
        
        章节内容：
        {content[:4000]}
        
        返回JSON格式。
        '''
        """
        # TODO: 调用LLM进行深度分析
        # 目前返回基础分析
        
        characters = []
        
        # 简单的角色名提取（占位符）
        # 实际应该用NER或LLM
        common_names = ["张三", "李四", "王五", "主角", "反派"]
        for name in common_names:
            if name in content:
                char = CharacterAppearance(
                    character_name=name,
                    dialogue_count=content.count(f"{name}说") + content.count(f"{name}道"),
                    role_in_chapter="主角" if name in ["主角", "张三"] else "配角"
                )
                characters.append(char)
        
        return characters
    
    async def _analyze_plot(
        self,
        content: str,
        context: Optional[Dict[str, Any]]
    ) -> Tuple[List[KeyEvent], PlotFunction, str]:
        """
        分析情节维度
        
        提取：
        - 关键事件序列
        - 事件因果关系
        - 情节功能
        - 情节概要
        
        LLM Prompt示例：
        '''
        分析章节的情节结构：
        
        1. 提取关键事件（5-10个）：
           - 事件描述（一句话）
           - 事件类型（对话/行动/发现/决定/转折）
           - 参与者
           - 重要性（1-10）
           - 因果关系（触发了什么/被什么触发）
        
        2. 判断本章的情节功能：
           - 铺垫：背景介绍、世界观展示
           - 发展：矛盾发展、情节推进
           - 高潮：冲突爆发、关键转折
           - 回落：冲突解决、情节收尾
           - 结局：最终结局、主题升华
           - 过渡：场景转换、时间跳跃
           - 伏笔：埋下伏笔、暗示未来
        
        3. 一句话概括本章情节
        
        章节内容：
        {content[:4000]}
        '''
        """
        # TODO: LLM分析
        
        events = []
        plot_function = PlotFunction.EXPOSITION
        summary = "本章主要内容..."
        
        # 简单的事件提取（占位符）
        if "战斗" in content or "打斗" in content:
            events.append(KeyEvent(
                event_description="发生战斗",
                event_type="行动",
                importance=8
            ))
            plot_function = PlotFunction.CLIMAX
        
        return events, plot_function, summary
    
    async def _analyze_conflicts(
        self,
        content: str,
        context: Optional[Dict[str, Any]]
    ) -> Tuple[List[ConflictPoint], Optional[ConflictPoint]]:
        """
        分析冲突维度
        
        提取：
        - 所有冲突点
        - 冲突类型
        - 冲突强度和阶段
        - 参与者
        - 因果关系
        
        这是最核心的分析！
        """
        # TODO: LLM深度分析冲突
        
        conflicts = []
        main_conflict = None
        
        # 简单的冲突检测（占位符）
        conflict_keywords = {
            "人物vs人物": ["对抗", "争执", "战斗", "冲突"],
            "人物vs自我": ["挣扎", "犹豫", "矛盾", "纠结"],
            "人物vs社会": ["反抗", "压迫", "规则"],
            "人物vs自然": ["灾难", "天气", "环境"],
            "人物vs命运": ["宿命", "命运", "注定"]
        }
        
        for conflict_type, keywords in conflict_keywords.items():
            for keyword in keywords:
                if keyword in content:
                    conflict = ConflictPoint(
                        conflict_type=ConflictType(conflict_type),
                        description=f"涉及{keyword}的冲突",
                        intensity=5,
                        stage="发展"
                    )
                    conflicts.append(conflict)
                    if not main_conflict:
                        main_conflict = conflict
                    break
        
        return conflicts, main_conflict
    
    async def _analyze_world(
        self,
        content: str,
        context: Optional[Dict[str, Any]]
    ) -> List[WorldElement]:
        """分析世界观维度"""
        # TODO: LLM提取世界观元素
        return []
    
    async def _analyze_narrative(
        self,
        content: str,
        context: Optional[Dict[str, Any]]
    ) -> NarrativeStructure:
        """分析叙事维度"""
        # TODO: LLM分析叙事结构
        return NarrativeStructure()
    
    async def _analyze_emotion(
        self,
        content: str,
        context: Optional[Dict[str, Any]]
    ) -> EmotionalCurve:
        """分析情感维度"""
        # TODO: LLM分析情感曲线
        return EmotionalCurve()
    
    async def _analyze_themes(
        self,
        content: str,
        context: Optional[Dict[str, Any]]
    ) -> Tuple[List[str], List[Dict[str, str]]]:
        """分析主题维度"""
        # TODO: LLM提取主题和象征
        return [], []
    
    def _calculate_confidence(self, analysis: DeepChapterAnalysis) -> float:
        """
        计算分析置信度
        
        基于：
        - 提取到的信息量
        - 各维度的完整性
        - 逻辑一致性
        """
        score = 0.0
        total = 7.0  # 7个维度
        
        if analysis.character_appearances:
            score += 1.0
        if analysis.key_events:
            score += 1.0
        if analysis.conflicts:
            score += 1.0
        if analysis.world_elements:
            score += 1.0
        if analysis.narrative.pov:
            score += 1.0
        if analysis.emotional.overall_tone:
            score += 1.0
        if analysis.themes:
            score += 1.0
        
        return score / total


# 单例
_deep_analyzer_instance: Optional[ChapterDeepAnalyzer] = None


def get_chapter_deep_analyzer() -> ChapterDeepAnalyzer:
    """获取章节深度分析器实例"""
    global _deep_analyzer_instance
    if _deep_analyzer_instance is None:
        _deep_analyzer_instance = ChapterDeepAnalyzer()
    return _deep_analyzer_instance
