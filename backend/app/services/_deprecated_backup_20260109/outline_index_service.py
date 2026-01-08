"""
大纲索引服务

为AI创作提供大纲指引和冲突检测。

核心功能：
1. 大纲向量化索引：将大纲结构转换为向量，支持语义检索
2. 创作前检索：根据章节位置检索相关大纲内容
3. 冲突检测：检测AI创作内容是否与大纲冲突
4. 自动调整：基于大纲进行内容调整建议
"""

import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
import hashlib
import json

from app.services.search.faiss_local_search import VectorIndexEngine
from app.models import Outline, Chapter, Work

logger = logging.getLogger(__name__)


@dataclass
class OutlineGuidance:
    """大纲指引"""
    chapter_number: int
    chapter_title: str
    chapter_summary: str  # 本章应该写什么
    key_events: List[str]  # 本章的关键事件
    plot_requirements: List[str]  # 情节要求
    character_requirements: List[str]  # 角色要求
    word_count_target: int
    notes: Optional[str] = None
    
    # 上下文信息
    previous_chapters_summary: Optional[str] = None  # 前面章节的概要
    next_chapters_preview: Optional[str] = None  # 后续章节的预告


@dataclass
class OutlineConflict:
    """大纲冲突"""
    conflict_type: str  # plot/character/event/logic
    severity: str  # high/medium/low
    description: str  # 冲突描述
    outline_requirement: str  # 大纲要求
    actual_content: str  # 实际内容
    suggestion: str  # 调整建议
    
    # 定位信息
    chapter_number: int
    conflict_location: Optional[str] = None  # 冲突位置（段落/句子）


class OutlineIndexService:
    """
    大纲索引服务
    
    为AI创作提供大纲驱动的指引和检测
    """
    
    def __init__(self, faiss_service: VectorIndexEngine):
        self.faiss_service = faiss_service
        self.outline_cache: Dict[str, Dict] = {}  # outline_id -> outline_data
        self.chapter_outline_mapping: Dict[str, str] = {}  # chapter_id -> outline_id
    
    # ==================== 大纲索引 ====================
    
    async def index_outline(
        self,
        outline: Outline,
        work_id: str,
        user_id: int
    ) -> bool:
        """
        索引大纲内容
        
        将大纲的每个章节计划向量化，支持语义检索
        
        Args:
            outline: 大纲对象
            work_id: 作品ID
            user_id: 用户ID
            
        Returns:
            是否成功
        """
        try:
            logger.info(f"📋 索引大纲: {outline.id} ({outline.title})")
            
            # 1. 解析大纲结构
            structure = outline.structure
            if isinstance(structure, str):
                structure = json.loads(structure)
            
            chapters = structure.get('chapters', [])
            if not chapters:
                logger.warning(f"大纲 {outline.id} 没有章节数据")
                return False
            
            # 2. 为每个章节计划创建向量
            indexed_count = 0
            for chapter_plan in chapters:
                # 构建章节计划的完整文本
                chapter_text = self._build_chapter_plan_text(chapter_plan, structure)
                
                # 生成唯一ID
                chapter_number = chapter_plan.get('chapter_number', 0)
                doc_id = f"outline_{outline.id}_ch{chapter_number}"
                
                # 向量化并索引
                await self.faiss_service.add_or_update_content(
                    content_id=doc_id,
                    content=chapter_text,
                    user_id=user_id,
                    metadata={
                        "type": "outline_chapter",
                        "outline_id": outline.id,
                        "work_id": work_id,
                        "chapter_number": chapter_number,
                        "chapter_title": chapter_plan.get('title', ''),
                        "summary": chapter_plan.get('summary', ''),
                        "word_count_target": chapter_plan.get('word_count_target', 0),
                        "notes": chapter_plan.get('notes', '')
                    }
                )
                
                indexed_count += 1
            
            # 3. 缓存大纲数据
            self.outline_cache[outline.id] = {
                "outline_id": outline.id,
                "work_id": work_id,
                "title": outline.title,
                "structure": structure,
                "indexed_at": "now"  # TODO: 使用实际时间
            }
            
            logger.info(f"✅ 大纲索引完成: {indexed_count} 个章节计划")
            return True
            
        except Exception as e:
            logger.error(f"索引大纲失败: {str(e)}", exc_info=True)
            return False
    
    def _build_chapter_plan_text(
        self,
        chapter_plan: Dict,
        structure: Dict
    ) -> str:
        """
        构建章节计划的完整文本（用于向量化）
        
        包含：章节标题、概要、关键信息、上下文
        """
        parts = []
        
        # 1. 章节基本信息
        chapter_number = chapter_plan.get('chapter_number', 0)
        title = chapter_plan.get('title', '')
        summary = chapter_plan.get('summary', '')
        
        parts.append(f"第{chapter_number}章：{title}")
        parts.append(f"章节概要：{summary}")
        
        # 2. 关键信息
        if chapter_plan.get('notes'):
            parts.append(f"备注：{chapter_plan['notes']}")
        
        # 3. 叙事结构上下文
        narrative_structure = structure.get('narrative_structure', '')
        if narrative_structure:
            parts.append(f"叙事结构：{narrative_structure}")
        
        # 4. 字数目标
        word_count = chapter_plan.get('word_count_target', 0)
        if word_count:
            parts.append(f"目标字数：{word_count}")
        
        return '\n'.join(parts)
    
    # ==================== 创作前：大纲检索 ====================
    
    async def get_chapter_guidance(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        outline_id: Optional[str] = None
    ) -> Optional[OutlineGuidance]:
        """
        获取章节创作指引
        
        在AI创作前，检索大纲中对应章节的要求
        
        Args:
            work_id: 作品ID
            chapter_number: 章节编号
            user_id: 用户ID
            outline_id: 大纲ID（可选，如果不提供则使用作品关联的大纲）
            
        Returns:
            章节创作指引
        """
        try:
            logger.info(f"📖 获取章节 {chapter_number} 的创作指引")
            
            # 1. 获取大纲
            outline_data = await self._get_outline_data(work_id, user_id, outline_id)
            if not outline_data:
                logger.warning(f"未找到作品 {work_id} 的大纲")
                return None
            
            structure = outline_data['structure']
            chapters = structure.get('chapters', [])
            
            # 2. 查找对应章节的计划
            chapter_plan = None
            for ch in chapters:
                if ch.get('chapter_number') == chapter_number:
                    chapter_plan = ch
                    break
            
            if not chapter_plan:
                logger.warning(f"大纲中未找到第 {chapter_number} 章的计划")
                return None
            
            # 3. 提取关键信息
            summary = chapter_plan.get('summary', '')
            notes = chapter_plan.get('notes', '')
            
            # 从 notes 中解析关键事件、角色等
            key_events, plot_reqs, char_reqs = self._parse_chapter_notes(notes)
            
            # 4. 获取上下文信息
            prev_summary = self._get_previous_chapters_summary(chapters, chapter_number)
            next_preview = self._get_next_chapters_preview(chapters, chapter_number)
            
            # 5. 构建指引
            guidance = OutlineGuidance(
                chapter_number=chapter_number,
                chapter_title=chapter_plan.get('title', ''),
                chapter_summary=summary,
                key_events=key_events,
                plot_requirements=plot_reqs,
                character_requirements=char_reqs,
                word_count_target=chapter_plan.get('word_count_target', 3000),
                notes=notes,
                previous_chapters_summary=prev_summary,
                next_chapters_preview=next_preview
            )
            
            logger.info(f"✅ 章节指引生成完成: {len(key_events)} 个关键事件")
            return guidance
            
        except Exception as e:
            logger.error(f"获取章节指引失败: {str(e)}", exc_info=True)
            return None
    
    def _parse_chapter_notes(self, notes: Optional[str]) -> Tuple[List[str], List[str], List[str]]:
        """
        解析章节备注，提取关键事件、情节要求、角色要求
        
        备注格式示例：
        "关键事件: 修炼, 警告, 返回 | 涉及角色: 李墨, 神秘人物 | 情节: 师门危机开始显现"
        """
        key_events = []
        plot_reqs = []
        char_reqs = []
        
        if not notes:
            return key_events, plot_reqs, char_reqs
        
        # 简单解析（可以用更复杂的NLP）
        parts = notes.split('|')
        for part in parts:
            part = part.strip()
            
            if part.startswith('关键事件:'):
                events_str = part.replace('关键事件:', '').strip()
                key_events = [e.strip() for e in events_str.split(',')]
            
            elif part.startswith('涉及角色:'):
                chars_str = part.replace('涉及角色:', '').strip()
                char_reqs = [c.strip() for c in chars_str.split(',')]
            
            elif part.startswith('情节:'):
                plot_str = part.replace('情节:', '').strip()
                plot_reqs = [plot_str]
        
        return key_events, plot_reqs, char_reqs
    
    def _get_previous_chapters_summary(
        self,
        chapters: List[Dict],
        current_chapter_number: int,
        context_window: int = 3
    ) -> str:
        """
        获取前面章节的概要（提供上下文）
        """
        prev_chapters = [
            ch for ch in chapters
            if ch.get('chapter_number', 0) < current_chapter_number
        ]
        
        # 取最近的几章
        prev_chapters = sorted(
            prev_chapters,
            key=lambda x: x.get('chapter_number', 0),
            reverse=True
        )[:context_window]
        
        if not prev_chapters:
            return "这是第一章"
        
        summaries = [
            f"第{ch.get('chapter_number')}章 {ch.get('title')}: {ch.get('summary', '')[:100]}"
            for ch in reversed(prev_chapters)
        ]
        
        return '\n'.join(summaries)
    
    def _get_next_chapters_preview(
        self,
        chapters: List[Dict],
        current_chapter_number: int,
        preview_window: int = 2
    ) -> str:
        """
        获取后续章节的预告（提供方向感）
        """
        next_chapters = [
            ch for ch in chapters
            if ch.get('chapter_number', 0) > current_chapter_number
        ]
        
        # 取接下来的几章
        next_chapters = sorted(
            next_chapters,
            key=lambda x: x.get('chapter_number', 0)
        )[:preview_window]
        
        if not next_chapters:
            return "这是最后一章"
        
        previews = [
            f"第{ch.get('chapter_number')}章 {ch.get('title')}: {ch.get('summary', '')[:100]}"
            for ch in next_chapters
        ]
        
        return '\n'.join(previews)
    
    async def _get_outline_data(
        self,
        work_id: str,
        user_id: int,
        outline_id: Optional[str] = None
    ) -> Optional[Dict]:
        """
        获取大纲数据（优先从缓存）
        """
        # 1. 如果指定了 outline_id，直接使用
        if outline_id and outline_id in self.outline_cache:
            return self.outline_cache[outline_id]
        
        # 2. 从数据库查询
        # TODO: 实现数据库查询
        # 这里需要查询 Work 表，获取 outline_template_id
        # 然后查询 Outline 表
        
        return None
    
    # ==================== 创作后：冲突检测 ====================
    
    async def detect_conflicts(
        self,
        chapter: Chapter,
        user_id: int,
        outline_id: Optional[str] = None
    ) -> List[OutlineConflict]:
        """
        检测AI创作内容与大纲的冲突
        
        Args:
            chapter: 章节对象（包含AI创作的内容）
            user_id: 用户ID
            outline_id: 大纲ID（可选）
            
        Returns:
            冲突列表
        """
        try:
            logger.info(f"🔍 检测章节 {chapter.id} 与大纲的冲突")
            
            conflicts = []
            
            # 1. 获取章节的创作指引
            guidance = await self.get_chapter_guidance(
                chapter.work_id,
                chapter.order,
                user_id,
                outline_id
            )
            
            if not guidance:
                logger.warning(f"未找到章节 {chapter.order} 的大纲指引，跳过冲突检测")
                return conflicts
            
            # 2. 检测各类冲突
            
            # 2.1 情节冲突：检查关键事件是否出现
            plot_conflicts = await self._detect_plot_conflicts(
                chapter, guidance
            )
            conflicts.extend(plot_conflicts)
            
            # 2.2 角色冲突：检查要求的角色是否出场
            character_conflicts = await self._detect_character_conflicts(
                chapter, guidance
            )
            conflicts.extend(character_conflicts)
            
            # 2.3 字数冲突：检查字数是否符合目标
            word_count_conflicts = self._detect_word_count_conflicts(
                chapter, guidance
            )
            conflicts.extend(word_count_conflicts)
            
            # 2.4 逻辑冲突：检查是否与前后章节逻辑一致
            # TODO: 需要更复杂的LLM分析
            
            logger.info(f"✅ 冲突检测完成: 发现 {len(conflicts)} 个冲突")
            return conflicts
            
        except Exception as e:
            logger.error(f"冲突检测失败: {str(e)}", exc_info=True)
            return []
    
    async def _detect_plot_conflicts(
        self,
        chapter: Chapter,
        guidance: OutlineGuidance
    ) -> List[OutlineConflict]:
        """
        检测情节冲突
        
        检查大纲要求的关键事件是否在章节中出现
        """
        conflicts = []
        content = chapter.content or ''
        
        for event in guidance.key_events:
            # 简单检查：事件关键词是否出现在内容中
            # TODO: 使用更智能的语义匹配
            if event not in content:
                conflict = OutlineConflict(
                    conflict_type="plot",
                    severity="high",
                    description=f"大纲要求的关键事件未出现",
                    outline_requirement=f"本章应包含事件：{event}",
                    actual_content=f"章节内容中未找到相关描述",
                    suggestion=f"建议在章节中添加关于 '{event}' 的情节",
                    chapter_number=chapter.order
                )
                conflicts.append(conflict)
        
        return conflicts
    
    async def _detect_character_conflicts(
        self,
        chapter: Chapter,
        guidance: OutlineGuidance
    ) -> List[OutlineConflict]:
        """
        检测角色冲突
        
        检查大纲要求的角色是否出场
        """
        conflicts = []
        content = chapter.content or ''
        
        for character in guidance.character_requirements:
            # 简单检查：角色名是否出现
            # TODO: 使用角色提及检测服务
            if character not in content:
                conflict = OutlineConflict(
                    conflict_type="character",
                    severity="medium",
                    description=f"大纲要求的角色未出场",
                    outline_requirement=f"本章应涉及角色：{character}",
                    actual_content=f"章节内容中未提及该角色",
                    suggestion=f"建议在章节中添加角色 '{character}' 的戏份",
                    chapter_number=chapter.order
                )
                conflicts.append(conflict)
        
        return conflicts
    
    def _detect_word_count_conflicts(
        self,
        chapter: Chapter,
        guidance: OutlineGuidance
    ) -> List[OutlineConflict]:
        """
        检测字数冲突
        """
        conflicts = []
        
        actual_count = chapter.word_count or 0
        target_count = guidance.word_count_target
        
        # 允许 ±20% 的偏差
        min_count = target_count * 0.8
        max_count = target_count * 1.2
        
        if actual_count < min_count:
            conflict = OutlineConflict(
                conflict_type="word_count",
                severity="low",
                description=f"章节字数不足",
                outline_requirement=f"目标字数：{target_count}",
                actual_content=f"实际字数：{actual_count}",
                suggestion=f"建议补充 {int(min_count - actual_count)} 字以上",
                chapter_number=chapter.order
            )
            conflicts.append(conflict)
        
        elif actual_count > max_count:
            conflict = OutlineConflict(
                conflict_type="word_count",
                severity="low",
                description=f"章节字数超标",
                outline_requirement=f"目标字数：{target_count}",
                actual_content=f"实际字数：{actual_count}",
                suggestion=f"建议精简 {int(actual_count - max_count)} 字以上",
                chapter_number=chapter.order
            )
            conflicts.append(conflict)
        
        return conflicts
    
    # ==================== AI反思和调整 ====================
    
    async def generate_adjustment_prompt(
        self,
        chapter: Chapter,
        conflicts: List[OutlineConflict],
        guidance: OutlineGuidance
    ) -> str:
        """
        生成AI调整提示词
        
        基于检测到的冲突，生成让AI反思和调整的提示词
        
        Args:
            chapter: 章节对象
            conflicts: 冲突列表
            guidance: 大纲指引
            
        Returns:
            调整提示词
        """
        if not conflicts:
            return ""
        
        # 按严重程度排序
        high_conflicts = [c for c in conflicts if c.severity == "high"]
        medium_conflicts = [c for c in conflicts if c.severity == "medium"]
        low_conflicts = [c for c in conflicts if c.severity == "low"]
        
        prompt_parts = [
            "# 大纲冲突检测报告",
            "",
            f"你创作的第{chapter.order}章《{chapter.title}》与大纲存在以下冲突，请进行反思和调整：",
            ""
        ]
        
        # 1. 高优先级冲突
        if high_conflicts:
            prompt_parts.append("## 🔴 高优先级冲突（必须修改）")
            for i, conflict in enumerate(high_conflicts, 1):
                prompt_parts.append(f"\n### {i}. {conflict.description}")
                prompt_parts.append(f"- **大纲要求**：{conflict.outline_requirement}")
                prompt_parts.append(f"- **实际内容**：{conflict.actual_content}")
                prompt_parts.append(f"- **调整建议**：{conflict.suggestion}")
        
        # 2. 中优先级冲突
        if medium_conflicts:
            prompt_parts.append("\n## 🟡 中优先级冲突（建议修改）")
            for i, conflict in enumerate(medium_conflicts, 1):
                prompt_parts.append(f"\n### {i}. {conflict.description}")
                prompt_parts.append(f"- **大纲要求**：{conflict.outline_requirement}")
                prompt_parts.append(f"- **调整建议**：{conflict.suggestion}")
        
        # 3. 低优先级冲突
        if low_conflicts:
            prompt_parts.append("\n## 🟢 低优先级冲突（可选修改）")
            for i, conflict in enumerate(low_conflicts, 1):
                prompt_parts.append(f"\n### {i}. {conflict.description}")
                prompt_parts.append(f"- **调整建议**：{conflict.suggestion}")
        
        # 4. 大纲要求回顾
        prompt_parts.extend([
            "",
            "---",
            "",
            "## 📋 大纲要求回顾",
            "",
            f"**章节概要**：{guidance.chapter_summary}",
            ""
        ])
        
        if guidance.key_events:
            prompt_parts.append(f"**关键事件**：{', '.join(guidance.key_events)}")
        
        if guidance.character_requirements:
            prompt_parts.append(f"**涉及角色**：{', '.join(guidance.character_requirements)}")
        
        if guidance.plot_requirements:
            prompt_parts.append(f"**情节要求**：{', '.join(guidance.plot_requirements)}")
        
        # 5. 调整指令
        prompt_parts.extend([
            "",
            "---",
            "",
            "## 🔧 调整指令",
            "",
            "请基于以上冲突报告和大纲要求，对章节内容进行调整：",
            "",
            "1. **优先解决高优先级冲突**：确保关键情节和角色符合大纲",
            "2. **保持原有优点**：保留创作中的精彩部分",
            "3. **自然融合**：调整后的内容要与原文自然衔接",
            "4. **符合大纲**：始终以大纲为准，不要偏离主线",
            "",
            "请输出调整后的完整章节内容。"
        ])
        
        return '\n'.join(prompt_parts)
    
    # ==================== 辅助方法 ====================
    
    async def remove_outline_index(
        self,
        outline_id: str,
        user_id: int
    ) -> bool:
        """
        删除大纲索引
        """
        try:
            logger.info(f"🗑️ 删除大纲索引: {outline_id}")
            
            # 1. 从缓存中删除
            if outline_id in self.outline_cache:
                del self.outline_cache[outline_id]
            
            # 2. 从向量索引中删除
            # TODO: 需要删除所有 outline_{outline_id}_ch* 的文档
            
            logger.info(f"✅ 大纲索引删除完成")
            return True
            
        except Exception as e:
            logger.error(f"删除大纲索引失败: {str(e)}", exc_info=True)
            return False


# ==================== 全局实例 ====================

_outline_index_service: Optional[OutlineIndexService] = None


def get_outline_index_service(
    faiss_service: Optional[VectorIndexEngine] = None
) -> OutlineIndexService:
    """获取大纲索引服务实例"""
    global _outline_index_service
    
    if _outline_index_service is None:
        if faiss_service is None:
            from app.services.search.faiss_local_search import get_vector_index
            faiss_service = await get_vector_index()
        
        _outline_index_service = OutlineIndexService(faiss_service)
    
    return _outline_index_service
