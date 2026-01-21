"""
验证和审查节点（完整版）

整合功能:
1. 工具结果审查 (原 review_tool_result) - OODA循环
2. 整体结果审查 (原 review_results) - 任务状态管理
3. 语法验证 (新增) - 代码语法检查
4. 功能验证 (新增) - 功能正确性验证
5. 影响分析 (新增) - 变更影响评估
"""

from typing import Dict, Any, List
from app.langgraph_agent.state import AgentState, update_core, update_runtime, update_metrics, increment_llm_calls, increment_tool_calls
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ValidationAndReview:
    """验证和审查处理器"""
    
    @staticmethod
    def validate_tool_result(last_result: Dict[str, Any], state: AgentState) -> Dict[str, Any]:
        """
        验证单个工具结果（OODA - Observe & Orient）
        
        Args:
            last_result: 最后一个工具执行结果
            state: 当前状态
            
        Returns:
            验证结果
        """
        logger.info("🔍 验证工具执行结果（OODA - Observe）")
        
        if not last_result:
            return {"review_passed": True}
        
        # Observe: 检查执行是否成功
        if not last_result.get("success"):
            error = last_result.get("error", "")
            error_lower = error.lower()
            
            # 检测工具不存在错误
            if "tool not found" in error_lower or "工具不存在" in error_lower:
                logger.error(f"❌ 严重错误：调用了不存在的工具")
                return {
                    "review_passed": False,
                    "review_action": "fail",
                    "review_reason": f"工具不存在：{error}"
                }
            
            # Orient: 分析错误类型
            if "not found" in error_lower or "不存在" in error_lower:
                return {
                    "review_passed": False,
                    "review_action": "retry_with_search",
                    "review_reason": "资源不存在"
                }
            elif "invalid" in error_lower or "参数" in error_lower:
                return {
                    "review_passed": False,
                    "review_action": "fix_parameters",
                    "review_reason": "参数错误"
                }
            else:
                # 其他未知错误
                return {
                    "review_passed": False,
                    "review_action": "fail",
                    "review_reason": error
                }
        
        # Observe: 检查结果是否为空
        data = last_result.get("data")
        if data is None or (isinstance(data, (list, str)) and len(data) == 0):
            return {
                "review_passed": False,
                "review_action": "expand_search",
                "review_reason": "结果为空"
            }
        
        # 连续错误检测
        consecutive_errors = state.get("consecutive_errors", 0)
        max_consecutive_errors = state.get("max_consecutive_errors", 3)
        
        if not last_result.get("success"):
            consecutive_errors += 1
            logger.warning(f"⚠️ 工具执行失败，连续错误次数: {consecutive_errors}/{max_consecutive_errors}")
            
            if consecutive_errors >= max_consecutive_errors:
                logger.error(f"❌ 连续失败 {consecutive_errors} 次，强制停止")
                return {
                    "consecutive_errors": consecutive_errors,
                    "should_continue": False,
                    "step_budget_exhausted": True,
                    "completion_reason": "max_consecutive_errors",
                    "error": f"连续失败 {consecutive_errors} 次",
                    "review_passed": False,
                    "review_action": "fail"
                }
        else:
            consecutive_errors = 0
        
        # 步数跟踪
        step_count = state.get("step_count", 0) + 1
        max_steps = state.get("max_steps", 15)
        
        if step_count >= max_steps:
            logger.warning(f"⚠️ 达到最大步数限制 {max_steps}")
            return {
                "step_count": step_count,
                "consecutive_errors": consecutive_errors,
                "should_continue": False,
                "step_budget_exhausted": True,
                "completion_reason": "max_steps_reached",
                "review_passed": True,
                "review_action": "continue"
            }
        
        logger.info("✅ 工具结果验证通过")
        return {
            "step_count": step_count,
            "consecutive_errors": consecutive_errors,
            "review_passed": True,
            "review_action": "continue"
        }
    
    @staticmethod
    def validate_syntax(tool_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        语法验证（新增功能）
        
        检查代码修改的语法正确性
        
        Args:
            tool_result: 工具执行结果
            
        Returns:
            语法验证结果
        """
        logger.info("🔍 执行语法验证...")
        
        # 检查是否是代码修改操作
        tool_name = tool_result.get("tool_name", "")
        if "modify" not in tool_name.lower() and "edit" not in tool_name.lower():
            return {"syntax_valid": True, "syntax_errors": []}
        
        # TODO: 实现实际的语法检查
        # 这里可以调用 Python AST、ESLint 等工具
        
        logger.info("✅ 语法验证通过（待实现）")
        return {
            "syntax_valid": True,
            "syntax_errors": []
        }
    
    @staticmethod
    def validate_functionality(tool_result: Dict[str, Any], state: AgentState) -> Dict[str, Any]:
        """
        功能验证（新增功能）
        
        验证修改是否达到预期效果
        
        Args:
            tool_result: 工具执行结果
            state: 当前状态
            
        Returns:
            功能验证结果
        """
        logger.info("🔍 执行功能验证...")
        
        # 获取需求和成功标准
        requirements = state.get("requirements", {})
        success_criteria = requirements.get("success_criteria", [])
        
        if not success_criteria:
            return {"functionality_valid": True, "unmet_criteria": []}
        
        # TODO: 实现实际的功能验证
        # 这里可以运行测试、检查输出等
        
        logger.info("✅ 功能验证通过（待实现）")
        return {
            "functionality_valid": True,
            "unmet_criteria": []
        }
    
    @staticmethod
    def analyze_impact(tool_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        影响分析（新增功能）
        
        分析修改对其他模块的影响
        
        Args:
            tool_result: 工具执行结果
            
        Returns:
            影响分析结果
        """
        logger.info("🔍 执行影响分析...")
        
        # TODO: 实现实际的影响分析
        # 这里可以分析依赖关系、调用链等
        
        logger.info("✅ 影响分析完成（待实现）")
        return {
            "impact_level": "low",
            "affected_modules": [],
            "requires_regression_test": False
        }
    
    @staticmethod
    def review_all_results(state: AgentState) -> Dict[str, Any]:
        """
        审查所有任务执行结果
        
        Args:
            state: 当前状态
            
        Returns:
            审查结果
        """
        logger.info("📊 审查任务执行结果...")
        
        # 从state中提取core
        core = state["core"]
        
        # 检查前置任务是否失败
        if not state.get("review_passed", True):
            action = state.get("review_action")
            if action == "fail":
                reason = state.get("review_reason", "前置任务执行失败")
                logger.error(f"❌ 前置任务失败: {reason}")
                return {
                    "should_continue": False,
                    "needs_replan": False,
                    "final_answer": f"执行失败：{reason}"
                }
        
        tasks = core.get("tasks", [])
        current_index = core.get("current_task_index", 0)
        tool_results = state.get("tool_results", [])
        max_iterations = core.get("max_iterations", 10)
        current_iteration = state.get("current_iteration", 0)
        
        # 统计任务状态
        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.get("status") == "completed")
        failed_tasks = sum(1 for t in tasks if t.get("status") == "failed")
        pending_tasks = sum(1 for t in tasks if t.get("status") == "pending")
        
        logger.debug(f"任务状态: 总计={total_tasks}, 完成={completed_tasks}, 失败={failed_tasks}, 待处理={pending_tasks}")
        
        # 失败时自动触发重新规划
        if failed_tasks > 0:
            failed_task_info = []
            for task in tasks:
                if task.get("status") == "failed":
                    failed_task_info.append({
                        "description": task.get("description"),
                        "tool_name": task.get("tool_name"),
                        "error": task.get("error")
                    })
            
            logger.warning(f"⚠️ 检测到 {failed_tasks} 个失败任务")
            for info in failed_task_info:
                logger.warning(f"   失败任务: {info['description']}")
                logger.warning(f"   错误: {info['error']}")
            
            # 防止无限循环
            if current_iteration > 1 and pending_tasks == 0:
                logger.error(f"❌ 重新规划未产生新任务，停止执行")
                return {
                    "needs_replan": False,
                    "should_continue": False,
                    "current_iteration": current_iteration + 1,
                    "final_status": "failed",
                    "error": f"有 {failed_tasks} 个任务失败"
                }
            
            logger.warning(f"⚠️ 触发重新规划")
            return {
                "needs_replan": True,
                "replan_reason": f"有 {failed_tasks} 个任务失败",
                "should_continue": False,
                "current_iteration": current_iteration + 1
            }
        
        # 收集编辑操作
        edit_operations = []
        for result in tool_results:
            if result.get("success") and result.get("metadata"):
                metadata = result["metadata"]
                if "edit_operation" in metadata:
                    edit_operations.append(metadata["edit_operation"])
        
        new_iteration = current_iteration + 1
        should_continue = False
        needs_replan = False
        
        # 🔥 移除 PLACEHOLDER 检测逻辑
        # PLACEHOLDER 应该由 tool_executor 在执行前解析，而不是触发重新规划
        # 如果需要重新规划，应该由失败的任务触发，而不是检测占位符
        
        # 检查是否还有待处理的任务
        if pending_tasks > 0 and new_iteration < max_iterations:
            should_continue = True
            logger.info("📌 还有待处理任务，继续执行")
        elif new_iteration >= max_iterations:
            logger.warning(f"⚠️ 达到最大迭代次数 ({max_iterations})")
        else:
            logger.info("✅ 所有任务已完成")
        
        return {
            "current_iteration": new_iteration,
            "should_continue": should_continue,
            "needs_replan": needs_replan,
            "edit_operations": edit_operations
        }


async def validate_and_review_node(state: AgentState) -> Dict[str, Any]:
    
    # 使用新的状态结构
    core = state["core"]
    runtime = state["runtime"]
    metrics = state["metrics"]
    
    """
    验证和审查节点（完整版）
    
    整合功能:
    1. 工具结果验证（OODA循环）
    2. 语法验证（新增）
    3. 功能验证（新增）
    4. 影响分析（新增）
    5. 整体结果审查
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🔍 开始验证和审查...")
    
    # 推送状态到前端
    from app.langgraph_agent.sse_helper import push_status
    await push_status("reviewing", "验证结果...")
    
    processor = ValidationAndReview()
    tool_results = state.get("tool_results", [])
    
    try:
        # 1. 验证最后一个工具结果（OODA）
        if tool_results:
            last_result = tool_results[-1]
            
            # 工具结果验证
            tool_validation = processor.validate_tool_result(last_result, state)
            
            # 如果工具结果验证失败，直接返回
            if not tool_validation.get("review_passed", True):
                logger.warning("⚠️ 工具结果验证失败")
                return tool_validation
            
            # 2. 语法验证（新增）
            syntax_validation = processor.validate_syntax(last_result)
            if not syntax_validation.get("syntax_valid", True):
                logger.error("❌ 语法验证失败")
                return {
                    **tool_validation,
                    "review_passed": False,
                    "review_action": "fail",
                    "review_reason": f"语法错误: {syntax_validation.get('syntax_errors')}",
                    "syntax_validation": syntax_validation
                }
            
            # 3. 功能验证（新增）
            functionality_validation = processor.validate_functionality(last_result, state)
            if not functionality_validation.get("functionality_valid", True):
                logger.error("❌ 功能验证失败")
                return {
                    **tool_validation,
                    "review_passed": False,
                    "review_action": "fail",
                    "review_reason": f"功能验证失败: {functionality_validation.get('unmet_criteria')}",
                    "functionality_validation": functionality_validation
                }
            
            # 4. 影响分析（新增）
            impact_analysis = processor.analyze_impact(last_result)
            
            # 合并工具验证结果
            result = {
                **tool_validation,
                "syntax_validation": syntax_validation,
                "functionality_validation": functionality_validation,
                "impact_analysis": impact_analysis
            }
        else:
            result = {"review_passed": True}
        
        # 5. 审查所有任务结果
        overall_review = processor.review_all_results(state)
        
        logger.info("✅ 验证和审查完成")
        
        # 使用辅助函数更新状态
        from app.langgraph_agent.state import update_runtime
        
        # 提取runtime相关字段
        should_continue = overall_review.get("should_continue", False)
        needs_replan = overall_review.get("needs_replan", False)
        replan_reason = overall_review.get("replan_reason")
        
        # 更新runtime状态
        updated_state = update_runtime(state,
            should_continue=should_continue,
            needs_replan=needs_replan,
            replan_reason=replan_reason
        )
        
        # 🔥 保存节点输出到中间状态管理器
        try:
            session_id = core.get("session_id")
            if session_id:
                from app.langgraph_agent.cache.manager import get_intermediate_state_manager
                from app.langgraph_agent.cache.models import TTLPresets
                import asyncio
                
                # 统计任务结果
                tasks = core.get("tasks", [])
                completed = sum(1 for t in tasks if t.get("status") == "completed")
                failed = sum(1 for t in tasks if t.get("status") == "failed")
                
                cache_mgr = get_intermediate_state_manager(session_id)
                asyncio.create_task(cache_mgr.save_node_output(
                    node_name="validate_and_review",
                    data={
                        "should_continue": should_continue,
                        "needs_replan": needs_replan,
                        "replan_reason": replan_reason,
                        "task_stats": {"completed": completed, "failed": failed, "total": len(tasks)},
                        "tool_results_count": len(tool_results)
                    },
                    summary=f"验证结果: {completed}/{len(tasks)} 完成, continue={should_continue}, replan={needs_replan}",
                    keywords=["validation", "review"] + (["replan"] if needs_replan else []),
                    ttl_seconds=TTLPresets.SHORT  # 30 分钟
                ))
                logger.debug(f"💾 validate_and_review 输出已保存")
        except Exception as cache_err:
            logger.warning(f"⚠️ 保存 validate_and_review 输出失败: {cache_err}")
        
        return updated_state
    
    except Exception as e:
        logger.error(f"❌ 验证和审查失败: {e}")
        
        # 使用辅助函数更新错误状态
        from app.langgraph_agent.state import update_runtime, update_core
        
        updated_state = update_runtime(state,
            should_continue=False,
            needs_replan=False
        )
        
        updated_state = update_core(updated_state,
            status="failed",
            error=str(e)
        )
        
        return updated_state
