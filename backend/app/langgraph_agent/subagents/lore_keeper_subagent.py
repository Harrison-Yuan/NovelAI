"""
The Lore Keeper Subagent - 知识管理专家（Lore Keeper）

定位：系统的"知识库"与"记忆宫殿"

职责：
1. 查询世界圣经（World Bible）数据
2. 查询 Ln 架构数据（L1, L2, L3 等）
3. 查询图数据库（实体、事件、关系等）
4. 智能规划查询策略

核心能力：
- 语义搜索与向量检索
- 多数据源联合查询
- 上下文智能推理
"""

from typing import Dict, Any, List
from pathlib import Path

from app.langgraph_agent.subagents.base import BaseSubagent, SubagentResult, SubagentType
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger
from app.core.log_utils import summarize_tool_result, truncate_string

logger = get_logger(__name__)


class LoreKeeperSubagent(BaseSubagent):
    """
    The Lore Keeper - 知识管理专家
    
    负责所有知识查询任务，包括：
    - 世界圣经查询（实体、关系、区域、时间线）
    - Ln 架构数据查询（L1, L2, L3）
    - 图数据库查询（实体、事件、关系）
    - 章节信息查询
    """
    
    def __init__(self):
        super().__init__()
        self.type = SubagentType.LORE_KEEPER
    
    def get_type(self) -> SubagentType:
        """获取 Subagent 类型"""
        return self.type
    
    def can_handle(self, step_type: str) -> bool:
        """判断是否能处理该类型任务"""
        return step_type in ["lore_keeper", "query", "search", "lookup", "retrieve"]
    
    async def _tactical_plan(
        self,
        objective: str,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        战术规划：决定查询策略
        
        分析 objective，决定：
        1. 需要查询哪些数据源？
        2. 查询顺序是什么？
        3. 需要什么参数？
        
        Args:
            objective: 查询目标
            context: 上下文
            
        Returns:
            战术计划
        """
        self.logger.info(f"🧠 战术规划: {objective}")
        
        # 使用 LLM 生成战术计划
        model = context.get("novel_context", {}).get("model", "deepseek")
        llm = get_llm_provider(model)
        
        system_prompt = """你是一个智能查询规划助手。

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
  - mode='detail': 获取章节详情
  - mode='content': 获取章节内容
  - mode='tree': 获取章节树

### 上下文工具
- **get_writing_context**: 获取写作上下文
  - mode='worldbible': 获取World Bible信息
  - mode='continuation': 获取续写上下文

### 搜索工具
- **search_context**: 搜索历史和记忆库
  - search_type='history': 搜索对话历史
  - search_type='memory_bank': 搜索规则库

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
3. **依赖处理**：如果查询B依赖查询A的结果，按顺序排列
"""
        
        user_prompt = f"""查询目标: {objective}

当前上下文:
- 作品ID: {context.get('work_id', '无')}
- 之前的查询结果: {context.get('previous_results', [])}

请制定查询计划。"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        response = await llm.chat(messages, temperature=0.3, max_tokens=2048)
        
        # 解析 JSON
        import json
        import re
        
        content = response.content.strip()
        
        # 移除 markdown 代码块
        if content.startswith("```"):
            content = re.sub(r'^```(?:json)?\s*', '', content)
            content = re.sub(r'\s*```$', '', content)
        
        try:
            plan = json.loads(content)
            self.logger.info(f"✅ 战术计划: {len(plan.get('query_sequence', []))} 个查询步骤")
            self.logger.debug(f"完整战术计划: {plan}")
            return plan
        except json.JSONDecodeError as e:
            self.logger.error(f"❌ 解析战术计划失败: {e}")
            # 返回默认计划
            return {
                "tools": ["query_graph"],
                "query_sequence": [
                    {
                        "tool_name": "query_graph",
                        "parameters": {
                            "query_type": "auto",
                            "query": objective
                        },
                        "reason": "使用自动查询模式"
                    }
                ],
                "expected_result": objective
            }
    
    async def _execute_query(
        self,
        query_step: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        执行单个查询步骤 - 通过工具注册表调用工具
        
        Args:
            query_step: 查询步骤
            context: 上下文
            
        Returns:
            查询结果
        """
        from app.tools.registry import get_tool_registry
        
        tool_name = query_step.get("tool_name")
        parameters = query_step.get("parameters", {})
        
        self.logger.info(f"🔧 调用工具: {tool_name}")
        self.logger.debug(f"工具参数: {parameters}")
        
        try:
            registry = get_tool_registry()
            tool = registry.get(tool_name)
            
            if not tool:
                self.logger.warning(f"⚠️ 工具未找到: {tool_name}")
                return {"error": f"工具未找到: {tool_name}"}
            
            # 调用工具（使用 execute 方法）
            tool_result = await tool.execute(**parameters)
            
            if tool_result.success:
                # 🔥 使用摘要日志
                result_dict = {
                    "tool_name": tool_name,
                    "success": True,
                    "data": tool_result.data,
                    "observation": tool_result.message
                }
                self.logger.info(summarize_tool_result(result_dict))
                self.logger.debug(f"完整工具结果: {tool_result.data}")
                
                return {
                    "result": tool_result.data or tool_result.message,
                    "tool": tool_name,
                    "extractable_values": tool_result.extractable_values
                }
            else:
                self.logger.warning(f"⚠️ 工具执行失败: {truncate_string(tool_result.error, 100)}")
                return {
                    "error": tool_result.error,
                    "tool": tool_name
                }
            
        except Exception as e:
            self.logger.error(f"❌ 工具调用失败: {e}", exc_info=True)
            return {"error": str(e), "tool": tool_name}
    
    async def execute(
        self,
        objective: str,
        context: Dict[str, Any]
    ) -> SubagentResult:
        """
        执行查询任务
        
        流程：
        1. 战术规划（决定查什么、怎么查）
        2. 按序执行查询
        3. 汇总结果
        4. 格式化输出
        
        Args:
            objective: 查询目标
            context: 执行上下文
            
        Returns:
            SubagentResult
        """
        self.logger.info(f"🚀 LoreKeeperSubagent 开始执行: {objective}")
        
        # 🔥 推送 Subagent 启动事件
        from app.langgraph_agent.sse_helper import push_subagent_start
        await push_subagent_start(
            subagent_type="lore_keeper",
            objective=objective,
            step_id="step_lore_keeper"
        )
        
        try:
            # 1. 战术规划
            # 🔥 推送思考过程
            from app.langgraph_agent.sse_helper import push_internal_thought
            await push_internal_thought("lore_keeper", "planning", "正在分析查询需求，制定查询策略...")
            
            plan = await self._tactical_plan(objective, context)
            
            # 2. 执行查询序列
            query_sequence = plan.get("query_sequence", [])
            results = []
            
            # 🔥 推送查询计划
            await push_internal_thought(
                "lore_keeper", 
                "plan_ready", 
                f"查询计划已制定，共需执行 {len(query_sequence)} 个查询步骤"
            )
            
            for i, query_step in enumerate(query_sequence, 1):
                tool_name = query_step.get("tool_name", "unknown")
                parameters = query_step.get("parameters", {})
                reason = query_step.get("reason", "")
                
                self.logger.info(f"📋 执行查询 {i}/{len(query_sequence)}")
                
                # 🔥 推送工具调用开始
                from app.langgraph_agent.sse_helper import push_subagent_tool_start
                await push_subagent_tool_start(
                    tool_name=tool_name,
                    args=parameters
                )
                
                result = await self._execute_query(query_step, context)
                
                success = "error" not in result
                
                # 🔥 推送工具调用结果
                from app.langgraph_agent.sse_helper import push_subagent_tool_result
                await push_subagent_tool_result(
                    tool_name=tool_name,
                    success=success,
                    result_summary=str(result.get("result", ""))[:200] if success else result.get("error", "未知错误")
                )
                
                results.append({
                    "step": i,
                    "tool": tool_name,
                    "parameters": parameters,
                    "result": result,
                    "success": success
                })
            
            # 3. 汇总结果
            success_count = sum(1 for r in results if r["success"])
            total_count = len(results)
            
            # 🔥 推送完成事件
            from app.langgraph_agent.sse_helper import push_subagent_end
            await push_subagent_end(
                "lore_keeper",
                success=(success_count > 0),
                summary=f"完成 {total_count} 个查询，成功 {success_count} 个"
            )
            
            # 4. 格式化输出
            final_result = {
                "objective": objective,
                "plan": plan,
                "query_results": results,
                "summary": {
                    "total_queries": total_count,
                    "successful_queries": success_count,
                    "failed_queries": total_count - success_count
                }
            }
            
            reasoning = f"执行了 {total_count} 个查询，成功 {success_count} 个"
            
            self.logger.info(f"✅ LoreKeeperSubagent 完成: {reasoning}")
            
            return SubagentResult(
                success=(success_count > 0),  # 至少有一个成功就算成功
                result=final_result,
                reasoning=reasoning,
                metadata={
                    "query_count": total_count,
                    "success_rate": success_count / total_count if total_count > 0 else 0
                }
            )
            
        except Exception as e:
            self.logger.error(f"❌ LoreKeeperSubagent 执行失败: {e}", exc_info=True)
            return SubagentResult(
                success=False,
                result=None,
                reasoning=f"执行失败: {str(e)}",
                error=str(e)
            )
