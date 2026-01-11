"""
Planner Subagent - 规划子Agent

负责复杂任务的多轮深度规划：
1. 理解意图 + 工作流路由
2. 查询上下文（调用工具）
3. 检测冲突
4. 结构规划
5. 任务拆解
6. 自我验证

集成 Memory Bank 工作流作为知识库参考。
"""

import json
import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import asdict

from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.langgraph_agent.artifacts import CreationPlanArtifact, ArtifactStore
from app.services.project.project_context import project_context
from app.services.world_bible import WorldBibleStore

logger = get_logger(__name__)

# Memory Bank 工作流路由配置
WORKFLOW_ROUTER = {
    "generation": {
        "keywords": ["续写", "生成", "写一段", "帮我写", "继续写", "创作"],
        "file": "@generation.md",
        "description": "内容生成工作流"
    },
    "polishing": {
        "keywords": ["润色", "优化", "改写", "美化", "修饰"],
        "file": "@polishing.md",
        "description": "文本润色工作流"
    },
    "creation": {
        "keywords": ["新建小说", "新建作品", "开始创作", "新故事"],
        "file": "@creation.md",
        "description": "新建项目工作流"
    },
    "consistency": {
        "keywords": ["检测", "分析矛盾", "逻辑问题", "一致性"],
        "file": "@consistency.md",
        "description": "一致性检测工作流"
    },
    "query": {
        "keywords": ["查询", "有哪些", "是什么", "告诉我", "介绍"],
        "file": "@query.md",
        "description": "信息查询工作流"
    },
    "editing": {
        "keywords": ["修改", "删除", "移动", "重命名", "更新"],
        "file": "@editing.md",
        "description": "编辑修改工作流"
    }
}

MEMORY_BANK_ROOT = Path(__file__).parent.parent.parent.parent / "memory-bank"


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
        
        try:
            # 第零轮：工作流路由（读取 Memory Bank 最佳实践）
            logger.info("📚 第0轮：工作流路由...")
            workflow_type, workflow_content = self._route_workflow(request)
            logger.info(f"  路由到: {workflow_type}")
            
            # 第一轮：理解意图（结合工作流最佳实践）
            logger.info("📖 第1轮：理解意图...")
            intent = await self._analyze_intent(request, context, workflow_content)
            artifact.main_plot = intent.get("main_plot", "")
            artifact.chapter_order = intent.get("chapter_order")
            artifact.estimated_words = intent.get("estimated_words", 2000)
            
            # 第二轮：查询上下文
            logger.info("🔍 第2轮：查询上下文...")
            context_data = await self._gather_context(intent)
            artifact.characters = context_data.get("characters", [])
            artifact.character_states = context_data.get("states", {})
            artifact.active_hooks = context_data.get("hooks", [])
            
            # 第三轮：冲突预检
            logger.info("⚠️ 第3轮：冲突预检...")
            conflicts = await self._detect_conflicts(artifact, context_data)
            artifact.potential_conflicts = conflicts.get("issues", [])
            artifact.conflict_resolutions = conflicts.get("resolutions", [])
            
            # 第四轮：结构规划
            logger.info("📝 第4轮：结构规划...")
            structure = await self._plan_structure(request, artifact, context_data)
            artifact.scene_outline = structure.get("scenes", [])
            artifact.chapter_ending = structure.get("ending", "")
            artifact.hooks_to_resolve = structure.get("hooks_to_resolve", [])
            
            # 第五轮：任务拆解
            logger.info("📋 第5轮：任务拆解...")
            artifact.tasks = await self._decompose_tasks(artifact)
            
            # 第六轮：自我验证
            logger.info("✅ 第6轮：自我验证...")
            validation = await self._self_validate(artifact)
            if not validation.get("valid", True):
                logger.info("🔄 验证发现问题，进行修正...")
                artifact = await self._refine_plan(artifact, validation.get("issues", []))
            
            # 保存 Artifact
            self.artifact_store.save(artifact, session_id)
            
            logger.info(f"✅ 规划完成: artifact_id={artifact.artifact_id}")
            return artifact
            
        except Exception as e:
            logger.error(f"❌ 规划失败: {e}", exc_info=True)
            artifact.potential_conflicts.append(f"规划过程出错: {str(e)}")
            return artifact
    
    def _route_workflow(self, request: str) -> tuple[str, str]:
        """第零轮：工作流路由
        
        根据用户请求匹配 Memory Bank 工作流，返回工作流类型和内容
        """
        # 关键词匹配
        matched_type = "query"  # 默认
        for wf_type, config in WORKFLOW_ROUTER.items():
            for kw in config["keywords"]:
                if kw in request:
                    matched_type = wf_type
                    break
            if matched_type != "query":
                break
        
        # 读取工作流文件
        workflow_content = ""
        try:
            wf_file = MEMORY_BANK_ROOT / "workflows" / WORKFLOW_ROUTER[matched_type]["file"]
            if wf_file.exists():
                content = wf_file.read_text(encoding="utf-8")
                # 只取执行步骤部分（避免 prompt 过长）
                if "## 📝 执行步骤" in content:
                    parts = content.split("## 📝 执行步骤")
                    if len(parts) > 1:
                        steps_part = parts[1].split("---")[0]  # 取到下一个分隔符
                        workflow_content = f"## 最佳实践（来自 {WORKFLOW_ROUTER[matched_type]['file']}）\n{steps_part}"
                else:
                    # 只取前 2000 字符
                    workflow_content = content[:2000]
        except Exception as e:
            logger.warning(f"读取工作流文件失败: {e}")
        
        return matched_type, workflow_content
    
    async def _analyze_intent(self, request: str, context: Dict, workflow_content: str = "") -> Dict:
        """第一轮：理解意图（结合工作流最佳实践）"""
        
        workflow_hint = ""
        if workflow_content:
            workflow_hint = f"""
参考以下最佳实践来规划任务：
{workflow_content[:1500]}
"""
        
        prompt = f"""分析以下创作请求的意图：

用户请求：{request}

当前上下文：
- 当前章节: {context.get('current_chapter', '未知')}
- 作品名称: {context.get('work_name', '未知')}
{workflow_hint}
请提取：
1. main_plot: 主线剧情（一句话概括）
2. chapter_order: 章节序号（如果涉及具体章节）
3. characters: 涉及的角色名称列表
4. estimated_words: 预计字数
5. special_requirements: 特殊要求

返回JSON格式。
"""
        response = await self.llm.chat([Message(role="user", content=prompt)])
        
        try:
            # 尝试提取 JSON
            return self._extract_json(response)
        except:
            return {
                "main_plot": request[:100],
                "chapter_order": context.get("current_chapter"),
                "characters": [],
                "estimated_words": 2000
            }
    
    async def _gather_context(self, intent: Dict) -> Dict:
        """第二轮：查询上下文（并行，优化分工）
        
        分工策略：
        - L1 摘要: 近期剧情（章节摘要/事件）
        - World Bible: 全局设定（文风/伏笔/冲突）
        - 原文尾部: 文字衔接
        """
        chapter_order = intent.get("chapter_order", 1)
        
        # 并行查询（优化后的分工）
        results = await asyncio.gather(
            # 1. L1 摘要 + 前文衔接（新工具）
            self._query_continuation_context(chapter_order),
            # 2. World Bible 设定（不重复获取人物，由 L1 提供）
            self._query_world_bible_settings(),
            return_exceptions=True
        )
        
        continuation_ctx = results[0] if isinstance(results[0], dict) else {}
        world_bible_ctx = results[1] if isinstance(results[1], dict) else {}
        
        return {
            # 从 L1 获取的章节摘要
            "chapter_summaries": continuation_ctx.get("chapter_summaries", []),
            "recent_events": continuation_ctx.get("events", []),
            "tail_content": continuation_ctx.get("tail_content", ""),
            # 从 World Bible 获取的全局设定
            "style": world_bible_ctx.get("style", {}),
            "hooks": world_bible_ctx.get("hooks", []),
            "conflicts": world_bible_ctx.get("conflicts", [])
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
                    "pov": wb.style.pov if wb.style else None,
                    "tone": wb.style.tone if wb.style else None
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
    
    async def _query_world_bible_settings(self) -> Dict:
        """获取 World Bible 设定（优化版：只获取文风/伏笔/冲突，不获取人物）"""
        try:
            store = WorldBibleStore(self.project_path)
            wb = store.load()
            
            result = {}
            
            # 文风
            if wb.style:
                result["style"] = {
                    "pov": wb.style.pov,
                    "tone": wb.style.tone,
                    "pace": wb.style.pace
                }
            
            # 活跃伏笔
            if wb.hooks and wb.hooks.hooks:
                active_hooks = [h for h in wb.hooks.hooks if h.status != "Resolved"][:5]
                result["hooks"] = [h.desc for h in active_hooks]
            
            # 活跃冲突
            if wb.hooks and wb.hooks.conflicts:
                active_conflicts = [c for c in wb.hooks.conflicts if c.status == "active"][:3]
                result["conflicts"] = [c.description for c in active_conflicts]
            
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

返回JSON: {{"issues": ["冲突1", "冲突2"], "resolutions": ["解决方案1", "解决方案2"]}}
如果无冲突返回: {{"issues": [], "resolutions": []}}
"""
        response = await self.llm.chat([Message(role="user", content=prompt)])
        
        try:
            return self._extract_json(response)
        except:
            return {"issues": [], "resolutions": []}
    
    async def _plan_structure(self, request: str, artifact: CreationPlanArtifact, context: Dict) -> Dict:
        """第四轮：结构规划"""
        prompt = f"""根据以下信息规划章节结构：

用户请求：{request}
主线剧情：{artifact.main_plot}
章节序号：第{artifact.chapter_order}章
涉及角色：{artifact.characters}
活跃伏笔：{context.get('hooks', [])}
预计字数：{artifact.estimated_words}

请规划：
1. scenes: 场景大纲列表（3-5个场景，每个一句话）
2. ending: 章节结尾方向（悬念/温馨/转折等）
3. hooks_to_resolve: 本章要回收的伏笔

返回JSON格式。
"""
        response = await self.llm.chat([Message(role="user", content=prompt)])
        
        try:
            return self._extract_json(response)
        except:
            return {
                "scenes": [artifact.main_plot],
                "ending": "待定",
                "hooks_to_resolve": []
            }
    
    async def _decompose_tasks(self, artifact: CreationPlanArtifact) -> List[Dict]:
        """第五轮：任务拆解"""
        tasks = []
        
        # 任务1：获取上下文
        tasks.append({
            "step": 1,
            "tool_name": "get_world_bible_context",
            "tool_display": "获取创作上下文",
            "tool_args": {},
            "status": "pending"
        })
        
        # 任务2：生成内容
        tasks.append({
            "step": 2,
            "tool_name": "generate_chapter_content_local",
            "tool_display": f"生成第{artifact.chapter_order}章内容",
            "tool_args": {
                "chapter_order": artifact.chapter_order,
                "target_word_count": artifact.estimated_words,
                "outline": "\n".join(artifact.scene_outline),
                "user_requirements": artifact.main_plot
            },
            "status": "pending",
            "dependencies": [1]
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

返回JSON: {{"valid": true/false, "issues": ["问题1", "问题2"]}}
"""
        response = await self.llm.chat([Message(role="user", content=prompt)])
        
        try:
            return self._extract_json(response)
        except:
            return {"valid": True, "issues": []}
    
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
