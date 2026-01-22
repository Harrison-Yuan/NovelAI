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

你的任务是分析用户的查询需求，制定最优查询策略。

## 可用数据源

1. **世界圣经（World Bible）**
   - 实体（人物、地点、物品）
   - 关系（人物关系）
   - 区域（Section）
   - 时间线事件
   - 章节大纲、卷大纲

2. **Ln 架构数据**
   - L1: 章节级细粒度图数据（实体、事件、关系、因果、冲突、状态）
   - L2/L3: 聚合数据

3. **图数据库（Kuzu）**
   - 实体查询
   - 关系查询
   - 路径查询

4. **章节信息**
   - 章节树
   - 章节内容
   - 章节摘要

## 输出格式

请输出 JSON 格式的战术计划：

```json
{
  "data_sources": ["world_bible", "l1_graph", "chapter_info"],
  "query_sequence": [
    {
      "source": "world_bible",
      "query_type": "entity",
      "parameters": {"entity_name": "张三"},
      "reason": "首先查询主要角色信息"
    }
  ],
  "expected_result": "获取张三的详细信息"
}
```

## 原则

1. **最小化查询**：能一次查到的不要分两次
2. **优先级**：World Bible > L1 Graph > 原始章节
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
            self.logger.info(f"✅ 战术计划: {plan.get('query_sequence', [])}")
            return plan
        except json.JSONDecodeError as e:
            self.logger.error(f"❌ 解析战术计划失败: {e}")
            # 返回默认计划
            return {
                "data_sources": ["world_bible"],
                "query_sequence": [
                    {
                        "source": "world_bible",
                        "query_type": "auto",
                        "parameters": {"query": objective},
                        "reason": "默认查询"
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
        执行单个查询步骤
        
        Args:
            query_step: 查询步骤
            context: 上下文
            
        Returns:
            查询结果
        """
        source = query_step.get("source")
        query_type = query_step.get("query_type")
        parameters = query_step.get("parameters", {})
        
        self.logger.info(f"🔍 执行查询: {source}.{query_type}({parameters})")
        
        try:
            if source == "world_bible":
                return await self._query_world_bible(query_type, parameters, context)
            elif source == "l1_graph":
                return await self._query_l1_graph(query_type, parameters, context)
            elif source == "chapter_info":
                return await self._query_chapter_info(query_type, parameters, context)
            else:
                self.logger.warning(f"⚠️ 未知数据源: {source}")
                return {"error": f"未知数据源: {source}"}
        except Exception as e:
            self.logger.error(f"❌ 查询失败: {e}", exc_info=True)
            return {"error": str(e)}
    
    async def _query_world_bible(
        self,
        query_type: str,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """查询世界圣经"""
        from app.services.world_bible.world_bible_store import WorldBibleStore
        from app.services.project.project_context import project_context
        
        project_path = project_context.get_project_path()
        if not project_path:
            return {"error": "项目未打开"}
        
        store = WorldBibleStore(project_path)
        
        # 根据查询类型执行不同操作
        if query_type == "entity":
            entity_name = parameters.get("entity_name")
            if entity_name:
                result = store.get_entity_by_name(entity_name)
                return {"entity": result} if result else {"error": f"未找到实体: {entity_name}"}
        
        elif query_type == "entities":
            # 获取所有实体
            entities = store.get_all_entities()
            return {"entities": entities, "count": len(entities)}
        
        elif query_type == "relation":
            from_entity = parameters.get("from_entity")
            to_entity = parameters.get("to_entity")
            if from_entity and to_entity:
                relation = store.get_relation(from_entity, to_entity)
                return {"relation": relation} if relation else {"error": "未找到关系"}
        
        elif query_type == "relations":
            entity_name = parameters.get("entity_name")
            if entity_name:
                relations = store.get_entity_relations(entity_name)
                return {"relations": relations, "count": len(relations)}
        
        elif query_type == "section":
            section_name = parameters.get("section_name")
            if section_name:
                section = store.get_section_by_name(section_name)
                return {"section": section} if section else {"error": f"未找到区域: {section_name}"}
        
        elif query_type == "auto":
            # 自动推断查询类型
            query = parameters.get("query", "")
            # 简单实现：先尝试查实体
            result = store.get_entity_by_name(query)
            if result:
                return {"entity": result, "matched_type": "entity"}
            # 再尝试查区域
            section = store.get_section_by_name(query)
            if section:
                return {"section": section, "matched_type": "section"}
            return {"error": f"未找到匹配: {query}"}
        
        else:
            return {"error": f"不支持的查询类型: {query_type}"}
    
    async def _query_l1_graph(
        self,
        query_type: str,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """查询 L1 图数据"""
        # TODO: 实现 L1 图数据查询
        # 这里需要调用 L1 数据查询工具
        self.logger.warning("⚠️ L1 图查询暂未实现")
        return {"error": "L1 图查询暂未实现", "query_type": query_type, "parameters": parameters}
    
    async def _query_chapter_info(
        self,
        query_type: str,
        parameters: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """查询章节信息"""
        # TODO: 实现章节信息查询
        self.logger.warning("⚠️ 章节信息查询暂未实现")
        return {"error": "章节信息查询暂未实现", "query_type": query_type, "parameters": parameters}
    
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
        
        try:
            # 1. 战术规划
            plan = await self._tactical_plan(objective, context)
            
            # 2. 执行查询序列
            query_sequence = plan.get("query_sequence", [])
            results = []
            
            for i, query_step in enumerate(query_sequence, 1):
                self.logger.info(f"📋 执行查询 {i}/{len(query_sequence)}")
                result = await self._execute_query(query_step, context)
                results.append({
                    "step": i,
                    "source": query_step.get("source"),
                    "query_type": query_step.get("query_type"),
                    "result": result,
                    "success": "error" not in result
                })
            
            # 3. 汇总结果
            success_count = sum(1 for r in results if r["success"])
            total_count = len(results)
            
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
