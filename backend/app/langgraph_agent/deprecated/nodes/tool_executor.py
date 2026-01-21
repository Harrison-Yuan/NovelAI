"""
工具执行节点
执行规划好的工具调用
"""

from typing import Dict, Any, Optional
import time
from app.langgraph_agent.state import AgentState, update_core, update_runtime, increment_tool_calls
from app.langgraph_agent.context import AgentContext
from app.tools.registry import get_tool_registry
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from langgraph.runtime import Runtime
from app.langgraph_agent.validators import validator_registry, ValidationResult
from app.langgraph_agent.sse_helper import (
    push_status,
    push_tool_start,
    push_tool_result,
    get_result_summary,
    push_execution_block,
    get_next_block_id
)

logger = get_logger(__name__)


async def self_correct(
    task: Dict[str, Any],
    error: str,
    context: Dict[str, Any],
    tool_results: list
) -> Optional[Dict[str, Any]]:
    """
    自我纠正机制
    
    当工具执行失败时，尝试分析原因并提供修正方案
    
    Args:
        task: 失败的任务
        error: 错误信息
        context: 上下文信息
        tool_results: 之前的工具执行结果
        
    Returns:
        修正后的任务参数，如果无法修正则返回 None
    """
    logger.info("🔧 尝试自我纠正...")
    
    try:
        model = context.get('model')  # None 会使用默认模型
        llm = get_llm_provider(model)
        
        # 构建上下文信息
        previous_results = []
        for result in tool_results[-3:]:  # 只看最近3个结果
            if result.get("success"):
                previous_results.append(f"✅ {result.get('tool_name')}: 成功")
            else:
                previous_results.append(f"❌ {result.get('tool_name')}: {result.get('error')}")
        
        system_prompt = """你是一个智能错误分析助手。

## 🎯 核心职责
分析工具执行失败的原因并提供修正方案。

## 📋 分析流程

### 1. 失败原因分析
- ID不存在 → 使用标题代替ID
- 标题不匹配 → 使用模糊匹配
- 参数缺失 → 补充必需参数
- 参数类型错误 → 转换为正确类型
- **上下文不足** → 添加前置检索任务

### 2. 可修正判断
**可修正**:
- 参数调整可解决
- 使用替代方案可成功
- 添加前置步骤可完成

**不可修正**:
- 资源真的不存在
- 权限不足
- 系统错误

### 3. 修正方案

如果可以修正,返回:
```json
{
  "can_correct": true,
  "reasoning": "失败原因分析和修正思路",
  "new_tool_args": {修正后的参数}
}
```

如果无法修正,返回:
```json
{
  "can_correct": false,
  "reasoning": "无法修正的原因"
}
```

## 🚨 关键原则

1. **深度优先**: 充分理解失败原因
2. **上下文检查**: 检查是否缺少必要的上下文信息
3. **参数验证**: 确保修正后的参数完整且正确
"""
        
        user_prompt = f"""任务失败了：

任务描述: {task.get('description')}
工具名称: {task.get('tool_name')}
原参数: {task.get('tool_args')}
错误信息: {error}

之前的执行结果:
{chr(10).join(previous_results) if previous_results else "无"}

请分析是否可以修正这个错误。"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.3, max_tokens=8192)
        
        # 解析响应
        import json
        import re
        content = response.content.strip()
        
        # 移除 markdown 代码块
        if content.startswith("```"):
            content = re.sub(r'^```(?:json)?\s*', '', content)
            content = re.sub(r'\s*```$', '', content)
        
        result = json.loads(content)
        
        if result.get("can_correct"):
            logger.info(f"✅ 找到修正方案: {result.get('reasoning')}")
            return {
                "tool_name": task.get("tool_name"),
                "tool_args": result.get("new_tool_args"),
                "description": f"{task.get('description')} (自动修正)",
                "reasoning": result.get("reasoning")
            }
        else:
            logger.info(f"❌ 无法自动修正: {result.get('reasoning')}")
            return None
            
    except Exception as e:
        logger.error(f"自我纠正失败: {e}")
        return None


async def execute_tools_node(state: AgentState, runtime: Runtime[AgentContext]) -> Dict[str, Any]:
    """
    工具执行节点
    
    执行当前任务的工具调用：
    - 获取当前任务
    - 调用相应的工具
    - 记录执行结果
    - 更新任务状态
    
    Args:
        state: 当前状态
        runtime: 运行时上下文（包含 db 和 user）
        
    Returns:
        更新后的状态
    """
    logger.info("🔧 开始执行工具...")
    
    # 使用新的状态结构
    core = state["core"]
    runtime_state = state["runtime"]
    metrics = state["metrics"]
    
    # 从 runtime.context 获取 db 和 user
    db = runtime.context.db
    user = runtime.context.user
    session_id = runtime.context.session_id
    
    # 获取状态变量（必须在使用前定义）
    tasks = core.get("tasks", [])
    current_index = core.get("current_task_index", 0)
    # task_results是字典,转为列表以兼容现有代码
    task_results_dict = core.get("task_results", {})
    tool_results = list(task_results_dict.values()) if task_results_dict else []
    context = core.get("novel_context", {})
    
    # 🔥 Cursor 风格：推送执行状态（仅第一次）
    if current_index == 0:
        await push_status("executing")
    
    try:
        # 检查是否有任务要执行
        if not tasks or current_index >= len(tasks):
            logger.info("没有更多任务需要执行")
            return {
                "current_task_index": current_index,
                "task_results": tool_results
            }
        
        # 获取当前任务
        current_task = tasks[current_index]
        tool_name = current_task.get("tool_name")
        tool_args = current_task.get("tool_args", {}).copy()  # 复制避免修改原始数据
        
        # 🔥 详细日志：查看 LLM 生成的原始参数
        logger.info(f"🔍 工具 {tool_name} 的原始参数:")
        logger.info(f"   tool_args 类型: {type(tool_args)}")
        logger.info(f"   tool_args 内容: {tool_args}")
        
        # 🔥 Cursor 风格：推送工具开始
        await push_tool_start(
            tool_call_id=current_task.get("task_id", str(current_index)),
            tool_name=tool_name,
            args=tool_args
        )
        
        # 🔥 动态注入 resolved_params（Cursor 架构）
        resolved_params = core.get("task_results", {})
        if resolved_params:
            logger.info(f"📋 检测到已解析参数: {list(resolved_params.keys())}")
            for param_name, param_value in resolved_params.items():
                if param_name not in tool_args:
                    tool_args[param_name] = param_value
                    logger.info(f"✅ 自动注入参数: {param_name} = {param_value}")
        
        # 🔥 解析任务依赖参数（从前置任务结果中提取值）
        dependencies = current_task.get("dependencies", [])
        
        # 🔥 详细日志：显示任务依赖和参数状态
        logger.info(f"📋 任务依赖信息:")
        logger.info(f"   dependencies: {dependencies}")
        logger.info(f"   tool_args 是否为空: {not tool_args}")
        logger.info(f"   tool_args 内容: {tool_args}")
        
        # 🔥 检查 PLACEHOLDER（即使 dependencies 为空也要检查）
        for param_name, param_value in list(tool_args.items()):
            if isinstance(param_value, str) and "PLACEHOLDER" in param_value:
                logger.info(f"🔍 检测到占位符参数: {param_name}={param_value}")
                
                # 🔥 解析 PLACEHOLDER_XXX_FROM_TASK_N 格式
                import re
                import json as json_lib
                match = re.search(r'PLACEHOLDER_(.+?)_FROM_TASK_(\d+)', param_value)
                if match:
                    placeholder_name = match.group(1)
                    task_index = int(match.group(2))
                    
                    logger.info(f"   占位符名称: {placeholder_name}")
                    logger.info(f"   依赖任务索引: {task_index}")
                    
                    # 从前置任务结果中提取值
                    if task_index < len(tool_results):
                        dep_result = tool_results[task_index]
                        if dep_result.get("success"):
                            extracted_value = None
                            
                            # 🔥 方式 0：优先从 extractable_values 提取（最可靠）
                            extractable = dep_result.get("extractable_values", {})
                            if extractable and placeholder_name in extractable:
                                extracted_value = extractable[placeholder_name]
                                logger.info(f"   ✅ 方式0成功: 从 extractable_values 提取 {placeholder_name}={extracted_value}")
                            
                            # 如果 extractable_values 中没有，回退到其他方式
                            if extracted_value is None:
                                dep_data = dep_result.get("data", "")
                                
                                # 🔥 根据占位符名称提取对应的值（多种方式）
                                if "LAST_CHAPTER_ORDER" in placeholder_name or "TOTAL_CHAPTERS" in placeholder_name:
                                    logger.info("   尝试提取章节总数...")
                                    
                                    # 方式 1: 直接从 dict 对象提取
                                    if isinstance(dep_data, dict):
                                        extracted_value = dep_data.get("total_chapters")
                                        if extracted_value:
                                            logger.info(f"   ✅ 方式1成功: 从 dict 提取 total_chapters={extracted_value}")
                                    
                                    # 方式 2: 解析 JSON 字符串
                                    if not extracted_value and isinstance(dep_data, str):
                                        try:
                                            data_obj = json_lib.loads(dep_data)
                                            extracted_value = data_obj.get("total_chapters")
                                            if extracted_value:
                                                logger.info(f"   ✅ 方式2成功: 从 JSON 字符串提取 total_chapters={extracted_value}")
                                        except:
                                            pass
                                    
                                    # 方式 3-5: 正则表达式
                                    if not extracted_value:
                                        for pattern, desc in [
                                            (r'(\d+)\s*章', "'N 章'"),
                                            (r'共\s*(\d+)\s*章', "'共 N 章'"),
                                            (r'"total_chapters":\s*(\d+)', "JSON 键值")
                                        ]:
                                            match_count = re.search(pattern, str(dep_data))
                                            if match_count:
                                                extracted_value = int(match_count.group(1))
                                                logger.info(f"   ✅ 正则匹配成功: {desc} = {extracted_value}")
                                                break
                                
                                elif "CHAPTER_ID" in placeholder_name:
                                    logger.info("   尝试提取章节ID...")
                                    
                                    # 方式 1: 从 dict 对象提取
                                    if isinstance(dep_data, dict):
                                        extracted_value = dep_data.get("chapter_id")
                                        if extracted_value:
                                            logger.info(f"   ✅ 方式1成功: 从 dict 提取 chapter_id={extracted_value}")
                                    
                                    # 方式 2: 正则表达式
                                    if not extracted_value:
                                        match_id = re.search(r'"chapter_id":\s*"([^"]+)"', str(dep_data))
                                        if match_id:
                                            extracted_value = match_id.group(1)
                                            logger.info(f"   ✅ 方式2成功: 正则匹配 chapter_id={extracted_value}")
                            
                            # 应用提取的值
                            if extracted_value is not None:
                                tool_args[param_name] = extracted_value
                                logger.info(f"✅ 成功解析占位符: {param_name}={extracted_value}")
                            else:
                                logger.warning(f"⚠️ 无法从任务 {task_index} 结果中提取值")
                                logger.warning(f"   占位符: {placeholder_name}")
                                logger.warning(f"   extractable_values: {extractable}")
                                logger.warning(f"   结果类型: {type(dep_result.get('data'))}")
                    else:
                        logger.warning(f"⚠️ 依赖任务索引 {task_index} 超出范围（共 {len(tool_results)} 个结果）")
        
        if not tool_name:
            logger.warning(f"任务 {current_index + 1} 没有指定工具")
            # 标记任务为失败并继续
            tasks[current_index]["status"] = "failed"
            tasks[current_index]["error"] = "未指定工具"
            
            # 更新任务索引（移动到下一个任务）
            next_index = current_index + 1
            logger.info(f"📌 任务进度: {next_index}/{len(tasks)}")
            
            # 使用辅助函数更新状态
            from app.langgraph_agent.state import update_core, increment_tool_calls
            
            # 将tool_results列表转回字典格式
            task_results_dict = {}
            for i, result in enumerate(tool_results):
                task_id = result.get("task_id", f"task_{i}")
                task_results_dict[task_id] = result
            
            updated_state = update_core(state,
                tasks=tasks, # 更新任务列表，包含失败的任务
                current_task_index=next_index,
                task_results=task_results_dict
            )
            
            updated_state = increment_tool_calls(updated_state)
            
            return updated_state
        
        logger.info(f"执行工具: {tool_name}")
        
        # 获取工具注册表
        registry = get_tool_registry()
        
        # 🔥 新增: 上下文检索钩子 (基于Cursor的深度优先理念)
        if tool_name in ["generate_resource", "generate_chapter_content"]:
            logger.info("🔍 检查生成所需上下文...")
            
            content_type = tool_args.get("content_type", "")
            
            # 检查章节生成的上下文
            if content_type == "chapter" or tool_name == "generate_chapter_content":
                missing_context = []
                tool_results_list = core.get("task_results", [])
                
                # 1. 检查是否有角色设定
                has_characters = any(
                    r.get("tool_name") == "query_resource" and
                    r.get("success") and
                    "characters" in str(r.get("data", {}))
                    for r in tool_results_list
                )
                if not has_characters:
                    missing_context.append("角色设定")
                
                # 2. 检查是否有世界观设定
                has_worldbuilding = any(
                    r.get("tool_name") == "query_resource" and
                    r.get("success") and
                    "worldbuilding" in str(r.get("data", {}))
                    for r in tool_results_list
                )
                if not has_worldbuilding:
                    missing_context.append("世界观设定")
                
                # 3. 如果是续写,检查是否有前序章节
                requirements = tool_args.get("requirements", "")
                if any(keyword in requirements for keyword in ["续写", "接着", "继续"]):
                    has_previous = any(
                        r.get("tool_name") == "query_resource" and
                        r.get("success") and
                        "chapter_content" in str(r.get("data", {}))
                        for r in tool_results_list
                    )
                    if not has_previous:
                        missing_context.append("前序章节内容")
                
                if missing_context:
                    logger.warning(f"⚠️ 缺少必要上下文: {', '.join(missing_context)}")
                    logger.debug("建议: 在生成前先检索相关设定以提高质量")
                    # 注意: 这里只是警告,不强制中断,因为有些场景可能不需要所有上下文
        
        # 添加上下文信息到工具参数
        # 注意：只有当 work_id 不为空字符串时才注入
        if "work_id" not in tool_args:
            work_id_from_context = context.get("work_id")
            if work_id_from_context and work_id_from_context.strip():
                tool_args["work_id"] = work_id_from_context
                logger.debug(f"Injected work_id from context: {work_id_from_context}")
        
        if "user_id" not in tool_args and context.get("user_id"):
            tool_args["user_id"] = context["user_id"]
        
        # 🔥 修复：从 Tool 对象获取原始函数签名，只注入它需要的参数
        import inspect
        tool_obj = registry.get(tool_name)
        if tool_obj:
            # Tool 对象有 function 属性指向原始函数
            tool_func = getattr(tool_obj, 'function', None) or getattr(tool_obj, 'func', None) or tool_obj
            try:
                sig = inspect.signature(tool_func)
                params = sig.parameters
                
                # 只在工具需要时注入 db
                if "db" in params and "db" not in tool_args:
                    tool_args["db"] = db
                    logger.debug(f"Injected db from runtime context")
                
                # 只在工具需要时注入 user
                if "user" in params and "user" not in tool_args:
                    tool_args["user"] = user
                    logger.debug(f"Injected user from runtime context")
                
                # 只在工具需要时注入 session_id
                if "session_id" in params and "session_id" not in tool_args:
                    tool_args["session_id"] = session_id
                    logger.debug(f"Injected session_id from runtime context: {session_id}")
            except Exception as e:
                logger.warning(f"无法检查工具签名: {e}，将注入所有参数")
                # 如果无法检查签名，注入所有参数（向后兼容）
                if "db" not in tool_args:
                    tool_args["db"] = db
                if "user" not in tool_args:
                    tool_args["user"] = user
                if "session_id" not in tool_args:
                    tool_args["session_id"] = session_id
        
        # 准备工具调用状态（开始执行）
        tool_call_start = {
            "tool": tool_name,
            "parameters": tool_args,
            "status": "running",
            "task_description": current_task.get("description", "")
        }
        
        # 🔥 使用执行块推送工具调用开始
        tool_block_id = get_next_block_id(session_id)
        await push_execution_block(
            block_id=tool_block_id,
            block_type="tool_call",
            title=f"🔧 {tool_name}",
            status="running",
            tool_name=tool_name,
            tool_args=tool_args,
            content=current_task.get("description", "")
        )
        
        # 执行工具（记录执行时间）
        start_time = time.time()
        result = await registry.execute(tool_name, tool_args)
        duration_ms = int((time.time() - start_time) * 1000)
        
        # 🔥 使用执行块推送工具结果
        await push_execution_block(
            block_id=tool_block_id,
            block_type="tool_call",
            title=f"🔧 {tool_name}",
            status="completed" if result.success else "failed",
            tool_name=tool_name,
            tool_result={
                "success": result.success,
                "message": get_result_summary(result)
            },
            content=get_result_summary(result)
        )
        
        
        # 记录结果（保留metadata和extractable_values用于后续节点）
        tool_result = {
            "task_id": current_task.get("task_id"),
            "tool_name": tool_name,
            "success": result.success,
            "error": result.error if not result.success else None,
            "data": result.data if result.success else None,  # 保留 data 用于 SSE 发送
            "message": result.message if hasattr(result, 'message') and result.message else None,  # 🔥 保留压缩 MD 格式给 LLM
            "metadata": result.metadata if hasattr(result, 'metadata') else None,
            "extractable_values": result.extractable_values if hasattr(result, 'extractable_values') else None,  # 🔥 保留用于参数依赖
            "step": current_index + 1,  # 添加步骤编号
        }
        
        tool_results.append(tool_result)
        
        # 🔥 动态任务生成：如果是 get_chapter_tree，检查是否需要生成后续任务
        if result.success and tool_name == "get_chapter_tree":
            # 检查下一个任务是否是 generate_chapter_content
            if current_index + 1 < len(tasks):
                next_task = tasks[current_index + 1]
                if next_task.get("tool_name") == "generate_chapter_content":
                    # 检查是否只有少量示例任务（< 5个生成任务）
                    generate_tasks_count = sum(
                        1 for t in tasks[current_index + 1:] 
                        if t.get("tool_name") == "generate_chapter_content"
                    )
                    
                    if generate_tasks_count < 5 and result.data:
                        # 动态生成所有章节的任务
                        logger.info(f"🔄 检测到批量生成需求，动态生成所有章节任务...")
                        
                        volumes = result.data.get("volumes", [])
                        new_tasks = []
                        task_id_counter = len(tasks) + 1
                        
                        for volume in volumes:
                            chapters = volume.get("chapters", [])
                            for chapter in chapters:
                                # 注意：get_chapter_tree 返回的字段名是 chapter_id，不是 id
                                chapter_id = chapter.get("chapter_id") or chapter.get("id")
                                chapter_title = chapter.get("title", "未命名章节")
                                volume_title = volume.get("title", "未命名卷")
                                
                                # 获取目标字数（从第一个示例任务中获取）
                                target_word_count = next_task.get("tool_args", {}).get("target_word_count", 2000)
                                
                                new_task = {
                                    "task_id": str(task_id_counter),
                                    "description": f"为{volume_title}{chapter_title}生成{target_word_count}字内容",
                                    "tool_name": "generate_chapter_content",
                                    "tool_args": {
                                        "chapter_id": chapter_id,
                                        "target_word_count": target_word_count
                                    },
                                    "status": "pending"
                                }
                                new_tasks.append(new_task)
                                task_id_counter += 1
                        
                        # 移除原有的示例任务，替换为完整任务列表
                        tasks = tasks[:current_index + 1] + new_tasks
                        logger.info(f"✅ 动态生成了 {len(new_tasks)} 个章节生成任务")
                        
                        # 调试：打印前3个任务
                        for i, task in enumerate(new_tasks[:3], 1):
                            logger.debug(f"   任务{i}: {task.get('description')}")
                            logger.debug(f"   参数: {task.get('tool_args')}")
        
        # 更新任务状态和推理链
        reasoning_chain = core.get("reasoning_chain", [])
        
        if result.success:
            tasks[current_index]["status"] = "completed"
            # 不存储 result，避免序列化问题
            # 结果已经在 tool_results 中，不需要重复存储
            tasks[current_index]["result"] = None
            # 成功：简洁日志
            logger.info(f"✅ {tool_name} - 完成")
            
            # 🔥 持久化任务进度到文件
            try:
                from app.langgraph_agent.plan_manager import get_plan_manager
                plan_manager = get_plan_manager()
                plan_manager.update_task_progress(
                    session_id=session_id,
                    task_index=current_index,
                    status="completed",
                    result=get_result_summary(result)
                )
            except Exception as persist_err:
                logger.warning(f"任务进度持久化失败: {persist_err}")
            
            # 🆕 验证结果
            validation_result = await validator_registry.validate(
                tool_name=tool_name,
                task=current_task,
                result=result,
                db=db
            )
            
            if not validation_result.success:
                # 验证失败
                logger.error(f"❌ 验证失败: {validation_result.reason}")
                if validation_result.suggestions:
                    logger.error(f"   建议: {', '.join(validation_result.suggestions)}")
                
                # 标记任务失败
                tasks[current_index]["status"] = "failed"
                tasks[current_index]["error"] = f"验证失败: {validation_result.reason}"
                
                # 如果是严重错误,尝试自我纠正
                if validation_result.is_critical():
                    logger.debug("尝试自我纠正...")
                    correction = await self_correct(
                        task=current_task,
                        error=validation_result.reason,
                        context=context,
                        tool_results=tool_results
                    )
                    
                    if correction:
                        # 有修正方案,重新执行
                        logger.info(f"🔄 验证失败,使用修正方案重试: {correction.get('reasoning')}")
                        
                        # 更新任务参数
                        current_task["tool_args"] = correction.get("tool_args", {})
                        current_task["description"] = correction.get("description", current_task["description"])
                        
                        # 重新执行工具
                        try:
                            result = await registry.execute(
                                tool_name=correction.get("tool_name", tool_name),
                                tool_args=correction.get("tool_args", {})
                            )
                            
                            # 重新验证
                            validation_result = await validator_registry.validate(
                                tool_name=tool_name,
                                task=current_task,
                                result=result,
                                db=db
                            )
                            
                            if validation_result.success:
                                logger.info("✅ 修正后验证通过")
                                tasks[current_index]["status"] = "completed"
                                tasks[current_index]["result"] = result.data if hasattr(result, 'data') else None
                                tasks[current_index]["error"] = None
                            else:
                                logger.error("❌ 修正后仍然验证失败,停止执行")
                                return {
                                    "should_continue": False,
                                    "error": f"任务验证失败且修正无效: {validation_result.reason}"
                                }
                        except Exception as retry_error:
                            logger.error(f"❌ 重试执行失败: {retry_error}")
                            return {
                                "should_continue": False,
                                "error": f"任务重试失败: {str(retry_error)}"
                            }
                    else:
                        # 无法修正,停止执行
                        logger.error("❌ 无法自动修正,停止执行")
                        return {
                            "should_continue": False,
                            "error": f"任务验证失败且无法修正: {validation_result.reason}"
                        }
                else:
                    # 警告级别,记录但继续执行
                    logger.warning(f"⚠️  验证警告: {validation_result.reason}")
                    tasks[current_index]["status"] = "completed"
                    tasks[current_index]["warning"] = validation_result.reason
            else:
                # 验证通过
                logger.info(f"✅ 验证通过: {tool_name}")
                tasks[current_index]["status"] = "completed"
            
            tool_call_final = {
                "tool": tool_name,
                "parameters": tool_args,
                "status": "completed",
                # 不存储 result.data，避免序列化问题
            }
            
            # 更新推理链的 observation（成功）
            observation = "执行成功"
            if result.data and isinstance(result.data, dict):
                # 提取关键信息作为观察结果
                if "total_volumes" in result.data:
                    observation = f"找到 {result.data['total_volumes']} 个卷，{result.data.get('total_chapters', 0)} 个章节"
                elif "deleted_volumes" in result.data:
                    deleted_vols = len(result.data.get("deleted_volumes", []))
                    deleted_chs = len(result.data.get("deleted_chapters", []))
                    observation = f"成功删除 {deleted_vols} 个卷，{deleted_chs} 个章节"
        # 如果执行失败，尝试自我纠正
        if not result.success:
            logger.error(f"❌ {tool_name} - 失败")
            logger.error(f"   任务: {current_task.get('description')}")
            logger.error(f"   错误: {result.error}")
            
            # 🔥 关键修复：检查是否是工具不存在错误
            error_lower = result.error.lower() if result.error else ""
            if "tool not found" in error_lower or "工具不存在" in error_lower:
                logger.error(f"❌ 严重错误：工具不存在，无法修正")
                # 直接标记为失败，不尝试修正
                tasks[current_index]["status"] = "failed"
                tasks[current_index]["error"] = result.error
                
                # tool_result 已经在前面 append 了，这里只需要更新它的值
                # 或者如果需要一个新的 tool_result，则重新创建并替换
                # 考虑到 tool_results[-1] 已经是当前任务的 tool_result，直接修改即可
                tool_results[-1].update({
                    "success": False,
                    "error": result.error,
                    "data": None,
                })
                
                # 直接返回，不继续执行
                return {
                    "tasks": tasks,
                    "current_task_index": current_index + 1,
                    "task_results": tool_results,
                    "error": f"工具不存在: {result.error}" # 添加错误信息到返回
                }
            
            # 尝试自我纠正（仅对其他类型的错误）
            correction = await self_correct(
                task=current_task,
                error=result.error,
                context=core.get("novel_context", {}),
                tool_results=tool_results
            )
            
            if correction:
                # 有修正方案，立即重试
                logger.info(f"🔄 应用修正方案并重试...")
                logger.info(f"   修正理由: {correction.get('reasoning')}")
                logger.info(f"   新参数: {correction.get('tool_args')}")
                
                # 🔥 验证参数类型
                tool_args_raw = correction.get("tool_args", {})
                if not isinstance(tool_args_raw, dict):
                    logger.error(f"❌ 修正方案返回的参数格式错误: {type(tool_args_raw)}, 期望 dict")
                    logger.error(f"   参数内容: {tool_args_raw}")
                    # 标记任务失败
                    tasks[current_index]["status"] = "failed"
                    tasks[current_index]["error"] = f"修正方案参数格式错误: 期望 dict，实际 {type(tool_args_raw)}"
                    # 继续下一个任务
                    return {
                        "tasks": tasks,
                        "current_task_index": current_index + 1,
                        "task_results": tool_results
                    }
                
                # 重新执行工具（注入 db 和 user 到 parameters）
                corrected_args = tool_args_raw.copy()
                
                # 🔥 修复：检查工具签名并只注入需要的参数
                tool_obj = registry.get(correction["tool_name"])
                if tool_obj:
                    import inspect
                    tool_func = getattr(tool_obj, 'function', None) or getattr(tool_obj, 'func', None) or tool_obj
                    try:
                        sig = inspect.signature(tool_func)
                        params = sig.parameters
                        
                        # 只在工具需要时注入
                        if "db" in params and "db" not in corrected_args:
                            corrected_args["db"] = db
                        if "user" in params and "user" not in corrected_args:
                            corrected_args["user"] = user
                        if "session_id" in params and "session_id" not in corrected_args:
                            corrected_args["session_id"] = session_id
                    except Exception as e:
                        logger.warning(f"无法检查工具签名: {e}，注入所有参数")
                        corrected_args["db"] = db
                        corrected_args["user"] = user
                        corrected_args["session_id"] = session_id
                
                logger.info(f"   最终参数: {corrected_args}")
                
                corrected_result = await registry.execute(
                    tool_name=correction["tool_name"],
                    parameters=corrected_args
                )
                
                if corrected_result.success:
                    # 修正成功
                    logger.info(f"✅ 修正后执行成功！")
                    tasks[current_index]["status"] = "completed"
                    tasks[current_index]["result"] = None  # 不存储，避免序列化问题
                    tool_call_final = {
                        "tool": tool_name,
                        "parameters": correction["tool_args"],
                        "status": "completed",
                        # 不存储 result.data，避免序列化问题
                    }
                    
                    # 更新观察结果
                    observation = "初次失败后自动修正成功"
                    if corrected_result.data and isinstance(corrected_result.data, dict):
                        if "deleted_volumes" in corrected_result.data:
                            deleted_vols = len(corrected_result.data.get("deleted_volumes", []))
                            deleted_chs = len(corrected_result.data.get("deleted_chapters", []))
                            observation = f"初次失败后自动修正成功: 删除 {deleted_vols} 个卷，{deleted_chs} 个章节"
                    result = corrected_result  # 更新 result 以便后续处理
                    
                    # 更新 tool_result 为修正后的结果
                    tool_result = {
                        "task_id": current_task.get("task_id"),
                        "tool_name": tool_name,
                        "success": True,
                        "error": None,
                        "data": corrected_result.data,
                        "message": corrected_result.message if hasattr(corrected_result, 'message') and corrected_result.message else None,  # 🔥 保留压缩 MD
                        "extractable_values": corrected_result.extractable_values if hasattr(corrected_result, 'extractable_values') else None,
                        "step": current_index + 1,
                        "correction": correction.get("reasoning")
                    }
                    # 更新数组中的结果
                    tool_results[-1] = tool_result
                else:
                    # 修正后仍然失败
                    logger.error(f"❌ 修正后仍然失败: {corrected_result.error}")
                    tasks[current_index]["status"] = "failed"
                    tasks[current_index]["error"] = f"原错误: {result.error}; 修正后: {corrected_result.error}"
                    tool_call_final = {
                        "tool": tool_name,
                        "parameters": correction["tool_args"],
                        "status": "failed",
                        "result": {"success": False, "error": corrected_result.error}
                    }
                    observation = f"执行失败（已尝试自动修正）: {corrected_result.error}"
                    
                    # 更新 tool_result 为修正后的失败结果
                    tool_result = {
                        "task_id": current_task.get("task_id"),
                        "tool_name": tool_name,
                        "success": False,
                        "error": f"原错误: {result.error}; 修正后: {corrected_result.error}",
                        "data": None,
                        "step": current_index + 1,
                        "correction": correction.get("reasoning")
                    }
                    # 更新数组中的结果
                    tool_results[-1] = tool_result
            else:
                # 无法自动修正
                tasks[current_index]["status"] = "failed"
                tasks[current_index]["error"] = result.error
                tool_call_final = {
                    "tool": tool_name,
                    "parameters": tool_args,
                    "status": "failed",
                    "result": {"success": False, "error": result.error}
                }
                observation = f"执行失败: {result.error}"
        
        # 🔥 关键修复：标记任务为已完成
        tasks[current_index]["status"] = "completed"
        tasks[current_index]["result"] = result.data
        
        logger.info(f"✅ 任务 {current_index + 1} 执行成功")
        
        # 更新 reasoning_chain
        for step in reasoning_chain:
            if step.get("step") == current_index + 1:
                step["observation"] = observation
                step["status"] = "success" if result.success else "failed"
                break
        
        # 移到下一个任务
        next_index = current_index + 1
        logger.info(f"📌 任务进度: {next_index}/{len(tasks)}")
        
        # 使用辅助函数更新状态
        from app.langgraph_agent.state import update_core, increment_tool_calls
        
        # 将tool_results列表转回字典格式
        task_results_dict = {}
        for i, result in enumerate(tool_results):
            task_id = result.get("task_id", f"task_{i}")
            task_results_dict[task_id] = result
        
        updated_state = update_core(state,
            tasks=tasks,
            current_task_index=next_index,
            task_results=task_results_dict
        )
        
        updated_state = increment_tool_calls(updated_state)
        
        return updated_state
        
    except Exception as e:
        logger.error(f"❌ 工具执行异常: {e}")
        
        # 标记当前任务为失败
        if current_index < len(tasks):
            tasks[current_index]["status"] = "failed"
            tasks[current_index]["error"] = str(e)
        
        # 使用辅助函数更新错误状态
        from app.langgraph_agent.state import update_core
        
        # 将tool_results列表转回字典格式
        task_results_dict = {}
        for i, result in enumerate(tool_results):
            task_id = result.get("task_id", f"task_{i}")
            task_results_dict[task_id] = result
        
        return update_core(state,
            tasks=tasks,
            current_task_index=current_index + 1,
            task_results=task_results_dict,
            status="failed",
            error=f"工具执行异常: {str(e)}"
        )

