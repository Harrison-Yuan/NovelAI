# 知识图谱与文章关联方案

## 🎯 核心思路

**AI 自动提取（80%）+ 人工审核（20%）= 最佳实践**

```
章节保存 → LLM 自动提取知识图谱 → 嵌入 NST → 索引 → 后续可查询/修正
```

---

## 📊 数据结构

### **1. Entity（实体）**

```python
class Entity:
    name: str              # 实体名称，如"陈默"
    type: EntityType       # 类型：character/location/item/organization/concept
    first_mention: bool    # 是否首次出现
    description: str       # 本章对该实体的描述
    aliases: List[str]     # 别名，如["小陈", "陈先生"]
```

**示例**：
```json
{
  "name": "陈默",
  "type": "character",
  "first_mention": true,
  "description": "主角，年轻的程序员，性格内向",
  "aliases": ["小陈"]
}
```

### **2. Relation（关系）**

```python
class Relation:
    from_entity: str       # 实体1
    to_entity: str         # 实体2
    relation_type: str     # 关系类型：遇见/冲突/合作/爱恋/背叛等
    description: str       # 关系描述
    bidirectional: bool    # 是否双向关系
```

**示例**：
```json
{
  "from_entity": "陈默",
  "to_entity": "神秘老人",
  "relation_type": "遇见",
  "description": "雨夜偶遇，老人行为诡异",
  "bidirectional": false
}
```

### **3. Event（事件）**

```python
class Event:
    description: str           # 事件描述
    participants: List[str]    # 参与者
    location: str              # 发生地点
    importance: float          # 重要性 0-1
    is_foreshadowing: bool     # 是否是伏笔
    foreshadowing_id: str      # 伏笔ID
    resolves_foreshadowing: str # 解决的伏笔ID
```

**示例**：
```json
{
  "description": "陈默发现老人并非人类",
  "participants": ["陈默", "神秘老人"],
  "location": "雨夜街道",
  "importance": 0.9,
  "is_foreshadowing": true,
  "foreshadowing_id": "foreshadow_001"
}
```

---

## 🤖 AI 自动提取（推荐）

### **工作流程**

```
用户保存章节
  ↓
LLM 分析章节内容
  ↓
自动提取：
  - 实体（人物、地点、物品）
  - 关系（谁和谁发生了什么）
  - 事件（重要情节）
  ↓
嵌入到 NST 结构中
  ↓
存储到索引（Faiss + SQLite）
  ↓
后续可查询和修正
```

### **LLM 提示词示例**

```
请从以下章节中提取知识图谱：

1. **实体**：
   - 人物：名字、描述、别名
   - 地点：名称、描述
   - 物品：名称、重要性

2. **关系**：
   - 谁和谁发生了什么关系
   - 关系类型：遇见/冲突/合作/爱恋/背叛等

3. **事件**：
   - 重要情节
   - 参与者
   - 是否是伏笔

返回 JSON 格式。
```

### **优势**

- ✅ **自动化**：无需手动维护
- ✅ **一致性**：LLM 提取标准统一
- ✅ **高效**：章节保存时自动完成
- ✅ **可修正**：后续可人工审核和修改

---

## 👤 人工审核（可选）

### **审核时机**

1. **AI 提取后**：检查是否有遗漏或错误
2. **关键章节**：重要情节手动确认
3. **冲突解决**：AI 提取不准确时修正

### **审核界面（建议）**

```
章节：第1章 - 雨夜相遇

知识图谱：
┌─────────────────────────────────┐
│ 实体                            │
│ - 陈默 (人物) ✅                │
│ - 神秘老人 (人物) ✅            │
│ - 雨夜街道 (地点) ⚠️ 修改为"市中心街道" │
└─────────────────────────────────┘

┌─────────────────────────────────┐
│ 关系                            │
│ - 陈默 → 神秘老人：遇见 ✅      │
│ - 添加新关系 ➕                 │
└─────────────────────────────────┘

┌─────────────────────────────────┐
│ 事件                            │
│ - 陈默发现老人的秘密 (伏笔) ✅  │
│ - 标记为重要事件 ⭐             │
└─────────────────────────────────┘
```

---

## 🔗 知识图谱与文章的关联

### **方案 1：嵌入 NST（推荐）** ⭐⭐⭐

```python
class NSTStructure:
    # ... 原有字段
    
    # 知识图谱
    entities: List[Entity] = []
    relations: List[Relation] = []
    events: List[Event] = []
```

**优势**：
- ✅ 与章节内容紧密关联
- ✅ 随章节一起索引和存储
- ✅ 查询章节时自动获取知识图谱
- ✅ 实现简单，无需额外表

**关联方式**：
```python
# 保存章节时
nst = await compiler.compile(content, title)
# nst.entities, nst.relations, nst.events 已自动提取

# 查询章节时
nst = await index.get_chapter_nst(chapter_id)
entities = nst.entities  # 本章的实体
relations = nst.relations  # 本章的关系
```

### **方案 2：独立知识图谱表（可选）** ⭐⭐

```python
# 数据库表
class KnowledgeGraphNode(Base):
    id: int
    work_id: str
    user_id: int
    entity_name: str
    entity_type: str
    first_chapter_id: str  # 首次出现的章节
    
class KnowledgeGraphEdge(Base):
    id: int
    work_id: str
    user_id: int
    from_entity: str
    to_entity: str
    relation_type: str
    chapter_id: str  # 发生在哪一章
```

**优势**：
- ✅ 全局视角，可跨章节查询
- ✅ 支持复杂的图查询
- ✅ 可独立维护和优化

**劣势**：
- ❌ 需要额外的表和维护
- ❌ 与章节内容分离
- ❌ 实现复杂度高

---

## 🚀 推荐实现方案

### **Phase 1：AI 自动提取（立即可做）** ✅

1. **修改 NST Schema**：添加 `entities`, `relations`, `events` 字段 ✅
2. **修改 LLM 提示词**：要求 LLM 提取知识图谱
3. **自动索引**：章节保存时自动提取和索引

### **Phase 2：查询和展示（中期）**

1. **API 端点**：
   ```python
   GET /api/works/{work_id}/knowledge-graph
   # 返回整本小说的知识图谱
   
   GET /api/chapters/{chapter_id}/knowledge-graph
   # 返回单章的知识图谱
   ```

2. **前端可视化**：
   - 人物关系网络图
   - 情节线时间轴
   - 伏笔追踪

### **Phase 3：人工审核和修正（长期）**

1. **审核界面**：展示 AI 提取的知识图谱
2. **修正功能**：支持添加/删除/修改实体和关系
3. **版本控制**：记录修改历史

---

## 💡 使用场景

### **1. 智能搜索**

```
用户：李墨的徒弟是谁？
AI：查询知识图谱 → 找到关系：李墨 --师徒--> 陈默
```

### **2. 情节连贯性检查**

```
AI：检测到第3章埋下的伏笔"神秘组织"在后续章节中未解决
建议：在第10章解决这个伏笔
```

### **3. 人物关系网**

```
陈默的关系网：
  - 师父：李墨
  - 朋友：张三、李四
  - 敌人：王五
  - 爱人：小红
```

### **4. 写作助手**

```
用户：我想写第10章
AI：
  - 第3章的伏笔"神秘组织"还没解决
  - 陈默和小红的爱情线已经5章没进展
  - 反派王五已经10章没出现
建议：在第10章推进这些情节
```

---

## 🎯 总结

### **推荐方案：AI 自动提取 + 嵌入 NST**

**理由**：
- ✅ 实现简单，无需额外表
- ✅ 与章节内容紧密关联
- ✅ 自动化程度高
- ✅ 后续可扩展为独立图谱

### **实现优先级**：

1. **立即**：修改 NST Schema，添加知识图谱字段 ✅
2. **短期**：修改 LLM 提示词，自动提取知识图谱
3. **中期**：添加查询 API 和前端展示
4. **长期**：人工审核界面和修正功能

### **核心思想**：

```
不是让你手动维护知识图谱
而是让 AI 自动提取，你只需审核和修正
```

**这样既保证了自动化，又保留了人工控制！** 🎉
