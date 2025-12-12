"""
任务规划节点 - Cursor 风格的 Agent 规划器
"""

from typing import Dict, Any, List
import json
import re
from app.langgraph_agent.state import AgentState, Task
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.novel_tools.tool_registry import generate_tool_description_for_prompt
from app.langgraph_agent.sse_helper import push_status, push_thought

logger = get_logger(__name__)


async def plan_tasks_node(state: AgentState) -> Dict[str, Any]:
    """
    任务规划节点
    
    基于用户意图和上下文，规划具体的执行任务
    
    核心职责：
    1. 理解用户意图
    2. 规划任务序列
    3. 选择合适工具
    4. 确保任务连贯
    """
    # 🔥 Cursor 风格：推送状态
    await push_status("planning")
    
    logger.info("📋 开始规划任务...")
    
    intent = state.get("intent", "chat")
    user_input = state.get("user_input", "")
    context = state.get("context", {})
    
    try:
        # 简单对话，不需要工具
        if intent == "chat":
            logger.info("💬 识别为简单对话，直接响应")
            return {
                "tasks": [],
                "current_task_index": 0,
                "thinking": "用户只是想聊天，不需要调用工具"
            }
        
        # 大纲查询 - 不使用快速路径，让 LLM 规划
        # 因为可能需要多步骤：先找大纲ID，再获取详情
        # if intent == "outline":
        #     pass  # 继续使用 LLM 规划
        
        # ✅ 使用 tool_registry 动态生成工具说明
        from app.novel_tools.tool_registry import generate_tool_description_for_prompt
        
        tools_text = generate_tool_description_for_prompt()
        
        # 获取 LLM（从上下文中获取模型选择，如果没有则使用默认模型）
        model = context.get('model')  # None 会使用默认模型
        llm = get_llm_provider(model)
        
        # 构建任务规划提示词
        system_prompt = f"""
🚨 **CRITICAL - 工具名称已更新，请务必遵守**:

**已废弃的工具（禁止使用）**:
- ❌ query_resource - 此工具已被删除，不存在！
- ❌ 如果你使用 query_resource，任务将失败！

**正确的工具**:
- ✅ get_resource_list - 获取资源列表（章节列表、角色列表等）
- ✅ query_chapter_content - 查询章节内容（语义搜索）
- ✅ query_entities - 查询实体（KuzuDB）
- ✅ query_relationships - 查询关系（KuzuDB）

**重要提示**:
如果你需要查询章节内容，使用 query_chapter_content，不是 query_resource！
如果你需要获取章节列表，使用 get_resource_list，不是 query_resource！

---

你是一个任务规划助手，负责将用户的请求分解为具体的执行任务。

## 核心职责

1. **理解用户意图**：准确理解用户想要做什么
2. **规划任务序列**：将复杂请求分解为多个可执行的任务
3. **选择合适工具**：为每个任务选择最合适的工具
4. **确保任务连贯**：任务之间要有逻辑关系，后续任务可以使用前面任务的结果

## 可用工具详情
{tools_text}

## 🔥 工具调用协议（CRITICAL - Cursor 架构）

### 参数约束（严格遵守）

**query_chapter_content**:
- `chapter_id`: 必需，6位UUID（如 "ch001a"）
- `query`: 必需，1-500字符

**get_chapter_id_by_order**:
- `work_id`: 必需，6位UUID
- `chapter_reference`: 必需，如"第一章"

**get_resource_list**:
- `resource_type`: 必需，["chapters", "characters", "outlines", "worldbuilding"]
- `work_id`: 必需，6位UUID

### PLACEHOLDER 使用

如果参数依赖前置任务，使用 PLACEHOLDER：
```json
{{
  "tasks": [
    {{"tool_name": "get_chapter_id_by_order", "tool_args": {{"chapter_reference": "第一章"}}}},
    {{"tool_name": "query_chapter_content", "tool_args": {{"chapter_id": "PLACEHOLDER:chapter_id"}}}}
  ]
}}
```

## 🚨 关键原则(CRITICAL)!)

### 常见问题的真实意图

| 用户问题 | 真实意图 | 正确工具 | ❌ 错误工具 |
|---------|---------|---------|-----------|
| "第X章讲了什么？" | 了解核心内容（事件、人物、矛盾） | query_chapter_content (FAISS) | ❌ get_resource_list |
| "第X章有哪些人物？" | 了解人物及关系 | query_entities + query_relationships | ❌ 只用 query_entities |
| "帮我写最新章节" | 基于上下文创作 | 先收集上下文（7步），再生成 | ❌ 直接生成 |
| "分析第X章" | 了解情节发展 | query_events + query_conflicts + query_chapter_content | ❌ 返回原文 |

### 关键原则

1. **查询类问题**：用户想要结构化信息，不是原文
   - ✅ 使用 FAISS（摘要）或 KuzuDB（结构化）
   - ❌ 不要使用 get_resource_list 返回原文（用户可以直接点击章节查看）

2. **生成类问题**：必须先收集上下文
   - ✅ 查询：大纲 → 人物 → 关系 → 事件 → 矛盾 → 前文
   - ❌ 不要直接生成

3. **分析类问题**：需要多维度数据
   - ✅ 组合使用：events + conflicts + chapter_content
   - ❌ 不要只用一个工具

## 📋 任务拆分方法论 (5步法)

### Step 1: 识别任务类型
- 查询类（Query）- "...是什么？" "...有哪些？"
- 生成类（Generate）- "帮我写..." "生成..."
- 分析类（Analyze）- "分析..." "评价..."
- 修改类（Modify）- "修改..." "删除..."

### Step 2: 确定信息需求
生成类任务必须收集：
1. 方向性信息（大纲、目标）
2. 实体信息（人物、地点）
3. 关系信息（人物关系）
4. 进展信息（事件、情节）
5. 冲突信息（矛盾、问题）
6. 连贯性信息（前文、风格）

### Step 3: 选择数据源
- 概要/摘要 → FAISS (query_chapter_content)
- 实体/关系/事件 → KuzuDB (query_entities/relationships/events)
- 列表/树结构 → MySQL (get_resource_list)

### Step 4: 确定任务顺序
1. 依赖关系：B 依赖 A 的结果 → A 在前
2. 重要性：关键信息优先
3. 效率：快速查询优先

### Step 5: 编写任务描述
每个任务必须包含 reasoning，说明：
- 为什么需要这个任务？
- 期望得到什么结果？
- 如何使用这个结果？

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

## 🗺️ 图查询层 (KuzuDB - 结构化数据)

**何时使用图查询？**
✅ 查询实体属性（人物性别、地点描述、物品特征）
✅ 查询关系网络（谁认识谁、谁在哪里、谁拥有什么）
✅ 查询事件序列（时间线、因果关系、参与者）
✅ 查询矛盾状态（矛盾类型、参与者、发展状态）

**可用工具**:
```
query_entities: 查询实体（人物/地点/物品）
├─ entity_type: Person, Location, Item
├─ entity_name: 实体名称（模糊匹配）
└─ 何时用: 需要实体的结构化信息（属性、首次出现等）

query_relationships: 查询人物关系
├─ person_name: 人物名称
├─ relationship_type: 关系类型
└─ 何时用: 查询关系网络、社交图谱、人物联系

query_events: 查询事件
├─ event_type: 事件类型
├─ participant: 参与者
├─ chapter_id: 章节ID
└─ 何时用: 查询情节发展、时间线、事件序列

query_graph_conflicts: 查询矛盾（图数据库）
├─ conflict_type: 矛盾类型
├─ participant: 参与者
└─ 何时用: 查询矛盾状态、冲突关系、矛盾发展
```

## 📊 数据源选择策略 (KuzuDB vs FAISS)

### 决策树

```
用户查询
│
├─ 需要精确结构化信息？
│  ├─ 实体属性 → query_entities (KuzuDB)
│  ├─ 关系网络 → query_relationships (KuzuDB) ⚠️ 不要用 get_resource_list
│  ├─ 事件序列 → query_events (KuzuDB)
│  └─ 矛盾状态 → query_graph_conflicts (KuzuDB)
│
└─ 需要语义理解？
   ├─ 章节内容 → query_chapter_content (FAISS)
   └─ 矛盾描述 → query_conflicts (FAISS)
```

### 对比表

| 查询类型 | 使用工具 | 数据源 | 示例 |
|---------|---------|--------|------|
| **精确属性** | query_entities | KuzuDB | "罗峰的性别是什么？" |
| **关系查询** | query_relationships | KuzuDB | "罗峰认识哪些人？" ⚠️ 不要用 get_resource_list |
| **事件查询** | query_events | KuzuDB | "罗峰参与了哪些事件？" |
| **矛盾状态** | query_graph_conflicts | KuzuDB | "主角与谁有矛盾？" |
| **语义理解** | query_chapter_content | FAISS | "哪些章节描述了主角的成长？" |
| **内容搜索** | query_conflicts | FAISS | "找出所有紧张的冲突场景" |

**搜索层** (Cursor风格):
```
semantic_search: 语义搜索 (Cursor的codebase_search)
├─ query: 完整问题("哪些章节描述了...")
├─ scope: 搜索范围(volume_ids, chapter_ids)
└─ 何时用: 探索性查询、理解内容、发现关联

exact_search: 精确搜索 (Cursor的grep)
├─ pattern: 搜索模式(支持正则)
├─ scope: 搜索范围
├─ context_lines: 上下文行数
└─ 何时用: 精确文本匹配、已知内容

search_content: ⚠️ 已废弃 (请用semantic_search)
└─ 仅为向后兼容保留,新任务请使用semantic_search
```

## 🔍 搜索策略 (Cursor理念)

### 何时使用semantic_search?
✅ 探索性查询: "哪些章节描述了主角的成长?"
✅ 理解内容: "主角如何克服困难?"
✅ 发现关联: "相关的战斗情节"
❌ 精确文本匹配 → 用exact_search
❌ 已知位置 → 用get_resource_list

### 何时使用exact_search?
✅ 精确文本: "李明"
✅ 正则表达式: "李.*说"
✅ 已知内容: 查找所有对话
❌ 探索性查询 → 用semantic_search

### Cursor搜索策略 (重要!)
1. **从广泛开始**: scope为空时搜索整部作品
2. **查看结果**: 如果某个卷/章节突出,重新聚焦
3. **拆分问题**: 将大问题分解为小问题
4. **多次搜索**: 使用不同措辞重新搜索

**示例: 渐进式搜索**
```
# 第一次: 广泛搜索
semantic_search(query="主角的成长", scope={{}})

# 第二次: 聚焦搜索 (基于第一次结果)
semantic_search(query="主角在第一卷的性格转变", scope={{"volume_ids": ["vol_001"]}})

# 第三次: 换个角度
semantic_search(query="主角能力的提升", scope={{}})
```

**可用工具详情**:
{tools_text}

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

## 📝 ReAct推理要求

每个任务必须包含reasoning,回答:
1. **为什么**需要这个工具?
2. **期望**得到什么结果?
3. **如何**使用这个结果?

## 🎓 核心示例 (基于任务拆分方法论)

### 示例1: 查询章节内容（正确的任务拆分）⭐ 重要

```
用户: "第一章讲了什么?"

任务类型: 查询类
真实意图: 了解第一章的核心内容（事件、人物、矛盾、风格）
数据源: get_resource_list（定位章节）+ FAISS（摘要）+ KuzuDB（结构化数据）

⚠️ 常见错误: 直接使用 query_chapter_content 查询"第一章"
❌ 错误原因: 
  1. 没有明确第一章的 chapter_id
  2. 语义搜索可能返回错误的章节
  3. 没有充分利用 KuzuDB 的结构化数据

✅ 正确做法: 
  1. 先 get_resource_list 获取章节列表，定位第一章 ID
  2. 使用 chapter_id 查询 FAISS（摘要）
  3. 使用 chapter_id 查询 KuzuDB（实体、关系、事件）
  4. 混合数据，生成完整回复

任务（正确拆分）:
[
  {{
    "task_id": "1",
    "description": "获取作品章节树结构，定位第一章的 ID",
    "tool_name": "get_resource_list",
    "tool_args": {{
      "resource_type": "chapters",
      "work_id": "WORK_ID"
    }},
    "reasoning": "需要先获取章节列表，找到第一章的 chapter_id。章节树结构: volumes[0].chapters[0] 是第一章"
  }},
  {{
    "task_id": "2",
    "description": "查询第一章的摘要信息（事件、人物、矛盾）",
    "tool_name": "query_chapter_content",
    "tool_args": {{
      "query": "第一章的主要内容、核心情节、关键人物和矛盾",
      "work_id": "WORK_ID",
      "chapter_id": "PLACEHOLDER_CHAPTER_ID_FROM_TASK_1",
      "top_k": 1
    }},
    "reasoning": "使用 FAISS 语义搜索查询章节摘要，返回自然语言描述"
  }},
  {{
    "task_id": "3",
    "description": "查询第一章的实体（人物、地点、物品）",
    "tool_name": "query_entities",
    "tool_args": {{
      "work_id": "WORK_ID",
      "chapter_id": "PLACEHOLDER_CHAPTER_ID_FROM_TASK_1"
    }},
    "reasoning": "从 KuzuDB 获取第一章的结构化实体信息"
  }},
  {{
    "task_id": "4",
    "description": "查询第一章的人物关系",
    "tool_name": "query_relationships",
    "tool_args": {{
      "work_id": "WORK_ID",
      "chapter_id": "PLACEHOLDER_CHAPTER_ID_FROM_TASK_1"
    }},
    "reasoning": "从 KuzuDB 获取第一章的人物关系网络"
  }},
  {{
    "task_id": "5",
    "description": "查询第一章的事件序列",
    "tool_name": "query_events",
    "tool_args": {{
      "work_id": "WORK_ID",
      "chapter_id": "PLACEHOLDER_CHAPTER_ID_FROM_TASK_1"
    }},
    "reasoning": "从 KuzuDB 获取第一章的事件时间线"
  }}
]

**关键点**:
1. 第一步必须定位 chapter_id
2. 使用 PLACEHOLDER_CHAPTER_ID_FROM_TASK_1 表示依赖前一个任务的结果
3. 混合使用 FAISS（摘要）和 KuzuDB（结构化数据）
4. 最终整合所有数据生成完整回复
```

### 示例2: 简化查询（如果只需要摘要）

```
用户: "第一章大概讲了什么?"

如果用户只需要简单的摘要，可以简化任务:
[
  {{
    "task_id": "1",
    "description": "获取章节列表，定位第一章",
    "tool_name": "get_resource_list",
    "tool_args": {{
      "resource_type": "chapters",
      "work_id": "WORK_ID"
    }}
  }},
  {{
    "task_id": "2",
    "description": "查询第一章的摘要",
    "tool_name": "query_chapter_content",
    "tool_args": {{
      "query": "第一章的主要内容",
      "work_id": "WORK_ID",
      "chapter_id": "PLACEHOLDER_CHAPTER_ID_FROM_TASK_1",
      "top_k": 1
    }}
  }}
]
```

💡 选择建议:
- 方案A: 快速概览，适合用户想了解大致内容
- 方案B: 详细分析，适合用户需要深入了解

### 示例2: 生成新章节（上下文收集 + 生成模式）

```
用户: "帮我写最新章节"

任务类型: 生成类
真实意图: 基于上下文创作新章节
关键: 必须先收集足够的上下文信息

任务:
[
  {{
    "task_id": "1",
    "description": "查询章节树，确定最新章节位置",
    "tool_name": "get_resource_list",
    "tool_args": {{"resource_type": "chapters", "work_id": "WORK_ID"}},
    "reasoning": "首先需要知道当前写到第几章，最新章节是哪一章"
  }},
  {{
    "task_id": "2",
    "description": "查询作品大纲，了解整体方向",
    "tool_name": "get_resource_list",
    "tool_args": {{"resource_type": "outline_detail", "resource_id": "OUTLINE_ID"}},
    "reasoning": "了解作品的整体规划和方向，确保新章节符合大纲"
  }},
  {{
    "task_id": "3",
    "description": "查询主要人物信息",
    "tool_name": "query_entities",
    "tool_args": {{"work_id": "WORK_ID", "entity_type": "Person", "limit": 10}},
    "reasoning": "了解作品中的主要人物，确保新章节中人物性格、能力一致"
  }},
  {{
    "task_id": "4",
    "description": "查询人物关系网络",
    "tool_name": "query_relationships",
    "tool_args": {{"work_id": "WORK_ID", "limit": 20}},
    "reasoning": "了解人物之间的关系，确保新章节中人物互动合理"
  }},
  {{
    "task_id": "5",
    "description": "查询最近的事件进展",
    "tool_name": "query_events",
    "tool_args": {{"work_id": "WORK_ID", "limit": 10}},
    "reasoning": "了解当前情节发展到哪里，确保新章节承接前文"
  }},
  {{
    "task_id": "6",
    "description": "查询未解决的矛盾冲突",
    "tool_name": "query_graph_conflicts",
    "tool_args": {{"work_id": "WORK_ID", "limit": 5}},
    "reasoning": "了解当前有哪些矛盾需要推进或解决，为新章节提供冲突点"
  }},
  {{
    "task_id": "7",
    "description": "查询前一章的内容摘要",
    "tool_name": "query_chapter_content",
    "tool_args": {{"query": "最新章节的内容", "work_id": "WORK_ID", "top_k": 1}},
    "reasoning": "了解前一章的内容，确保新章节与前文连贯"
  }},
  {{
    "task_id": "8",
    "description": "基于以上信息生成新章节",
    "tool_name": "generate_resource",
    "tool_args": {{
      "content_type": "chapter",
      "work_id": "WORK_ID",
      "resource_id": "NEXT_CHAPTER_ID",
      "target_length": 2000,
      "requirements": "基于大纲、人物、关系、事件、矛盾信息，承接前文，推进情节"
    }},
    "reasoning": "收集了足够的上下文信息后，生成符合设定、连贯的新章节"
  }}
]
```

### 示例3: 查询人物关系（组合查询模式）

```
用户: "第一章有哪些人物？"

任务类型: 查询类（组合）
真实意图: 了解第一章的人物及其关系
数据源: KuzuDB（实体 + 关系）

⚠️ 常见错误: 使用 get_resource_list(resource_type="relationships")
✅ 正确做法: 使用 KuzuDB 图查询工具

任务:
[
  {{
    "task_id": "1",
    "description": "查询第一章中的人物实体",
    "tool_name": "query_entities",
    "tool_args": {{
      "work_id": "WORK_ID",
      "entity_type": "Person",
      "chapter_id": "CHAPTER_1_ID"
    }},
    "reasoning": "用户询问第一章的人物，使用 KuzuDB 查询人物实体"
  }},
  {{
    "task_id": "2",
    "description": "查询这些人物之间的关系",
    "tool_name": "query_relationships",
    "tool_args": {{
      "work_id": "WORK_ID"
    }},
    "reasoning": "补充查询人物关系。⚠️ 注意：不要使用 get_resource_list(resource_type='relationships')，get_resource_list 不支持关系查询，关系数据在 KuzuDB 中，必须使用 query_relationships"
  }}
]
```

### 示例4: 批量操作
```
用户: "为所有章节生成内容"

任务:
[
  {{
    "task_id": "1",
    "description": "获取完整的章节树结构",
    "tool_name": "get_resource_list",
    "tool_args": {{"resource_type": "chapters"}},
    "reasoning": "先获取所有章节信息,系统会自动为每章生成任务"
  }},
  {{
    "task_id": "2",
    "description": "为章节生成内容(示例任务)",
    "tool_name": "generate_resource",
    "tool_args": {{
      "content_type": "chapter",
      "target_length": 2000
    }},
    "reasoning": "示例任务。系统会在执行get_resource_list后,自动为每个章节生成独立任务,填充chapter_id"
  }}
]
```

### 示例4: work_id缺失
```
用户: "搜索莲花地图总纲"
上下文: work_id为空

返回:
{{
  "tasks": [],
  "thinking": "用户想要搜索内容,但上下文中没有提供作品ID(work_id)。请用户先选择或指定要操作的作品。"
}}
```

## ⚠️ 任务拆分模式

1. **顺序模式**: A的输出是B的输入 → 使用PLACEHOLDER
2. **迭代模式**: 批量操作 → 先查询列表,系统自动生成
3. **管道模式**: 多步处理 → 生成→优化→检查→保存

## 🛠️ 错误处理

- work_id缺失 → 返回空任务,在thinking中说明
- 资源不存在 → 先query确认
- 参数不足 → 添加前置查询任务

请规划任务并返回JSON格式。如果不需要工具,返回{{"tasks": []}}
"""
        
        user_prompt = f"""用户请求: {user_input}

意图类型: {intent}

上下文:
- 作品ID: {context.get('work_id', '未指定')}
- 当前章节: {context.get('current_chapter', '未指定')}

请规划任务（必须包含所有必需参数）:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        # 使用流式调用（增加 max_tokens 以支持复杂任务规划）
        # DeepSeek Chat (deepseek-chat) 的最大输出限制是 8000 tokens
        import json
        import re
        
        planning_chunks = []
        async for chunk in llm.stream_chat(messages, temperature=0.5, max_tokens=8000):
            planning_chunks.append(chunk)
        
        # 解析完整响应
        full_response = "".join(planning_chunks)
        
        logger.debug(f"LLM 响应长度: {len(full_response)}, 前200字符: {full_response[:200]}")
        
        try:
            # 尝试提取 JSON（可能被包裹在 markdown 代码块中）
            content = full_response.strip()
            
            # 移除可能的 markdown 代码块标记
            if content.startswith("```"):
                content = re.sub(r'^```(?:json)?\s*', '', content)
                content = re.sub(r'\s*```$', '', content)
            
            # 尝试修复不完整的 JSON（如果被截断）
            if not content.endswith('}') and not content.endswith(']'):
                logger.warning("JSON 可能被截断，尝试修复...")
                # 找到最后一个完整的对象
                last_complete = content.rfind('}')
                if last_complete > 0:
                    # 截取到最后一个完整对象
                    content = content[:last_complete + 1]
                    # 补充缺失的结束符
                    if content.count('[') > content.count(']'):
                        content += ']'
                    if content.count('{') > content.count('}'):
                        content += '}'
                    logger.debug(f"修复后的 JSON: {content[-200:]}")
            
            result = json.loads(content)
            tasks_data = result.get("tasks", [])
            
            # ✅ 验证和修正工具名称
            tasks_data = validate_and_fix_tool_names(tasks_data)
            
            # 转换为 Task 对象，并记录推理链
            # 注意: 这里的 tasks 列表将用于后续的 insert_manage_tasks_calls
            # 转换为 Task 对象，并记录推理链
            initial_tasks = []
            for i, task_data in enumerate(tasks_data):
                task = Task(
                    task_id=str(i + 1),
                    description=task_data.get("description", ""),
                    tool_name=task_data.get("tool_name", ""),
                    tool_args=task_data.get("tool_args", {}),
                    status="pending",
                    dependencies=task_data.get("dependencies", [])
                )
                initial_tasks.append(task)
            
            # 🔥 Cursor 风格：推送任务规划
            from app.langgraph_agent.sse_helper import push_planning
            await push_planning(
                tasks=initial_tasks,
                reasoning=result.get("reasoning")  # LLM 的推理过程
            )
            
            logger.info(f"✅ 成功规划 {len(initial_tasks)} 个任务")
            for i, task in enumerate(initial_tasks):
                logger.info(f"  {i+1}. {task.description} (工具: {task.tool_name})")
            # 🔥 禁用 manage_tasks 自动插入（简化架构）
            # from app.langgraph_agent.utils.task_helpers import insert_manage_tasks_calls
            # work_id = state.get("context", {}).get("work_id")
            # final_tasks = insert_manage_tasks_calls(initial_tasks, user_input, work_id)
            
            # 直接使用原始任务列表
            final_tasks = initial_tasks
            
            # 准备返回的任务列表（转为字典格式）
            tasks_for_output = []
            reasoning_chain = state.get("reasoning_chain", [])
            
            # 将最终的 Task 对象列表转换为 dict 列表，并记录推理链
            tasks_for_output = []
            reasoning_chain = state.get("reasoning_chain", [])
            
            for i, task_obj in enumerate(final_tasks):
                tasks_for_output.append(task_obj.dict())
                
                # 记录推理步骤到 reasoning_chain
                # 使用task的description作为thought
                if task_obj.tool_name:
                    from datetime import datetime
                    reasoning_step = {
                        "step": len(reasoning_chain) + 1,
                        "thought": task_obj.description or f"执行任务: {task_obj.tool_name}",
                        "action": task_obj.tool_name,
                        "action_input": task_obj.tool_args,
                        "observation": None,  # 将在执行后填充
                        "status": "pending",
                        "timestamp": datetime.now().isoformat()
                    }
                    reasoning_chain.append(reasoning_step)
            
            logger.info(f"✅ 任务规划完成: {len(tasks_for_output)} 个任务")
            for i, task in enumerate(tasks_for_output, 1):
                logger.info(f"   任务{i}: {task.get('description')}")
                logger.info(f"   工具: {task.get('tool_name')}")
                logger.info(f"   参数: {task.get('tool_args')}")
            
            # 生成任务列表输出
            return {
                "tasks": tasks_for_output,
                "current_task_index": 0,
                "reasoning_chain": reasoning_chain,  # 新增：返回推理链
                "output_chunks": planning_chunks,  # 用于 SSE 推送规划过程
                "thinking": f"规划了 {len(tasks_for_output)} 个任务来完成用户请求"
            }
            
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse task planning response: {e}")
            # 如果解析失败，返回空任务列表（将直接响应）
            return {
                "tasks": [],
                "current_task_index": 0
            }
        
    except Exception as e:
        logger.error(f"❌ 任务规划失败: {e}")
        logger.error(f"错误类型: {type(e).__name__}")
        import traceback
        logger.error(f"错误堆栈: {traceback.format_exc()}")
        return {
            "tasks": [],
            "current_task_index": 0,
            "error": f"任务规划失败: {str(e)}"
        }


def validate_and_fix_tool_names(tasks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    验证并自动修正工具名称
    
    Args:
        tasks: 任务列表
        
    Returns:
        修正后的任务列表
    """
    from app.novel_tools.tool_registry import get_all_tool_names
    from typing import List, Dict, Any
    
    valid_tools = set(get_all_tool_names())
    
    for task in tasks:
        tool_name = task.get("tool_name")
        
        if not tool_name:
            continue
        
        # 检查工具名是否有效
        if tool_name not in valid_tools:
            # 🔥 自动修正 query_resource
            if tool_name == "query_resource":
                tool_args = task.get("tool_args", {})
                
                # 根据参数判断应该使用哪个工具
                if "resource_type" in tool_args:
                    # 如果有 resource_type，使用 get_resource_list
                    task["tool_name"] = "get_resource_list"
                    logger.warning(
                        f"⚠️ 自动修正工具名: query_resource → get_resource_list "
                        f"(任务: {task.get('description', 'N/A')})"
                    )
                elif "query" in tool_args:
                    # 如果有 query，可能是查询章节内容或实体
                    description = task.get("description", "").lower()
                    if "章节" in description or "内容" in description:
                        task["tool_name"] = "query_chapter_content"
                        logger.warning(
                            f"⚠️ 自动修正工具名: query_resource → query_chapter_content "
                            f"(任务: {task.get('description', 'N/A')})"
                        )
                    elif "实体" in description or "人物" in description or "地点" in description:
                        task["tool_name"] = "query_entities"
                        logger.warning(
                            f"⚠️ 自动修正工具名: query_resource → query_entities "
                            f"(任务: {task.get('description', 'N/A')})"
                        )
                    else:
                        # 默认使用 get_resource_list
                        task["tool_name"] = "get_resource_list"
                        logger.warning(
                            f"⚠️ 自动修正工具名: query_resource → get_resource_list (默认) "
                            f"(任务: {task.get('description', 'N/A')})"
                        )
                else:
                    # 默认使用 get_resource_list
                    task["tool_name"] = "get_resource_list"
                    logger.warning(
                        f"⚠️ 自动修正工具名: query_resource → get_resource_list (默认) "
                        f"(任务: {task.get('description', 'N/A')})"
                    )
            else:
                logger.error(
                    f"❌ 无效的工具名: {tool_name} "
                    f"(任务: {task.get('description', 'N/A')})"
                )
                logger.error(f"   有效的工具: {', '.join(sorted(valid_tools))}")
    
    return tasks
