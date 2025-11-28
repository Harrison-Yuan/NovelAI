"""
上下文整合器和提示词生成器

参考Cursor的Token管理机制，智能整合和截断上下文。
"""

import logging
from typing import List, Dict, Any
from dataclasses import dataclass

from app.services.creation.context_collector import (
    CreationContext,
    StoryContext,
    OutlineContext,
    CharacterContext,
    ConflictContext,
    ForeshadowingContext,
    WorldContext
)

logger = logging.getLogger(__name__)


@dataclass
class IntegratedContext:
    """整合后的上下文"""
    contexts: Dict[str, Any]
    total_tokens: int


class ContextIntegrator:
    """
    上下文整合器
    
    参考Cursor的Token管理，智能整合和截断上下文
    """
    
    def __init__(self, max_context_tokens: int = 100000):
        self.max_context_tokens = max_context_tokens
    
    async def integrate_context(
        self,
        context: CreationContext
    ) -> IntegratedContext:
        """
        整合上下文
        
        策略：
        1. 计算每部分的相关性评分
        2. 按评分排序
        3. 在Token预算内尽可能包含更多上下文
        4. 超出部分进行摘要或截断
        """
        # 1. 计算相关性评分
        scored_contexts = []
        
        # 故事线上下文（最高优先级）
        scored_contexts.append({
            "type": "story",
            "content": context.story,
            "score": 100,
            "tokens": self._count_tokens_story(context.story)
        })
        
        # 大纲上下文（第二优先级）
        scored_contexts.append({
            "type": "outline",
            "content": context.outline,
            "score": 95,
            "tokens": self._count_tokens_outline(context.outline)
        })
        
        # 角色上下文
        scored_contexts.append({
            "type": "characters",
            "content": context.characters,
            "score": 90,
            "tokens": self._count_tokens_characters(context.characters)
        })
        
        # 矛盾上下文
        scored_contexts.append({
            "type": "conflicts",
            "content": context.conflicts,
            "score": 85,
            "tokens": self._count_tokens_conflicts(context.conflicts)
        })
        
        # 伏笔上下文
        scored_contexts.append({
            "type": "foreshadowing",
            "content": context.foreshadowing,
            "score": 80,
            "tokens": self._count_tokens_foreshadowing(context.foreshadowing)
        })
        
        # 世界观上下文
        scored_contexts.append({
            "type": "world",
            "content": context.world,
            "score": 75,
            "tokens": self._count_tokens_world(context.world)
        })
        
        # 2. 按评分排序
        scored_contexts.sort(key=lambda x: x['score'], reverse=True)
        
        # 3. 在Token预算内整合
        integrated = {}
        used_tokens = 0
        
        for ctx in scored_contexts:
            if used_tokens + ctx['tokens'] <= self.max_context_tokens:
                # 完整包含
                integrated[ctx['type']] = ctx['content']
                used_tokens += ctx['tokens']
            else:
                # 超出预算，停止
                logger.warning(
                    f"⚠️ Token预算不足，跳过 {ctx['type']} "
                    f"({ctx['tokens']} tokens)"
                )
                break
        
        logger.info(
            f"📊 上下文整合完成: "
            f"使用 {used_tokens}/{self.max_context_tokens} tokens"
        )
        
        return IntegratedContext(
            contexts=integrated,
            total_tokens=used_tokens
        )
    
    def _count_tokens_story(self, story: StoryContext) -> int:
        """估算故事线上下文的Token数"""
        total = 0
        
        # 前3章完整内容
        for chapter in story.recent_chapters:
            total += len(chapter.get('content', '')) // 2  # 粗略估算：2字符≈1token
        
        # 其他章节摘要
        for chapter in story.mid_chapters + story.early_chapters:
            total += len(chapter.get('summary', '')) // 2
        
        return total
    
    def _count_tokens_outline(self, outline: OutlineContext) -> int:
        """估算大纲上下文的Token数"""
        total = 0
        
        if outline.current_chapter:
            total += len(str(outline.current_chapter)) // 2
        
        for chapter in outline.previous_chapters + outline.next_chapters:
            if chapter:
                total += len(str(chapter)) // 2
        
        if outline.current_volume:
            total += len(str(outline.current_volume)) // 2
        
        return total
    
    def _count_tokens_characters(self, characters: CharacterContext) -> int:
        """估算角色上下文的Token数"""
        total = 0
        
        for char in characters.main_characters + characters.other_characters:
            total += len(str(char)) // 2
        
        return total
    
    def _count_tokens_conflicts(self, conflicts: ConflictContext) -> int:
        """估算矛盾上下文的Token数"""
        total = 0
        
        for conflict in conflicts.active_conflicts:
            total += len(str(conflict)) // 2
        
        return total
    
    def _count_tokens_foreshadowing(self, foreshadowing: ForeshadowingContext) -> int:
        """估算伏笔上下文的Token数"""
        total = 0
        
        for item in (foreshadowing.previous_foreshadowing + 
                     foreshadowing.to_resolve + 
                     foreshadowing.to_plant):
            total += len(str(item)) // 2
        
        return total
    
    def _count_tokens_world(self, world: WorldContext) -> int:
        """估算世界观上下文的Token数"""
        return len(str(world.settings)) // 2 + len(str(world.ability_system)) // 2


class CreationPromptGenerator:
    """
    创作提示词生成器
    
    基于整合的上下文，生成结构化的创作提示词
    """
    
    async def generate_prompt(
        self,
        integrated_context: IntegratedContext,
        chapter_number: int
    ) -> str:
        """
        生成创作提示词
        """
        prompt_parts = [
            f"# 第 {chapter_number} 章创作任务",
            "",
            "---",
            ""
        ]
        
        # 1. 前情回顾
        if 'story' in integrated_context.contexts:
            prompt_parts.extend(self._build_story_recap(
                integrated_context.contexts['story']
            ))
        
        # 2. 大纲要求
        if 'outline' in integrated_context.contexts:
            prompt_parts.extend(self._build_outline_requirements(
                integrated_context.contexts['outline']
            ))
        
        # 3. 角色信息
        if 'characters' in integrated_context.contexts:
            prompt_parts.extend(self._build_character_info(
                integrated_context.contexts['characters']
            ))
        
        # 4. 矛盾推进
        if 'conflicts' in integrated_context.contexts:
            prompt_parts.extend(self._build_conflict_progression(
                integrated_context.contexts['conflicts']
            ))
        
        # 5. 伏笔处理
        if 'foreshadowing' in integrated_context.contexts:
            prompt_parts.extend(self._build_foreshadowing_guide(
                integrated_context.contexts['foreshadowing']
            ))
        
        # 6. 世界观设定
        if 'world' in integrated_context.contexts:
            prompt_parts.extend(self._build_world_settings(
                integrated_context.contexts['world']
            ))
        
        # 7. 创作指令
        prompt_parts.extend([
            "---",
            "",
            "## 📝 创作要求",
            "",
            "请基于以上信息创作本章内容，确保：",
            "",
            "1. **承接前文**：自然承接前面章节的故事线，保持连续性",
            "2. **符合大纲**：严格按照大纲要求展开情节",
            "3. **角色一致**：角色行为、对话符合设定和发展轨迹",
            "4. **推进矛盾**：按要求推进矛盾发展",
            "5. **处理伏笔**：回收需要回收的伏笔，埋下新的伏笔",
            "6. **遵守设定**：严格遵守世界观设定",
            "",
            "请开始创作："
        ])
        
        return '\n'.join(prompt_parts)
    
    def _build_story_recap(self, story_context: StoryContext) -> List[str]:
        """构建前情回顾"""
        parts = [
            "## 📖 前情回顾",
            ""
        ]
        
        # 最近3章的详细回顾
        if story_context.recent_chapters:
            parts.append("### 最近章节（重点参考）")
            parts.append("")
            
            for chapter in story_context.recent_chapters:
                parts.append(f"#### 第{chapter['chapter_number']}章：{chapter['title']}")
                parts.append("")
                parts.append(f"**摘要**：{chapter['summary']}")
                parts.append("")
                parts.append("**完整内容**：")
                parts.append(chapter['content'])
                parts.append("")
        
        # 前面章节的简要回顾
        if story_context.mid_chapters:
            parts.append("### 前面章节")
            parts.append("")
            
            for chapter in story_context.mid_chapters:
                parts.append(
                    f"- 第{chapter['chapter_number']}章《{chapter['title']}》："
                    f"{chapter['summary']}"
                )
            
            parts.append("")
        
        # 更早章节
        if story_context.early_chapters:
            parts.append("### 更早章节")
            parts.append("")
            
            for chapter in story_context.early_chapters:
                parts.append(
                    f"- 第{chapter['chapter_number']}章《{chapter['title']}》："
                    f"{chapter['summary']}"
                )
            
            parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_outline_requirements(self, outline_context: OutlineContext) -> List[str]:
        """构建大纲要求"""
        parts = [
            "## 📋 大纲要求",
            ""
        ]
        
        # 当前章节大纲
        if outline_context.current_chapter:
            current = outline_context.current_chapter
            
            parts.append("### 本章要求")
            parts.append("")
            parts.append(f"**章节标题**：{current.get('title', '')}")
            parts.append(f"**章节概要**：{current.get('summary', '')}")
            parts.append("")
            
            if 'key_events' in current and current['key_events']:
                parts.append("**关键事件**（必须包含）：")
                for event in current['key_events']:
                    parts.append(f"- {event}")
                parts.append("")
            
            if 'characters_involved' in current and current['characters_involved']:
                parts.append("**涉及角色**（必须出场）：")
                for char in current['characters_involved']:
                    parts.append(f"- {char}")
                parts.append("")
            
            if 'word_count_target' in current:
                parts.append(f"**目标字数**：{current['word_count_target']} 字")
                parts.append("")
        
        # 承上启下
        if outline_context.previous_chapters or outline_context.next_chapters:
            parts.append("### 承上启下")
            parts.append("")
            
            if outline_context.previous_chapters:
                parts.append("**前文铺垫**：")
                for prev in outline_context.previous_chapters:
                    if prev:
                        parts.append(
                            f"- 第{prev.get('chapter_number')}章："
                            f"{prev.get('summary', '')}"
                        )
                parts.append("")
            
            if outline_context.next_chapters:
                parts.append("**后续预告**：")
                for next_ch in outline_context.next_chapters:
                    if next_ch:
                        parts.append(
                            f"- 第{next_ch.get('chapter_number')}章："
                            f"{next_ch.get('summary', '')}"
                        )
                parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_character_info(self, character_context: CharacterContext) -> List[str]:
        """构建角色信息"""
        parts = [
            "## 👥 角色信息",
            ""
        ]
        
        # 本章主要角色
        if character_context.main_characters:
            parts.append("### 本章主要角色")
            parts.append("")
            
            for char in character_context.main_characters:
                parts.append(f"#### {char['name']}")
                parts.append("")
                
                if char.get('personality'):
                    parts.append(f"**性格**：{char['personality']}")
                if char.get('background'):
                    parts.append(f"**背景**：{char['background']}")
                if char.get('appearance'):
                    parts.append(f"**外貌**：{char['appearance']}")
                
                parts.append("")
                
                if 'development' in char and char['development']:
                    parts.append("**发展轨迹**：")
                    parts.append(char['development'])
                    parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_conflict_progression(self, conflict_context: ConflictContext) -> List[str]:
        """构建矛盾推进"""
        parts = [
            "## ⚔️ 矛盾推进",
            ""
        ]
        
        if conflict_context.active_conflicts:
            parts.append("### 本章活跃的矛盾")
            parts.append("")
            
            for conflict in conflict_context.active_conflicts:
                parts.append(f"#### {conflict['name']}")
                parts.append("")
                parts.append(f"**类型**：{conflict['type']}")
                parts.append(f"**描述**：{conflict['description']}")
                parts.append("")
        else:
            parts.append("本章暂无特定矛盾推进要求。")
            parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_foreshadowing_guide(self, foreshadowing_context: ForeshadowingContext) -> List[str]:
        """构建伏笔指引"""
        parts = [
            "## 🎯 伏笔处理",
            ""
        ]
        
        # 需要回收的伏笔
        if foreshadowing_context.to_resolve:
            parts.append("### 需要回收的伏笔")
            parts.append("")
            
            for foreshadow in foreshadowing_context.to_resolve:
                parts.append(f"- {foreshadow}")
            
            parts.append("")
        
        # 需要埋下的伏笔
        if foreshadowing_context.to_plant:
            parts.append("### 需要埋下的伏笔")
            parts.append("")
            
            for foreshadow in foreshadowing_context.to_plant:
                parts.append(f"- {foreshadow}")
            
            parts.append("")
        
        if not foreshadowing_context.to_resolve and not foreshadowing_context.to_plant:
            parts.append("本章暂无特定伏笔处理要求。")
            parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_world_settings(self, world_context: WorldContext) -> List[str]:
        """构建世界观设定"""
        parts = [
            "## 🌍 世界观设定",
            ""
        ]
        
        if world_context.settings:
            parts.append("### 基本设定")
            parts.append("")
            
            for key, value in world_context.settings.items():
                parts.append(f"**{key}**：{value}")
            
            parts.append("")
        else:
            parts.append("暂无特定世界观设定。")
            parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
