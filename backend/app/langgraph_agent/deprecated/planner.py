"""
Planner Subagent - 规划子Agent

负责复杂任务的多轮深度规划：
1. 理解意图
2. 查询上下文（调用工具）
3. 检测冲突
4. 结构规划
5. 任务拆解
6. 自我验证

LLM 自主规划，通过工具描述理解能力边界。
"""

import json
import asyncio
from typing import Dict, List, Optional, Any
from dataclasses import asdict

from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.langgraph_agent.artifacts import CreationPlanArtifact, ArtifactStore
from app.services.project.project_context import project_context
from app.services.world_bible import WorldBibleStore

logger = get_logger(__name__)


def assess_complexity(request: str, context: Dict = None) -> str:
    """
    评估任务复杂度
    
    Returns:
        "simple" | "medium" | "complex"
    """
    request_lower = request.lower()
    
    # 复杂任务标志
    complex_indicators = [
        # 🔥 续写/生成类任务必须触发 Planner
        "续写" in request,
        "生成" in request and ("章节" in request or "内容" in request),
        "帮我写" in request,
        "创作" in request,
        # 其他复杂任务
        "重构" in request or "重写" in request,
        "多章节" in request or "批量" in request,
        "大纲" in request and "设计" in request,
        "角色设计" in request,
        "世界观" in request and ("设计" in request or "扩展" in request),
        len(request) > 300,  # 长请求通常复杂
    ]
    
    # 简单任务标志
    simple_indicators = [
        "查询" in request or "介绍" in request or "是谁" in request,
        "润色" in request and "重写" not in request,
        "统计" in request,
        "格式" in request,
        len(request) < 50,  # 短请求通常简单
    ]
    
    # 判断
    if any(complex_indicators):
        return "complex"
    elif any(simple_indicators):
        return "simple"
    else:
        return "medium"


class PlannerSubagent:
    """规划子Agent - 多轮深度规划"""
    
    def __init__(self, project_path: str = None, model: str = "deepseek"):
        self.project_path = project_path or str(project_context.get_project_path())
        self.llm = get_llm_provider(model)
        self.artifact_store = ArtifactStore()
    
    async def _thoughtful_llm_call(
        self, 
        prompt: str, 
        thought_instruction: str = "你的分析总结（一句话，用于展示给用户）",
        default_thought: str = "分析完成",
        default_result: Dict = None
    ) -> Dict:
        """
        🔥 通用的 LLM 调用，自动处理 thought 字段
        
        Args:
            prompt: 原始 prompt（不含 thought 说明）
            thought_instruction: thought 字段的说明
            default_thought: 失败时的默认思考内容
            default_result: 失败时的默认返回值
            
        Returns:
            Dict，包含 _thought 字段（LLM 生成的阶段性思考）
        """
        # 在 prompt 末尾添加 thought 要求
        full_prompt = f"""{prompt}

注意：返回的 JSON 必须包含 "thought" 字段：{thought_instruction}
"""
        response = await self.llm.chat([Message(role="user", content=full_prompt)])
        
        try:
            result = self._extract_json(response)
            # 提取 thought 并重命名为 _thought
            result["_thought"] = result.pop("thought", default_thought)
            return result
        except:
            if default_result is None:
                default_result = {}
            default_result["_thought"] = default_thought
            return default_result
    
    async def create_plan(
        self, 
        request: str, 
        context: Dict,
        session_id: str
    ) -> CreationPlanArtifact:
        """
        创建创作计划（多轮规划）
        
        Args:
            request: 用户请求
            context: 上下文信息
            session_id: 会话ID
            
        Returns:
            CreationPlanArtifact
        """
        logger.info(f"🧠 Planner Subagent 开始规划...")
        
        artifact = CreationPlanArtifact()
        
        # 🔥 导入 SSE 推送函数
        from app.langgraph_agent.sse_helper import (
            push_progress, push_mode_change, push_task_card, 
            push_execution_block, get_next_block_id
        )
        
        # 🔥 初始化缓存管理器
        from app.langgraph_agent.cache.manager import get_intermediate_state_manager
        from app.langgraph_agent.cache.models import TTLPresets
        cache_mgr = get_intermediate_state_manager(session_id)
        
        TOTAL_ROUNDS = 6
        
        # 🔥 辅助函数：创建或更新执行块
        round_blocks = {}  # 存储每轮的 block_id
        
        async def push_round(round_name: str, title: str, status: str, content: str = None):
            """推送规划轮次执行块"""
            if round_name not in round_blocks:
                round_blocks[round_name] = get_next_block_id(session_id)
            await push_execution_block(
                block_id=round_blocks[round_name],
                block_type="thinking",
                title=title,
                status=status,
                content=content
            )
        
        async def save_step(step_number: int, step_name: str, data: dict, summary: str):
            """保存规划步骤到中间状态缓存"""
            try:
                await cache_mgr.save_planner_step(
                    step_number=step_number,
                    step_name=step_name,
                    data=data,
                    summary=summary,
                    keywords=[step_name] + list(data.keys())[:3],
                    ttl_seconds=TTLPresets.LONG  # 24 小时
                )
            except Exception as e:
                logger.warning(f"⚠️ 保存 planner 步骤失败: {e}")
        
        try:
            # 🔥 推送模式切换
            await push_mode_change("planning", "复杂任务，启动深度规划")
            
            # 🔥 推送任务卡片
            await push_task_card(
                title="创作任务规划",
                summary=f"分析请求: {request[:50]}..."
            )
            
            # ===== 第一轮：理解意图 =====
            await push_round("round_1", "📖 理解意图", "running", "分析用户请求...")
            await push_progress(1, TOTAL_ROUNDS, "分析用户请求...", "planning")
            logger.info("📖 第1轮：理解意图...")
            
            intent = await self._analyze_intent(request, context)
            artifact.main_plot = intent.get("main_plot", "")
            artifact.chapter_order = intent.get("chapter_order")
            artifact.estimated_words = intent.get("estimated_words", 2000)
            
            # 🔥 提取 LLM 生成的思考（阶段性结果）
            intent_thought = intent.get("_thought", f"理解请求：{request[:30]}...")
            
            # 后备方案：正则提取章节号
            if artifact.chapter_order is None:
                import re
                match = re.search(r'第?(\d+)章?', request)
                if match:
                    artifact.chapter_order = int(match.group(1))
                    logger.info(f"📌 从请求中提取章节号: {artifact.chapter_order}")
            
            # 终极后备：获取章节总数+1
            if artifact.chapter_order is None:
                await push_round("round_1", "📖 理解意图", "running", "自动获取章节总数...")
                try:
                    from app.tools.registry import get_tool_registry
                    registry = get_tool_registry()
                    tree_result = await registry.execute("get_chapter_tree", {})
                    if tree_result.success and tree_result.data:
                        total_chapters = tree_result.data.get("total_chapters", 0)
                        if total_chapters > 0:
                            artifact.chapter_order = total_chapters + 1
                            artifact.main_plot = f"续写第{artifact.chapter_order}章"
                        else:
                            artifact.chapter_order = 1
                            artifact.main_plot = "创建第1章"
                except Exception as e:
                    logger.warning(f"获取章节树失败: {e}")
                    artifact.chapter_order = 1
            
            # 🔥 使用 LLM 生成的思考作为阶段性结果
            await push_round("round_1", "📖 理解意图", "completed", 
                f"{intent_thought} 接下来获取角色和伏笔信息来保持连贯性。")
            # 🔥 保存步骤输出到缓存
            await save_step(1, "intent", intent, f"意图分析: {artifact.main_plot[:50]}")
            await asyncio.sleep(0.3)
            
            # ===== 第二轮：查询上下文 =====
            await push_round("round_2", "🔍 查询上下文", "running")
            await push_progress(2, TOTAL_ROUNDS, "获取角色、伏笔等信息...", "planning")
            logger.info("🔍 第2轮：查询上下文...")
            
            context_data = await self._gather_context(intent)
            artifact.characters = context_data.get("characters", [])
            artifact.character_states = context_data.get("states", {})
            artifact.active_hooks = context_data.get("hooks", [])
            
            await push_round("round_2", "🔍 查询上下文", "completed",
                f"找到 {len(artifact.characters)} 个角色，{len(artifact.active_hooks)} 个伏笔。接下来检查是否存在矛盾...")
            # 🔥 保存步骤输出到缓存
            await save_step(2, "context", context_data, f"上下文: {len(artifact.characters)}角色, {len(artifact.active_hooks)}伏笔")
            await asyncio.sleep(0.3)
            
            # ===== 第三轮：冲突预检 =====
            await push_round("round_3", "⚠️ 冲突预检", "running")
            await push_progress(3, TOTAL_ROUNDS, "检测潜在矛盾...", "planning")
            logger.info("⚠️ 第3轮：冲突预检...")
            
            conflicts = await self._detect_conflicts(artifact, context_data)
            artifact.potential_conflicts = conflicts.get("issues", [])
            artifact.conflict_resolutions = conflicts.get("resolutions", [])
            
            # 🔥 使用 LLM 生成的思考作为阶段性结果
            conflict_thought = conflicts.get("_thought", "冲突检查完成")
            await push_round("round_3", "⚠️ 冲突预检", "completed", 
                f"{conflict_thought} 现在设计章节结构...")
            # 🔥 保存步骤输出到缓存
            await save_step(3, "conflicts", conflicts, f"冲突: {len(artifact.potential_conflicts)}个")
            await asyncio.sleep(0.3)
            
            # ===== 第四轮：结构规划 =====
            await push_round("round_4", "📝 结构规划", "running")
            await push_progress(4, TOTAL_ROUNDS, "设计章节场景...", "planning")
            logger.info("📝 第4轮：结构规划...")
            
            structure = await self._plan_structure(request, artifact, context_data)
            artifact.scene_outline = structure.get("scenes", [])
            artifact.chapter_ending = structure.get("ending", "")
            artifact.hooks_to_resolve = structure.get("hooks_to_resolve", [])
            
            # 🔥 使用 LLM 生成的思考作为阶段性结果
            structure_thought = structure.get("_thought", f"规划了{len(artifact.scene_outline)}个场景")
            await push_round("round_4", "📝 结构规划", "completed",
                f"{structure_thought} 接下来拆解具体执行任务...")
            # 🔥 保存步骤输出到缓存
            await save_step(4, "structure", structure, f"结构: {len(artifact.scene_outline)}场景")
            await asyncio.sleep(0.3)
            
            # ===== 第五轮：任务拆解 =====
            await push_round("round_5", "📋 任务拆解", "running")
            await push_progress(5, TOTAL_ROUNDS, "生成执行步骤...", "planning")
            logger.info("📋 第5轮：任务拆解...")
            
            artifact.tasks = await self._decompose_tasks(artifact)
            
            await push_round("round_5", "📋 任务拆解", "completed",
                f"拆解为 {len(artifact.tasks)} 个任务。进行最终验证...")
            # 🔥 保存步骤输出到缓存
            await save_step(5, "tasks", {"tasks": artifact.tasks}, f"任务: {len(artifact.tasks)}个")
            await asyncio.sleep(0.3)
            
            # ===== 第六轮：自我验证 =====
            await push_round("round_6", "✅ 自我验证", "running")
            await push_progress(6, TOTAL_ROUNDS, "检查计划完整性...", "planning")
            logger.info("✅ 第6轮：自我验证...")
            
            validation = await self._self_validate(artifact)
            
            # 🔥 使用 LLM 生成的思考作为阶段性结果
            validation_thought = validation.get("_thought", "验证完成")
            
            if not validation.get("valid", True):
                await push_round("round_6", "✅ 自我验证", "running", "发现问题，正在修正...")
                artifact = await self._refine_plan(artifact, validation.get("issues", []))
                await push_round("round_6", "✅ 自我验证", "completed", 
                    f"{validation_thought} 计划已修正，共{len(artifact.tasks)}个执行任务。")
            else:
                await push_round("round_6", "✅ 自我验证", "completed", 
                    f"{validation_thought} 请确认是否开始创作。")
            
            # 🔥 保存步骤输出到缓存
            await save_step(6, "validation", validation, f"验证: valid={validation.get('valid', True)}")
            
            # 保存 Artifact
            self.artifact_store.save(artifact, session_id)
            
            # 🔥 推送完成进度
            await push_progress(TOTAL_ROUNDS, TOTAL_ROUNDS, "规划完成，等待确认", "planning")
            
            # 🔥 更新任务卡片
            await push_task_card(
                title="创作任务规划",
                summary=f"第{artifact.chapter_order}章 - {artifact.main_plot[:30]}..."
            )
            
            logger.info(f"✅ 规划完成: artifact_id={artifact.artifact_id}")
            return artifact
            
        except Exception as e:
            logger.error(f"❌ 规划失败: {e}", exc_info=True)
            artifact.potential_conflicts.append(f"规划过程出错: {str(e)}")
            return artifact
    
    async def _analyze_intent(self, request: str, context: Dict) -> Dict:
        """第一轮：理解意图"""
        prompt = f"""分析以下创作请求的意图：

用户请求：{request}

当前上下文：
- 当前章节: {context.get('current_chapter', '未知')}
- 作品名称: {context.get('work_name', '未知')}

请提取：
1. main_plot: 主线剧情（一句话概括）
2. chapter_order: 章节序号（如果涉及具体章节）
3. characters: 涉及的角色名称列表
4. estimated_words: 预计字数
5. special_requirements: 特殊要求

返回JSON格式。
"""
        # 🔥 使用通用组件
        return await self._thoughtful_llm_call(
            prompt=prompt,
            thought_instruction="你对这个请求的理解（一句话）",
            default_thought=f"用户希望{request[:30]}...",
            default_result={
                "main_plot": request[:100],
                "chapter_order": context.get("current_chapter"),
                "characters": [],
                "estimated_words": 2000
            }
        )
    
    async def _gather_context(self, intent: Dict) -> Dict:
        """第二轮：查询上下文（统一从 World Bible 向量索引查询）
        
        策略：
        - 使用 World Bible 向量搜索获取语义相关的角色、伏笔、冲突
        - 从 L1 摘要获取近期剧情和前文衔接
        - World Bible JSON 获取文风等全局设定
        """
        chapter_order = intent.get("chapter_order", 1)
        main_plot = intent.get("main_plot", "")
        character_names = intent.get("characters", [])  # 🔥 从意图中提取角色名
        
        # 并行查询
        results = await asyncio.gather(
            # 1. L1 摘要 + 前文衔接
            self._query_continuation_context(chapter_order),
            # 2. World Bible 向量搜索（基于意图查询相关上下文）
            self._query_world_bible_semantic(main_plot, character_names),
            # 3. World Bible 全局设定（JSON）
            self._query_world_bible_settings(),
            return_exceptions=True
        )
        
        continuation_ctx = results[0] if isinstance(results[0], dict) else {}
        semantic_ctx = results[1] if isinstance(results[1], dict) else {}
        world_bible_ctx = results[2] if isinstance(results[2], dict) else {}
        
        return {
            # 从 L1 获取的章节摘要
            "chapter_summaries": continuation_ctx.get("chapter_summaries", []),
            "recent_events": continuation_ctx.get("events", []),
            "tail_content": continuation_ctx.get("tail_content", ""),
            # 🔥 从 World Bible 向量搜索获取的语义相关上下文
            "characters": semantic_ctx.get("characters", []),
            "states": semantic_ctx.get("states", {}),
            "hooks": semantic_ctx.get("hooks", []) or world_bible_ctx.get("hooks", []),
            "conflicts": semantic_ctx.get("conflicts", []) or world_bible_ctx.get("conflicts", []),
            "concepts": semantic_ctx.get("concepts", []),
            "relations": semantic_ctx.get("relations", []),
            # 从 World Bible JSON 获取的全局设定
            "progress": world_bible_ctx.get("progress", {}),
            "outline": world_bible_ctx.get("outline", {}),
            "current_volume": world_bible_ctx.get("current_volume", {}),
            "timeline": world_bible_ctx.get("timeline", {}),
            "recent_arcs": world_bible_ctx.get("recent_arcs", []),
            "style": world_bible_ctx.get("style", {}),
        }
    
    async def _query_characters(self, names: List[str]) -> Dict:
        """查询角色信息（并行）"""
        if not names:
            return {"entities": [], "states": {}}
        
        try:
            from app.novel_tools.agent.graph_tools import query_entities
            
            # 并行查询所有角色
            async def query_single(name: str):
                try:
                    result = await query_entities(entity_name=name)
                    if result.success and result.data:
                        return result.data.get("entities", [])
                    return []
                except:
                    return []
            
            results = await asyncio.gather(*[query_single(name) for name in names[:5]])
            
            entities = []
            states = {}
            for name, result_entities in zip(names[:5], results):
                entities.extend(result_entities)
                for entity in result_entities:
                    if entity.get("name") == name:
                        states[name] = entity.get("description", "")[:100]
            
            return {"entities": [e.get("name") for e in entities], "states": states}
        except Exception as e:
            logger.warning(f"查询角色失败: {e}")
            return {"entities": names, "states": {}}
    
    async def _query_recent_chapters(self, chapter_order: int) -> str:
        """查询最近章节摘要（并行）"""
        try:
            from app.novel_tools.query.chapter_query import ChapterQueryService
            
            service = ChapterQueryService(self.project_path)
            
            # 并行获取前2章
            orders = list(range(max(1, chapter_order - 2), chapter_order))
            
            async def get_chapter_summary(order: int):
                try:
                    chapter = await service.get_chapter_by_order(order)
                    if chapter:
                        content = chapter.get("content", "")
                        summary = content[-300:] if len(content) > 300 else content
                        return f"第{order}章：{summary}"
                    return None
                except:
                    return None
            
            results = await asyncio.gather(*[get_chapter_summary(o) for o in orders])
            return "\n\n".join([r for r in results if r])
        except Exception as e:
            logger.warning(f"查询章节失败: {e}")
            return ""
    
    async def _query_active_hooks(self) -> List[str]:
        """查询活跃伏笔"""
        try:
            store = WorldBibleStore(self.project_path)
            wb = store.load()
            
            if wb.hooks and wb.hooks.open_loops:
                return [h.description for h in wb.hooks.open_loops if h.status == "active"][:5]
            return []
        except Exception as e:
            logger.warning(f"查询伏笔失败: {e}")
            return []
    
    async def _query_world_bible(self) -> Dict:
        """查询 World Bible（旧版，保留兼容）"""
        try:
            store = WorldBibleStore(self.project_path)
            wb = store.load()
            
            return {
                "style": {
                    "pov": wb.style.features.pov if wb.style and wb.style.features else None,
                    "tone": wb.style.features.tone if wb.style and wb.style.features else None
                } if wb.style else {},
                "entity_count": len(wb.entities) if wb.entities else 0
            }
        except Exception as e:
            logger.warning(f"查询 World Bible 失败: {e}")
            return {}
    
    async def _query_continuation_context(self, chapter_order: int) -> Dict:
        """获取续写上下文（使用新工具）"""
        try:
            from app.novel_tools.agent.context_tools import get_continuation_context_tool
            
            result = await get_continuation_context_tool(
                current_chapter=chapter_order,
                summary_count=5,
                tail_chars=500,
                include_events=True
            )
            
            if result.success:
                return result.data
            return {}
        except Exception as e:
            logger.warning(f"获取续写上下文失败: {e}")
            return {}
    
    async def _query_world_bible_semantic(self, query: str, character_names: List[str] = None) -> Dict:
        """从 World Bible 向量索引语义搜索相关上下文
        
        🔥 策略：分类分别查询，然后汇总
        - 角色：用意图中的角色名 + "主角"查询
        - 伏笔/冲突：用意图查询
        - 概念/关系：用意图查询
        
        Args:
            query: 搜索查询（通常是用户意图或主线剧情）
            character_names: 可选的角色名列表（用于专门查询角色）
            
        Returns:
            语义相关的角色、伏笔、冲突、概念等
        """
        if not query:
            return {}
        
        try:
            from app.services.world_bible.vectorizer import WorldBibleVectorizer
            
            vectorizer = WorldBibleVectorizer(self.project_path)
            
            # 🔥 分类查询（并行执行）
            async def query_characters():
                """专门查询角色"""
                chars = []
                states = {}
                
                # 1. 用意图中的角色名查询
                if character_names:
                    for name in character_names[:5]:
                        results = await vectorizer.search(name, top_k=3)
                        for doc in results:
                            if doc.get("type") == "entity" and doc.get("subtype") == "person":
                                char_name = doc.get("name", "")
                                if char_name and char_name not in chars:
                                    chars.append(char_name)
                                    text = doc.get("text", "")
                                    if "。" in text:
                                        states[char_name] = text.split("。", 1)[1][:100]
                
                # 2. 用"主角 主要角色"兜底
                if len(chars) < 3:
                    results = await vectorizer.search("主角 主要角色 人物", top_k=10)
                    for doc in results:
                        if doc.get("type") == "entity" and doc.get("subtype") == "person":
                            char_name = doc.get("name", "")
                            if char_name and char_name not in chars:
                                chars.append(char_name)
                                text = doc.get("text", "")
                                if "。" in text:
                                    states[char_name] = text.split("。", 1)[1][:100]
                
                return chars[:10], states
            
            async def query_hooks():
                """专门查询伏笔"""
                hooks = []
                results = await vectorizer.search(f"伏笔 {query}", top_k=10)
                for doc in results:
                    if doc.get("type") == "foreshadowing":
                        hooks.append(doc.get("text", "").replace("伏笔：", ""))
                return hooks[:5]
            
            async def query_conflicts():
                """专门查询冲突"""
                conflicts = []
                results = await vectorizer.search(f"冲突 矛盾 {query}", top_k=10)
                for doc in results:
                    if doc.get("type") == "conflict":
                        conflicts.append(doc.get("text", "").replace("冲突：", ""))
                return conflicts[:3]
            
            async def query_concepts_relations():
                """查询概念和关系"""
                concepts = []
                relations = []
                results = await vectorizer.search(query, top_k=20)
                for doc in results:
                    doc_type = doc.get("type", "")
                    if doc_type == "concept":
                        concepts.append(doc.get("name", ""))
                    elif doc_type == "relation":
                        rel_text = f"{doc.get('source', '')} 与 {doc.get('target', '')} 的关系：{doc.get('relation_type', '')}"
                        relations.append(rel_text)
                return concepts[:5], relations[:5]
            
            # 🔥 并行执行所有查询
            char_result, hooks, conflicts, concept_rel = await asyncio.gather(
                query_characters(),
                query_hooks(),
                query_conflicts(),
                query_concepts_relations()
            )
            
            characters, states = char_result
            concepts, relations = concept_rel
            
            logger.info(f"✅ World Bible 分类查询: 角色{len(characters)}, 伏笔{len(hooks)}, 冲突{len(conflicts)}, 概念{len(concepts)}")
            
            return {
                "characters": characters,
                "states": states,
                "hooks": hooks,
                "conflicts": conflicts,
                "concepts": concepts,
                "relations": relations
            }
        except Exception as e:
            logger.warning(f"World Bible 向量搜索失败: {e}")
            import traceback
            traceback.print_exc()
            return {}
    
    async def _query_world_bible_settings(self) -> Dict:
        """获取 World Bible 完整上下文
        
        Planner 规划任务前需要知道：
        - 大纲（Outline）: 作品目标、核心设定、卷/章规划
        - 进度（Meta）: latest_chapter
        - 时间线（Timeline）: book_summary, 最近剧情弧
        - 伏笔/冲突（Hooks）
        - 文风（Style）
        """
        try:
            store = WorldBibleStore(self.project_path)
            wb = store.load()
            
            result = {}
            
            # 1. 进度信息（Meta）
            if wb.meta:
                result["progress"] = {
                    "latest_chapter": wb.meta.latest_chapter,
                    "project_id": wb.meta.project_id
                }
            
            # 2. 大纲信息（Outline）
            if wb.outline:
                result["outline"] = {
                    "title": wb.outline.title,
                    "genre": wb.outline.genre,
                    "core_premise": wb.outline.core_premise,
                    "main_conflict": wb.outline.main_conflict,
                    "target_word_count": wb.outline.target_word_count
                }
                # 当前卷大纲
                if wb.outline.volumes:
                    current_vol = wb.outline.volumes[-1]  # 最新卷
                    result["current_volume"] = {
                        "title": current_vol.title,
                        "summary": current_vol.summary,
                        "main_conflict": current_vol.main_conflict,
                        "status": current_vol.status
                    }
            
            # 3. 时间线概要（Timeline）
            if wb.timeline:
                result["timeline"] = {
                    "book_summary": wb.timeline.book_summary[:500] if wb.timeline.book_summary else ""
                }
                # 最近剧情弧
                if wb.timeline.arcs:
                    recent_arcs = wb.timeline.arcs[-3:]  # 最近3个弧
                    result["recent_arcs"] = [
                        {"name": arc.name, "summary": arc.summary[:100] if arc.summary else ""}
                        for arc in recent_arcs
                    ]
            
            # 4. 文风设定
            if wb.style and wb.style.features:
                result["style"] = {
                    "pov": wb.style.features.pov,
                    "tone": wb.style.features.tone,
                    "pace": wb.style.features.pace
                }
            
            # 5. 活跃伏笔（从 Foreshadowing 获取）
            if wb.foreshadowing and wb.foreshadowing.items:
                active_hooks = [h for h in wb.foreshadowing.items if h.status != "Resolved"][:5]
                result["hooks"] = [h.desc for h in active_hooks]
            
            # 6. 活跃冲突（从 Conflicts 获取）
            if wb.conflicts and wb.conflicts.items:
                active_conflicts = [c for c in wb.conflicts.items if c.status != "Resolved"][:3]
                result["conflicts"] = [c.desc for c in active_conflicts]
            
            logger.info(f"✅ World Bible 上下文加载成功: progress={result.get('progress')}, outline={bool(result.get('outline'))}")
            return result
        except Exception as e:
            logger.warning(f"获取 World Bible 设定失败: {e}")
            return {}
    
    async def _detect_conflicts(self, artifact: CreationPlanArtifact, context: Dict) -> Dict:
        """第三轮：检测潜在冲突"""
        prompt = f"""分析以下创作计划是否与已有设定冲突：

主线剧情：{artifact.main_plot}
涉及角色：{artifact.characters}
角色状态：{artifact.character_states}
活跃伏笔：{context.get('hooks', [])}

请检查：
1. 角色能力/性格是否一致
2. 时间线是否合理
3. 地点是否正确
4. 伏笔使用是否恰当

返回JSON，必须包含以下字段:
- thought: 你的分析总结（一句话，用于展示给用户，说明检查结果和下一步计划）
- issues: 发现的冲突列表
- resolutions: 解决方案列表

如果无冲突: {{"thought": "检查完成，未发现明显矛盾，现在开始设计章节结构", "issues": [], "resolutions": []}}
"""
        response = await self.llm.chat([Message(role="user", content=prompt)])
        
        try:
            result = self._extract_json(response)
            result["_thought"] = result.pop("thought", "冲突检查完成")
            return result
        except:
            return {"issues": [], "resolutions": [], "_thought": "未发现明显冲突，继续规划"}
    
    async def _plan_structure(self, request: str, artifact: CreationPlanArtifact, context: Dict) -> Dict:
        """第四轮：结构规划
        
        基于 World Bible 和 L1 上下文生成智能场景大纲
        """
        # 提取上下文信息
        chapter_summaries = context.get("chapter_summaries", [])
        recent_summary = ""
        if chapter_summaries:
            recent_summary = "\n".join([
                f"- 第{s.get('order')}章《{s.get('title', '')}》: {s.get('summary', '')[:100]}"
                for s in chapter_summaries[-3:]  # 最近3章
            ])
        
        tail_content = context.get("tail_content", "")[:300]  # 前文衔接
        style = context.get("style", {})
        hooks = context.get("hooks", [])
        conflicts = context.get("conflicts", [])
        
        # 新增：大纲和进度信息
        progress = context.get("progress", {})
        outline = context.get("outline", {})
        current_volume = context.get("current_volume", {})
        timeline = context.get("timeline", {})
        recent_arcs = context.get("recent_arcs", [])
        
        prompt = f"""你是一个专业小说创作规划师。基于以下作品上下文，为第{artifact.chapter_order}章规划详细的场景大纲。

## 用户请求
{request}

## 作品全局信息

### 大纲
- 题材: {outline.get('genre', '未知')}
- 核心设定: {outline.get('core_premise', '未设定')}
- 全书主线矛盾: {outline.get('main_conflict', '未设定')}
- 当前卷: {current_volume.get('title', '未知')}（{current_volume.get('summary', '无摘要')[:100]}）
- 当前卷矛盾: {current_volume.get('main_conflict', '无')}

### 进度
- 最新章节: 第{progress.get('latest_chapter', '?')}章


### 全书概要
{timeline.get('book_summary', '（无全书概要）')[:300]}

### 最近剧情弧
{chr(10).join([f"- {arc.get('name', '')}: {arc.get('summary', '')}" for arc in recent_arcs]) if recent_arcs else "（无剧情弧数据）"}

## 近期上下文

### 最近章节摘要
{recent_summary if recent_summary else "（无摘要数据）"}

### 前文衔接（第{artifact.chapter_order - 1 if artifact.chapter_order else '?'}章结尾）
{tail_content if tail_content else "（无前文数据）"}

### 文风设定
- 人称: {style.get('pov', '未知')}
- 基调: {style.get('tone', '未知')}
- 节奏: {style.get('pace', '未知')}

### 活跃伏笔
{chr(10).join(['- ' + h for h in hooks[:5]]) if hooks else "（无活跃伏笔）"}

### 活跃冲突
{chr(10).join(['- ' + c for c in conflicts[:3]]) if conflicts else "（无活跃冲突）"}

## 任务
请基于以上上下文，规划第{artifact.chapter_order}章的内容：

1. **scenes**: 3-5个具体场景（每个场景包含：地点、人物、核心事件）
2. **ending**: 章节结尾方向（悬念/温馨/转折/高潮等）
3. **hooks_to_resolve**: 本章可以回收的伏笔（从活跃伏笔中选择）
4. **new_hooks**: 本章可以埋设的新伏笔（可选）

**重要**: 场景必须紧密衔接前文，保持剧情连贯性！

5. **thought**: 你对本章规划的一句话总结

返回JSON格式：
```json
{{
  "thought": "你的规划总结",
  "scenes": ["场景1描述", "场景2描述", ...],
  "ending": "结尾方向",
  "hooks_to_resolve": ["伏笔1", ...],
  "new_hooks": ["新伏笔1", ...]
}}
```
"""
        # 🔥 使用通用组件
        return await self._thoughtful_llm_call(
            prompt=prompt,
            thought_instruction="你对本章规划的一句话总结（展示给用户看）",
            default_thought="场景规划完成",
            default_result={
                "scenes": [artifact.main_plot],
                "ending": "待定",
                "hooks_to_resolve": []
            }
        )
    
    async def _decompose_tasks(self, artifact: CreationPlanArtifact) -> List[Dict]:
        """第五轮：任务拆解
        
        续写逻辑：
        1. 先获取章节树，确定目标章节是否存在
        2. 不存在 → 创建章节 → 生成内容
        3. 已存在 → 获取章节详情 → 续写/追加内容
        """
        tasks = []
        step = 1
        
        # 任务1：获取章节树（确定章节是否存在）
        tasks.append({
            "step": step,
            "task_id": str(step),
            "tool_name": "get_chapter_tree",
            "tool_display": "获取章节列表",
            "description": "获取章节树结构，确定目标章节是否存在",
            "tool_args": {},
            "status": "pending"
        })
        step += 1
        
        # 任务2：获取创作上下文
        tasks.append({
            "step": step,
            "task_id": str(step),
            "tool_name": "get_continuation_context",
            "tool_display": "获取续写上下文",
            "description": f"获取第{artifact.chapter_order}章的续写上下文",
            "tool_args": {
                "current_chapter": artifact.chapter_order,
                "summary_count": 5,
                "tail_chars": 500
            },
            "status": "pending",
            "dependencies": [1]
        })
        step += 1
        
        # 任务3：生成章节内容
        # 注：实际执行时，如果章节不存在会先创建
        tasks.append({
            "step": step,
            "task_id": str(step),
            "tool_name": "generate_chapter_content",
            "tool_display": f"生成第{artifact.chapter_order}章内容",
            "description": f"根据上下文生成第{artifact.chapter_order}章的内容",
            "tool_args": {
                "chapter_order": artifact.chapter_order,
                "target_word_count": artifact.estimated_words,
                "outline": "\n".join(artifact.scene_outline) if artifact.scene_outline else artifact.main_plot,
                "user_requirements": artifact.main_plot
            },
            "status": "pending",
            "dependencies": [1, 2]
        })
        
        return tasks
    
    async def _self_validate(self, artifact: CreationPlanArtifact) -> Dict:
        """第六轮：自我验证"""
        prompt = f"""验证以下创作计划的完整性：

主线剧情：{artifact.main_plot}
场景大纲：{artifact.scene_outline}
潜在冲突：{artifact.potential_conflicts}
任务数量：{len(artifact.tasks)}

检查：
1. 主线是否清晰
2. 场景是否完整
3. 冲突是否已有解决方案
4. 任务拆解是否合理

返回JSON，必须包含:
- thought: 你的验证总结（一句话，用于展示给用户）
- valid: true/false
- issues: 发现的问题列表
"""
        # 🔥 使用通用组件
        return await self._thoughtful_llm_call(
            prompt=prompt,
            thought_instruction="你的验证总结（一句话）",
            default_thought="验证完成",
            default_result={"valid": True, "issues": []}
        )
    
    async def _refine_plan(self, artifact: CreationPlanArtifact, issues: List[str]) -> CreationPlanArtifact:
        """修正计划"""
        for issue in issues:
            artifact.potential_conflicts.append(f"[自检发现] {issue}")
        return artifact
    
    def _extract_json(self, text: str) -> Dict:
        """从文本中提取 JSON"""
        # 尝试找到 JSON 块
        import re
        
        # 方法1：直接解析
        try:
            return json.loads(text)
        except:
            pass
        
        # 方法2：找 {} 块
        match = re.search(r'\{[\s\S]*\}', text)
        if match:
            try:
                return json.loads(match.group())
            except:
                pass
        
        # 方法3：找 ``` 代码块
        match = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
        if match:
            try:
                return json.loads(match.group(1))
            except:
                pass
        
        raise ValueError(f"无法从响应中提取 JSON: {text[:200]}")
