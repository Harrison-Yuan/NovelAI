"""
统一 Tool Calling 接口 - 使用示例

展示如何在不同场景下使用统一的工具调用接口
"""

# ==================== 示例 1: 注册新工具 ====================

from app.tools.decorators import tool
from app.tools.base import ToolResult

@tool(
    name="query_character_emotions",
    description="查询角色的情感状态和心理变化",
    category="lore",
    parameters=[
        {
            "name": "character_name",
            "type": "string",
            "description": "角色名称",
            "required": True
        },
        {
            "name": "chapter_range",
            "type": "string",
            "description": "章节范围，如 '1-10'",
            "required": False
        }
    ]
)
async def query_character_emotions(
    character_name: str,
    chapter_range: str = None
) -> ToolResult:
    """查询角色情感状态"""
    try:
        # 实现查询逻辑
        emotions = {
            "character": character_name,
            "current_emotion": "焦虑",
            "emotion_arc": ["平静", "紧张", "焦虑"],
            "triggers": ["发现真相", "面临选择"]
        }
        
        return ToolResult(
            success=True,
            data=emotions,
            message=f"{character_name} 当前情感状态：焦虑"
        )
    except Exception as e:
        return ToolResult(success=False, error=str(e))


# ==================== 示例 2: 配置工具权限 ====================

# 在 backend/app/tools/permissions.py 中添加：
"""
TOOL_PERMISSIONS = {
    "query_character_emotions": {WorkerRole.LORE_KEEPER, WorkerRole.ARCHITECT},
}
"""


# ==================== 示例 3: 在 Subagent 中使用 ====================

from app.langgraph_agent.subagents.tool_calling_mixin import ToolCallingMixin
from app.langgraph_agent.subagents.states import LoreKeeperState
from typing import Dict, Any

class LoreKeeperNodesExample(ToolCallingMixin):
    """LoreKeeper 节点示例（使用统一工具调用）"""
    
    async def execute_tool_node(self, state: LoreKeeperState) -> Dict[str, Any]:
        """Execute 节点：使用统一的工具调用接口"""
        query_plan = state.get("query_plan", [])
        tool_results = []
        
        # 方式 1: 单个工具执行
        for query_step in query_plan:
            tool_name = query_step.get("tool_name")
            parameters = query_step.get("parameters", {})
            
            # 🔥 使用统一接口执行工具
            result = await self.execute_tool(
                tool_name=tool_name,
                parameters=parameters,
                worker_name="LoreKeeper"
            )
            
            tool_results.append({
                "tool": tool_name,
                "success": result.success,
                "result": result.data,
                "error": result.error
            })
        
        return {"tool_results": tool_results}
    
    async def execute_tool_node_batch(self, state: LoreKeeperState) -> Dict[str, Any]:
        """Execute 节点：批量并发执行"""
        query_plan = state.get("query_plan", [])
        
        # 方式 2: 批量并发执行
        tool_calls = [
            {
                "name": step.get("tool_name"),
                "arguments": step.get("parameters", {})
            }
            for step in query_plan
        ]
        
        # 🔥 并发执行所有工具
        results = await self.execute_tools_batch(
            tool_calls=tool_calls,
            worker_name="LoreKeeper"
        )
        
        # 格式化结果
        tool_results = [
            {
                "tool": tool_calls[i]["name"],
                "success": result.success,
                "result": result.data,
                "error": result.error
            }
            for i, result in enumerate(results)
        ]
        
        return {"tool_results": tool_results}


# ==================== 示例 4: 在 LLM 调用中使用 ====================

from app.llm.factory import get_llm_provider
from app.llm.base import Message

class LoreKeeperWithLLMExample(ToolCallingMixin):
    """使用 LLM + Function Calling 的示例"""
    
    async def plan_with_tools(self, state: LoreKeeperState) -> Dict[str, Any]:
        """使用 LLM 规划工具调用"""
        instruction = state.get("instruction", "")
        
        # 🔥 获取可用工具的 Function Calling Schema
        available_tools = self.get_available_tools("LoreKeeper")
        
        # 构建 LLM 消息
        messages = [
            Message(
                role="system",
                content="你是知识查询专家，根据用户需求选择合适的工具。"
            ),
            Message(
                role="user",
                content=f"用户需求：{instruction}\n\n请选择合适的工具进行查询。"
            )
        ]
        
        # 调用 LLM（带 Function Calling）
        llm = get_llm_provider("deepseek")
        response = await llm.chat_with_tools(
            messages=messages,
            tools=available_tools,
            temperature=0.3
        )
        
        # 执行 LLM 选择的工具
        if response.tool_calls:
            results = []
            for tool_call in response.tool_calls:
                result = await self.execute_tool(
                    tool_name=tool_call.name,
                    parameters=tool_call.arguments,
                    worker_name="LoreKeeper"
                )
                results.append(result)
            
            # 格式化结果返回给 LLM
            formatted_results = self.format_tool_results_for_llm(results)
            
            return {
                "tool_results": results,
                "formatted_output": formatted_results
            }
        
        return {"tool_results": []}


# ==================== 示例 5: 获取工具统计信息 ====================

from app.tools.tracing import get_tool_tracer

def get_tool_usage_report():
    """获取工具使用报告"""
    tracer = get_tool_tracer()
    
    # 获取使用最多的工具
    top_tools = tracer.get_top_tools(limit=10)
    print("📊 使用最多的工具:")
    for tool in top_tools:
        print(f"  - {tool['tool_name']}: {tool['count']} 次, "
              f"成功率 {tool['success_rate']:.1%}, "
              f"平均耗时 {tool['avg_duration_ms']:.2f}ms")
    
    # 获取最慢的工具
    slowest_tools = tracer.get_slowest_tools(limit=5)
    print("\n⏱️ 最慢的工具:")
    for tool in slowest_tools:
        print(f"  - {tool['tool_name']}: "
              f"平均 {tool['avg_duration_ms']:.2f}ms, "
              f"最大 {tool['max_duration_ms']:.2f}ms")
    
    # 获取错误摘要
    errors = tracer.get_error_summary()
    if errors:
        print("\n❌ 错误摘要:")
        for tool_name, error_list in errors.items():
            print(f"  - {tool_name}: {len(error_list)} 个错误")


# ==================== 示例 6: 动态添加工具权限 ====================

from app.tools.permissions import add_permission, WorkerRole

def grant_temporary_permission():
    """临时授予权限（用于特殊场景）"""
    # 临时允许 Ghostwriter 使用查询工具
    add_permission("query_character", WorkerRole.GHOSTWRITER)
    
    print("✅ 已临时授予 Ghostwriter 使用 query_character 的权限")


# ==================== 示例 7: 查看权限配置 ====================

from app.tools.permissions import get_permission_summary

def print_permission_summary():
    """打印权限配置摘要"""
    summary = get_permission_summary()
    
    print("🔐 工具权限配置:")
    for worker, tools in summary.items():
        print(f"\n{worker}:")
        for tool in tools:
            print(f"  - {tool}")


# ==================== 示例 8: 应用启动时加载工具 ====================

# 在 backend/app/main.py 或 backend/app/__init__.py 中添加：
"""
from app.tools.loader import auto_load_tools

@app.on_event("startup")
async def startup_event():
    # 自动加载所有工具
    tool_count = auto_load_tools()
    logger.info(f"✅ 应用启动完成，加载了 {tool_count} 个工具")
"""

