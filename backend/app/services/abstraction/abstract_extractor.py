"""
抽象提取服务

从章节内容中提取结构化抽象信息
"""

import logging
from typing import Dict, Any, Optional, List
import json
import re
import hashlib
from sqlalchemy.orm import Session
from app.models import Chapter, Volume, Work, Outline
from app.models.abstracts import ChapterAbstract, VolumeAbstract, WorkAbstract, PlotStructureIndex
from app.services.deepseek_service import DeepSeekService
from app.core.logging_config import get_logger

logger = logging.getLogger(__name__)


class AbstractExtractor:
    """
    抽象提取器
    
    从章节内容提取结构化抽象
    """
    
    def __init__(self, llm_service=None):
        self.llm_service = llm_service
    
    async def extract_chapter_abstract(
        self,
        chapter: Chapter,
        db: Session,
        extraction_level: str = "full"  # "essential", "important", "full"
    ) -> Dict[str, Any]:
        """
        从章节内容提取抽象（15维度分层提取）
        
        Args:
            chapter: 章节对象
            db: 数据库会话
            extraction_level: 提取级别
                - "essential": 必需维度（4个）
                - "important": 必需+重要维度（9个）
                - "full": 完整15维度
            
        Returns:
            章节抽象字典
        """
        if not self.llm_service:
            # 降级方案：简单摘要
            return self._simple_chapter_abstract(chapter)
        
        # 根据提取级别选择提取策略
        if extraction_level == "essential":
            return await self._extract_essential_dimensions(chapter)
        elif extraction_level == "important":
            return await self._extract_important_dimensions(chapter)
        else:  # full
            return await self._extract_full_dimensions(chapter)
        
    
    async def _extract_essential_dimensions(self, chapter: Chapter) -> Dict[str, Any]:
        """
        提取必需维度（第一层：4个维度）
        - 核心情节
        - 角色动态
        - 场景结构
        - 情感基调
        """
        system_prompt = "你是一个专业的小说分析助手，请以JSON格式返回结果。"
        
        user_prompt = f"""
请从以下章节中提取核心抽象信息（第一层：必需维度）：

章节：第{chapter.order}章 {chapter.title}
内容：
{chapter.content[:4000]}

请以JSON格式返回：
{{
  "core_plot": {{
    "summary": "核心情节摘要（100字）",
    "plot_type": "exposition|rising_action|climax|falling_action|resolution",
    "plot_intensity": 1-10,
    "key_events": [
      {{"event": "关键事件", "importance": "critical|major|minor", "timestamp": "时间点（如果有）"}}
    ]
  }},
  "character_dynamics": {{
    "角色名": {{
      "actions": ["主要行为1", "主要行为2"],
      "goals": "本章目标",
      "obstacles": "遇到的障碍",
      "decisions": ["关键决策"],
      "emotional_arc": {{"start": "开始情绪", "end": "结束情绪", "turning_point": "转折点"}},
      "relationships_changed": [{{"with": "角色B", "change": "关系变化"}}],
      "growth": "角色成长"
    }}
  }},
  "scene_structure": {{
    "scenes": [
      {{
        "location": "地点",
        "time": "时间",
        "duration": "时长",
        "participants": ["参与角色"],
        "scene_type": "action|dialogue|description|reflection",
        "purpose": "场景目的",
        "mood": "场景氛围"
      }}
    ],
    "scene_transitions": [{{"from": "场景A", "to": "场景B", "method": "cut|fade|continuous"}}]
  }},
  "emotional_tone": {{
    "primary_emotion": "主要情绪",
    "secondary_emotions": ["次要情绪"],
    "emotional_intensity": 1-10,
    "emotional_variety": "单一|丰富",
    "reader_impact": "预期读者情绪反应"
  }}
}}
"""
        
        try:
            response, tokens_used, cost = await self.llm_service.call_deepseek_api(
                user_input=user_prompt,
                system_prompt=system_prompt,
                max_tokens=1500,
                temperature=0.7
            )
            
            import json
            result = json.loads(response)
            logger.info(f"✅ 必需维度提取成功，使用 {tokens_used} tokens，成本 ${cost:.6f}")
            return result
        
        except Exception as e:
            logger.error(f"提取必需维度失败: {str(e)}")
            return self._simple_chapter_abstract(chapter)
    
    async def _extract_important_dimensions(self, chapter: Chapter) -> Dict[str, Any]:
        """
        提取必需+重要维度（第二层：9个维度）
        在必需维度基础上增加：
        - 矛盾推进
        - 伏笔呼应
        - 时空信息
        - 叙事节奏
        - 章节功能
        """
        # 先提取必需维度
        essential = await self._extract_essential_dimensions(chapter)
        
        # 再提取重要维度
        system_prompt = "你是一个专业的小说分析助手，请以JSON格式返回结果。"
        
        user_prompt = f"""
请从以下章节中提取重要维度的抽象信息：

章节：第{chapter.order}章 {chapter.title}
内容：
{chapter.content[:4000]}

请以JSON格式返回：
{{
  "conflict_progress": {{
    "矛盾名": {{
      "type": "internal|external|interpersonal|societal",
      "stage": "introduction|escalation|peak|resolution",
      "intensity_change": "+2",
      "new_complications": ["新的复杂因素"],
      "resolution_hints": "解决线索"
    }}
  }},
  "foreshadowing_and_callbacks": {{
    "foreshadowing": [
      {{"content": "伏笔内容", "type": "hint|symbol|dialogue|event", "target": "预示的未来", "subtlety": "obvious|moderate|subtle"}}
    ],
    "callbacks": [
      {{"reference": "呼应的前文", "chapter": "第X章", "significance": "意义"}}
    ]
  }},
  "spatiotemporal_info": {{
    "timeline": {{
      "absolute_time": "具体时间（如果有）",
      "relative_time": "故事时间线位置",
      "time_span": "本章时间跨度",
      "time_flow": "linear|flashback|flash_forward|parallel"
    }},
    "locations": [
      {{"name": "地点", "type": "indoor|outdoor|virtual", "significance": "意义", "first_appearance": true|false}}
    ],
    "world_building": ["新增的世界观设定"]
  }},
  "narrative_pacing": {{
    "overall_pace": "slow|moderate|fast|varied",
    "pace_changes": [{{"position": "开头|中间|结尾", "from": "原节奏", "to": "新节奏", "reason": "原因"}}],
    "tension_curve": [0.3, 0.5, 0.7, 0.9, 0.6],
    "pacing_techniques": ["dialogue", "action", "description", "reflection"]
  }},
  "chapter_function": {{
    "primary_function": "exposition|development|climax|transition|resolution",
    "story_contribution": "对整体故事的贡献",
    "can_be_skipped": false,
    "importance_score": 8,
    "dependencies": {{"requires": ["必须先读的章节"], "enables": ["本章使后续章节成为可能"]}}
  }}
}}
"""
        
        try:
            response, tokens_used, cost = await self.llm_service.call_deepseek_api(
                user_input=user_prompt,
                system_prompt=system_prompt,
                max_tokens=1500,
                temperature=0.7
            )
            
            import json
            important = json.loads(response)
            
            # 合并必需维度和重要维度
            result = {**essential, **important}
            logger.info(f"✅ 重要维度提取成功，使用 {tokens_used} tokens，成本 ${cost:.6f}")
            return result
        
        except Exception as e:
            logger.error(f"提取重要维度失败: {str(e)}")
            return essential
    
    async def _extract_full_dimensions(self, chapter: Chapter) -> Dict[str, Any]:
        """
        提取完整15维度（第三层：全部维度）
        在必需+重要维度基础上增加：
        - 感官氛围
        - 叙事视角
        - 对话分析
        - 写作手法
        - 主题意义
        - 创作上下文
        """
        # 先提取必需+重要维度
        important = await self._extract_important_dimensions(chapter)
        
        # 再提取精细维度
        system_prompt = "你是一个专业的小说分析助手，请以JSON格式返回结果。"
        
        user_prompt = f"""
请从以下章节中提取精细维度的抽象信息：

章节：第{chapter.order}章 {chapter.title}
内容：
{chapter.content[:4000]}

请以JSON格式返回：
{{
  "sensory_and_atmosphere": {{
    "dominant_senses": ["visual", "auditory", "tactile", "olfactory", "gustatory"],
    "atmosphere": {{"overall": "整体氛围", "keywords": ["关键词"], "intensity": 1-10}},
    "symbolic_elements": [{{"symbol": "象征物", "meaning": "象征意义"}}]
  }},
  "narrative_perspective": {{
    "pov": "first_person|third_person_limited|third_person_omniscient|second_person",
    "pov_character": "视角角色",
    "pov_shifts": [{{"to_character": "角色", "reason": "原因"}}],
    "narrative_distance": "close|moderate|distant",
    "reliability": "reliable|unreliable"
  }},
  "dialogue_and_monologue": {{
    "dialogue_ratio": 0.4,
    "key_dialogues": [{{"speaker": "说话者", "content": "关键对话", "significance": "意义", "subtext": "潜台词"}}],
    "dialogue_functions": ["reveal_character", "advance_plot", "create_tension", "provide_info"],
    "internal_monologue": [{{"character": "角色", "content": "独白摘要", "reveals": "揭示的信息"}}]
  }},
  "writing_techniques": {{
    "literary_devices": [{{"device": "metaphor|simile|irony|parallelism", "example": "例子", "effect": "效果"}}],
    "narrative_techniques": ["show_not_tell", "in_medias_res", "cliffhanger"],
    "style_features": ["简洁", "华丽", "诗意", "写实"],
    "unique_elements": ["独特写作特点"]
  }},
  "theme_and_meaning": {{
    "themes": [{{"theme": "主题", "how_explored": "探讨方式", "depth": "surface|moderate|deep"}}],
    "moral_questions": ["道德问题"],
    "philosophical_elements": ["哲学思考"],
    "social_commentary": "社会评论"
  }},
  "creation_context": {{
    "continuation_points": ["可以从哪些点继续创作"],
    "unresolved_threads": ["未解决的线索"],
    "setup_for_future": ["为未来章节的铺垫"],
    "creative_opportunities": ["创作机会点"]
  }}
}}
"""
        
        try:
            response, tokens_used, cost = await self.llm_service.call_deepseek_api(
                user_input=user_prompt,
                system_prompt=system_prompt,
                max_tokens=2000,
                temperature=0.7
            )
            
            import json
            refined = json.loads(response)
            
            # 合并所有维度
            result = {**important, **refined}
            logger.info(f"✅ 完整15维度提取成功，使用 {tokens_used} tokens，成本 ${cost:.6f}")
            return result
        
        except Exception as e:
            logger.error(f"提取精细维度失败: {str(e)}")
            return important
    
    def _simple_chapter_abstract(self, chapter: Chapter) -> Dict[str, Any]:
        """
        简单的章节抽象（降级方案）
        
        当LLM不可用时使用
        """
        # 简单截取前300字作为摘要
        content_preview = chapter.content[:300] if len(chapter.content) > 300 else chapter.content
        
        return {
            "core_plot": content_preview,
            "character_actions": {},
            "conflict_progress": {},
            "emotional_tone": "",
            "connection": {
                "from_previous": "",
                "to_next": ""
            }
        }
    
    async def aggregate_volume_abstract(
        self,
        volume: Volume,
        db: Session
    ) -> Dict[str, Any]:
        """
        从卷内所有章节抽象聚合卷级抽象
        
        Args:
            volume: 卷对象
            db: 数据库会话
            
        Returns:
            卷级抽象字典
        """
        # 获取卷内所有章节抽象
        chapter_abstracts = db.query(ChapterAbstract).filter(
            ChapterAbstract.volume_id == volume.id,
            ChapterAbstract.user_id == volume.user_id
        ).order_by(ChapterAbstract.chapter_number).all()
        
        if not chapter_abstracts:
            logger.warning(f"卷 {volume.id} 没有章节抽象")
            return self._simple_volume_abstract(volume)
        
        if not self.llm_service:
            return self._simple_volume_abstract(volume)
        
        # 构建章节抽象摘要
        abstracts_text = "\n\n".join([
            f"第{abs.chapter_number}章：{abs.abstract.get('core_plot', '')}"
            for abs in chapter_abstracts
        ])
        
        prompt = f"""
请从以下章节抽象中聚合出卷级抽象：

卷：第{volume.order}卷 {volume.title}
章节范围：第{chapter_abstracts[0].chapter_number}章 - 第{chapter_abstracts[-1].chapter_number}章

章节抽象：
{abstracts_text}

请以JSON格式返回：
{{
  "theme": "卷主题（50字以内，概括本卷的核心主题）",
  "main_storyline": "主要情节线（200字以内，描述本卷的主要故事发展）",
  "character_growth": {{
    "角色名": "角色在本卷的变化（100字以内）"
  }},
  "conflict_evolution": {{
    "矛盾名": "矛盾的起承转合（100字以内）"
  }},
  "key_turning_points": ["关键转折点1", "关键转折点2"],
  "role_in_story": "在全书中的位置（100字以内，如：开端期/发展期/高潮期）"
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            if not isinstance(result, dict):
                logger.error(f"LLM返回格式错误: {type(result)}")
                return self._simple_volume_abstract(volume)
            
            return result
        
        except Exception as e:
            logger.error(f"聚合卷级抽象失败: {str(e)}")
            return self._simple_volume_abstract(volume)
    
    def _simple_volume_abstract(self, volume: Volume) -> Dict[str, Any]:
        """简单的卷级抽象（降级方案）"""
        return {
            "theme": f"第{volume.order}卷：{volume.title}",
            "main_storyline": "",
            "character_growth": {},
            "conflict_evolution": {},
            "key_turning_points": [],
            "role_in_story": ""
        }
    
    async def integrate_work_abstract(
        self,
        work: Work,
        db: Session
    ) -> Dict[str, Any]:
        """
        从所有卷级抽象整合作品级抽象
        
        Args:
            work: 作品对象
            db: 数据库会话
            
        Returns:
            作品级抽象字典
        """
        # 获取所有卷级抽象
        volume_abstracts = db.query(VolumeAbstract).filter(
            VolumeAbstract.work_id == work.id,
            VolumeAbstract.user_id == work.user_id
        ).order_by(VolumeAbstract.volume_number).all()
        
        if not volume_abstracts:
            logger.warning(f"作品 {work.id} 没有卷级抽象")
            return self._simple_work_abstract(work)
        
        if not self.llm_service:
            return self._simple_work_abstract(work)
        
        # 构建卷级抽象摘要
        volumes_text = "\n\n".join([
            f"第{abs.volume_number}卷：{abs.abstract.get('theme', '')}\n{abs.abstract.get('main_storyline', '')}"
            for abs in volume_abstracts
        ])
        
        prompt = f"""
请从以下卷级抽象中整合出作品级抽象：

作品：{work.work_name}
类型：{work.novel_genre}
风格：{work.writing_style}

卷级抽象：
{volumes_text}

请以JSON格式返回：
{{
  "overall_summary": "整体概要（300字以内，概括全书的核心故事）",
  "core_themes": ["主题1", "主题2", "主题3"],
  "main_characters": {{
    "角色名": {{
      "role": "角色定位（如：主角/导师/反派）",
      "arc": "角色弧光（100字以内，描述角色的成长轨迹）",
      "key_traits": ["特质1", "特质2"]
    }}
  }},
  "main_conflicts": {{
    "内部矛盾": {{
      "矛盾名": "矛盾描述"
    }},
    "外部矛盾": {{
      "矛盾名": "矛盾描述"
    }}
  }},
  "worldbuilding": {{
    "修炼体系": "体系描述",
    "地理设定": "地理描述",
    "势力分布": "势力描述"
  }},
  "narrative_structure": "叙事结构（如：三幕式/起承转合/英雄之旅）"
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            if not isinstance(result, dict):
                logger.error(f"LLM返回格式错误: {type(result)}")
                return self._simple_work_abstract(work)
            
            return result
        
        except Exception as e:
            logger.error(f"整合作品级抽象失败: {str(e)}")
            return self._simple_work_abstract(work)
    
    def _simple_work_abstract(self, work: Work) -> Dict[str, Any]:
        """简单的作品级抽象（降级方案）"""
        return {
            "overall_summary": f"{work.work_name}：{work.core_selling_point or ''}",
            "core_themes": [work.core_theme] if work.core_theme else [],
            "main_characters": {},
            "main_conflicts": {
                "内部矛盾": {},
                "外部矛盾": {}
            },
            "worldbuilding": {},
            "narrative_structure": ""
        }
    
    async def generate_plot_structure_index(
        self,
        work: Work,
        current_chapter: int,
        db: Session
    ) -> Dict[str, Any]:
        """
        生成情节进展索引
        
        基于作品级抽象和大纲，划分开端/发展/高潮/结局
        
        Args:
            work: 作品对象
            current_chapter: 当前章节号
            db: 数据库会话
            
        Returns:
            情节进展索引字典
        """
        # 获取作品级抽象
        work_abstract = db.query(WorkAbstract).filter(
            WorkAbstract.work_id == work.id
        ).first()
        
        # 获取大纲
        outline = None
        if work.outline_template_id:
            outline = db.query(Outline).filter(
                Outline.id == work.outline_template_id
            ).first()
        
        if not self.llm_service or not work_abstract:
            return self._simple_plot_structure(work, current_chapter, outline)
        
        prompt = f"""
请基于作品抽象和大纲，生成情节进展索引：

作品抽象：
{work_abstract.abstract.get('overall_summary', '')}

大纲：
{outline.structure if outline else '无大纲'}

当前章节：{current_chapter}

请将全书划分为开端/发展/高潮/结局四个阶段，并以JSON格式返回：
{{
  "plot_structure": {{
    "opening": {{
      "chapters": [起始章节, 结束章节],
      "stage": "开端期",
      "summary": "阶段摘要（200字以内）",
      "key_events": ["关键事件1", "关键事件2"],
      "character_state": {{"角色名": "状态描述"}},
      "conflict_state": {{"矛盾名": "状态描述"}}
    }},
    "development": {{...}},
    "climax": {{...}},
    "ending": {{...}}
  }},
  "current_position": {{
    "chapter": {current_chapter},
    "stage": "当前阶段（开端期/发展期/高潮期/结局期）",
    "progress": "百分比",
    "stage_progress": "阶段内进度"
  }}
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            if not isinstance(result, dict):
                logger.error(f"LLM返回格式错误: {type(result)}")
                return self._simple_plot_structure(work, current_chapter, outline)
            
            return result
        
        except Exception as e:
            logger.error(f"生成情节进展索引失败: {str(e)}")
            return self._simple_plot_structure(work, current_chapter, outline)
    
    def _simple_plot_structure(
        self,
        work: Work,
        current_chapter: int,
        outline: Optional[Outline]
    ) -> Dict[str, Any]:
        """简单的情节进展索引（降级方案）"""
        # 简单按章节数划分
        total_chapters = 100  # 默认假设100章
        
        if outline and outline.structure:
            total_chapters = outline.structure.get('total_chapters', 100)
        
        opening_end = int(total_chapters * 0.2)
        development_end = int(total_chapters * 0.6)
        climax_end = int(total_chapters * 0.9)
        
        # 确定当前阶段
        if current_chapter <= opening_end:
            stage = "开端期"
        elif current_chapter <= development_end:
            stage = "发展期"
        elif current_chapter <= climax_end:
            stage = "高潮期"
        else:
            stage = "结局期"
        
        return {
            "plot_structure": {
                "opening": {
                    "chapters": [1, opening_end],
                    "stage": "开端期",
                    "summary": "",
                    "key_events": [],
                    "character_state": {},
                    "conflict_state": {}
                },
                "development": {
                    "chapters": [opening_end + 1, development_end],
                    "stage": "发展期",
                    "summary": "",
                    "key_events": [],
                    "character_state": {},
                    "conflict_state": {}
                },
                "climax": {
                    "chapters": [development_end + 1, climax_end],
                    "stage": "高潮期",
                    "summary": "",
                    "key_events": [],
                    "character_state": {},
                    "conflict_state": {}
                },
                "ending": {
                    "chapters": [climax_end + 1, total_chapters],
                    "stage": "结局期",
                    "summary": "",
                    "key_events": [],
                    "character_state": {},
                    "conflict_state": {}
                }
            },
            "current_position": {
                "chapter": current_chapter,
                "stage": stage,
                "progress": f"{current_chapter / total_chapters * 100:.1f}%",
                "stage_progress": ""
            }
        }


# ==================== 全局实例 ====================

_abstract_extractor: Optional[AbstractExtractor] = None


def get_abstract_extractor(llm_service=None) -> AbstractExtractor:
    """获取抽象提取器实例"""
    global _abstract_extractor
    
    if _abstract_extractor is None:
        _abstract_extractor = AbstractExtractor(llm_service)
    
    return _abstract_extractor
