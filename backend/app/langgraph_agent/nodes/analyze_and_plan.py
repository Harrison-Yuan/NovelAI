"""
分析和规划节点（完整版）

整合功能:
1. 意图分析 (原 analyze_intent) - 保留完整规则
2. 需求分析 (新增) - 新功能
3. 任务规划 (原 plan_tasks) - 保留完整提示词
"""

from typing import Dict, Any, List, Optional
import json
import re
from pathlib import Path
from app.langgraph_agent.state import AgentState, Task
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.langgraph_agent.sse_helper import push_status, push_thought, push_planning
from app.langgraph_agent.task_inference import _infer_task_type

logger = get_logger(__name__)


async def load_memory_bank_context(
    task_type: Optional[str] = None,
    work_id: Optional[str] = None,
    session_id: Optional[str] = None
) -> str:
    """加载 memory-bank 上下文（使用 ContextEngine）
    
    Args:
        task_type: 任务类型（如 'chapter_writing', 'character_query'）
        work_id: 作品ID
        session_id: 会话ID
    
    Returns:
        str: 组合后的上下文文本
    """
    try:
        from app.langgraph_agent.context_engine import get_context_engine
        
        # 使用 ContextEngine 加载上下文
        context_engine = get_context_engine()
        context = context_engine.load_context(
            task_type=task_type,
            work_id=work_id,
            session_id=session_id,
            layers=['core', 'domain']  # 暂时只加载核心和领域知识
        )
        
        if context:
            logger.info(f"📚 上下文加载成功: size={len(context)} bytes")
            return context
        else:
            logger.warning("⚠️ 上下文为空，使用降级方案")
            return _load_legacy_context()
    
    except Exception as e:
        logger.error(f"❌ 上下文加载失败: {e}")
        return _load_legacy_context()


def _load_legacy_context() -> str:
    """降级方案：使用旧的加载方式"""
    try:
        current_file = Path(__file__)
        backend_root = current_file.parent.parent.parent.parent
        memory_bank_dir = backend_root / 'memory-bank' / 'core'
        
        if not memory_bank_dir.exists():
            logger.warning(f"⚠️ memory-bank/core 目录不存在: {memory_bank_dir}")
            return ""
        
        context_parts = []
        docs = [
            '@agent-rules.md',
            '@data-sources.md',
            '@tool-contracts.md',
            '@architectural-guardrails.md'
        ]
        
        for doc_name in docs:
            doc_path = memory_bank_dir / doc_name
            if doc_path.exists():
                with open(doc_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    context_parts.append(f"## {doc_name}\n\n{content}\n")
                    logger.info(f"✅ 加载 memory-bank 文档: {doc_name}")
            else:
                logger.warning(f"⚠️ memory-bank 文档不存在: {doc_name}")
        
        if context_parts:
            full_context = "\n".join(context_parts)
            logger.info(f"📚 降级方案加载完成，共 {len(context_parts)} 个文档")
            return full_context
        else:
            logger.warning("⚠️ 没有加载到任何 memory-bank 文档")
            return ""
            
    except Exception as e:
        logger.error(f"❌ 降级方案加载失败: {e}")
        return ""



class AnalysisAndPlanning:
    """分析和规划处理器"""
    
    @staticmethod
    async def unified_analyze_and_plan(
        user_input: str,
        context: Dict[str, Any],
        available_tools: List[str]
    ) -> Dict[str, Any]:
        """
        统一的端到端分析和规划（方案B）
        
        将意图分析、需求分析、任务规划合并为一次LLM调用
        
        Args:
            user_input: 用户输入
            context: 上下文信息
            available_tools: 可用工具列表
            
        Returns:
            {
                "understanding": {
                    "user_goal": "用户目标",
                    "intent_category": "意图分类",
                    "key_requirements": ["需求列表"],
                    "constraints": ["约束列表"]
                },
                "strategy": {
                    "approach": "执行策略",
                    "required_tools": ["工具列表"],
                    "execution_order": "执行顺序",
                    "reasoning": "策略理由"
                },
                "tasks": [任务列表],
                "reasoning": "完整推理过程"
            }
        """
        logger.info("🎯 端到端分析和规划...")
        
        # 推送分析状态
        await push_status("analyzing", "正在分析用户意图和需求...")
        
        try:
            model = context.get('model')
            llm = get_llm_provider(model)
            
            # 🔥 使用新的 ContextEngine 加载上下文
            # 提取任务类型（简单推断）
            task_type = _infer_task_type(user_input)
            work_id = context.get('work_id')
            
            memory_bank_context = await load_memory_bank_context(
                task_type=task_type,
                work_id=work_id
            )
            
            # 构建工具描述（包含参数schema）
            tools_desc = []
            for tool in available_tools:
                # available_tools现在是Tool对象列表
                if hasattr(tool, 'name') and hasattr(tool, 'description'):
                    # 构建详细的工具描述
                    tool_info = f"### {tool.name}\n"
                    tool_info += f"**描述**: {tool.description}\n"
                    
                    # 添加参数信息
                    if hasattr(tool, 'args_schema') and tool.args_schema:
                        tool_info += "**参数**:\n"
                        # 获取参数schema
                        schema = tool.args_schema
                        if hasattr(schema, 'schema'):
                            properties = schema.schema().get('properties', {})
                            required = schema.schema().get('required', [])
                            
                            for param_name, param_info in properties.items():
                                is_required = param_name in required
                                param_type = param_info.get('type', 'any')
                                param_desc = param_info.get('description', '无描述')
                                required_mark = " (必需)" if is_required else " (可选)"
                                tool_info += f"  - `{param_name}` ({param_type}){required_mark}: {param_desc}\n"
                    
                    tools_desc.append(tool_info)
                    
                elif isinstance(tool, str):
                    # 如果是字符串，尝试从registry获取
                    from app.tools.registry import get_tool_registry
                    registry = get_tool_registry()
                    tool_obj = registry.get(tool)
                    if tool_obj:
                        tools_desc.append(f"### {tool}\n**描述**: {tool_obj.description}\n")
            
            tools_text = "\n".join(tools_desc)

            # 🔥 加载 memory-bank 上下文
            memory_bank_context = await load_memory_bank_context()
            
            system_prompt = f"""你是一个智能任务规划助手。你需要理解用户需求并规划具体的执行任务。

## 📚 系统知识库 (memory-bank)

{memory_bank_context}

**你必须严格遵守以上所有规则和契约！**

---

## 🎯 ReAct 模式：思考-行动-观察循环

**核心原则**：先看地图再找路

你必须遵循以下循环模式：

1. **思考（Thought）**：分析当前状况，思考下一步应该做什么
   - 我现在知道什么？
   - 我还需要知道什么？
   - 下一步应该做什么？

2. **行动（Action）**：选择合适的工具执行操作
   - 优先使用查询工具获取信息（如 get_chapter_tree）
   - 基于获取的信息再执行具体操作

3. **观察（Observation）**：分析工具执行结果
   - 工具返回了什么信息？
   - 这些信息是否足够？
   - 是否需要继续执行其他操作？

**示例流程**：
```
用户请求：“更新最后一章的内容”

思考：我需要先知道最后一章是第几章
行动：使用 get_chapter_tree 获取章节树
观察：得知共10章，最后一章是第10章

思考：现在我知道了章节信息，可以执行更新操作
行动：使用 update_chapter_content 更新第10章
观察：更新成功
```

**关键规则**：
- ✅ 先查询信息，再执行操作
- ✅ 使用 get_chapter_tree 了解章节结构
- ✅ 基于实际数据做决策
- ❌ 不要盲目猜测章节编号
- ❌ 不要跳过信息收集步骤

## 📋 分析流程

请按以下三个阶段进行思考，并在最后输出JSON格式的结果：

### 阶段1: 理解用户意图
- 用户想要做什么？（核心目标）
- 这是什么类型的请求？（信息获取/内容生成/结构管理）
- 有哪些明确的需求？
- 有哪些隐含的需求？
- 有什么约束条件？
- **是否需要先查询信息？**（ReAct 思考）

### 阶段2: 制定执行策略
- 需要使用哪些工具？
- **第一步应该查询什么信息？**（ReAct 行动）
- 工具的执行顺序是什么？（顺序/并行）
- 为什么选择这个策略？
- 有什么潜在风险？

### 阶段3: 规划具体任务
- 每个任务具体做什么？
- 需要什么参数？
- 任务之间的依赖关系？
- 如何确保成功？
- **是否遵循了“先查询后操作”的原则？**（ReAct 验证）

## 🛠️ 可用工具

{tools_text}

## 📤 输出格式

请在思考完成后，输出以下JSON格式：

```json
{{
  "understanding": {{
    "user_goal": "用户的核心目标",
    "intent_category": "信息获取/内容生成/结构管理",
    "key_requirements": ["需求1", "需求2"],
    "constraints": ["约束1", "约束2"]
  }},
  "strategy": {{
    "approach": "执行策略的简要描述",
    "required_tools": ["tool1", "tool2"],
    "execution_order": "顺序/并行",
    "reasoning": "为什么选择这个策略"
  }},
  "tasks": [
    {{
      "description": "任务描述",
      "tool_name": "工具名称",
      "tool_args": {{
        "参数名": "参数值"
      }},
      "dependencies": []
    }}
  ],
  "reasoning": "完整的推理过程（包含三个阶段的思考）"
}}
```

## ⚠️ 重要规则

1. **项目隔离**: Agent 只能操作当前打开的项目目录
   
2. **参数完整性**: 确保所有工具参数都正确设置

3. **依赖关系**: 如果任务B需要任务A的结果，在dependencies中标注任务A的索引（从0开始）

4. **简洁高效**: 避免不必要的任务，直接达成目标

## 🔗 依赖关系说明

**dependencies数组**用于标注任务之间的依赖关系：

- **空数组 `[]`**: 该任务不依赖其他任务，可以立即执行
- **包含索引 `[0]`**: 该任务依赖第0个任务（tasks数组的第一个任务）
- **多个依赖 `[0, 1]`**: 该任务依赖第0和第1个任务

## ⚠️ 关键规则：参数依赖处理

**如果任务B的参数需要从任务A的结果中获取**：

1. **优先方案**：直接使用具体值（如果能推断出来）
   - 示例：chapter_order 设置为 1
   - dependencies 设置为空数组

2. **次选方案**：使用 PLACEHOLDER_参数名_FROM_TASK_N 格式
   - 示例：chapter_id 设置为 "PLACEHOLDER_CHAPTER_ID_FROM_TASK_0"
   - dependencies 设置为 [0]

3. **禁止使用描述性字符串**
   - 错误示例：chapter_id 设置为 "需要从任务0的结果中获取"
   - 这种格式系统无法解析


**示例1 - 查询最后一章（推荐）**:
```json
{{
  "tasks": [
    {{
      "description": "获取章节树，确定章节总数",
      "tool_name": "get_chapter_tree",
      "tool_args": {{}},
      "dependencies": []
    }},
    {{
      "description": "获取最后一章详情",
      "tool_name": "get_chapter_detail",
      "tool_args": {{
        "chapter_order": "PLACEHOLDER_LAST_CHAPTER_ORDER_FROM_TASK_0"
      }},
      "dependencies": [0]
    }}
  ]
}}
```

**示例2 - 并行执行**:
```json
{{
  "tasks": [
    {{
      "description": "查询人物信息",
      "tool_name": "query_characters",
      "dependencies": []  // 可并行
    }},
    {{
      "description": "查询事件信息",
      "tool_name": "query_events",
      "dependencies": []  // 可并行
    }}
  ]
}}
```

**示例3 - 复杂依赖**:
```json
{{
  "tasks": [
    {{
      "description": "获取章节ID",
      "tool_name": "list_chapters",
      "dependencies": []
    }},
    {{
      "description": "读取章节内容",
      "tool_name": "get_chapter_content",
      "dependencies": [0]
    }},
    {{
      "description": "分析章节内容",
      "tool_name": "analyze_content",
      "dependencies": [1]  // 依赖任务1
    }}
  ]
}}
```
"""
            
            # 📚 获取章节数量信息（扫描文件系统，与 get_chapter_tree 保持一致）
            chapter_count = "未知"
            if context.get('work_id'):
                try:
                    from app.services.project.project_context import project_context
                    if project_context.is_project_open():
                        chapters_dir = project_context.get_chapters_dir()
                        if chapters_dir and chapters_dir.exists():
                            # 扫描所有 chapter_*.md 文件
                            chapter_files = list(chapters_dir.glob("chapter_*.md"))
                            chapter_count = len(chapter_files)
                        else:
                            chapter_count = 0
                except Exception as e:
                    logger.warning(f"无法获取章节数量: {e}")
            
            user_prompt = f"""用户请求: {user_input}

当前上下文:
- 作品ID: {context.get('work_id', '无')}
- 用户ID: {context.get('user_id', '无')}
- 📚 当前小说共 {chapter_count} 章
- 当前章节: {context.get('current_chapter', '无')}
- 选中文本: {context.get('selected_text', '无')[:100] if context.get('selected_text') else '无'}

请按照三个阶段进行分析，然后输出JSON格式的规划结果。"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            # 推送规划状态
            await push_status("planning", "正在规划任务...")
            
            # 流式推送思考过程
            full_response = ""
            async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=8192):
                full_response += chunk
                await push_thought(chunk)
            
            # 解析JSON响应
            content = full_response.strip()
            
            # 移除markdown代码块
            if content.startswith("```"):
                content = re.sub(r'^```(?:json)?\s*', '', content)
                content = re.sub(r'\s*```$', '', content)
            
            logger.debug(f"准备解析的内容: {content[:500]}...")  # 只打印前500字符
            
            # 检查内容是否为空
            if not content or content.isspace():
                logger.error(f"LLM返回了空内容")
                logger.error(f"完整响应: '{full_response}'")
                raise ValueError("LLM返回了空内容，无法解析为JSON")
            
            try:
                result = json.loads(content)
            except json.JSONDecodeError as e:
                logger.error(f"JSON解析失败: {e}")
                logger.error(f"LLM返回的完整内容: {full_response}")
                logger.error(f"处理后的内容: {content}")
                
                # 尝试提取JSON（可能LLM在JSON前后有额外文本）
                json_match = re.search(r'\{[\s\S]*\}', content)
                if json_match:
                    try:
                        result = json.loads(json_match.group())
                        logger.info("成功从文本中提取JSON")
                    except Exception as extract_error:
                        logger.error(f"提取JSON也失败: {extract_error}")
                        raise ValueError(f"无法解析LLM响应为JSON: {e}")
                else:
                    raise ValueError(f"LLM响应中找不到JSON格式: {e}")
            
            # 验证必需字段
            if "understanding" not in result or "strategy" not in result or "tasks" not in result:
                logger.error(f"响应缺少必需字段。实际字段: {list(result.keys())}")
                raise ValueError(f"响应缺少必需字段: {list(result.keys())}")
            
            logger.info(f"✅ 端到端规划完成")
            logger.info(f"   目标: {result['understanding'].get('user_goal')}")
            logger.info(f"   策略: {result['strategy'].get('approach')}")
            logger.info(f"   任务数: {len(result.get('tasks', []))}")
            
            # 不在这里推送规划结果，因为tasks还是原始字典格式
            # 主节点函数会在转换为Task对象后推送
            # await push_planning({
            #     "tasks": result.get('tasks', []),
            #     "strategy": result['strategy'].get('approach', ''),
            #     "reasoning": result.get('reasoning', '')
            # })

            
            return result
            
        except Exception as e:
            logger.error(f"端到端规划失败: {e}")
            # 返回默认结构
            return {
                "understanding": {
                    "user_goal": user_input,
                    "intent_category": "未知",
                    "key_requirements": [user_input],
                    "constraints": []
                },
                "strategy": {
                    "approach": "默认策略",
                    "required_tools": [],
                    "execution_order": "顺序",
                    "reasoning": f"规划失败: {str(e)}"
                },
                "tasks": [],
                "reasoning": f"规划失败: {str(e)}",
                "error": str(e)
            }
    
    @staticmethod
    async def analyze_intent(user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        分析用户意图（保留完整规则）
        
        ⚠️ DEPRECATED: 建议使用 unified_analyze_and_plan()
        
        Returns:
            intent: 意图类型
            confidence: 置信度
            reasoning: 判断理由
        """
        logger.info("🔍 分析用户意图...")
        
        try:
            model = context.get('model')
            llm = get_llm_provider(model)
            
            # ✅ 保留原版的完整规则
            system_prompt = """你是一个智能意图分析助手。分析用户的请求并识别其意图类型。

可能的意图类型：
1. chat - 简单对话/咨询，不需要工具
2. query - 查询结构化信息（"有哪些人物"、"有哪些地点"、"人物关系"、"事件列表"、"第X章讲了什么"）
3. outline - 查询大纲相关（"大纲"、"总纲"、"章节规划"、"列出大纲"、"查看大纲"）
4. search - 搜索/查找特定内容（"搜索xxx"、"找到包含xxx的章节"）
5. create - 创建新的卷或章节（"创建卷"、"新建章节"、"添加卷"）
6. edit - 编辑现有文本（修改、删除、替换）
7. generate - 生成内容（"帮我写"、"生成对话"、"续写"等）
8. analyze - 分析内容（"分析节奏"、"分析一致性"等）
9. complex - 复杂任务，需要多个步骤

**重要规则**：
- 如果用户询问"有哪些xxx"、"xxx是什么"、"xxx的信息" → 必须是 query
- 如果用户询问"第X章讲了什么"、"第X章的内容" → 必须是 query
- 如果用户提到"大纲"、"总纲"、"章节规划" → 必须是 outline
- 如果用户说"搜索xxx"、"找到包含xxx的章节" → 才是 search
- 如果用户说"帮我写"、"生成内容"、"续写" → 才是 generate
- 如果用户说"创建卷"、"新建卷"、"添加卷" → 必须是 create

**query vs search 的区别**：
- query: 查询结构化信息（人物、地点、事件、关系、章节摘要）
- search: 搜索特定文本内容（"搜索包含'战斗'的章节"）

请分析用户输入并返回：
- intent: 意图类型
- confidence: 置信度 (0-1)
- reasoning: 判断理由

只返回 JSON 格式，例如：
{"intent": "query", "confidence": 0.95, "reasoning": "用户想要查询第一章的人物信息"}
"""
            
            user_prompt = f"""用户输入: {user_input}

当前上下文:
- 作品ID: {context.get('work_id', '无')}
- 当前章节: {context.get('current_chapter', '无')}
- 选中文本: {context.get('selected_text', '无')[:100] if context.get('selected_text') else '无'}

请分析意图:"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            chunks = []
            full_response = ""
            
            # 流式推送思考过程到前端
            async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=8192):
                chunks.append(chunk)
                full_response += chunk
                # 推送每个chunk到前端显示思考过程
                await push_thought(chunk)
            
            try:
                result = json.loads(full_response.strip())
                intent = result.get("intent", "chat")
                confidence = result.get("confidence", 0.5)
                reasoning = result.get("reasoning", "")
            except json.JSONDecodeError:
                logger.warning("Failed to parse intent analysis response, using defaults")
                intent = "chat"
                confidence = 0.5
                reasoning = "默认为对话模式"
            
            logger.info(f"✅ 意图分析完成: {intent} (confidence: {confidence})")
            
            return {
                "intent": intent,
                "confidence": confidence,
                "reasoning": reasoning,
                "chunks": chunks
            }
        
        except Exception as e:
            logger.error(f"❌ 意图分析失败: {e}")
            return {
                "intent": "chat",
                "confidence": 0.3,
                "reasoning": f"意图分析失败: {str(e)}",
                "chunks": []
            }
    
    @staticmethod
    async def analyze_requirements(
        user_input: str, 
        intent: str, 
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        需求分析（新增功能）
        
        分析用户真正想要什么:
        1. 显式需求（用户明确说的）
        2. 隐式需求（用户没说但需要的）
        3. 成功标准（如何判断完成）
        4. 约束条件（限制和要求）
        
        Returns:
            requirements: 需求列表
            success_criteria: 成功标准
            constraints: 约束条件
        """
        logger.info("📋 分析需求...")
        
        try:
            model = context.get('model')
            llm = get_llm_provider(model)
            
            system_prompt = """你是一个需求分析专家。分析用户请求，识别显式和隐式需求。

分析内容:
1. **显式需求**: 用户明确说的
2. **隐式需求**: 用户没说但需要的（如上下文、前置条件）
3. **成功标准**: 如何判断任务完成
4. **约束条件**: 限制和要求

返回 JSON 格式：
{
  "explicit_requirements": ["显式需求1", "显式需求2"],
  "implicit_requirements": ["隐式需求1", "隐式需求2"],
  "success_criteria": ["成功标准1", "成功标准2"],
  "constraints": ["约束1", "约束2"],
  "reasoning": "分析理由"
}
"""
            
            user_prompt = f"""用户请求: {user_input}
意图类型: {intent}

上下文:
- 作品ID: {context.get('work_id', '无')}
- 当前章节: {context.get('current_chapter', '无')}

请分析需求:"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            chunks = []
            full_response = ""
            
            # 流式推送需求分析思考过程
            async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=8192):
                chunks.append(chunk)
                full_response += chunk
                await push_thought(chunk)
            
            try:
                # 提取 JSON（可能被包裹在 markdown 代码块中）
                content = full_response.strip()
                
                # 移除可能的 markdown 代码块标记
                if content.startswith("```"):
                    content = re.sub(r'^```(?:json)?\s*', '', content)
                    content = re.sub(r'\s*```$', '', content)
                
                result = json.loads(content)
                logger.info(f"✅ 需求分析完成")
                return {
                    "explicit_requirements": result.get("explicit_requirements", []),
                    "implicit_requirements": result.get("implicit_requirements", []),
                    "success_criteria": result.get("success_criteria", []),
                    "constraints": result.get("constraints", []),
                    "reasoning": result.get("reasoning", ""),
                    "chunks": chunks
                }
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse requirements analysis: {e}")
                logger.debug(f"原始响应: {full_response[:200]}")
                return {
                    "explicit_requirements": [user_input],
                    "implicit_requirements": [],
                    "success_criteria": ["完成用户请求"],
                    "constraints": [],
                    "reasoning": "解析失败，使用默认值",
                    "chunks": chunks
                }
        
        except Exception as e:
            logger.error(f"需求分析失败: {e}")
            return {
                "explicit_requirements": [user_input],
                "implicit_requirements": [],
                "success_criteria": [],
                "constraints": [],
                "reasoning": f"分析失败: {str(e)}",
                "chunks": []
            }
    
    @staticmethod
    def _build_planning_prompt(tools_text: str) -> str:
        """
        构建任务规划提示词（保留原版完整内容）
        
        这是从原 task_planner.py 保留的完整提示词
        """
        return f"""你是一个任务规划助手，负责将用户的请求分解为具体的执行任务。

## 核心职责

1. **理解用户意图**：准确理解用户想要做什么
2. **规划任务序列**：将复杂请求分解为多个可执行的任务
3. **选择合适工具**：为每个任务选择最合适的工具
4. **确保任务连贯**：任务之间要有逻辑关系，后续任务可以使用前面任务的结果

## 可用工具详情
{tools_text}

## 任务规划原则

### 1. 任务分解
- 将复杂请求拆分为简单、独立的步骤
- 每个任务只做一件事
- 任务之间有清晰的依赖关系

### 2. 工具选择
- 根据任务需求选择最合适的工具
- 优先使用专用工具而不是通用工具
- 确保工具参数完整且正确

### 3. 参数设计
- 所有必需参数都要提供
- 参数值要具体，不要使用占位符
- 如果需要从前置任务获取参数，明确说明依赖关系

## 📋 决策树(按顺序检查)

### 1. 是否需要工具?
- **简单对话/咨询** → 返回空任务列表 `{{"tasks": []}}`
- **需要查询/修改/生成** → 继续下一步

### 2. 资源是否明确?
- **用户提到具体资源**(章节/角色/大纲) → 🚨 第一步必须get_resource_list
- **资源不明确** → 先搜索,再操作
- **work_id缺失** → 返回空任务,在thinking中说明

### 3. 任务复杂度?
- **单步操作** → 1个任务
- **多步骤** → 拆分为顺序任务
- **批量操作** → 先查询列表,再迭代(使用动态生成)

## 🔧 工具选择策略

**本地化章节层**（本地文件操作）:
```
get_chapter_tree
├─ 参数: 无
└─ 返回: 章节ID、标题、顺序、字数

get_chapter_content
├─ 参数: chapter_id 或 chapter_order
└─ 返回: 章节标题、内容、字数

create_chapter
├─ 参数: title（必需）、content（可选）
└─ 返回: chapter_id

update_chapter_content
├─ 参数: chapter_id、content、mode（replace/append）
└─ 返回: 更新后的字数

delete_chapter
├─ 参数: chapter_id
└─ 返回: 删除结果

move_chapter
├─ 参数: chapter_id、new_order
└─ 返回: 新的 chapter_id

generate_chapter_content
├─ 参数: chapter_id、content_type（full/dialogue/description）
│         target_word_count、requirements、context
└─ 返回: 生成的字数
```

**通用层**（MySQL 基础数据）:
```
get_resource_list: 获取资源列表
├─ resource_type: chapters, characters, materials, outlines, worldbuilding
├─ 何时用: 获取章节列表、角色列表、大纲等
└─ ❌ 不返回: 章节详细内容、关系、事件、矛盾

modify_resource: 创建/更新/删除
├─ action: create, update, delete, move
├─ resource_type: chapter, character, outline等
└─ 何时用: 需要修改数据

generate_resource: 生成内容
├─ content_type: chapter, character, outline等
└─ 何时用: 需要AI生成内容
```

## 🎯 图查询层 (KuzuDB) - 结构化数据

**数据来源**: KuzuDB 图数据库
**特点**: 精确查询、关系网络、时间序列

**使用场景**:
✅ 查询关系网络（谁认识谁、谁在哪里、谁拥有什么）

**可用工具**:
```
query_relationships: 查询人物关系
├─ person_name: 人物名称
├─ relationship_type: 关系类型
└─ 何时用: 查询关系网络、社交图谱、人物联系（跨章节）
```

## 🚨 关键原则(CRITICAL)

### 1. 资源定位铁律
✅ 用户提到资源 → 第一步get_resource_list
❌ 不能假设资源存在
❌ 不能使用current_chapter(用户说的不是当前章节)

**示例**:
- 用户:"第一章的角色",当前在第二章 → 查询第一章,不是第二章!
- 用户:"删除第六章",当前在第三章 → 查询第六章,不是第三章!

### 2. 上下文检索强制
生成前必须检索:
- ✅ 角色设定
- ✅ 前序内容
- ✅ 世界观规则

### 3. 参数完整性
- tool_args必须包含所有必需参数
- work_id从上下文自动注入(如有)
- 动态参数使用: `PLACEHOLDER_XXX_FROM_TASK_N`

### 4. 章节定位规则
用户提到"第X章"时:
1. 必须先get_resource_list(resource_type="chapters")
2. 从结果中获取chapter_id
3. 使用chapter_id最可靠

**章节树结构**:
```json
{{
  "volumes": [
    {{
      "title": "第一卷",
      "chapters": [
        {{"chapter_id": "ch001", "title": "第一章", "order": 1}}
      ]
    }}
  ]
}}
```
🔴 "第一章"在volumes[0].chapters[0],不是volumes[0]!

## 🎓 核心示例

### 示例1: 查询章节详细信息（推荐使用 get_chapter_detail）⭐ 重要

```
用户: "第一章讲了什么?"

任务类型: 查询类
真实意图: 了解第一章的详细信息（内容摘要、人物、事件、关系）

✅ 最佳做法（使用 get_chapter_detail）:
  - 一次调用获取所有信息
  - 支持按章节顺序（chapter_order）或 ID（chapter_id）查询
  - 自动从 L1 索引获取数据

任务（推荐）:
[
  {{
    "task_id": "1",
    "description": "获取第一章的详细信息",
    "tool_name": "get_chapter_detail",
    "tool_args": {{
      "chapter_order": 1,
      "include_content": true,
      "include_entities": true,
      "include_events": true,
      "include_relations": true
    }},
    "dependencies": [],
    "reasoning": "使用 get_chapter_detail 一站式获取章节所有信息"
  }}
]

⚠️ 注意:
- 用户说"第一章" → chapter_order=1
- 用户说"第二章" → chapter_order=2
- 用户说"第三章" → chapter_order=3
- 必须提取数字并设置 chapter_order 参数！
```

### 示例1b: 查询章节内容（传统方式，仅在需要搜索时使用）

```
用户: "搜索包含'战斗'的章节"

任务类型: 搜索类
真实意图: 使用语义搜索查找相关内容

⚠️ 常见错误: 直接使用 query_chapter_content 查询"第一章"
❌ 错误原因: 
  1. 没有明确第一章的 chapter_id
  2. 语义搜索可能返回错误的章节

✅ 正确做法（仅用于搜索场景）: 
  1. 先 get_chapter_tree 获取章节列表，定位章节 ID
  2. 使用 chapter_id 进行语义搜索

任务（传统拆分，仅用于搜索）:
[
  {{
    "task_id": "1",
    "description": "获取作品章节树结构",
    "tool_name": "get_chapter_tree",
    "tool_args": {{}},
    "dependencies": [],
    "reasoning": "需要先获取章节列表"
  }},
  {{
    "task_id": "2",
    "description": "搜索包含'战斗'的章节",
    "tool_name": "query_chapter_content",
    "tool_args": {{
      "query": "战斗场景",
      "top_k": 5
    }},
    "dependencies": [0],
    "reasoning": "使用 FAISS 语义搜索查询相关内容"
  }}
]
```

### 示例2: 生成新章节（上下文收集 + 生成模式）

```
用户: "帮我写最新章节"

任务类型: 生成类
关键: 必须先收集足够的上下文信息

任务:
[
  {{
    "task_id": "1",
    "description": "查询章节树，确定最新章节位置",
    "tool_name": "get_resource_list",
    "tool_args": {{"resource_type": "chapters", "work_id": "WORK_ID"}},
    "reasoning": "首先需要知道当前写到第几章"
  }},
  {{
    "task_id": "2",
    "description": "查询作品大纲",
    "tool_name": "get_resource_list",
    "tool_args": {{"resource_type": "outline_detail", "resource_id": "OUTLINE_ID"}},
    "reasoning": "了解作品的整体规划和方向"
  }},
  {{
    "task_id": "3",
    "description": "查询主要人物信息",
    "tool_name": "query_entities",
    "tool_args": {{"work_id": "WORK_ID", "entity_type": "Person", "limit": 10}},
    "reasoning": "了解作品中的主要人物"
  }},
  {{
    "task_id": "4",
    "description": "基于以上信息生成新章节",
    "tool_name": "generate_resource",
    "tool_args": {{
      "content_type": "chapter",
      "work_id": "WORK_ID",
      "target_length": 2000
    }},
    "reasoning": "收集了足够的上下文信息后生成"
  }}
]
```

## ⚠️ 任务拆分模式

1. **顺序模式**: A的输出是B的输入 → 使用PLACEHOLDER
2. **迭代模式**: 批量操作 → 先查询列表,系统自动生成
3. **管道模式**: 多步处理 → 生成→优化→检查→保存

## 🛠️ 错误处理

- work_id缺失 → 返回空任务,在thinking中说明
- 资源不存在 → 先query确认
- 参数不足 → 添加前置查询任务

## 输出格式

返回 JSON 格式：
```json
{{
  "tasks": [
    {{
      "description": "任务描述",
      "tool_name": "工具名称",
      "tool_args": {{"参数名": "参数值"}},
      "dependencies": [],
      "reasoning": "为什么需要这个任务"
    }}
  ],
  "reasoning": "整体规划思路"
}}
```

如果不需要工具，返回 `{{"tasks": []}}`

请规划任务并返回JSON格式。
"""
    
    @staticmethod
    async def plan_tasks(
        user_input: str,
        intent: str,
        requirements: Dict[str, Any],
        context: Dict[str, Any],
        state: AgentState
    ) -> Dict[str, Any]:
        """
        任务规划（保留完整提示词）
        
        基于意图和需求规划具体任务
        """
        logger.info("📋 规划任务...")
        
        try:
            # 获取工具描述
            from app.tools.registry import get_tool_registry
            registry = get_tool_registry()
            tools = registry.list_tools()
            
            tools_text = "# 可用工具\n\n"
            for tool in tools:
                tools_text += f"## {tool.name}\n{tool.description}\n\n"
            
            model = context.get('model')
            llm = get_llm_provider(model)
            
            # ✅ 使用完整的提示词
            system_prompt = AnalysisAndPlanning._build_planning_prompt(tools_text)
            
            # 获取已完成的任务
            existing_tasks = state.get("tasks", [])
            completed_tasks = [t for t in existing_tasks if t.get("status") == "completed"]
            
            completed_info = ""
            if completed_tasks:
                completed_info = "\n\n## ✅ 已完成的任务\n\n"
                completed_info += "以下任务已经完成，**请不要重新规划这些任务**：\n\n"
                for i, task in enumerate(completed_tasks, 1):
                    completed_info += f"{i}. {task.get('description')}\n"
                    completed_info += f"   - 工具: {task.get('tool_name')}\n"
                    if task.get('result'):
                        result_preview = str(task.get('result'))[:100]
                        completed_info += f"   - 结果: {result_preview}...\n"
                completed_info += "\n**请只规划剩余未完成的任务。**\n"
            
            user_prompt = f"""用户请求: {user_input}

意图类型: {intent}

需求分析:
- 显式需求: {', '.join(requirements.get('explicit_requirements', []))}
- 隐式需求: {', '.join(requirements.get('implicit_requirements', []))}
- 成功标准: {', '.join(requirements.get('success_criteria', []))}

上下文:
- 作品ID: {context.get('work_id', '未指定')}
- 当前章节: {context.get('current_chapter', '未指定')}
{completed_info}
请规划任务（必须包含所有必需参数）:"""
            
            messages = [
                Message(role="system", content=system_prompt),
                Message(role="user", content=user_prompt)
            ]
            
            chunks = []
            full_response = ""
            
            # 流式推送任务规划思考过程
            async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=8192):
                chunks.append(chunk)
                full_response += chunk
                await push_thought(chunk)
            
            logger.debug(f"LLM 原始响应长度: {len(full_response)}")
            
            try:
                # 提取 JSON（可能被包裹在 markdown 代码块中）
                content = full_response.strip()
                
                # 移除可能的 markdown 代码块标记
                if content.startswith("```"):
                    content = re.sub(r'^```(?:json)?\s*', '', content)
                    content = re.sub(r'\s*```$', '', content)
                
                # 尝试修复不完整的 JSON（如果被截断）
                if not content.endswith('}') and not content.endswith(']'):
                    logger.warning("JSON 可能被截断，尝试修复...")
                    last_complete = content.rfind('}')
                    if last_complete > 0:
                        content = content[:last_complete + 1]
                        if content.count('[') > content.count(']'):
                            content += ']'
                        if content.count('{') > content.count('}'):
                            content += '}'
                
                result = json.loads(content)
                tasks_data = result.get("tasks", [])
                
                logger.debug(f"原始任务数量: {len(tasks_data)}")
                
                # 转换为 Task 对象
                tasks = []
                reasoning_chain = state.get("reasoning_chain", [])
                
                for i, task_data in enumerate(tasks_data):
                    task = Task(
                        task_id=str(i + 1),
                        description=task_data.get("description", ""),
                        tool_name=task_data.get("tool_name", ""),
                        tool_args=task_data.get("tool_args", {}),
                        status="pending",
                        dependencies=task_data.get("dependencies", [])
                    )
                    tasks.append(task)
                    
                    # 记录推理步骤
                    if task.tool_name:
                        from datetime import datetime
                        reasoning_step = {
                            "step": len(reasoning_chain) + 1,
                            "thought": task.description or f"执行任务: {task.tool_name}",
                            "action": task.tool_name,
                            "action_input": task.tool_args,
                            "observation": None,
                            "status": "pending",
                            "timestamp": datetime.now().isoformat()
                        }
                        reasoning_chain.append(reasoning_step)
                
                logger.info(f"✅ 规划了 {len(tasks)} 个任务")
                for i, task in enumerate(tasks, 1):
                    logger.info(f"  {i}. {task.description} (工具: {task.tool_name})")
                
                # 推送规划结果
                await push_planning(tasks=tasks, reasoning=result.get("reasoning"))
                
                # 合并已完成的任务
                if completed_tasks:
                    logger.info(f"📌 保留 {len(completed_tasks)} 个已完成的任务")
                    final_tasks = completed_tasks + [t.dict() for t in tasks]
                    next_index = len(completed_tasks)
                else:
                    final_tasks = [t.dict() for t in tasks]
                    next_index = 0
                
                return {
                    "tasks": final_tasks,
                    "current_task_index": next_index,
                    "reasoning_chain": reasoning_chain,
                    "planning_reasoning": result.get("reasoning", ""),
                    "chunks": chunks
                }
            
            except json.JSONDecodeError as e:
                logger.error(f"JSON 解析失败: {e}")
                logger.error(f"原始响应: {full_response}")
                return {
                    "tasks": [],
                    "current_task_index": 0,
                    "reasoning_chain": state.get("reasoning_chain", []),
                    "planning_reasoning": "规划失败",
                    "chunks": chunks,
                    "error": f"JSON解析失败: {str(e)}"
                }
        
        except Exception as e:
            logger.error(f"任务规划失败: {e}")
            return {
                "tasks": [],
                "current_task_index": 0,
                "reasoning_chain": state.get("reasoning_chain", []),
                "planning_reasoning": f"规划失败: {str(e)}",
                "chunks": [],
                "error": str(e)
            }


async def analyze_and_plan_node(state: AgentState) -> Dict[str, Any]:
    """
    分析和规划节点（端到端版本）
    
    使用统一的LLM调用完成意图分析、需求分析和任务规划
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🎯 开始端到端分析和规划...")
    
    # 使用新的状态结构
    core = state["core"]
    runtime = state["runtime"]
    metrics = state["metrics"]
    
    processor = AnalysisAndPlanning()
    user_input = core.get("user_input", "")
    context = core.get("novel_context", {})
    
    try:
        # 获取可用工具列表
        from app.tools.registry import get_tool_registry
        registry = get_tool_registry()
        available_tools = registry.list_tools()
        
        # 使用统一的端到端规划
        result = await processor.unified_analyze_and_plan(
            user_input=user_input,
            context=context,
            available_tools=available_tools
        )
        
        # 提取结果
        understanding = result.get("understanding", {})
        strategy = result.get("strategy", {})
        tasks_data = result.get("tasks", [])
        
        # 转换任务格式
        tasks = []
        reasoning_chain = core.get("reasoning_chain", [])
        
        for i, task_data in enumerate(tasks_data):
            task = Task(
                task_id=str(i + 1),
                description=task_data.get("description", ""),
                tool_name=task_data.get("tool_name", ""),
                tool_args=task_data.get("tool_args", {}),
                status="pending"
            )
            tasks.append(task)
            
            # 记录推理步骤
            if task.tool_name:
                from datetime import datetime
                reasoning_step = {
                    "step": len(reasoning_chain) + 1,
                    "thought": task.description or f"执行任务: {task.tool_name}",
                    "action": task.tool_name,
                    "action_input": task.tool_args,
                    "observation": None,
                    "status": "pending",
                    "timestamp": datetime.now().isoformat()
                }
                reasoning_chain.append(reasoning_step)
        
        logger.info(f"✅ 端到端规划完成")
        logger.info(f"   目标: {understanding.get('user_goal')}")
        logger.info(f"   策略: {strategy.get('approach')}")
        logger.info(f"   任务数: {len(tasks)}")
        
        # 推送规划结果
        await push_planning({
            "tasks": [t.dict() for t in tasks],
            "strategy": strategy.get("approach", ""),
            "reasoning": result.get("reasoning", "")
        })
        
        # 返回更新后的状态
        from app.langgraph_agent.state import update_core, update_runtime, increment_llm_calls
        
        # 更新core状态
        updated_state = update_core(state,
            tasks=[t.dict() for t in tasks],
            current_task_index=0,
            reasoning_chain=reasoning_chain
        )
        
        # 更新runtime状态
        updated_state = update_runtime(updated_state,
            intent=understanding.get("intent_category", "unknown"),
            current_thought=f"目标: {understanding.get('user_goal')}, 规划了 {len(tasks)} 个任务"
        )
        
        # 更新metrics
        updated_state = increment_llm_calls(updated_state)
        
        return updated_state
    
    except Exception as e:
        logger.error(f"❌ 端到端规划失败: {e}")
        import traceback
        traceback.print_exc()
        
        # 返回错误状态
        from app.langgraph_agent.state import update_core, update_runtime
        
        updated_state = update_core(state,
            tasks=[],
            current_task_index=0,
            status="failed",
            error=f"端到端规划失败: {str(e)}"
        )
        
        updated_state = update_runtime(updated_state,
            intent="chat"
        )
        
        return updated_state
