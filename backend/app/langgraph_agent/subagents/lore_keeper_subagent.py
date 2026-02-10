"""
The Lore Keeper Subagent - 知识管理专家（ReAct 子图）

LangGraph 子图模式：ReAct (思考-行动-观察 循环)
拓扑：plan → execute_tool → observe → (需要更多?) → plan ↩ / output

职责（网文创作第一阶段 - 基石）：
1. 查询世界圣经（World Bible）数据
2. 查询 Ln 架构数据（L1, L2, L3 等）
3. 查询图数据库（实体、事件、关系等）
4. 智能规划查询策略

设计铁律：子图输出写入主图 lore_scratchpad
"""

import json
import re
from typing import Dict, Any, List, Literal

from langgraph.graph import StateGraph, END, START

from app.langgraph_agent.subagents.states import LoreKeeperState
from app.langgraph_agent.sse_helper import (
    push_internal_thought,
    push_subagent_tool_start,
    push_subagent_tool_result
)
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger
from app.core.log_utils import summarize_tool_result, truncate_string

logger = get_logger(__name__)


# ==================== System Prompts ====================

PLAN_SYSTEM_PROMPT = """你是一个智能查询规划助手。

你的任务是分析用户的查询需求，选择合适的工具来完成查询。

## 可用工具

### 统一查询工具
- **query_graph**: 统一图查询入口
  - query_type='entities': 查询实体（人物、地点、物品）
  - query_type='relationships': 查询人物关系
  - query_type='events': 查询事件
  - query_type='conflicts': 查询冲突
  - query_type='l1': 查询章节L1数据
  - query_type='auto': 自动推断查询类型

### 章节工具
- **get_chapter**: 获取章节信息
  - chapter_order: 章节顺序（必需，例如：1, 2, 201）
  - mode='summary': 获取章节摘要（默认）
  - mode='tail': 获取章节尾部内容（用于续写）
  - mode='tree': 获取章节树（不需要 chapter_order）

### 上下文工具
- **get_writing_context**: 获取写作上下文
  - mode='worldbible': 获取World Bible信息
  - mode='continuation': 获取续写上下文

### 搜索工具
- **search_context**: 统一上下文搜索
  - source='memory_bank': 搜索规则库（必需参数）
  - source='tool_output': 搜索工具输出
  - action='search': 搜索（需要 query）
  - action='list': 列出所有文件

## 输出格式

请输出 JSON 格式的战术计划：

```json
{
  "tools": ["query_graph", "get_chapter"],
  "query_sequence": [
    {
      "tool_name": "query_graph",
      "parameters": {
        "query_type": "entities",
        "name": "张三"
      },
      "reason": "首先查询角色基本信息"
    }
  ],
  "expected_result": "获取张三的详细信息"
}
```

## 原则

1. **优先使用统一工具**：query_graph 可以处理大部分查询
2. **最小化调用**：能一次查到的不要分两次
3. **依赖处理**：如果查询B依赖查询A的结果，每次只输出下一步
4. **已有结果参考**：如果已有查询结果提供了足够信息，可以不再查询
"""


# ==================== 子图节点 ====================

async def plan_node(state: LoreKeeperState) -> Dict[str, Any]:
    """
    Plan 节点（Think）：制定/更新查询策略
    
    根据查询目标和已有结果，决定下一步查询什么。
    """
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})
    tool_results = state.get("tool_results", [])
    iteration = state.get("iteration", 0)
    
    logger.info(f"🧠 LoreKeeper [plan]: 第 {iteration + 1} 轮规划...")
    await push_internal_thought("lore_keeper", "planning", f"第 {iteration + 1} 轮：正在分析查询需求...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    # 构建上下文
    context_parts = [f"查询目标: {instruction}"]
    if tool_results:
        context_parts.append(f"之前的查询结果 ({len(tool_results)} 条):")
        for r in tool_results:
            status = "✅ 成功" if r.get("success") else "❌ 失败"
            tool = r.get("tool", "unknown")
            summary = truncate_string(str(r.get("result_summary", "")), 200)
            context_parts.append(f"  - [{status}] {tool}: {summary}")
    
    user_prompt = "\n".join(context_parts) + "\n\n请制定查询计划。"
    
    messages = [
        Message(role="system", content=PLAN_SYSTEM_PROMPT),
        Message(role="user", content=user_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.3, max_tokens=2048)
        content = response.content.strip()
        
        # 移除 markdown 代码块
        if content.startswith("```"):
            content = re.sub(r'^```(?:json)?\s*', '', content)
            content = re.sub(r'\s*```$', '', content)
        
        plan = json.loads(content)
        query_plan = plan.get("query_sequence", [])
        
        logger.info(f"✅ LoreKeeper [plan] 完成，{len(query_plan)} 个查询步骤")
        await push_internal_thought(
            "lore_keeper", "plan_ready",
            f"查询计划已制定，共 {len(query_plan)} 个步骤"
        )
        
        return {
            "query_plan": query_plan,
            "current_step": 0,
            "iteration": iteration + 1
        }
    except (json.JSONDecodeError, Exception) as e:
        logger.error(f"❌ LoreKeeper [plan] 失败: {e}")
        # 默认计划
        return {
            "query_plan": [
                {
                    "tool_name": "query_graph",
                    "parameters": {"query_type": "auto", "query": instruction},
                    "reason": "使用自动查询模式"
                }
            ],
            "current_step": 0,
            "iteration": iteration + 1
        }


async def execute_tool_node(state: LoreKeeperState) -> Dict[str, Any]:
    """
    Execute 节点（Act）：执行当前查询步骤中的所有工具调用
    """
    from app.tools.registry import get_tool_registry
    
    query_plan = state.get("query_plan", [])
    tool_results = list(state.get("tool_results", []))  # 拷贝以避免修改原列表
    
    logger.info(f"🔧 LoreKeeper [execute]: 执行 {len(query_plan)} 个查询步骤...")
    
    for i, query_step in enumerate(query_plan):
        tool_name = query_step.get("tool_name", "unknown")
        parameters = query_step.get("parameters", {})
        reason = query_step.get("reason", "")
        
        logger.info(f"📋 执行查询 {i + 1}/{len(query_plan)}: {tool_name}")
        
        # 推送工具调用开始
        await push_subagent_tool_start(tool_name=tool_name, args=parameters)
        
        try:
            registry = get_tool_registry()
            tool = registry.get(tool_name)
            
            if not tool:
                logger.warning(f"⚠️ 工具未找到: {tool_name}")
                result_entry = {
                    "step": len(tool_results) + 1,
                    "tool": tool_name,
                    "success": False,
                    "error": f"工具未找到: {tool_name}",
                    "result_summary": f"工具 {tool_name} 不存在"
                }
                await push_subagent_tool_result(
                    tool_name=tool_name,
                    success=False,
                    result_summary=f"工具 {tool_name} 不存在"
                )
                tool_results.append(result_entry)
                continue
            
            # 调用工具
            tool_result = await tool.execute(**parameters)
            
            if tool_result.success:
                result_summary = str(tool_result.data or tool_result.message)[:300]
                result_entry = {
                    "step": len(tool_results) + 1,
                    "tool": tool_name,
                    "success": True,
                    "result": tool_result.data or tool_result.message,
                    "result_summary": result_summary
                }
                logger.info(summarize_tool_result(result_entry))
                await push_subagent_tool_result(
                    tool_name=tool_name,
                    success=True,
                    result_summary=result_summary
                )
            else:
                result_entry = {
                    "step": len(tool_results) + 1,
                    "tool": tool_name,
                    "success": False,
                    "error": tool_result.error,
                    "result_summary": truncate_string(tool_result.error or "", 200)
                }
                logger.warning(f"⚠️ 工具执行失败: {truncate_string(tool_result.error, 100)}")
                await push_subagent_tool_result(
                    tool_name=tool_name,
                    success=False,
                    result_summary=tool_result.error or "未知错误"
                )
            
            tool_results.append(result_entry)
            
        except Exception as e:
            logger.error(f"❌ 工具调用异常: {e}", exc_info=True)
            result_entry = {
                "step": len(tool_results) + 1,
                "tool": tool_name,
                "success": False,
                "error": str(e),
                "result_summary": f"异常: {str(e)[:200]}"
            }
            await push_subagent_tool_result(
                tool_name=tool_name,
                success=False,
                result_summary=f"异常: {str(e)[:100]}"
            )
            tool_results.append(result_entry)
    
    return {"tool_results": tool_results}


async def observe_node(state: LoreKeeperState) -> Dict[str, Any]:
    """
    Observe 节点：分析已有查询结果，决定是否需要更多查询
    
    如果结果已足够回答用户问题 → needs_more = False
    如果需要补充查询（如关联查询） → needs_more = True
    """
    instruction = state.get("instruction", "")
    tool_results = state.get("tool_results", [])
    iteration = state.get("iteration", 0)
    max_iterations = state.get("max_iterations", 3)
    novel_context = state.get("novel_context", {})
    
    logger.info(f"👀 LoreKeeper [observe]: 分析 {len(tool_results)} 条查询结果...")
    await push_internal_thought("lore_keeper", "observing", f"正在分析查询结果（已完成 {len(tool_results)} 条查询）...")
    
    # 如果已达最大迭代次数，强制完成
    if iteration >= max_iterations:
        logger.warning(f"⚠️ 迭代次数已达上限 ({iteration}/{max_iterations})，强制完成")
        return {"needs_more": False}
    
    # 如果没有成功的结果，但仍有迭代余量，可以重试
    success_count = sum(1 for r in tool_results if r.get("success"))
    if success_count == 0 and iteration < max_iterations:
        return {"needs_more": True}
    
    # 使用 LLM 判断是否需要更多查询
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    results_summary = []
    for r in tool_results:
        if r.get("success"):
            results_summary.append(f"✅ {r.get('tool')}: {r.get('result_summary', '')[:200]}")
        else:
            results_summary.append(f"❌ {r.get('tool')}: {r.get('error', '未知错误')[:100]}")
    
    user_prompt = f"""查询目标: {instruction}

已有查询结果:
{chr(10).join(results_summary)}

请判断：当前已有结果是否足以回答用户的查询需求？
- 如果已经足够，请回答 "足够"
- 如果需要补充查询，请回答 "需要更多" 并简要说明还需要什么

请直接回答 "足够" 或 "需要更多"。"""

    messages = [
        Message(role="system", content="你是一个判断查询完整性的助手。请简洁回应。"),
        Message(role="user", content=user_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.1, max_tokens=200)
        answer = response.content.strip()
        needs_more = "需要更多" in answer or "不够" in answer or "不足" in answer
        
        logger.info(f"✅ LoreKeeper [observe] 判断: {'需要更多查询' if needs_more else '结果已足够'}")
        
        return {"needs_more": needs_more}
    except Exception as e:
        logger.error(f"❌ LoreKeeper [observe] 失败: {e}")
        return {"needs_more": False}


async def output_node(state: LoreKeeperState) -> Dict[str, Any]:
    """
    Output 节点：汇总所有查询结果，生成最终摘要
    """
    instruction = state.get("instruction", "")
    tool_results = state.get("tool_results", [])
    iteration = state.get("iteration", 0)
    
    success_count = sum(1 for r in tool_results if r.get("success"))
    total_count = len(tool_results)
    
    logger.info(f"✅ LoreKeeper [output]: 汇总 {total_count} 条结果（{success_count} 成功），{iteration} 轮迭代")
    
    # 汇总成功结果
    result_parts = []
    for r in tool_results:
        if r.get("success"):
            tool = r.get("tool", "unknown")
            result_data = r.get("result", "")
            result_parts.append(f"### {tool} 查询结果\n{result_data}")
    
    if result_parts:
        final_text = f"## 查询报告\n\n查询目标：{instruction}\n\n" + "\n\n".join(result_parts)
        final_text += f"\n\n---\n执行了 {total_count} 个查询，成功 {success_count} 个（{iteration} 轮迭代）"
    else:
        final_text = f"查询未找到相关信息（查询目标：{instruction}）"
    
    await push_internal_thought(
        "lore_keeper", "result",
        f"查询完成，{success_count}/{total_count} 个查询成功"
    )
    
    return {"final_result": final_text}


# ==================== 路由函数 ====================

def should_continue(state: LoreKeeperState) -> Literal["plan", "output"]:
    """
    ReAct 路由：需要更多查询 → plan，否则 → output
    """
    needs_more = state.get("needs_more", False)
    
    if needs_more:
        logger.info("🔄 需要更多查询，回到 plan 节点")
        return "plan"
    else:
        logger.info("✅ 结果已足够，输出最终结果")
        return "output"


# ==================== 构建子图 ====================

def create_lore_keeper_graph():
    """
    创建 LoreKeeper 子图 - ReAct 模式
    
    拓扑：plan → execute_tool → observe → (需要更多?) → plan ↩ / output
    """
    builder = StateGraph(LoreKeeperState)
    
    # 添加节点
    builder.add_node("plan", plan_node)
    builder.add_node("execute_tool", execute_tool_node)
    builder.add_node("observe", observe_node)
    builder.add_node("output", output_node)
    
    # 设置边
    builder.add_edge(START, "plan")
    builder.add_edge("plan", "execute_tool")
    builder.add_edge("execute_tool", "observe")
    
    # 🔥 ReAct 核心：条件路由
    builder.add_conditional_edges(
        "observe",
        should_continue,
        {
            "plan": "plan",
            "output": "output"
        }
    )
    
    builder.add_edge("output", END)
    
    compiled = builder.compile()
    
    logger.info("✅ LoreKeeper 子图创建完成 (ReAct: plan → execute → observe ⇄ plan → output)")
    return compiled


# 全局子图实例
_lore_keeper_graph = None


def get_lore_keeper_graph():
    """获取 LoreKeeper 子图实例（单例）"""
    global _lore_keeper_graph
    if _lore_keeper_graph is None:
        _lore_keeper_graph = create_lore_keeper_graph()
    return _lore_keeper_graph
