"""
LoreKeeper 子图节点 - ReAct 模式

节点：plan → execute_tool → observe → output
"""

import json
import re
from typing import Dict, Any, Literal

from app.langgraph_agent.subagents.states import LoreKeeperState
from app.langgraph_agent.subagents.lore_keeper.prompts import PLAN_SYSTEM_PROMPT
from app.langgraph_agent.sse import push_content, push_metadata, push_log
from app.langgraph_agent.token_budget import (
    lorekeeper_plan_max_tokens,
    lorekeeper_observe_max_tokens,
    LOREKEEPER_MAX_ITERATIONS,
    get_worker_model,
)
from langsmith import traceable
# 注意：工具调用事件由 astream_events 自动捕获，无需手动推送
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
    await push_log(f"第 {iteration + 1} 轮：正在分析查询需求...", log_type="thought", internal_agent="LoreKeeper")

    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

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
        response = await llm.chat(messages, temperature=0.3, max_tokens=lorekeeper_plan_max_tokens())
        content = response.content.strip()

        if content.startswith("```"):
            content = re.sub(r'^```(?:json)?\s*', '', content)
            content = re.sub(r'\s*```$', '', content)

        plan = json.loads(content)
        query_plan = plan.get("query_sequence", [])

        logger.info(f"✅ LoreKeeper [plan] 完成，{len(query_plan)} 个查询步骤")
        await push_log(f"查询计划已制定，共 {len(query_plan)} 个步骤", log_type="thought", internal_agent="LoreKeeper")

        return {"query_plan": query_plan, "current_step": 0, "iteration": iteration + 1}
    except (json.JSONDecodeError, Exception) as e:
        logger.error(f"❌ LoreKeeper [plan] 失败: {e}")
        return {
            "query_plan": [{"tool_name": "query_graph", "parameters": {"query_type": "auto", "query": instruction}, "reason": "使用自动查询模式"}],
            "current_step": 0,
            "iteration": iteration + 1
        }


@traceable(name="lorekeeper_tool_execution", run_type="tool", metadata={"component": "lore_keeper"})
async def execute_tool_node(state: LoreKeeperState) -> Dict[str, Any]:
    """Execute 节点（Act）：执行当前查询步骤中的所有工具调用"""
    from app.tools.registry import get_tool_registry

    query_plan = state.get("query_plan", [])
    tool_results = list(state.get("tool_results", []))

    logger.info(f"🔧 LoreKeeper [execute]: 执行 {len(query_plan)} 个查询步骤...")

    # 🔥 并发执行所有查询步骤
    async def _execute_single(query_step: dict, index: int) -> dict:
        """执行单个查询步骤"""
        tool_name = query_step.get("tool_name", "unknown")
        parameters = query_step.get("parameters", {})
        
        logger.info(f"📋 开始查询 {index + 1}/{len(query_plan)}: {tool_name}")
        
        try:
            registry = get_tool_registry()
            tool = registry.get(tool_name)
            
            if not tool:
                logger.warning(f"⚠️ 工具未找到: {tool_name}")
                return {"step": index + 1, "tool": tool_name, "success": False, "error": f"工具未找到: {tool_name}", "result_summary": f"工具 {tool_name} 不存在"}
            
            tool_result = await tool.execute(**parameters)
            
            if tool_result.success:
                # 🔥 特殊处理：llm_answer 返回的是 dict，需要提取 answer 字段
                if tool_name == "llm_answer" and isinstance(tool_result.data, dict):
                    answer = tool_result.data.get("answer", "")
                    result_summary = answer[:300] if answer else str(tool_result.data)[:300]
                    entry = {
                        "step": index + 1,
                        "tool": tool_name,
                        "success": True,
                        "result": answer,  # 直接使用 answer 字段
                        "result_summary": result_summary
                    }
                else:
                    result_summary = str(tool_result.data or tool_result.message)[:300]
                    entry = {
                        "step": index + 1,
                        "tool": tool_name,
                        "success": True,
                        "result": tool_result.data or tool_result.message,
                        "result_summary": result_summary
                    }
                
                logger.info(summarize_tool_result(entry))
                return entry
            else:
                entry = {"step": index + 1, "tool": tool_name, "success": False, "error": tool_result.error, "result_summary": truncate_string(tool_result.error or "", 200)}
                logger.warning(f"⚠️ 工具执行失败: {truncate_string(tool_result.error, 100)}")
                return entry
        except Exception as e:
            logger.error(f"❌ 工具调用异常: {e}", exc_info=True)
            return {"step": index + 1, "tool": tool_name, "success": False, "error": str(e), "result_summary": f"异常: {str(e)[:200]}"}

    if query_plan:
        import asyncio
        tasks = [_execute_single(step, i) for i, step in enumerate(query_plan)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for result in results:
            if isinstance(result, Exception):
                tool_results.append({"step": len(tool_results) + 1, "tool": "unknown", "success": False, "error": str(result), "result_summary": f"异常: {str(result)[:200]}"})
            else:
                tool_results.append(result)
        
        logger.info(f"✅ 并发执行完成: {sum(1 for r in results if isinstance(r, dict) and r.get('success'))}/{len(results)} 成功")

    return {"tool_results": tool_results}


async def observe_node(state: LoreKeeperState) -> Dict[str, Any]:
    """Observe 节点：分析已有查询结果，决定是否需要更多查询
    
    🔥 优化策略：
    1. 如果第一轮查询成功，直接完成（不浪费资源）
    2. 只有在查询失败或明确需要补充时才继续
    3. 最多 2 轮迭代（降低资源消耗）
    """
    instruction = state.get("instruction", "")
    tool_results = state.get("tool_results", [])
    iteration = state.get("iteration", 0)
    max_iterations = state.get("max_iterations", LOREKEEPER_MAX_ITERATIONS)
    novel_context = state.get("novel_context", {})

    logger.info(f"👀 LoreKeeper [observe]: 分析 {len(tool_results)} 条查询结果...")
    await push_log(f"正在分析查询结果（已完成 {len(tool_results)} 条查询）...", log_type="thought", internal_agent="LoreKeeper")

    # 🔥 硬上限 1：达到最大迭代次数，强制完成
    if iteration >= max_iterations:
        logger.warning(f"⚠️ 迭代次数已达上限 ({iteration}/{max_iterations})，强制完成")
        return {"needs_more": False}

    # 🔥 硬上限 2：工具调用总次数超限（防止 LLM 误判导致无限循环）
    max_tool_calls = state.get("max_tool_calls", 9)
    if len(tool_results) >= max_tool_calls:
        logger.warning(f"⚠️ 工具调用次数已达硬上限 ({len(tool_results)}/{max_tool_calls})，强制完成")
        return {"needs_more": False}

    success_count = sum(1 for r in tool_results if r.get("success"))
    
    # 🔥 优化2：检查是否有"工具未找到"的错误
    tool_not_found = any("工具未找到" in str(r.get("error", "")) or "Tool not found" in str(r.get("error", "")) 
                         for r in tool_results if not r.get("success"))
    
    # 如果是工具未找到，直接完成，不要重试
    if tool_not_found:
        logger.warning("⚠️ 工具未找到，停止查询")
        return {"needs_more": False}
    
    # 如果没有任何成功的查询，且未达上限，继续尝试
    if success_count == 0 and iteration < max_iterations:
        logger.info("⚠️ 所有查询都失败，需要重新规划")
        return {"needs_more": True}
    
    # 🔥 优化3：如果第一轮就查询成功，直接完成（节省资源）
    if iteration == 1 and success_count > 0:
        logger.info(f"✅ 第一轮查询成功（{success_count} 个结果），直接完成")
        return {"needs_more": False}
    
    # 🔥 优化4：如果已经有 2 轮或以上，且有成功结果，直接完成
    if iteration >= 2 and success_count > 0:
        logger.info(f"✅ 已完成 {iteration} 轮查询，有 {success_count} 个成功结果，直接完成")
        return {"needs_more": False}

    # 🔥 只有在特殊情况下才使用 LLM 判断（节省资源）
    # 例如：第一轮查询部分成功，可能需要补充
    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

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
        response = await llm.chat(messages, temperature=0.1, max_tokens=lorekeeper_observe_max_tokens())
        answer = response.content.strip()
        needs_more = "需要更多" in answer or "不够" in answer or "不足" in answer
        logger.info(f"✅ LoreKeeper [observe] LLM判断: {'需要更多查询' if needs_more else '结果已足够'}")
        return {"needs_more": needs_more}
    except Exception as e:
        logger.error(f"❌ LoreKeeper [observe] 失败: {e}")
        return {"needs_more": False}


async def output_node(state: LoreKeeperState) -> Dict[str, Any]:
    """Output 节点：汇总所有查询结果，生成最终摘要"""
    import json as _json
    from app.langgraph_agent.sse import push_content, push_metadata, push_log

    instruction = state.get("instruction", "")
    tool_results = state.get("tool_results", [])
    iteration = state.get("iteration", 0)

    success_count = sum(1 for r in tool_results if r.get("success"))
    total_count = len(tool_results)

    logger.info(f"✅ LoreKeeper [output]: 汇总 {total_count} 条结果（{success_count} 成功），{iteration} 轮迭代")

    # 🔥 流式推送查询结果
    await push_content(f"\n\n📚 **查询结果**\n\n")

    result_parts = []
    for r in tool_results:
        if r.get("success"):
            tool = r.get("tool", "unknown")
            result_data = r.get("result", "")

            # 🔥 将结构化数据（dict/list）格式化为 JSON 代码块，而非原始 repr
            if isinstance(result_data, (dict, list)):
                try:
                    data_str = _json.dumps(result_data, ensure_ascii=False, indent=2)
                    # 生成人可读摘要行
                    if isinstance(result_data, dict):
                        title = (result_data.get("work_title") or result_data.get("title")
                                 or result_data.get("name") or "")
                        total_ch = result_data.get("total_chapters")
                        summary_parts = [p for p in [title, f"共 {total_ch} 章" if total_ch else ""] if p]
                        summary_line = " · ".join(summary_parts) if summary_parts else f"{len(result_data)} 个字段"
                    else:
                        summary_line = f"{len(result_data)} 条记录"
                    formatted_data = f"> {summary_line}\n\n```json\n{data_str}\n```"
                except Exception:
                    formatted_data = f"```\n{result_data}\n```"
            else:
                formatted_data = str(result_data)

            result_part = f"### {tool} 查询结果\n{formatted_data}"
            result_parts.append(result_part)

            # 🔥 实时推送每个查询结果
            await push_content(f"{result_part}\n\n")

    if result_parts:
        final_text = f"## 查询报告\n\n查询目标：{instruction}\n\n" + "\n\n".join(result_parts)
        final_text += f"\n\n---\n执行了 {total_count} 个查询，成功 {success_count} 个（{iteration} 轮迭代）"

        # 🔥 推送统计信息
        await push_content(f"---\n✅ 执行了 {total_count} 个查询，成功 {success_count} 个\n\n")
    else:
        final_text = f"查询未找到相关信息（查询目标：{instruction}）"
        await push_content(f"⚠️ 查询未找到相关信息\n\n")

    await push_log(f"查询完成，{success_count}/{total_count} 个查询成功", log_type="thought", internal_agent="LoreKeeper")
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
