"""
LoreKeeper 子图节点 - ReAct 模式

节点：plan → execute_tool → observe → output
"""

import json
import re
from typing import Dict, Any, Literal

from app.langgraph_agent.subagents.states import LoreKeeperState
from app.langgraph_agent.subagents.lore_keeper.prompts import PLAN_SYSTEM_PROMPT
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


async def plan_node(state: LoreKeeperState) -> Dict[str, Any]:
    """Plan 节点（Think）：制定/更新查询策略"""
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})
    tool_results = state.get("tool_results", [])
    iteration = state.get("iteration", 0)

    logger.info(f"🧠 LoreKeeper [plan]: 第 {iteration + 1} 轮规划...")
    await push_internal_thought("lore_keeper", "planning", f"第 {iteration + 1} 轮：正在分析查询需求...")

    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)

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

        if content.startswith("```"):
            content = re.sub(r'^```(?:json)?\s*', '', content)
            content = re.sub(r'\s*```$', '', content)

        plan = json.loads(content)
        query_plan = plan.get("query_sequence", [])

        logger.info(f"✅ LoreKeeper [plan] 完成，{len(query_plan)} 个查询步骤")
        await push_internal_thought("lore_keeper", "plan_ready", f"查询计划已制定，共 {len(query_plan)} 个步骤")

        return {"query_plan": query_plan, "current_step": 0, "iteration": iteration + 1}
    except (json.JSONDecodeError, Exception) as e:
        logger.error(f"❌ LoreKeeper [plan] 失败: {e}")
        return {
            "query_plan": [{"tool_name": "query_graph", "parameters": {"query_type": "auto", "query": instruction}, "reason": "使用自动查询模式"}],
            "current_step": 0,
            "iteration": iteration + 1
        }


async def execute_tool_node(state: LoreKeeperState) -> Dict[str, Any]:
    """Execute 节点（Act）：执行当前查询步骤中的所有工具调用"""
    from app.tools.registry import get_tool_registry

    query_plan = state.get("query_plan", [])
    tool_results = list(state.get("tool_results", []))

    logger.info(f"🔧 LoreKeeper [execute]: 执行 {len(query_plan)} 个查询步骤...")

    for i, query_step in enumerate(query_plan):
        tool_name = query_step.get("tool_name", "unknown")
        parameters = query_step.get("parameters", {})

        logger.info(f"📋 执行查询 {i + 1}/{len(query_plan)}: {tool_name}")
        await push_subagent_tool_start(tool_name=tool_name, args=parameters)

        try:
            registry = get_tool_registry()
            tool = registry.get(tool_name)

            if not tool:
                logger.warning(f"⚠️ 工具未找到: {tool_name}")
                result_entry = {"step": len(tool_results) + 1, "tool": tool_name, "success": False, "error": f"工具未找到: {tool_name}", "result_summary": f"工具 {tool_name} 不存在"}
                await push_subagent_tool_result(tool_name=tool_name, success=False, result_summary=f"工具 {tool_name} 不存在")
                tool_results.append(result_entry)
                continue

            tool_result = await tool.execute(**parameters)

            if tool_result.success:
                result_summary = str(tool_result.data or tool_result.message)[:300]
                result_entry = {"step": len(tool_results) + 1, "tool": tool_name, "success": True, "result": tool_result.data or tool_result.message, "result_summary": result_summary}
                logger.info(summarize_tool_result(result_entry))
                await push_subagent_tool_result(tool_name=tool_name, success=True, result_summary=result_summary)
            else:
                result_entry = {"step": len(tool_results) + 1, "tool": tool_name, "success": False, "error": tool_result.error, "result_summary": truncate_string(tool_result.error or "", 200)}
                logger.warning(f"⚠️ 工具执行失败: {truncate_string(tool_result.error, 100)}")
                await push_subagent_tool_result(tool_name=tool_name, success=False, result_summary=tool_result.error or "未知错误")

            tool_results.append(result_entry)

        except Exception as e:
            logger.error(f"❌ 工具调用异常: {e}", exc_info=True)
            result_entry = {"step": len(tool_results) + 1, "tool": tool_name, "success": False, "error": str(e), "result_summary": f"异常: {str(e)[:200]}"}
            await push_subagent_tool_result(tool_name=tool_name, success=False, result_summary=f"异常: {str(e)[:100]}")
            tool_results.append(result_entry)

    return {"tool_results": tool_results}


async def observe_node(state: LoreKeeperState) -> Dict[str, Any]:
    """Observe 节点：分析已有查询结果，决定是否需要更多查询"""
    instruction = state.get("instruction", "")
    tool_results = state.get("tool_results", [])
    iteration = state.get("iteration", 0)
    max_iterations = state.get("max_iterations", 3)
    novel_context = state.get("novel_context", {})

    logger.info(f"👀 LoreKeeper [observe]: 分析 {len(tool_results)} 条查询结果...")
    await push_internal_thought("lore_keeper", "observing", f"正在分析查询结果（已完成 {len(tool_results)} 条查询）...")

    if iteration >= max_iterations:
        logger.warning(f"⚠️ 迭代次数已达上限 ({iteration}/{max_iterations})，强制完成")
        return {"needs_more": False}

    success_count = sum(1 for r in tool_results if r.get("success"))
    if success_count == 0 and iteration < max_iterations:
        return {"needs_more": True}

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
    """Output 节点：汇总所有查询结果，生成最终摘要"""
    instruction = state.get("instruction", "")
    tool_results = state.get("tool_results", [])
    iteration = state.get("iteration", 0)

    success_count = sum(1 for r in tool_results if r.get("success"))
    total_count = len(tool_results)

    logger.info(f"✅ LoreKeeper [output]: 汇总 {total_count} 条结果（{success_count} 成功），{iteration} 轮迭代")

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

    await push_internal_thought("lore_keeper", "result", f"查询完成，{success_count}/{total_count} 个查询成功")
    return {"final_result": final_text}


def should_continue(state: LoreKeeperState) -> Literal["plan", "output"]:
    """ReAct 路由：需要更多查询 → plan，否则 → output"""
    needs_more = state.get("needs_more", False)
    if needs_more:
        logger.info("🔄 需要更多查询，回到 plan 节点")
        return "plan"
    else:
        logger.info("✅ 结果已足够，输出最终结果")
        return "output"
