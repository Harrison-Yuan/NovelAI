# 智能数据查询工作流 (Query)

> 版本：v2.0
> 更新时间：2026-01-04

## 📋 概述

智能数据查询工作流，支持：
- 用户主动查询（忘记人物、关系、情节）
- Agent 内部查询（续写时获取上下文）
- 多层数据源自动选择

## 🎯 触发条件

### 用户触发
- "第一章有哪些人物？"
- "主角和反派是什么关系？"
- "最近发生了什么事件？"
- "这个角色的背景是什么？"

### Agent 内部触发
- 续写前获取人物信息
- 生成对话前查询关系
- 一致性检测时获取设定

---

## 🗂️ 数据层级

```
┌─────────────────────────────────────────────────────────┐
│                    查询请求                              │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                   查询路由器                             │
│  根据查询类型选择最佳数据源                              │
└─────────────────────────────────────────────────────────┘
          ↓              ↓              ↓
    ┌─────────┐    ┌─────────┐    ┌─────────┐
    │   L1    │    │  L2/L3  │    │  图数据库 │
    │ 章节索引 │    │ 剧情弧  │    │  KuzuDB  │
    └─────────┘    └─────────┘    └─────────┘
         │              │              │
         ↓              ↓              ↓
    单章节详情      跨章节聚合     关系网络
    事件/人物       剧情走向       实体关联
```

### 数据层说明

| 层级 | 存储位置 | 适用查询 | 工具 |
|------|---------|---------|------|
| L1 | `.novelai/l1_index/{chapter}.json` | 单章节人物/事件 | `get_chapter_detail`, `query_chapter_l1_data` |
| L2 | `.novelai/l2_index/` | 剧情弧（10章聚合） | `query_l2_arc` |
| L3 | `.novelai/l3_index/` | 篇章（多L2聚合） | `query_l3_section` |
| Graph | `.novelai/kuzu/` | 关系网络、实体关联 | `query_entities`, `query_relationships`, `query_events` |

---

## 🧠 智能查询策略

### 策略选择决策树

```
查询请求
    │
    ├─ 查"某个人物的信息" 
    │      → 策略A: 实体优先
    │
    ├─ 查"某个事件的详情"
    │      → 策略B: 事件优先
    │
    ├─ 查"某章发生了什么"
    │      → 策略C: 章节优先
    │
    ├─ 查"人物之间的关系"
    │      → 策略D: 关系优先
    │
    └─ 查"某个剧情线/伏笔"
           → 策略E: 跨章节聚合
```

---

## 📝 策略详解

### 策略A: 实体优先（查人物/物品/地点）

```
用户: "主角罗峰是谁？有什么能力？"

Step 1: 查询实体
工具: query_entities
参数: { name: "罗峰", type: "Person" }
结果: 实体基本信息

Step 2: 查询关联事件
工具: query_events  
参数: { participant: "罗峰", limit: 10 }
结果: 该人物参与的主要事件

Step 3: 查询人物关系
工具: query_relationships
参数: { person_name: "罗峰" }
结果: 与其他人物的关系

Step 4: 整合返回
组合: 实体信息 + 主要事件 + 关系网络
```

**适用场景**：
- "XX是谁？"
- "XX有什么能力/背景？"
- "XX和谁有关系？"

---

### 策略B: 事件优先（查情节/事件）

```
用户: "武者考核那段是怎么回事？"

Step 1: 语义搜索事件
工具: search_chapters_semantic
参数: { query: "武者考核" }
结果: 相关章节列表

Step 2: 查询事件详情
工具: query_events
参数: { keyword: "武者考核" }
结果: 事件详细信息

Step 3: 查询参与者
工具: query_entities
参数: { 从事件中提取的人物名 }
结果: 参与者信息

Step 4: 整合返回
组合: 事件详情 + 时间线 + 参与者
```

**适用场景**：
- "XX事件是怎么回事？"
- "发生了什么导致XX？"
- "XX剧情的来龙去脉"

---

### 策略C: 章节优先（查特定章节）

```
用户: "第五章讲了什么？"

Step 1: 获取章节详情
工具: get_chapter_detail
参数: { chapter_order: 5, include_entities: true }
结果: 章节摘要 + 人物 + 事件

如果 L1 不存在:
Step 1.5: 触发 L1 提取
工具: (内部触发 L1 extraction)
等待完成后重新获取

Step 2: 补充关联信息（可选）
工具: query_chapter_l1_data
参数: { chapter_order: 5, data_type: "all" }
结果: 完整L1数据（因果、冲突、状态变化）

Step 3: 整合返回
组合: 摘要 + 人物列表 + 事件列表 + 关键因果
```

**适用场景**：
- "第X章讲了什么？"
- "第X章有哪些人物？"
- "第X章发生了什么事？"

---

### 策略D: 关系优先（查人物关系）

```
用户: "主角和反派是什么关系？"

Step 1: 查询双方关系
工具: query_relationships
参数: { person_name: "主角名" }
结果: 关系列表

Step 2: 过滤目标关系
从结果中找到与"反派名"的关系

Step 3: 查询关系演变（可选）
工具: query_events
参数: { participants: ["主角名", "反派名"] }
结果: 两人共同参与的事件

Step 4: 整合返回
组合: 关系描述 + 关系演变历程
```

**适用场景**：
- "A和B是什么关系？"
- "A和B有过什么冲突？"
- "A对B的态度变化"

---

### 策略E: 跨章节聚合（查剧情线/伏笔）

```
用户: "这条伏笔后来怎么回收的？"

Step 1: 语义搜索
工具: search_chapters_semantic
参数: { query: "伏笔关键词" }
结果: 相关章节

Step 2: 查询 L2 剧情弧（如果有）
工具: query_l2_arc
参数: { arc_id: 从搜索结果判断 }
结果: 剧情弧概述

Step 3: 查询因果链
工具: query_chapter_l1_data
参数: { data_type: "causality" }
结果: 因果关系链

Step 4: 整合返回
组合: 伏笔设立 → 发展 → 回收的完整链条
```

**适用场景**：
- "这个伏笔后来怎样了？"
- "这条剧情线的走向"
- "前后呼应的地方"

---

## 🔧 工具调用映射

| 查询类型 | 主要工具 | 辅助工具 |
|---------|---------|---------|
| 单个实体 | `query_entities` | `query_relationships`, `query_events` |
| 实体列表 | `query_entities` | - |
| 单个事件 | `query_events` | `query_entities` |
| 事件列表 | `query_events` | - |
| 人物关系 | `query_relationships` | `query_events` |
| 章节详情 | `get_chapter_detail` | `query_chapter_l1_data` |
| 语义搜索 | `search_chapters_semantic` | `get_chapter_detail` |
| 剧情弧 | `query_l2_arc` | `query_events` |

---

## 🤖 Agent 内部调用

### 续写时自动查询

```python
# 在 generation 工作流中调用
async def prepare_context_for_generation(chapter_order: int):
    """续写前准备上下文"""
    
    # 1. 获取前文摘要
    prev_chapter = await get_chapter_detail(chapter_order - 1)
    
    # 2. 获取活跃人物
    entities = await query_entities(
        chapter_order=chapter_order - 1,
        type="Person",
        limit=10
    )
    
    # 3. 获取未解决的冲突
    conflicts = await query_chapter_l1_data(
        chapter_order=chapter_order - 1,
        data_type="conflicts"
    )
    
    return {
        "summary": prev_chapter.summary,
        "characters": entities,
        "open_conflicts": conflicts
    }
```

### 一致性检测时查询

```python
async def get_entity_across_chapters(entity_name: str):
    """获取实体在各章节的描述"""
    
    # 查询实体在所有章节的出现
    appearances = await query_entities(name=entity_name)
    
    # 按章节分组
    by_chapter = group_by_chapter(appearances)
    
    # 检测描述差异
    return analyze_consistency(by_chapter)
```

---

## 📊 数据源选择规则

### 自动选择逻辑

```python
def select_data_source(query_type: str, scope: str) -> str:
    """根据查询类型和范围选择数据源"""
    
    if scope == "single_chapter":
        return "L1"  # 单章节用 L1
    
    elif scope == "multi_chapter" and query_type in ["arc", "plot"]:
        return "L2"  # 跨章节剧情用 L2
    
    elif query_type == "relationship":
        return "Graph"  # 关系查询用图数据库
    
    elif query_type == "global":
        return "L3"  # 全书查询用 L3
    
    else:
        return "L1"  # 默认 L1
```

### 降级策略

```
优先: L2/L3 (如果存在)
  ↓ 不存在
降级: L1 聚合查询
  ↓ 不存在  
降级: 原文搜索
  ↓ 仍未找到
返回: 明确告知无数据
```

---

## ⚠️ 常见问题

### Q1: 数据不存在怎么办？

```
情况1: L1 不存在
→ 提示用户运行索引，或自动触发

情况2: 实体/事件不存在
→ 尝试语义搜索
→ 返回"未找到"并建议

情况3: 图数据库为空
→ 降级到 L1 查询
```

### Q2: 查询结果太多？

```
1. 分页返回，先显示最相关的
2. 提供筛选选项
3. 询问用户是否需要更多
```

### Q3: 查询太慢？

```
1. 优先返回缓存结果
2. L1 比图数据库更快
3. 限制搜索范围
```

---

## 📊 成功标准

- [ ] 正确识别查询类型
- [ ] 选择最优数据源
- [ ] 返回结构化结果
- [ ] 有数据来源标注
- [ ] 无结果时有清晰说明
- [ ] 支持关联查询
