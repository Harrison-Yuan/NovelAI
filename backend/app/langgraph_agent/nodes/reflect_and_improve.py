"""
反思和改进节点（增强版）

原有功能:
1. 简单统计 (原 reflect)

新增功能:
2. 深度分析 - 分析成功/失败原因
3. 经验记录 - 记录经验教训
4. 策略更新 - 更新执行策略
5. 改进建议 - 生成具体建议
"""

from typing import Dict, Any, List
from datetime import datetime
from app.langgraph_agent.state import AgentState, update_core, update_runtime, update_metrics, increment_llm_calls, increment_tool_calls
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ReflectionAndImprovement:
    """反思和改进处理器"""
    
    @staticmethod
    def analyze_success_factors(state: AgentState) -> List[str]:
        """
        分析成功因素
        
        Args:
            state: 当前状态
            
        Returns:
            成功因素列表
        """
        logger.info("🔍 分析成功因素...")
        
        # 从state中提取core
        core = state["core"]
        runtime = state["runtime"]
        metrics = state["metrics"]
        
        factors = []
        tasks = core.get("tasks", [])
        
        # 分析成功的任务
        successful_tasks = [t for t in tasks if t.get("status") == "completed"]
        if successful_tasks:
            # 工具选择正确
            tool_usage = {}
            for task in successful_tasks:
                tool_name = task.get("tool_name")
                if tool_name:
                    tool_usage[tool_name] = tool_usage.get(tool_name, 0) + 1
            
            if tool_usage:
                most_used = max(tool_usage.items(), key=lambda x: x[1])
                factors.append(f"工具选择正确：{most_used[0]} 使用了 {most_used[1]} 次")
            
            # 参数设置合理
            params_complete = sum(1 for t in successful_tasks if t.get("tool_args"))
            if params_complete == len(successful_tasks):
                factors.append("参数设置完整且合理")
            
            # 任务分解合理
            if len(successful_tasks) > 1:
                factors.append(f"任务分解合理：{len(successful_tasks)} 个子任务顺利完成")
        
        # 分析执行效率
        iteration = core.get("iteration", 0)
        if iteration < 5:
            factors.append(f"执行效率高：仅用 {iteration} 次迭代完成")
        
        logger.info(f"✅ 识别了 {len(factors)} 个成功因素")
        return factors
    
    @staticmethod
    def analyze_failure_reasons(state: AgentState) -> List[Dict[str, str]]:
        """
        分析失败原因
        
        Args:
            state: 当前状态
            
        Returns:
            失败原因列表
        """
        logger.info("🔍 分析失败原因...")
        
        # 从state中提取core
        core = state["core"]
        
        reasons = []
        tasks = core.get("tasks", [])
        
        # 分析失败的任务
        failed_tasks = [t for t in tasks if t.get("status") == "failed"]
        for task in failed_tasks:
            error = task.get("error", "未知错误")
            tool_name = task.get("tool_name", "未知工具")
            
            reason = {
                "task": task.get("description", "未知任务"),
                "tool": tool_name,
                "error": error,
                "category": "unknown"
            }
            
            # 分类错误
            error_lower = error.lower()
            if "not found" in error_lower or "不存在" in error_lower:
                reason["category"] = "resource_not_found"
                reason["suggestion"] = "需要先查询资源列表确认资源存在"
            elif "invalid" in error_lower or "参数" in error_lower:
                reason["category"] = "invalid_parameters"
                reason["suggestion"] = "需要检查参数类型和格式"
            elif "timeout" in error_lower or "超时" in error_lower:
                reason["category"] = "timeout"
                reason["suggestion"] = "需要优化查询条件或增加超时时间"
            else:
                reason["suggestion"] = "需要人工介入分析"
            
            reasons.append(reason)
        
        logger.info(f"✅ 识别了 {len(reasons)} 个失败原因")
        return reasons
    
    @staticmethod
    def identify_improvements(
        success_factors: List[str],
        failure_reasons: List[Dict[str, str]],
        state: AgentState
    ) -> List[str]:
        """
        识别改进机会
        
        Args:
            success_factors: 成功因素
            failure_reasons: 失败原因
            state: 当前状态
            
        Returns:
            改进建议列表
        """
        logger.info("🔍 识别改进机会...")
        
        improvements = []
        
        # 基于失败原因的改进
        for reason in failure_reasons:
            if reason["category"] == "resource_not_found":
                improvements.append("改进：在操作资源前，始终先查询资源列表")
            elif reason["category"] == "invalid_parameters":
                improvements.append("改进：增强参数验证，在执行前检查参数完整性")
            elif reason["category"] == "timeout":
                improvements.append("改进：优化查询策略，使用更精确的过滤条件")
        
        # 基于执行效率的改进
        step_count = state.get("step_count", 0)
        max_steps = state.get("max_steps", 15)
        if step_count > max_steps * 0.8:
            improvements.append(f"改进：执行步数接近上限（{step_count}/{max_steps}），需要优化任务分解")
        
        # 基于迭代次数的改进
        current_iteration = state.get("current_iteration", 0)
        if current_iteration > 3:
            improvements.append(f"改进：迭代次数较多（{current_iteration}次），需要提升规划质量")
        
        logger.info(f"✅ 识别了 {len(improvements)} 个改进机会")
        return improvements
    
    @staticmethod
    def record_lessons(
        success_factors: List[str],
        failure_reasons: List[Dict[str, str]],
        improvements: List[str]
    ) -> Dict[str, Any]:
        """
        记录经验教训
        
        Args:
            success_factors: 成功因素
            failure_reasons: 失败原因
            improvements: 改进建议
            
        Returns:
            经验教训记录
        """
        logger.info("📝 记录经验教训...")
        
        lesson = {
            "timestamp": datetime.now().isoformat(),
            "success_factors": success_factors,
            "failure_reasons": failure_reasons,
            "improvements": improvements,
            "summary": ""
        }
        
        # 生成摘要
        summary_parts = []
        if success_factors:
            summary_parts.append(f"成功因素: {len(success_factors)}个")
        if failure_reasons:
            summary_parts.append(f"失败原因: {len(failure_reasons)}个")
        if improvements:
            summary_parts.append(f"改进建议: {len(improvements)}个")
        
        lesson["summary"] = ", ".join(summary_parts)
        
        # TODO: 将经验教训存储到数据库或文件
        # 这样可以在后续任务中学习和应用
        
        logger.info(f"✅ 经验教训已记录: {lesson['summary']}")
        return lesson
    
    @staticmethod
    def update_strategies(
        improvements: List[str],
        state: AgentState
    ) -> Dict[str, Any]:
        """
        更新执行策略
        
        Args:
            improvements: 改进建议
            state: 当前状态
            
        Returns:
            更新的策略
        """
        logger.info("🔄 更新执行策略...")
        
        strategies = {
            "resource_validation": False,
            "parameter_validation": False,
            "query_optimization": False,
            "task_decomposition_optimization": False
        }
        
        # 基于改进建议更新策略
        for improvement in improvements:
            if "资源列表" in improvement:
                strategies["resource_validation"] = True
            if "参数验证" in improvement:
                strategies["parameter_validation"] = True
            if "查询策略" in improvement or "过滤条件" in improvement:
                strategies["query_optimization"] = True
            if "任务分解" in improvement:
                strategies["task_decomposition_optimization"] = True
        
        # TODO: 将策略更新应用到后续任务
        # 例如：在规划阶段强制执行资源验证
        
        active_strategies = [k for k, v in strategies.items() if v]
        logger.info(f"✅ 更新了 {len(active_strategies)} 个策略")
        
        return strategies
    
    @staticmethod
    def generate_recommendations(
        success_factors: List[str],
        failure_reasons: List[Dict[str, str]],
        improvements: List[str]
    ) -> List[str]:
        """
        生成改进建议
        
        Args:
            success_factors: 成功因素
            failure_reasons: 失败原因
            improvements: 改进机会
            
        Returns:
            具体的改进建议
        """
        logger.info("💡 生成改进建议...")
        
        recommendations = []
        
        # 基于成功因素的建议
        if success_factors:
            recommendations.append(f"继续保持：{success_factors[0]}")
        
        # 基于失败原因的建议
        if failure_reasons:
            top_category = {}
            for reason in failure_reasons:
                category = reason["category"]
                top_category[category] = top_category.get(category, 0) + 1
            
            most_common = max(top_category.items(), key=lambda x: x[1])
            if most_common[0] == "resource_not_found":
                recommendations.append("建议：在所有资源操作前，先使用 get_resource_list 确认资源存在")
            elif most_common[0] == "invalid_parameters":
                recommendations.append("建议：增强参数验证，使用类型检查和范围验证")
        
        # 基于改进机会的建议
        for improvement in improvements[:3]:  # 只取前3个最重要的
            recommendations.append(improvement)
        
        logger.info(f"✅ 生成了 {len(recommendations)} 条建议")
        return recommendations


async def reflect_and_improve_node(state: AgentState) -> Dict[str, Any]:
    
    # 使用新的状态结构
    core = state["core"]
    runtime = state["runtime"]
    metrics = state["metrics"]
    
    """
    反思和改进节点（增强版）
    
    功能:
    1. 深度分析成功/失败原因
    2. 识别改进机会
    3. 记录经验教训
    4. 更新执行策略
    5. 生成改进建议
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🤔 开始深度反思和改进...")
    
    # 推送状态到前端
    from app.langgraph_agent.sse_helper import push_status
    await push_status("reviewing", "反思和改进...")
    
    processor = ReflectionAndImprovement()
    
    try:
        # 1. 分析成功因素
        success_factors = processor.analyze_success_factors(state)
        
        # 2. 分析失败原因
        failure_reasons = processor.analyze_failure_reasons(state)
        
        # 3. 识别改进机会
        improvements = processor.identify_improvements(
            success_factors, failure_reasons, state
        )
        
        # 4. 记录经验教训
        lesson = processor.record_lessons(
            success_factors, failure_reasons, improvements
        )
        
        # 5. 更新执行策略
        strategies = processor.update_strategies(improvements, state)
        
        # 6. 生成改进建议
        recommendations = processor.generate_recommendations(
            success_factors, failure_reasons, improvements
        )
        
        # 生成反思文本（兼容原有格式）
        reflection_parts = []
        if success_factors:
            reflection_parts.append(f"成功因素: {'; '.join(success_factors)}")
        if failure_reasons:
            reflection_parts.append(f"失败原因: {len(failure_reasons)}个")
        if improvements:
            reflection_parts.append(f"改进机会: {len(improvements)}个")
        
        reflection_text = "\n".join(reflection_parts) if reflection_parts else "执行顺利"
        
        logger.info("✅ 深度反思完成")
        logger.info(f"   成功因素: {len(success_factors)}个")
        logger.info(f"   失败原因: {len(failure_reasons)}个")
        logger.info(f"   改进建议: {len(recommendations)}条")
        
        # 🔥 推送最终答案到前端
        final_output = core.get("final_output", "")
        if final_output:
            logger.info(f"📤 推送最终答案到前端: {len(final_output)} 字符")
            from app.langgraph_agent.sse_helper import push_content
            # 分块推送，模拟打字效果
            chunk_size = 50
            for i in range(0, len(final_output), chunk_size):
                chunk = final_output[i:i+chunk_size]
                await push_content(chunk, index=i//chunk_size)
        else:
            logger.warning("⚠️ 没有找到final_output，无法推送")
        
        
        # 🔥 使用辅助函数更新状态，确保LangGraph正确传递
        from app.langgraph_agent.state import update_core
        
        logger.info(f"🔍 准备更新状态: final_output长度={len(final_output)}")
        
        updated_state = update_core(state,
            final_output=final_output,  # 确保final_output被保存到状态中
            reflection=reflection_text,
            success_factors=success_factors,
            failure_reasons=failure_reasons,
            improvements=improvements,
            lesson=lesson,
            strategies=strategies,
            recommendations=recommendations
        )
        
        logger.info(f"🔍 状态已更新: final_output在core中={bool(updated_state['core'].get('final_output'))}")
        
        return updated_state
    
    except Exception as e:
        logger.error(f"❌ 反思失败: {e}")
        return {
            "reflection": f"反思过程出错: {str(e)}",
            "success_factors": [],
            "failure_reasons": [],
            "improvements": [],
            "recommendations": [],
            "error": str(e)
        }
