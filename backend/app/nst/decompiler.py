"""
NST 反编译器

将 NST 结构反编译为可读文本或其他格式

支持多种输出格式：
1. 自然语言描述
2. Markdown 文档
3. 搜索索引文本
4. 结构化 JSON
"""

from typing import Dict, Any, List
from .schema import NSTStructure


class NSTDecompiler:
    """NST 反编译器"""
    
    def decompile_to_text(self, nst: NSTStructure, format: str = "natural") -> str:
        """
        反编译为文本
        
        Args:
            nst: NST 结构
            format: 输出格式
                - "natural": 自然语言描述
                - "markdown": Markdown 文档
                - "search": 搜索索引文本
                - "compact": 紧凑格式
        
        Returns:
            文本字符串
        """
        
        if format == "natural":
            return self._decompile_natural(nst)
        elif format == "markdown":
            return self._decompile_markdown(nst)
        elif format == "search":
            return self._decompile_search(nst)
        elif format == "compact":
            return self._decompile_compact(nst)
        else:
            raise ValueError(f"Unknown format: {format}")
    
    def _decompile_natural(self, nst: NSTStructure) -> str:
        """反编译为自然语言描述"""
        
        parts = []
        
        # 摘要
        parts.append(f"【摘要】{nst.summary}")
        parts.append("")
        
        # 叙事层
        nl = nst.narrative_layer
        parts.append("【叙事结构】")
        parts.append(f"本章的核心情节是：{nl.plot_point}。")
        parts.append(f"主要冲突为：{nl.conflict}。")
        if nl.turning_point:
            parts.append(f"转折点在于：{nl.turning_point}。")
        parts.append(f"情节推进方向：{nl.progression}。")
        if nl.stakes:
            parts.append(f"利害关系：{nl.stakes}。")
        parts.append("")
        
        # 故事层
        sl = nst.story_layer
        parts.append("【场景设定】")
        parts.append(f"场景：{sl.scene}")
        parts.append(f"地点：{sl.location}，时间：{sl.time}")
        parts.append(f"出场人物：{', '.join(sl.characters)}")
        parts.append(f"氛围：{sl.atmosphere}")
        if sl.props:
            parts.append(f"重要道具：{', '.join(sl.props)}")
        parts.append("")
        
        # 文本层
        tl = nst.text_layer
        parts.append("【表现手法】")
        parts.append(f"语气：{tl.mood.value}，节奏：{tl.pace.value}")
        parts.append(f"风格：{tl.style.value}，视角：{tl.pov.value}")
        if tl.techniques:
            parts.append(f"写作技巧：{', '.join(tl.techniques)}")
        parts.append("")
        
        # 关键元素
        ke = nst.key_elements
        parts.append("【关键元素】")
        if ke.events:
            parts.append(f"关键事件：{', '.join(ke.events)}")
        if ke.emotions:
            parts.append(f"主要情感：{', '.join(ke.emotions)}")
        if ke.objects:
            parts.append(f"重要物品：{', '.join(ke.objects)}")
        if ke.foreshadowing:
            parts.append(f"伏笔：{', '.join(ke.foreshadowing)}")
        if ke.themes:
            parts.append(f"主题：{', '.join(ke.themes)}")
        
        return "\n".join(parts)
    
    def _decompile_markdown(self, nst: NSTStructure) -> str:
        """反编译为 Markdown 文档"""
        
        parts = []
        
        # 标题和摘要
        parts.append("# 章节分析")
        parts.append("")
        parts.append(f"> {nst.summary}")
        parts.append("")
        parts.append(f"**关键词**：{', '.join(nst.keywords)}")
        parts.append("")
        
        # 叙事层
        parts.append("## 叙事结构")
        parts.append("")
        nl = nst.narrative_layer
        parts.append(f"- **情节点**：{nl.plot_point}")
        parts.append(f"- **冲突**：{nl.conflict}")
        if nl.turning_point:
            parts.append(f"- **转折**：{nl.turning_point}")
        parts.append(f"- **推进**：{nl.progression}")
        if nl.stakes:
            parts.append(f"- **利害**：{nl.stakes}")
        parts.append("")
        
        # 故事层
        parts.append("## 场景设定")
        parts.append("")
        sl = nst.story_layer
        parts.append(f"- **场景**：{sl.scene}")
        parts.append(f"- **地点**：{sl.location}")
        parts.append(f"- **时间**：{sl.time}")
        parts.append(f"- **人物**：{', '.join(sl.characters)}")
        parts.append(f"- **氛围**：{sl.atmosphere}")
        if sl.props:
            parts.append(f"- **道具**：{', '.join(sl.props)}")
        parts.append("")
        
        # 文本层
        parts.append("## 表现手法")
        parts.append("")
        tl = nst.text_layer
        parts.append(f"- **语气**：{tl.mood.value}")
        parts.append(f"- **节奏**：{tl.pace.value}")
        parts.append(f"- **风格**：{tl.style.value}")
        parts.append(f"- **视角**：{tl.pov.value}")
        if tl.techniques:
            parts.append(f"- **技巧**：{', '.join(tl.techniques)}")
        parts.append("")
        
        # 关键元素
        parts.append("## 关键元素")
        parts.append("")
        ke = nst.key_elements
        if ke.events:
            parts.append(f"**事件**：{', '.join(ke.events)}")
        if ke.emotions:
            parts.append(f"**情感**：{', '.join(ke.emotions)}")
        if ke.objects:
            parts.append(f"**物品**：{', '.join(ke.objects)}")
        if ke.foreshadowing:
            parts.append(f"**伏笔**：{', '.join(ke.foreshadowing)}")
        if ke.themes:
            parts.append(f"**主题**：{', '.join(ke.themes)}")
        
        return "\n".join(parts)
    
    def _decompile_search(self, nst: NSTStructure) -> str:
        """反编译为搜索索引文本（用于全文搜索）"""
        
        parts = []
        
        # 摘要和关键词
        parts.append(nst.summary)
        parts.extend(nst.keywords)
        
        # 叙事层
        nl = nst.narrative_layer
        parts.append(nl.plot_point)
        parts.append(nl.conflict)
        if nl.turning_point:
            parts.append(nl.turning_point)
        parts.append(nl.progression)
        if nl.stakes:
            parts.append(nl.stakes)
        
        # 故事层
        sl = nst.story_layer
        parts.append(sl.scene)
        parts.extend(sl.characters)
        parts.append(sl.location)
        parts.append(sl.time)
        parts.append(sl.atmosphere)
        if sl.props:
            parts.extend(sl.props)
        
        # 关键元素
        ke = nst.key_elements
        parts.extend(ke.characters)
        parts.extend(ke.locations)
        parts.extend(ke.events)
        parts.extend(ke.emotions)
        parts.extend(ke.objects)
        parts.extend(ke.foreshadowing)
        parts.extend(ke.themes)
        
        # 去重并连接
        unique_parts = list(dict.fromkeys(parts))  # 保持顺序去重
        return " ".join(unique_parts)
    
    def _decompile_compact(self, nst: NSTStructure) -> str:
        """反编译为紧凑格式（用于 AI 上下文）"""
        
        nl = nst.narrative_layer
        sl = nst.story_layer
        ke = nst.key_elements
        
        parts = [
            f"情节：{nl.plot_point}",
            f"冲突：{nl.conflict}",
            f"场景：{sl.scene}",
            f"人物：{', '.join(sl.characters[:3])}",  # 最多3个
            f"地点：{sl.location}",
            f"事件：{', '.join(ke.events[:3])}"  # 最多3个
        ]
        
        return " | ".join(parts)
    
    def decompile_to_dict(self, nst: NSTStructure) -> Dict[str, Any]:
        """反编译为字典（用于 API 返回）"""
        return nst.to_dict()
    
    def build_search_context(self, nst_list: List[NSTStructure]) -> str:
        """
        从多个 NST 构建搜索上下文
        
        用于 AI 理解全文时提供结构化的上下文
        """
        
        context_parts = []
        
        for i, nst in enumerate(nst_list, 1):
            compact = self._decompile_compact(nst)
            context_parts.append(f"章节{i}：{compact}")
        
        return "\n".join(context_parts)


# 便捷函数
def decompile_to_text(nst: NSTStructure, format: str = "natural") -> str:
    """
    反编译为文本（便捷函数）
    
    Args:
        nst: NST 结构
        format: 输出格式（natural/markdown/search/compact）
    
    Returns:
        文本字符串
    """
    decompiler = NSTDecompiler()
    return decompiler.decompile_to_text(nst, format)


def build_search_context(nst_list: List[NSTStructure]) -> str:
    """
    构建搜索上下文（便捷函数）
    
    Args:
        nst_list: NST 结构列表
    
    Returns:
        上下文文本
    """
    decompiler = NSTDecompiler()
    return decompiler.build_search_context(nst_list)
