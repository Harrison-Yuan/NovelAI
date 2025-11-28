# 大纲驱动的AI创作系统

## 核心理念

**AI创作必须以大纲为准，确保内容符合预设规划。**

```
大纲索引
    ↓
创作前：获取大纲指引
    ↓
AI创作（基于指引）
    ↓
创作后：冲突检测
    ↓
if 有冲突:
    AI反思并调整（以大纲为准）
else:
    创作完成
```

---

## 系统架构

### **三阶段流程**

```
┌─────────────────────────────────────────────────────────┐
│ 阶段1：大纲索引（创作准备）                             │
├─────────────────────────────────────────────────────────┤
│ - 向量化大纲内容                                        │
│ - 支持语义检索                                          │
│ - 缓存大纲数据                                          │
└─────────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────┐
│ 阶段2：创作前指引（AI创作前）                           │
├─────────────────────────────────────────────────────────┤
│ - 检索章节大纲要求                                      │
│ - 生成创作提示词                                        │
│ - 提供上下文信息                                        │
└─────────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────┐
│ AI创作章节内容                                          │
└─────────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────┐
│ 阶段3：冲突检测与调整（AI创作后）                       │
├─────────────────────────────────────────────────────────┤
│ - 检测与大纲的冲突                                      │
│ - 生成调整提示词                                        │
│ - AI反思并调整                                          │
│ - 以大纲为准                                            │
└─────────────────────────────────────────────────────────┘
```

---

## 阶段1：大纲索引

### **目标**
将大纲结构向量化，支持快速检索和语义匹配。

### **实现**

```python
# 索引大纲
await outline_index_service.index_outline(
    outline=outline,
    work_id=work_id,
    user_id=user_id
)
```

### **索引内容**

每个章节计划被转换为向量：

```python
{
    "doc_id": "outline_{outline_id}_ch{chapter_number}",
    "content": """
        第1章：暗影潜伏
        章节概要：李墨在悬崖边修炼时遇到神秘人物，得知师门即将面临危机...
        备注：关键事件: 修炼, 警告, 返回 | 涉及角色: 李墨, 神秘人物
        叙事结构：三幕式
        目标字数：3500
    """,
    "metadata": {
        "type": "outline_chapter",
        "outline_id": "abc123",
        "work_id": "work_456",
        "chapter_number": 1,
        "chapter_title": "暗影潜伏",
        "summary": "李墨在悬崖边修炼...",
        "word_count_target": 3500
    }
}
```

### **触发时机**

```python
# 1. 创建大纲时
POST /api/outlines
    ↓
自动索引大纲

# 2. 更新大纲时
PUT /api/outlines/{id}
    ↓
重新索引大纲

# 3. 作品关联大纲时
PUT /api/works/{id}
    ↓
索引关联的大纲
```

---

## 阶段2：创作前指引

### **目标**
在AI开始创作前，提供详细的大纲要求和上下文。

### **实现**

```python
# 获取创作指引
guidance = await get_outline_guidance_for_creation(
    db=db,
    work_id=work_id,
    chapter_number=5,
    user_id=user_id
)
```

### **返回内容**

```json
{
    "has_outline": true,
    "guidance": {
        "chapter_number": 5,
        "chapter_title": "第五章 真相浮现",
        "chapter_summary": "李墨通过调查发现师门危机的根源...",
        "key_events": [
            "调查线索",
            "发现真相",
            "做出决定"
        ],
        "plot_requirements": [
            "师门危机的根源开始显现"
        ],
        "character_requirements": [
            "李墨",
            "师父",
            "神秘人物"
        ],
        "word_count_target": 3500,
        "previous_chapters_summary": "第4章：李墨返回师门，发现师门正面临威胁...",
        "next_chapters_preview": "第6章：李墨决定采取行动..."
    },
    "creation_prompt": "# 第5章 创作指引\n\n..."
}
```

### **创作提示词格式**

```markdown
# 第5章 创作指引

## 📋 章节标题
第五章 真相浮现

## 📝 章节概要
李墨通过调查发现师门危机的根源...

## 🎯 关键事件（必须包含）
1. 调查线索
2. 发现真相
3. 做出决定

## 👥 涉及角色
李墨, 师父, 神秘人物

## 📖 情节要求
- 师门危机的根源开始显现

## 📚 前情回顾
第4章：李墨返回师门，发现师门正面临威胁...

## 🔮 后续预告
第6章：李墨决定采取行动...

## 📊 创作要求
- 目标字数：3500 字（允许 ±20%）
- 必须包含所有关键事件
- 必须让所有要求的角色出场
- 保持与前后章节的逻辑一致性

---

请严格按照以上大纲要求进行创作，确保所有关键要素都得到体现。
```

### **AI创作流程**

```python
# 1. 获取大纲指引
guidance = await get_outline_guidance_for_creation(...)

# 2. 构建AI提示词
ai_prompt = f"""
{guidance['creation_prompt']}

---

请基于以上大纲要求，创作第{chapter_number}章的完整内容。
"""

# 3. AI创作
content = await llm_service.generate(ai_prompt)

# 4. 保存章节
chapter = Chapter(
    work_id=work_id,
    title=guidance['guidance']['chapter_title'],
    content=content,
    order=chapter_number,
    ...
)
db.add(chapter)
db.commit()
```

---

## 阶段3：冲突检测与调整

### **目标**
检测AI创作内容是否符合大纲，如有冲突则自动调整。

### **冲突类型**

#### **1. 情节冲突（高优先级）**

```python
{
    "conflict_type": "plot",
    "severity": "high",
    "description": "大纲要求的关键事件未出现",
    "outline_requirement": "本章应包含事件：发现真相",
    "actual_content": "章节内容中未找到相关描述",
    "suggestion": "建议在章节中添加关于 '发现真相' 的情节"
}
```

#### **2. 角色冲突（中优先级）**

```python
{
    "conflict_type": "character",
    "severity": "medium",
    "description": "大纲要求的角色未出场",
    "outline_requirement": "本章应涉及角色：师父",
    "actual_content": "章节内容中未提及该角色",
    "suggestion": "建议在章节中添加角色 '师父' 的戏份"
}
```

#### **3. 字数冲突（低优先级）**

```python
{
    "conflict_type": "word_count",
    "severity": "low",
    "description": "章节字数不足",
    "outline_requirement": "目标字数：3500",
    "actual_content": "实际字数：2500",
    "suggestion": "建议补充 300 字以上"
}
```

### **冲突检测流程**

```python
# 1. 检测冲突
result = await check_outline_conflicts_after_creation(
    db=db,
    chapter_id=chapter_id,
    user_id=user_id
)

# 2. 分析结果
if result['has_conflicts']:
    print(f"发现 {result['conflict_count']} 个冲突")
    
    # 高优先级冲突
    high_conflicts = [
        c for c in result['conflicts']
        if c['severity'] == 'high'
    ]
    
    if high_conflicts:
        print("⚠️ 必须修改！")
```

### **AI反思提示词**

```markdown
# 大纲冲突检测报告

你创作的第5章《真相浮现》与大纲存在以下冲突，请进行反思和调整：

## 🔴 高优先级冲突（必须修改）

### 1. 大纲要求的关键事件未出现
- **大纲要求**：本章应包含事件：发现真相
- **实际内容**：章节内容中未找到相关描述
- **调整建议**：建议在章节中添加关于 '发现真相' 的情节

## 🟡 中优先级冲突（建议修改）

### 1. 大纲要求的角色未出场
- **大纲要求**：本章应涉及角色：师父
- **调整建议**：建议在章节中添加角色 '师父' 的戏份

---

## 📋 大纲要求回顾

**章节概要**：李墨通过调查发现师门危机的根源...

**关键事件**：调查线索, 发现真相, 做出决定

**涉及角色**：李墨, 师父, 神秘人物

**情节要求**：师门危机的根源开始显现

---

## 🔧 调整指令

请基于以上冲突报告和大纲要求，对章节内容进行调整：

1. **优先解决高优先级冲突**：确保关键情节和角色符合大纲
2. **保持原有优点**：保留创作中的精彩部分
3. **自然融合**：调整后的内容要与原文自然衔接
4. **符合大纲**：始终以大纲为准，不要偏离主线

请输出调整后的完整章节内容。
```

### **自动调整流程**

```python
# 1. 检测冲突
conflict_result = await check_outline_conflicts_after_creation(...)

# 2. 如果有冲突，自动调整
if conflict_result['needs_adjustment']:
    adjustment_result = await adjust_chapter_with_outline(
        db=db,
        chapter_id=chapter_id,
        user_id=user_id,
        llm_service=llm_service
    )
    
    if adjustment_result['adjusted']:
        print(f"✅ 已调整，解决了 {adjustment_result['conflicts_resolved']} 个冲突")
```

---

## 集成到统一索引协调器

### **大纲创建时**

```python
# unified_index_coordinator.py

async def on_outline_created(self, db, outline_id, user_id):
    """大纲创建时触发"""
    
    # 1. 现有逻辑：索引大纲到Faiss
    # ...
    
    # 2. 新增：索引大纲章节计划
    from app.services.analysis.outline_index_service import get_outline_index_service
    
    outline = db.query(Outline).filter(Outline.id == outline_id).first()
    if outline:
        outline_service = get_outline_index_service()
        await outline_service.index_outline(
            outline=outline,
            work_id=outline.work_id or '',
            user_id=user_id
        )
```

### **章节创作时**

```python
# AI Agent 创作流程

async def create_chapter_with_ai(work_id, chapter_number, user_id):
    """AI创作章节"""
    
    # 1. 获取大纲指引
    guidance = await get_outline_guidance_for_creation(
        db=db,
        work_id=work_id,
        chapter_number=chapter_number,
        user_id=user_id
    )
    
    # 2. 基于指引创作
    if guidance['has_outline']:
        ai_prompt = guidance['creation_prompt']
    else:
        ai_prompt = "自由创作第{chapter_number}章"
    
    content = await llm_service.generate(ai_prompt)
    
    # 3. 保存章节
    chapter = Chapter(...)
    db.add(chapter)
    db.commit()
    
    # 4. 冲突检测
    conflict_result = await check_outline_conflicts_after_creation(
        db=db,
        chapter_id=chapter.id,
        user_id=user_id
    )
    
    # 5. 如果有冲突，自动调整
    if conflict_result['needs_adjustment']:
        await adjust_chapter_with_outline(
            db=db,
            chapter_id=chapter.id,
            user_id=user_id,
            llm_service=llm_service
        )
    
    return chapter
```

---

## Agent工具注册

### **工具1：获取大纲指引**

```python
{
    "name": "get_outline_guidance",
    "description": "获取章节创作的大纲指引，在开始创作前调用",
    "parameters": {
        "work_id": "作品ID",
        "chapter_number": "章节编号"
    }
}
```

**使用示例**：
```
AI: 我需要创作第5章，先获取大纲指引
    ↓
调用 get_outline_guidance(work_id="work_123", chapter_number=5)
    ↓
获得详细的创作要求
    ↓
基于要求创作内容
```

### **工具2：检查大纲冲突**

```python
{
    "name": "check_outline_conflicts",
    "description": "检查创作内容是否与大纲冲突，在创作完成后调用",
    "parameters": {
        "chapter_id": "章节ID"
    }
}
```

**使用示例**：
```
AI: 我已经创作完第5章，检查是否符合大纲
    ↓
调用 check_outline_conflicts(chapter_id="ch_789")
    ↓
发现3个冲突
    ↓
获得调整建议
```

### **工具3：基于大纲调整**

```python
{
    "name": "adjust_with_outline",
    "description": "基于大纲自动调整章节内容，解决冲突",
    "parameters": {
        "chapter_id": "章节ID"
    }
}
```

**使用示例**：
```
AI: 发现冲突，需要调整
    ↓
调用 adjust_with_outline(chapter_id="ch_789")
    ↓
自动调整内容
    ↓
解决所有冲突
```

---

## 完整创作流程示例

### **场景：AI创作第5章**

```
1. AI: "我需要创作第5章"
   ↓
   调用 get_outline_guidance(work_id="work_123", chapter_number=5)
   ↓
   获得指引：
   - 章节标题：真相浮现
   - 关键事件：调查线索、发现真相、做出决定
   - 涉及角色：李墨、师父、神秘人物
   - 目标字数：3500

2. AI: "基于指引创作内容"
   ↓
   生成章节内容（3200字）
   ↓
   保存章节

3. AI: "检查是否符合大纲"
   ↓
   调用 check_outline_conflicts(chapter_id="ch_789")
   ↓
   发现冲突：
   - 🔴 关键事件"发现真相"未出现
   - 🟡 角色"师父"未出场
   - 🟢 字数略少（3200 vs 3500）

4. AI: "有冲突，需要调整"
   ↓
   调用 adjust_with_outline(chapter_id="ch_789")
   ↓
   自动调整：
   - 添加"发现真相"的情节
   - 增加"师父"的戏份
   - 补充内容到3500字
   ↓
   调整完成

5. AI: "再次检查"
   ↓
   调用 check_outline_conflicts(chapter_id="ch_789")
   ↓
   无冲突
   ↓
   创作完成 ✅
```

---

## 性能优化

### **1. 大纲缓存**

```python
# 缓存大纲数据，避免重复查询
outline_cache = {
    "outline_id": {
        "structure": {...},
        "indexed_at": "2024-01-01"
    }
}
```

### **2. 批量检测**

```python
# 批量检测多个章节的冲突
async def detect_conflicts_batch(chapter_ids: List[str]):
    tasks = [detect_conflicts(ch_id) for ch_id in chapter_ids]
    results = await asyncio.gather(*tasks)
    return results
```

### **3. 智能触发**

```python
# 只在必要时触发冲突检测
if chapter.content_changed and work.has_outline:
    await check_outline_conflicts(...)
```

---

## 成本估算

### **Token使用**

| 操作 | Token消耗 | 成本（GPT-4） |
|------|----------|--------------|
| 获取创作指引 | ~500 | $0.015 |
| 冲突检测 | ~1000 | $0.03 |
| 自动调整 | ~4000 | $0.12 |
| **完整流程（1章）** | **~5500** | **~$0.165** |

### **优化策略**

- ✅ 缓存大纲数据：减少重复查询
- ✅ 智能触发：只在必要时检测冲突
- ✅ 批量处理：多章节一起检测

---

## 核心优势

### **1. 确保一致性**
```
AI创作 → 大纲检测 → 自动调整 → 符合规划
```

### **2. 提高质量**
```
有明确指引 → 创作更聚焦 → 质量更高
```

### **3. 减少返工**
```
创作前指引 → 减少偏离 → 减少返工
```

### **4. 自动化流程**
```
检测 → 反思 → 调整 → 全自动
```

---

## 文件清单

### **核心服务**
- `/app/services/analysis/outline_index_service.py` - 大纲索引服务
- `/app/novel_tools/outline_guided_creation.py` - 创作工具

### **集成点**
- `/app/services/search/unified_index_coordinator.py` - 统一索引协调器
- `/app/novel_tools/register_tools.py` - 工具注册

### **文档**
- `/OUTLINE_DRIVEN_CREATION.md` - 本文档

---

## 总结

**大纲驱动的AI创作系统**确保AI始终以大纲为准：

```
创作前：获取指引 → 明确要求
创作中：基于指引 → 聚焦内容
创作后：检测冲突 → 自动调整
```

**核心原则**：
1. ✅ 大纲优先：始终以大纲为准
2. ✅ 自动检测：创作后自动检测冲突
3. ✅ 智能调整：AI反思并自动调整
4. ✅ 质量保证：确保内容符合规划

**这是真正的大纲驱动创作！** 🎯
