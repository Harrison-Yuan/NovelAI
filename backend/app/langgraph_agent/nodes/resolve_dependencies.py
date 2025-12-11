"""
参数依赖链解析节点

分析缺失参数，构建依赖任务链
"""

from typing import Dict, Any, List
from app.core.logging_config import get_logger
from app.langgraph_agent.state import AgentState

logger = get_logger(__name__)


def analyze_required_params(state: AgentState) -> List[str]:
    """
    分析需要哪些参数
    
    根据用户意图和槽位，确定需要哪些参数
    """
    slots = state.get("slots", {})
    required = []
    
    # 如果提到章节，需要 chapter_id
    if "chapter_reference" in slots:
        required.append("chapter_id")
    
    # 如果提到人物，需要 entity_id
    if "character_name" in slots:
        required.append("entity_id")
    
    # 所有查询都需要 work_id
    required.append("work_id")
    
    return required


def build_resolver_args(dep_info: Dict, slots: Dict, work_id: str) -> Dict:
    """
    构建解析器参数
    """
    args = {}
    
    for dep in dep_info["depends_on"]:
        if dep == "work_id":
            args["work_id"] = work_id
        elif dep in slots:
            args[dep] = slots[dep]
    
    return args


async def resolve_dependencies_node(state: AgentState) -> Dict[str, Any]:
    """
    参数依赖链解析节点
    
    参考 Cursor: 自动拆解任务，不让用户猜
    
    分析缺失参数，构建依赖任务链
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🔍 开始参数依赖链解析")
    
    slots = state.get("slots", {})
    current_work_id = state.get("current_work_id")
    thoughts = state.get("thoughts", [])
    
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
    required_params = analyze_required_params(state)
    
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
                # 创建依赖任务
                task = {
                    "task_id": f"dep_{param}",
                    "description": dep_info["description"],
                    "tool_name": dep_info["resolver"],
                    "tool_args": build_resolver_args(dep_info, slots, current_work_id),
                    "is_dependency": True,  # 标记为依赖任务
                    "resolves": param  # 解析哪个参数
                }
                dependency_tasks.append(task)
                thoughts.append(f"需要解析 {param}: {dep_info['description']}")
    
    logger.info(f"✅ 构建依赖任务链: {len(dependency_tasks)} 个任务")
    
    return {
        "dependency_tasks": dependency_tasks,
        "thoughts": thoughts
    }
