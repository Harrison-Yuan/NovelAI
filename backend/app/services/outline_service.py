import time
import json
from typing import List, Dict, Any, Optional, AsyncGenerator
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.core.logging_config import get_logger
from ..models import Outline, Work, WorkWorldBuilding, WorkConflictSystem
from ..schemas.outline import (
    OutlineCreate, 
    OutlineUpdate, 
    OutlineGenerationRequest,
    OutlineGenerationResponse,
    ChapterOutline,
    OutlineStructure
)
from ..schemas.conflict_system import ConflictEnhancedOutlineRequest
from ..schemas.deepseek import DeepSeekCallRequest, CallType
from .deepseek_service import DeepSeekService
from .conflict_system_service import ConflictSystemService

logger = get_logger(__name__)

class OutlineService:
    def __init__(self, db: Session):
        self.db = db
        self.deepseek_service = DeepSeekService(self.db)
        self.conflict_service = ConflictSystemService(self.db)
    
    def get_work_outlines(self, user_id: int, work_id: str) -> List[Outline]:
        """获取指定作品的所有大纲"""
        return self.db.query(Outline).filter(
            Outline.user_id == user_id,
            Outline.work_id == work_id
        ).order_by(desc(Outline.created_at)).all()
    
    def get_outline_by_id(self, user_id: int, outline_id: str) -> Optional[Outline]:
        """根据ID获取大纲"""
        return self.db.query(Outline).filter(
            Outline.id == outline_id,
            Outline.user_id == user_id
        ).first()
    
    def delete_outline(self, user_id: int, outline_id: str) -> bool:
        """删除大纲"""
        outline = self.get_outline_by_id(user_id, outline_id)
        if outline:
            self.db.delete(outline)
            self.db.commit()
            return True
        return False
    
    async def generate_outline(self, user_id: int, request: OutlineGenerationRequest) -> OutlineGenerationResponse:
        """生成大纲 - 传入作品信息和文章结构内容，返回前端可解析的数据结构"""
        start_time = time.time()
        
        try:
            # 获取作品信息
            work = self.db.query(Work).filter(
                Work.id == request.work_id,
                Work.user_id == user_id
            ).first()
            
            if not work:
                raise ValueError("作品不存在或无权限访问")
            
            # 获取世界观信息
            worldbuilding = self.db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id == request.work_id
            ).first()
            
            # 构建包含作品信息、世界观和矛盾体系的生成提示词
            generation_prompt = self._build_enhanced_generation_prompt(work, worldbuilding, request, user_id)
            
            # 构建生成上下文数据，包含完整的作品信息和世界观信息
            generation_context = {
                "work_id": request.work_id,
                "work_info": {
                    "work_name": work.work_name,
                    "novel_genre": work.novel_genre,
                    "writing_style": work.writing_style,
                    "description": getattr(work, 'description', ''),
                },
                "worldbuilding_info": {
                    "environment_setting": worldbuilding.environment_setting if worldbuilding else None,
                    "social_structure": worldbuilding.social_structure if worldbuilding else None,
                    "rule_system": worldbuilding.rule_system if worldbuilding else None,
                    "historical_background": worldbuilding.historical_background if worldbuilding else None,
                } if worldbuilding else None,
                "narrative_structure": request.narrative_structure,
                "additional_requirements": request.additional_requirements
            }
            
            # 调用DeepSeek API生成大纲
            deepseek_request = DeepSeekCallRequest(
                call_type=CallType.OUTLINE_MAIN,
                user_input=generation_prompt,
                context_data=generation_context
            )
            
            result = await self.deepseek_service.process_call(user_id, deepseek_request)
            
            if not result.success:
                raise ValueError(f"AI生成失败: {getattr(result, 'error_message', '未知错误')}")
            
            # 解析AI响应为前端可直接使用的数据结构
            outline_structure = self._parse_ai_response_for_frontend(
                result.content, 
                request.narrative_structure
            )
            
            # 创建大纲记录
            outline = Outline(
                work_id=request.work_id,
                title=request.title,
                structure=outline_structure.model_dump(),
                generation_prompt=generation_prompt,
                generation_context=generation_context,
                user_id=user_id
            )
            
            # 保存到数据库
            self.db.add(outline)
            self.db.commit()
            self.db.refresh(outline)
            
            # 计算生成时间
            generation_time = time.time() - start_time
            
            # 构建 OutlineResponse 对象
            from app.schemas.outline import OutlineResponse
            outline_response = OutlineResponse(
                id=outline.id,
                work_id=outline.work_id,
                title=outline.title,
                structure=outline_structure,
                generation_prompt=outline.generation_prompt,
                generation_context=outline.generation_context,
                created_at=outline.created_at,
                updated_at=outline.updated_at
            )
            
            # 构建响应
            response = OutlineGenerationResponse(
                outline=outline_response,
                generation_time=generation_time,
                token_usage={"total_tokens": getattr(result, 'tokens_used', 0)} if hasattr(result, 'tokens_used') else None
            )
            
            return response
            
        except Exception as e:
            logger.error(f"生成大纲失败: {str(e)}")
            raise
    
    def _build_enhanced_generation_prompt(self, work: Work, worldbuilding: Optional[WorkWorldBuilding], request: OutlineGenerationRequest, user_id: int = None) -> str:
        """构建包含作品信息、世界观和矛盾体系的增强大纲生成提示词"""
        
        # 基础作品信息
        work_info = f"""作品信息:
- 作品名称: {work.work_name}
- 小说类型: {work.novel_genre}
- 写作风格: {work.writing_style}"""
        
        if hasattr(work, 'description') and work.description:
            work_info += f"\n- 作品描述: {work.description}"
        
        # 世界观信息
        world_info = ""
        if worldbuilding:
            world_info = "\n\n世界观设定:"
            if worldbuilding.environment_setting:
                world_info += f"\n- 环境设定: {worldbuilding.environment_setting}"
            if worldbuilding.social_structure:
                world_info += f"\n- 社会结构: {worldbuilding.social_structure}"
            if worldbuilding.rule_system:
                world_info += f"\n- 规则体系: {worldbuilding.rule_system}"
            if worldbuilding.historical_background:
                world_info += f"\n- 历史背景: {worldbuilding.historical_background}"
        
        # 矛盾体系信息
        conflict_info = ""
        if user_id:
            conflict_summary = self.conflict_service.get_conflict_summary_for_outline(user_id, request.work_id)
            if conflict_summary and conflict_summary.get('has_conflict_system'):
                conflict_info = "\n\n矛盾体系设定:"
                
                # 核心冲突
                if conflict_summary.get('core_conflict'):
                    core_conflict = conflict_summary['core_conflict']
                    conflict_info += f"\n- 核心冲突: {core_conflict.get('description', '')}"
                    if core_conflict.get('conflict_type'):
                        conflict_info += f" (类型: {core_conflict['conflict_type']})"
                
                # 主线冲突
                main_conflicts = conflict_summary.get('main_plot_conflicts', [])
                if main_conflicts:
                    conflict_info += "\n- 主线冲突:"
                    for i, conflict in enumerate(main_conflicts[:3], 1):  # 最多显示3个
                        conflict_info += f"\n  {i}. {conflict.get('description', '')}"
                        if conflict.get('resolution_method'):
                            conflict_info += f" (解决方式: {conflict['resolution_method']})"
                
                # 冲突分布策略
                distribution = conflict_summary.get('distribution_strategy')
                if distribution:
                    conflict_info += "\n- 冲突分布策略:"
                    if distribution.get('opening_conflicts'):
                        conflict_info += f"\n  开篇冲突: {distribution['opening_conflicts']}"
                    if distribution.get('development_conflicts'):
                        conflict_info += f"\n  发展冲突: {distribution['development_conflicts']}"
                    if distribution.get('climax_conflicts'):
                        conflict_info += f"\n  高潮冲突: {distribution['climax_conflicts']}"
                    if distribution.get('resolution_conflicts'):
                        conflict_info += f"\n  结局冲突: {distribution['resolution_conflicts']}"
        
        # 叙事结构要求
        structure_info = f"\n\n叙事结构: {request.narrative_structure}"
        
        # 额外要求
        additional_info = ""
        if request.additional_requirements:
            additional_info = f"\n\n额外要求: {request.additional_requirements}"
        
        # 构建完整提示词
        conflict_integration_prompt = ""
        if conflict_info:
            conflict_integration_prompt = "\n\n矛盾冲突融入要求:\n1. 在章节大纲中合理融入上述矛盾冲突\n2. 确保核心冲突贯穿整个故事\n3. 主线冲突应在适当章节中展开和解决\n4. 根据冲突分布策略安排冲突在各章节中的出现\n5. 每个章节的概要中应体现相关的冲突元素"
        
        base_prompt = f"""{work_info}{world_info}{conflict_info}{structure_info}{additional_info}{conflict_integration_prompt}

请基于以上信息生成详细的章节大纲。要求:
1. 根据叙事结构特点，生成合适数量的章节大纲（通常15-25章）
2. 每个章节只需包含: 章节标题、简短概要（不超过200字）
3. 章节标题要具体且吸引人
4. 章节概要要简洁明了，点明本章的核心内容和推进作用
5. 遵循{request.narrative_structure}的叙事结构
6. 确保章节间有逻辑递进关系
7. 平均每章目标字数: 3000字
{'8. 在章节中合理融入矛盾冲突，确保冲突推动情节发展' if conflict_info else ''}

请以严格的JSON格式返回:
{{
    "total_chapters": 20,
    "target_word_count": 60000,
    "narrative_structure": "{request.narrative_structure}",
    "chapters": [
        {{
            "chapter_number": 1,
            "title": "章节标题",
            "summary": "章节概要，不超过200字，简洁明了地描述本章核心内容{'和相关冲突' if conflict_info else ''}",
            "word_count_target": 3000,
            "notes": "备注信息（可选）{'，包括本章涉及的主要冲突' if conflict_info else ''}"
        }}
    ]
}}

注意: 只生成章节大纲框架，不需要详细的情节内容。
请确保生成15-25个章节，每章节目标字数2000-4000字。"""
        
        return base_prompt
    
    def _parse_ai_response(self, response_text: str) -> OutlineStructure:
        """解析AI响应的大纲数据"""
        try:
            # 尝试直接解析JSON
            data = json.loads(response_text)
            
            # 验证必要字段
            if not isinstance(data, dict):
                raise ValueError("响应不是有效的JSON对象")
            
            if "chapters" not in data:
                raise ValueError("响应中缺少chapters字段")
            
            # 构建章节列表
            chapters = []
            for chapter_data in data["chapters"]:
                chapter = ChapterOutline(
                    chapter_number=chapter_data.get("chapter_number", 0),
                    title=chapter_data.get("title", ""),
                    summary=chapter_data.get("summary", ""),
                    word_count_target=chapter_data.get("word_count_target", 3000),
                    notes=chapter_data.get("notes")
                )
                chapters.append(chapter)
            
            # 构建大纲结构
            structure = OutlineStructure(
                total_chapters=data.get("total_chapters", len(chapters)),
                target_word_count=data.get("target_word_count", 30000),
                narrative_structure=data.get("narrative_structure", "三幕式"),
                chapters=chapters
            )
            
            return structure
            
        except json.JSONDecodeError as e:
            logger.error(f"解析AI响应JSON失败: {e}")
            raise ValueError("AI响应格式错误，无法解析为有效的JSON")
        except Exception as e:
            logger.error(f"解析AI响应失败: {e}")
            raise ValueError(f"解析AI响应失败: {str(e)}")
    
    def _parse_ai_response_for_frontend(self, ai_response: str, narrative_structure: str) -> OutlineStructure:
        """解析AI响应为前端可直接使用的数据结构"""
        try:
            # 清理响应内容，移除可能的markdown标记
            cleaned_response = ai_response.strip()
            if cleaned_response.startswith('```json'):
                cleaned_response = cleaned_response[7:]
            if cleaned_response.endswith('```'):
                cleaned_response = cleaned_response[:-3]
            cleaned_response = cleaned_response.strip()
            
            # 解析JSON
            data = json.loads(cleaned_response)
            
            # 验证必要字段
            if not isinstance(data, dict):
                raise ValueError("响应不是有效的JSON对象")
            
            if "chapters" not in data:
                raise ValueError("响应中缺少chapters字段")
            
            # 构建章节列表，确保数据结构完整
            chapters = []
            for i, chapter_data in enumerate(data["chapters"]):
                chapter = ChapterOutline(
                    chapter_number=chapter_data.get("chapter_number", i + 1),
                    title=chapter_data.get("title", f"第{i + 1}章"),
                    summary=chapter_data.get("summary", ""),
                    word_count_target=chapter_data.get("word_count_target", 3000),
                    notes=chapter_data.get("notes")
                )
                chapters.append(chapter)
            
            # 构建大纲结构，包含前端需要的所有信息
            structure = OutlineStructure(
                total_chapters=data.get("total_chapters", len(chapters)),
                target_word_count=data.get("target_word_count", len(chapters) * 3000),
                narrative_structure=data.get("narrative_structure", narrative_structure),
                chapters=chapters
            )
            
            return structure
            
        except json.JSONDecodeError as e:
            logger.error(f"解析AI响应JSON失败: {e}")
            # 如果JSON解析失败，生成默认的大纲结构
            return self._generate_fallback_outline(narrative_structure)
        except Exception as e:
            logger.error(f"解析AI响应失败: {e}")
            # 如果解析失败，生成默认的大纲结构
            return self._generate_fallback_outline(narrative_structure)
    
    def _generate_fallback_outline(self, narrative_structure: str) -> OutlineStructure:
        """生成默认的大纲结构作为后备方案"""
        chapters = []
        chapter_count = 20  # 默认20章
        
        for i in range(chapter_count):
            chapter = ChapterOutline(
                chapter_number=i + 1,
                title=f"第{i + 1}章",
                summary=f"第{i + 1}章的故事内容概要",
                word_count_target=3000,
                notes=None
            )
            chapters.append(chapter)
        
        return OutlineStructure(
            total_chapters=chapter_count,
            target_word_count=chapter_count * 3000,
            narrative_structure=narrative_structure,
            chapters=chapters
        )
    


    async def generate_outline_stream(self, user_id: int, request: OutlineGenerationRequest) -> AsyncGenerator[Dict[str, Any], None]:
        """流式生成大纲 - 直接返回DeepSeek的原始内容"""
        start_time = time.time()
        
        try:
            # 获取作品信息
            work = self.db.query(Work).filter(
                Work.id == request.work_id,
                Work.user_id == user_id
            ).first()
            
            if not work:
                raise ValueError("作品不存在或无权限访问")
            
            # 获取世界观信息
            worldbuilding = self.db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id == request.work_id
            ).first()
            
            # 构建生成提示词
            generation_prompt = self._build_generation_prompt(work, worldbuilding, request)
            
            # 构建生成上下文
            generation_context = {
                "work_id": request.work_id,
                "narrative_structure": request.narrative_structure,
                "additional_requirements": request.additional_requirements
            }
            
            # 调用DeepSeek API流式生成
            deepseek_request = DeepSeekCallRequest(
                call_type=CallType.OUTLINE_STREAM,
                user_input=generation_prompt,
                context_data=generation_context
            )
            
            # 直接转发DeepSeek的流式响应，不做任何解析处理
            async for chunk in self.deepseek_service.process_call_stream(user_id, deepseek_request):
                # 直接返回DeepSeek的原始响应
                yield chunk
            
        except Exception as e:
            logger.error(f"流式生成大纲失败: {str(e)}")
            yield {
                "type": "error",
                "message": f"生成失败: {str(e)}"
            }
    
    async def generate_conflict_enhanced_outline(self, user_id: int, request: ConflictEnhancedOutlineRequest) -> OutlineGenerationResponse:
        """生成融入矛盾体系的增强大纲"""
        start_time = time.time()
        
        try:
            # 获取作品信息
            work = self.db.query(Work).filter(
                Work.id == request.work_id,
                Work.user_id == user_id
            ).first()
            
            if not work:
                raise ValueError("作品不存在或无权限访问")
            
            # 获取世界观信息
            worldbuilding = self.db.query(WorkWorldBuilding).filter(
                WorkWorldBuilding.work_id == request.work_id
            ).first()
            
            # 获取矛盾体系信息
            conflict_system = self.conflict_service.get_work_conflict_system(user_id, request.work_id)
            
            if not conflict_system:
                # 如果没有矛盾体系，回退到普通大纲生成
                logger.warning(f"Work {request.work_id} has no conflict system, falling back to normal outline generation")
                normal_request = OutlineGenerationRequest(
                    work_id=request.work_id,
                    narrative_structure=request.narrative_structure,
                    additional_requirements=request.additional_requirements
                )
                return await self.generate_outline(user_id, normal_request)
            
            # 构建矛盾体系增强的生成提示词
            generation_prompt = self._build_conflict_enhanced_prompt(work, worldbuilding, conflict_system, request)
            
            # 构建生成上下文数据
            generation_context = {
                "work_id": request.work_id,
                "work_info": {
                    "work_name": work.work_name,
                    "novel_genre": work.novel_genre,
                    "writing_style": work.writing_style,
                    "description": getattr(work, 'description', ''),
                },
                "worldbuilding_info": {
                    "environment_setting": worldbuilding.environment_setting if worldbuilding else None,
                    "social_structure": worldbuilding.social_structure if worldbuilding else None,
                    "rule_system": worldbuilding.rule_system if worldbuilding else None,
                    "historical_background": worldbuilding.historical_background if worldbuilding else None,
                } if worldbuilding else None,
                "conflict_system": {
                    "core_conflict": conflict_system.core_conflict,
                    "main_plot_conflicts": conflict_system.main_plot_conflicts,
                    "episodic_conflicts": conflict_system.episodic_conflicts,
                    "internal_conflicts": conflict_system.internal_conflicts,
                    "story_structure_conflicts": conflict_system.story_structure_conflicts,
                    "conflict_distribution_strategy": conflict_system.conflict_distribution_strategy
                },
                "narrative_structure": request.narrative_structure,
                "additional_requirements": request.additional_requirements,
                "conflict_focus_areas": request.conflict_focus_areas
            }
            
            # 调用DeepSeek API生成大纲
            deepseek_request = DeepSeekCallRequest(
                call_type=CallType.OUTLINE_MAIN,
                user_input=generation_prompt,
                context_data=generation_context
            )
            
            result = await self.deepseek_service.process_call(user_id, deepseek_request)
            
            if not result.success:
                logger.error(f"DeepSeek API call failed: {result.error_message}")
                # 生成备用大纲
                fallback_outline = self._generate_fallback_outline(request.narrative_structure)
                return OutlineGenerationResponse(
                    success=False,
                    outline_data=fallback_outline,
                    generation_time=time.time() - start_time,
                    error_message="AI生成失败，返回备用大纲"
                )
            
            # 解析AI响应
            try:
                outline_data = self._parse_ai_response_for_frontend(result.response_content, request.narrative_structure)
                
                return OutlineGenerationResponse(
                    success=True,
                    outline_data=outline_data,
                    generation_time=time.time() - start_time
                )
            except Exception as parse_error:
                logger.error(f"Failed to parse AI response: {str(parse_error)}")
                # 生成备用大纲
                fallback_outline = self._generate_fallback_outline(request.narrative_structure)
                return OutlineGenerationResponse(
                    success=False,
                    outline_data=fallback_outline,
                    generation_time=time.time() - start_time,
                    error_message="解析AI响应失败，返回备用大纲"
                )
                
        except Exception as e:
            logger.error(f"Error generating conflict-enhanced outline: {str(e)}")
            # 生成备用大纲
            fallback_outline = self._generate_fallback_outline(request.narrative_structure)
            return OutlineGenerationResponse(
                success=False,
                outline_data=fallback_outline,
                generation_time=time.time() - start_time,
                error_message=f"生成大纲时发生错误: {str(e)}"
            )
    
    def _build_conflict_enhanced_prompt(self, work: Work, worldbuilding: Optional[WorkWorldBuilding], conflict_system: WorkConflictSystem, request: ConflictEnhancedOutlineRequest) -> str:
        """构建矛盾体系增强的大纲生成提示词"""
        
        # 基础作品信息
        work_info = f"""作品信息:
- 作品名称: {work.work_name}
- 小说类型: {work.novel_genre}
- 写作风格: {work.writing_style}"""
        
        if hasattr(work, 'description') and work.description:
            work_info += f"\n- 作品描述: {work.description}"
        
        # 世界观信息
        world_info = ""
        if worldbuilding:
            world_info = "\n\n世界观设定:"
            if worldbuilding.environment_setting:
                world_info += f"\n- 环境设定: {worldbuilding.environment_setting}"
            if worldbuilding.social_structure:
                world_info += f"\n- 社会结构: {worldbuilding.social_structure}"
            if worldbuilding.rule_system:
                world_info += f"\n- 规则体系: {worldbuilding.rule_system}"
            if worldbuilding.historical_background:
                world_info += f"\n- 历史背景: {worldbuilding.historical_background}"
        
        # 详细的矛盾体系信息
        conflict_info = "\n\n矛盾体系设定:"
        
        # 核心冲突
        if conflict_system.core_conflict:
            core_conflict = conflict_system.core_conflict
            conflict_info += f"\n- 核心冲突: {core_conflict.get('description', '')}"
            if core_conflict.get('conflict_type'):
                conflict_info += f" (类型: {core_conflict['conflict_type']})"
            if core_conflict.get('participants'):
                conflict_info += f"\n  参与方: {', '.join(core_conflict['participants'])}"
            if core_conflict.get('stakes'):
                conflict_info += f"\n  冲突关键: {core_conflict['stakes']}"
        
        # 主线冲突
        if conflict_system.main_plot_conflicts:
            conflict_info += "\n- 主线冲突:"
            for i, conflict in enumerate(conflict_system.main_plot_conflicts, 1):
                conflict_info += f"\n  {i}. {conflict.get('description', '')}"
                if conflict.get('trigger_condition'):
                    conflict_info += f"\n     触发条件: {conflict['trigger_condition']}"
                if conflict.get('resolution_method'):
                    conflict_info += f"\n     解决方式: {conflict['resolution_method']}"
                if conflict.get('impact_on_story'):
                    conflict_info += f"\n     故事影响: {conflict['impact_on_story']}"
        
        # 情景冲突
        if conflict_system.episodic_conflicts:
            conflict_info += "\n- 情景冲突:"
            for i, conflict in enumerate(conflict_system.episodic_conflicts, 1):
                conflict_info += f"\n  {i}. {conflict.get('description', '')}"
                if conflict.get('scene_context'):
                    conflict_info += f" (场景: {conflict['scene_context']})"
        
        # 内在冲突
        if conflict_system.internal_conflicts:
            conflict_info += "\n- 内在冲突:"
            for i, conflict in enumerate(conflict_system.internal_conflicts, 1):
                conflict_info += f"\n  {i}. {conflict.get('description', '')}"
                if conflict.get('character_name'):
                    conflict_info += f" (角色: {conflict['character_name']})"
        
        # 冲突分布策略
        if conflict_system.conflict_distribution_strategy:
            distribution = conflict_system.conflict_distribution_strategy
            conflict_info += "\n- 冲突分布策略:"
            if distribution.get('opening_conflicts'):
                conflict_info += f"\n  开篇冲突: {distribution['opening_conflicts']}"
            if distribution.get('development_conflicts'):
                conflict_info += f"\n  发展冲突: {distribution['development_conflicts']}"
            if distribution.get('climax_conflicts'):
                conflict_info += f"\n  高潮冲突: {distribution['climax_conflicts']}"
            if distribution.get('resolution_conflicts'):
                conflict_info += f"\n  结局冲突: {distribution['resolution_conflicts']}"
        
        # 叙事结构要求
        structure_info = f"\n\n叙事结构: {request.narrative_structure}"
        
        # 冲突重点关注领域
        focus_info = ""
        if request.conflict_focus_areas:
            focus_info = f"\n\n冲突重点关注: {', '.join(request.conflict_focus_areas)}"
        
        # 额外要求
        additional_info = ""
        if request.additional_requirements:
            additional_info = f"\n\n额外要求: {request.additional_requirements}"
        
        # 构建完整提示词
        base_prompt = f"""{work_info}{world_info}{conflict_info}{structure_info}{focus_info}{additional_info}

请基于以上信息生成融入矛盾体系的详细章节大纲。特别要求:
1. 严格按照矛盾体系设定，将各类冲突合理分布到章节中
2. 确保核心冲突贯穿整个故事，在关键章节中得到体现和推进
3. 主线冲突应在适当的章节中引入、发展和解决
4. 情景冲突和内在冲突要与主要情节线有机结合
5. 根据冲突分布策略，在故事的不同阶段安排相应的冲突
6. 每个章节的概要中必须明确体现相关的冲突元素
7. 章节标题应反映本章的主要冲突或冲突发展
8. 生成15-25个章节，每章节目标字数2000-4000字
9. 遵循{request.narrative_structure}的叙事结构
10. 确保冲突的逐步升级和合理解决

请以严格的JSON格式返回:
{{
    "total_chapters": 20,
    "target_word_count": 60000,
    "narrative_structure": "{request.narrative_structure}",
    "conflict_integration": true,
    "chapters": [
        {{
            "chapter_number": 1,
            "title": "体现冲突的章节标题",
            "summary": "章节概要，必须包含本章的主要冲突元素和推进作用，不超过200字",
            "word_count_target": 3000,
            "primary_conflicts": ["本章涉及的主要冲突类型"],
            "conflict_development": "本章中冲突的发展状态（引入/发展/高潮/解决）",
            "notes": "备注信息，包括冲突处理的具体方式"
        }}
    ]
}}

注意: 这是一个矛盾体系增强的大纲，每个章节都必须与设定的冲突体系紧密结合。"""
        
        return base_prompt
    
    def _build_generation_prompt(self, work: Work, worldbuilding: Optional[WorkWorldBuilding], request: OutlineGenerationRequest) -> str:
        """构建大纲生成提示词"""
        
        # 构建详细的提示词模版
        prompt = f"""你是一位经验丰富的起点白金小说家和故事架构师。现在，请你根据我提供的以下信息，为我创作一份详细的故事大纲。

**第一部分：故事核心基石 (Core Foundation)**

1. **故事类型 (Genre):** {work.novel_genre}

2. **核心概念/一句话简介 (Logline):** {work.work_name} - 基于作品设定的核心故事概念

3. **核心主题 (Theme):** 基于作品类型和设定探讨的深层思想

4. **目标受众与风格 (Audience & Tone):** {work.writing_style}

**第二部分：冲突与人物 (Conflict & Characters)**

1. **核心冲突 (Core Conflict):** 贯穿全文的最大矛盾（需要根据作品设定推导）

2. **主要人物 (Key Characters):**
   * **主角:** 姓名、核心欲望、最大的性格缺陷、人物弧光
   * **反派/对立面:** 姓名或势力名称、目标、为什么与主角对立
   * **关键配角:** 姓名、角色、与主角的关系

**第三部分：世界观信息 (World Building)**"""
        
        # 添加世界观信息
        if worldbuilding:
            if worldbuilding.environment_setting:
                prompt += f"\n\n**环境设定:** {worldbuilding.environment_setting}"
            if worldbuilding.social_structure:
                prompt += f"\n\n**社会结构:** {worldbuilding.social_structure}"
            if worldbuilding.rule_system:
                prompt += f"\n\n**规则体系:** {worldbuilding.rule_system}"
            if worldbuilding.historical_background:
                prompt += f"\n\n**历史背景:** {worldbuilding.historical_background}"
        
        prompt += f"""

**第四部分：结构与篇幅 (Structure & Scope)**

1. **文章结构 (Story Structure):** {request.narrative_structure}

2. **目标篇幅 (Target Length):** 约20-25章，每章3000字左右"""
        
        # 添加额外要求
        if request.additional_requirements:
            prompt += f"\n\n**额外要求:** {request.additional_requirements}"
        
        prompt += f"""

**第五部分：输出要求 (Output Requirements)**

1. 请严格按照我选择的 **{request.narrative_structure}** 来构建大纲。
2. 将大纲分为明确的几个部分（根据叙事结构特点）。
3. 在每个部分中，列出关键的情节节点（章节）。
4. 对于每个情节节点，请简要描述：
   * **事件 (Event):** 发生了什么？
   * **目的 (Purpose):** 这个情节如何推动主线冲突？它展现了人物的哪方面成长？
5. 请在情节中合理地融入主要人物的动机和核心冲突。
6. 请用中文输出。
7. 请逐章节生成，每生成一章就返回该章节的信息，包括：章节标题、章节概要（不超过200字）、字数目标。

请开始生成详细的故事大纲："""
        
        return prompt