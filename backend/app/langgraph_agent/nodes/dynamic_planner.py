"""
动态任务规划节点
根据前一个任务的执行结果，动态生成下一个任务
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger
import json
import re

logger = get_logger(__name__)


async def dynamic_plan_node(state: AgentState) -> Dict[str, Any]:
    """
    动态任务规划节点
    
    根据已完成任务的结果，重新规划待处理的任务
    
    Args:
        state: 当前状态
        
    Returns:
        更新后的状态
    """
    logger.info("🔄 开始动态任务规划...")
    
    tasks = state.get("tasks", [])
    tool_results = state.get("tool_results", [])
    user_input = state.get("user_input", "")
    context = state.get("context", {})
    
    try:
        # 找到需要重新规划的任务
        pending_tasks = [t for t in tasks if t.get("status") == "pending"]
        completed_tasks = [t for t in tasks if t.get("status") == "completed"]
        
        if not pending_tasks:
            logger.info("没有待处理的任务需要规划")
            return {}
        
        # 获取最近完成的任务结果
        last_result = tool_results[-1] if tool_results else {}
        last_result_data = last_result.get("data", {})
        last_result_message = last_result.get("message", "")
        
        logger.info(f"📊 最近任务结果数据: {json.dumps(last_result_data, ensure_ascii=False)[:500]}...")
        logger.info(f"📝 待处理任务: {pending_tasks[0].get('description')}")
        
        # 获取 LLM（从上下文中获取模型选择，如果没有则使用默认模型）
        model = context.get('model')  # None 会使用默认模型
        llm = get_llm_provider(model)
        
        # 构建提示词
        system_prompt = """你是一个任务规划助手。

## 🎯 核心职责
根据前一个任务的执行结果,重新规划下一个任务的参数。

## 📋 规划流程

### 1. 结果分析
- 从前置任务结果中提取实际的ID或数据
- 理解失败原因(如果失败)
- 评估是否需要调整策略

### 2. 参数提取
🚨 **关键规则**:
- **绝对不要使用占位符或描述性文本**(如"从任务1获取")
- **必须使用具体的数值或字符串**
- **从结果数据中精确提取**

### 3. 完整性验证
检查提取的参数:
- ✅ 是否为实际值(非占位符)
- ✅ 类型是否正确(字符串/数字/数组)
- ✅ 是否包含所有必需字段

## 🔧 工具参数规范

**query_resource**:
- resource_type: chapters/characters/materials等
- resource_id: 实际的ID(如"abc123"),不能是描述性文本

**modify_resource**:
- action: create/update/delete/move
- resource_type: chapter/character等
- resource_id: 实际的ID(如"abc123"),不能是描述性文本

**generate_resource**:
- content_type: chapter/character/outline等
- resource_id: 实际的ID(如"abc123"),不能是描述性文本
- target_length, requirements: 可选参数

## 🎓 示例

### 示例1: 从章节树提取chapter_id
前一个任务结果(query_resource with resource_type="chapters"):
```json
{
  "volumes": [
    {
      "volume_id": 1,
      "title": "第一卷",
      "chapters": [
        {"chapter_id": "abc123", "title": "风起陇西", "order": 1},
        {"chapter_id": "def456", "title": "暗流涌动", "order": 2}
      ]
    }
  ]
}
```

待处理任务: 为"风起陇西"生成内容
原参数: {"content_type": "chapter", "resource_id": "从任务1获取"}

✅ 正确的新参数:
```json
{
  "content_type": "chapter",
  "resource_id": "abc123",
  "target_length": 1500
}
```

❌ 错误的参数(不要这样):
```json
{
  "content_type": "chapter",
  "resource_id": "从章节树中获取的ID"
}
```

### 示例2: 删除章节
待处理任务: 删除"暗流涌动"章节
原参数: {"action": "delete", "resource_type": "chapter", "resource_id": "从query_resource获取"}

✅ 正确的新参数:
```json
{
  "action": "delete",
  "resource_type": "chapter",
  "resource_id": "def456"
}
```

## 🚨 关键原则

1. **精确提取**: resource_id必须是字符串类型的实际ID
2. **从结果中提取**: 从query_resource结果的chapters数组中提取chapter_id字段
3. **工具名称**: 必须使用新的通用工具(query_resource, modify_resource, generate_resource)
4. **找不到资源**: 如果找不到对应的资源,返回错误说明

返回JSON格式:
```json
{
  "tool_name": "任务的工具名称",
  "tool_args": {实际的参数,使用从结果中提取的具体值},
  "reasoning": "为什么这样调整"
}
```
"""
        
        # 构建用户提示（包含失败信息）
        completed_info = []
        failed_info = []
        
        for task in tasks:
            status = task.get('status')
            if status == 'completed':
                completed_info.append(f"- ✅ {task.get('description')} (工具: {task.get('tool_name')})")
            elif status == 'failed':
                failed_info.append(f"- ❌ {task.get('description')} (工具: {task.get('tool_name')}, 错误: {task.get('error')})")
        
        # 获取重新规划原因
        replan_reason = state.get("replan_reason", "需要调整参数")
        
        user_prompt = f"""用户原始请求: {user_input}

重新规划原因: {replan_reason}

已完成的任务:
{chr(10).join(completed_info) if completed_info else "无"}

失败的任务:
{chr(10).join(failed_info) if failed_info else "无"}

最近任务的执行结果:
{last_result_message}

结果数据:
{json.dumps(last_result_data, ensure_ascii=False, indent=2)}

待处理的任务:
{json.dumps(pending_tasks[0] if pending_tasks else {}, ensure_ascii=False, indent=2)}

请分析失败原因并重新规划：
1. 如果是参数错误，使用正确的参数重试
2. 如果是工具选择错误，选择正确的工具
3. 如果需要额外步骤，添加前置任务

返回 JSON 格式:
{{
  "tool_name": "任务的工具名称",
  "tool_args": {{实际的参数，使用从结果中提取的具体值}},
  "reasoning": "为什么这样调整"
}}
"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.3, max_tokens=1000)
        
        logger.info(f"🤖 LLM动态规划响应: {response.content}")
        
        # 解析响应
        content = response.content.strip()
        
        # 移除可能的 markdown 代码块标记
        if content.startswith("```"):
            content = re.sub(r'^```(?:json)?\s*', '', content)
            content = re.sub(r'\s*```$', '', content)
        
        result = json.loads(content)
        
        # 更新待处理任务的参数
        updated_tasks = []
        for task in tasks:
            if task.get("status") == "pending" and task == pending_tasks[0]:
                # 更新第一个待处理任务
                if "tool_name" in result:
                    task["tool_name"] = result["tool_name"]
                    logger.info(f"✅ 更新工具: {task.get('description')}")
                    logger.info(f"   新工具: {task['tool_name']}")
                task["tool_args"] = result.get("tool_args", task.get("tool_args", {}))
                logger.info(f"✅ 更新任务参数: {task.get('description')}")
                logger.info(f"   新参数: {task['tool_args']}")
            updated_tasks.append(task)
        
        return {
            "tasks": updated_tasks,
            "needs_replan": False  # 重置标志
        }
        
    except Exception as e:
        logger.error(f"❌ 动态任务规划失败: {e}")
        return {
            "needs_replan": False  # 即使失败也重置标志，避免无限循环
        }
