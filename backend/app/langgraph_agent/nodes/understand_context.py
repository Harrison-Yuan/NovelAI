"""
统一上下文理解节点

整合以下功能:
1. 上下文检查 (原 check_context)
2. 槽位填充 (原 fill_slots)
3. 依赖解析 (原 resolve_dependencies)
4. 指代消解 (原 resolve_reference)
"""

from typing import Dict, Any, List
import re
from app.core.logging_config import get_logger
from app.langgraph_agent.state import AgentState, update_core, update_runtime, update_metrics, increment_llm_calls, increment_tool_calls
from app.novel_tools.reference_tools import (
    get_chapter_id_by_order,
    get_entity_id_by_name,
    get_current_work_context
)

logger = get_logger(__name__)


class ContextUnderstanding:
    """上下文理解处理器"""
    
    @staticmethod
    def check_work_context(state: AgentState) -> Dict[str, Any]:
        """
        检查作品上下文
        
        优先级:
        1. 从 project_context 获取项目路径（推荐）
        2. 显式传入 (explicit_work_id)
        3. 全局上下文 (context.work_id)
        4. 需要用户澄清
        """
        thoughts = []
        
        # 优先级 1: 从 project_context 获取项目路径（推荐）
        try:
            from app.services.project.project_context import project_context
            
            project_path = project_context.get_project_path()
            if project_path:
                # 从项目配置获取作品名称
                config = project_context.get_config()
                work_name = config.get("work_name") if config else None
                
                logger.info(f"✅ 从 project_context 获取项目: {project_path}")
                thoughts.append(f"使用当前打开的项目: {work_name or project_path.name}")
                return {
                    "current_work_id": str(project_path),  # 使用路径作为 ID
                    "current_work_name": work_name or project_path.name,
                    "project_path": str(project_path),
                    "thoughts": thoughts
                }
        except Exception as e:
            logger.warning(f"获取 project_context 失败: {e}")
        
        # 优先级 2: 显式传入
        explicit_work_id = state.get("explicit_work_id")
        if explicit_work_id:
            logger.info(f"✅ 使用显式传入的 work_id: {explicit_work_id}")
            thoughts.append(f"使用显式传入的 work_id: {explicit_work_id}")
            return {
                "current_work_id": explicit_work_id,
                "current_work_name": None,
                "thoughts": thoughts
            }
        
        # 优先级 3: 全局上下文
        context = state.get("context", {})
        work_id = context.get("work_id")
        
        if work_id:
            logger.info(f"✅ 从上下文获取 work_id: {work_id}")
            thoughts.append(f"从上下文获取 work_id: {work_id}")
            return {
                "current_work_id": work_id,
                "current_work_name": None,
                "thoughts": thoughts
            }
        
        # 优先级 4: 需要澄清
        logger.warning("⚠️ 无法确定当前作品，需要用户澄清")
        thoughts.append("无法确定当前作品")
        return {
            "current_work_id": None,
            "current_work_name": None,
            "needs_clarification": True,
            "clarification_question": "请先打开一个作品项目",
            "thoughts": thoughts
        }
    
    @staticmethod
    def extract_slots(user_input: str) -> Dict[str, Any]:
        """
        从用户输入中提取槽位
        
        提取内容:
        - chapter_reference: 章节引用
        - character_name: 人物名称
        - query_type: 查询类型
        """
        slots = {}
        thoughts = []
        
        # 提取章节引用
        chapter_match = re.search(
            r'(第[一二三四五六七八九十\d]+章|最新章节|上一章|下一章)', 
            user_input
        )
        if chapter_match:
            slots["chapter_reference"] = chapter_match.group(1)
            thoughts.append(f"提取章节引用: {chapter_match.group(1)}")
        
        # 提取查询类型
        if any(keyword in user_input for keyword in ["讲了什么", "内容", "摘要", "大概"]):
            slots["query_type"] = "摘要"
            thoughts.append("查询类型: 摘要")
        elif any(keyword in user_input for keyword in ["人物", "角色", "谁"]):
            slots["query_type"] = "人物"
            thoughts.append("查询类型: 人物")
        elif any(keyword in user_input for keyword in ["关系", "认识"]):
            slots["query_type"] = "关系"
            thoughts.append("查询类型: 关系")
        elif any(keyword in user_input for keyword in ["事件", "发生", "情节"]):
            slots["query_type"] = "事件"
            thoughts.append("查询类型: 事件")
        
        logger.info(f"✅ 提取槽位: {slots}")
        
        return {
            "slots": slots,
            "thoughts": thoughts
        }
    
    @staticmethod
    def analyze_dependencies(state: AgentState) -> List[Dict[str, Any]]:
        """
        分析参数依赖，构建依赖任务链
        
        Returns:
            依赖任务列表
        """
        slots = state.get("slots", {})
        current_work_id = state.get("current_work_id")
        thoughts = []
        
        # 参数依赖图
        dependency_graph = {
            "chapter_id": {
                "depends_on": ["chapter_reference", "work_id"],
                "resolver": "get_chapter_id_by_order",
                "description": "根据章节引用获取 chapter_id"
            },
            "entity_id": {
                "depends_on": ["character_name", "work_id"],
                "resolver": "get_entity_id_by_name",
                "description": "根据人物名称获取 entity_id"
            },
            "work_id": {
                "depends_on": [],
                "resolver": "get_current_work_context",
                "description": "从上下文获取 work_id"
            }
        }
        
        # 分析需要哪些参数
        required_params = []
        if "chapter_reference" in slots:
            required_params.append("chapter_id")
        if "character_name" in slots:
            required_params.append("entity_id")
        required_params.append("work_id")
        
        # 构建依赖任务链
        dependency_tasks = []
        
        for param in required_params:
            # 如果参数已存在，跳过
            if param == "work_id" and current_work_id:
                continue
            
            if param in dependency_graph:
                dep_info = dependency_graph[param]
                
                # 检查依赖是否满足
                deps_satisfied = all(
                    dep in slots or (dep == "work_id" and current_work_id)
                    for dep in dep_info["depends_on"]
                )
                
                if deps_satisfied:
                    # 构建参数
                    args = {}
                    for dep in dep_info["depends_on"]:
                        if dep == "work_id":
                            args["work_id"] = current_work_id
                        elif dep in slots:
                            args[dep] = slots[dep]
                    
                    # 创建依赖任务
                    task = {
                        "task_id": f"dep_{param}",
                        "description": dep_info["description"],
                        "tool_name": dep_info["resolver"],
                        "tool_args": args,
                        "is_dependency": True,
                        "resolves": param
                    }
                    dependency_tasks.append(task)
                    thoughts.append(f"需要解析 {param}: {dep_info['description']}")
        
        logger.info(f"✅ 构建依赖任务链: {len(dependency_tasks)} 个任务")
        
        return dependency_tasks, thoughts
    
    @staticmethod
    async def resolve_references(
        dependency_tasks: List[Dict[str, Any]], 
        runtime
    ) -> Dict[str, Any]:
        """
        执行依赖任务，解析指代
        
        Args:
            dependency_tasks: 依赖任务列表
            runtime: LangGraph runtime context
            
        Returns:
            解析的参数字典
        """
        thoughts = []
        resolved_params = {}
        
        if not dependency_tasks:
            logger.info("✅ 无依赖任务，跳过")
            return resolved_params, thoughts
        
        # 从 runtime context 获取 db
        db = runtime.context.db if runtime and hasattr(runtime, 'context') else None
        
        if not db:
            logger.error("无法获取数据库连接，跳过依赖任务执行")
            thoughts.append("❌ 无法获取数据库连接，依赖任务未执行")
            return resolved_params, thoughts
        
        # 执行每个依赖任务
        for task in dependency_tasks:
            task_name = task.get("tool_name")
            task_args = task.get("tool_args", {})
            resolves = task.get("resolves")
            
            logger.info(f"执行依赖任务: {task_name}({task_args})")
            
            try:
                result = None
                
                if task_name == "get_chapter_id_by_order":
                    result = get_chapter_id_by_order(db=db, **task_args)
                    if result:
                        resolved_params[resolves] = result
                        thoughts.append(f"✅ 解析 {resolves}: {result}")
                    else:
                        thoughts.append(f"❌ 无法解析 {resolves}")
                
                elif task_name == "get_entity_id_by_name":
                    result = get_entity_id_by_name(db=db, **task_args)
                    if result:
                        resolved_params[resolves] = result
                        thoughts.append(f"✅ 解析 {resolves}: {result}")
                    else:
                        thoughts.append(f"❌ 无法解析 {resolves}")
                
                elif task_name == "get_current_work_context":
                    result = await get_current_work_context(db=db, **task_args)
                    if result:
                        resolved_params["work_id"] = result.get("work_id")
                        resolved_params["work_name"] = result.get("work_name")
                        thoughts.append(f"✅ 解析作品上下文: {result.get('work_name')}")
                    else:
                        thoughts.append("❌ 无法解析作品上下文")
            
            except Exception as e:
                logger.error(f"执行依赖任务失败: {e}")
                thoughts.append(f"❌ 执行 {task_name} 失败: {str(e)}")
        
        logger.info(f"✅ 依赖任务执行完成，解析参数: {resolved_params}")
        
        return resolved_params, thoughts


async def understand_context_node(state: AgentState) -> Dict[str, Any]:
    
    # 使用新的状态结构
    core = state["core"]
    runtime = state["runtime"]
    metrics = state["metrics"]
    
    """
    统一上下文理解节点
    
    整合功能:
    1. 检查工作上下文 (原 check_context)
    2. 提取槽位 (原 fill_slots)
    3. 分析依赖 (原 resolve_dependencies)
    4. 解析指代 (原 resolve_reference)
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🔍 开始统一上下文理解...")
    
    # 推送状态到前端
    from app.langgraph_agent.sse_helper import push_status
    await push_status("analyzing", "理解上下文...")
    
    processor = ContextUnderstanding()
    all_thoughts = state.get("thoughts", [])
    
    # 1. 检查作品上下文
    work_context = processor.check_work_context(state)
    all_thoughts.extend(work_context.get("thoughts", []))
    
    # 如果需要澄清，提前返回
    if work_context.get("needs_clarification"):
        logger.warning("⚠️ 需要用户澄清作品上下文")
        return {
            **work_context,
            "thoughts": all_thoughts
        }
    
    # 2. 提取槽位
    user_input = core.get("user_input", "")
    slot_result = processor.extract_slots(user_input)
    all_thoughts.extend(slot_result.get("thoughts", []))
    
    # 3. 分析依赖
    # 更新状态以便分析依赖
    temp_state = {
        **state,
        "slots": slot_result["slots"],
        "current_work_id": work_context.get("current_work_id")
    }
    dependency_tasks, dep_thoughts = processor.analyze_dependencies(temp_state)
    all_thoughts.extend(dep_thoughts)
    
    # 4. 执行指代消解
    resolved_params, resolve_thoughts = await processor.resolve_references(
        dependency_tasks, 
        runtime
    )
    all_thoughts.extend(resolve_thoughts)
    
    logger.info("✅ 上下文理解完成")
    
    # 🔥 保存节点输出到中间状态管理器
    try:
        session_id = core.get("session_id")
        if session_id:
            from app.langgraph_agent.cache.manager import get_intermediate_state_manager
            from app.langgraph_agent.cache.models import TTLPresets
            
            cache_mgr = get_intermediate_state_manager(session_id)
            import asyncio
            asyncio.create_task(cache_mgr.save_node_output(
                node_name="understand_context",
                data={
                    "current_work_id": work_context.get("current_work_id"),
                    "current_work_name": work_context.get("current_work_name"),
                    "slots": slot_result["slots"],
                    "resolved_params": resolved_params
                },
                summary=f"上下文理解: {len(slot_result['slots'])} 个槽位, 作品={work_context.get('current_work_name', 'unknown')}",
                keywords=list(slot_result["slots"].keys()),
                ttl_seconds=TTLPresets.SHORT  # 30 分钟
            ))
            logger.debug(f"💾 understand_context 输出已保存")
    except Exception as e:
        logger.warning(f"⚠️ 保存 understand_context 输出失败: {e}")
    
    return {
        "current_work_id": work_context.get("current_work_id"),
        "current_work_name": work_context.get("current_work_name"),
        "slots": slot_result["slots"],
        "dependency_tasks": dependency_tasks,
        "resolved_params": resolved_params,
        "thoughts": all_thoughts
    }
