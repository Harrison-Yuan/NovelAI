# 大纲提取系统设计文档

## 概述

从已有的章节内容中**逆向提取大纲结构**，符合系统的大纲模板格式。

## 核心功能

### 1️⃣ **章节级提取**

从单个章节提取详细的大纲信息：

```python
# 提取内容
{
    "chapter_number": 1,
    "title": "第一章 暗影潜伏",
    "summary": "李墨在悬崖边修炼时遇到神秘人物，得知师门即将面临危机...",  # 不超过200字
    "word_count": 3500,
    "key_events": [
        "李墨在悬崖边修炼",
        "神秘人物出现并警告",
        "决定提前返回师门"
    ],
    "characters_involved": ["李墨", "神秘人物"],
    "plot_progress": "主线：师门危机开始显现；支线：李墨的实力提升",
    "conflicts": ["李墨内心的挣扎", "师门与外部势力的矛盾"],
    "foreshadowing": ["神秘人物的真实身份", "师门危机的根源"]
}
```

### 2️⃣ **卷级聚合**

聚合卷内所有章节的大纲信息：

```python
{
    "volume_title": "第一卷 风云初起",
    "volume_summary": "本卷讲述李墨返回师门，发现师门正面临外部势力的威胁...",
    "main_plotline": "李墨返回师门 → 发现危机 → 调查真相 → 初步对抗",
    "sub_plotlines": [
        "李墨与师妹的感情线",
        "神秘势力的阴谋"
    ],
    "character_arcs": [
        "李墨：从独行侠到承担责任",
        "师妹：从天真到成熟"
    ],
    "chapters": [...]  # 所有章节的大纲
}
```

### 3️⃣ **作品级总结**

生成符合 `OutlineStructure` 的完整大纲：

```python
{
    "total_chapters": 50,
    "target_word_count": 150000,
    "narrative_structure": "三幕式",  # 或 "英雄之旅"、"五幕式"等
    "chapters": [
        {
            "chapter_number": 1,
            "title": "第一章 暗影潜伏",
            "summary": "李墨在悬崖边修炼时遇到神秘人物...",
            "word_count_target": 3500,
            "notes": "关键事件: 修炼, 警告, 返回 | 涉及角色: 李墨, 神秘人物"
        },
        ...
    ]
}
```

---

## 技术架构

### **核心组件**

```
OutlineExtractor（大纲提取器）
    ↓
├─ extract_chapter_outline()      # 章节级提取
├─ extract_volume_outline()       # 卷级聚合
├─ extract_work_outline()         # 作品级总结
├─ extract_outline_batch()        # 批量提取
└─ update_outline_incremental()   # 增量更新
```

### **数据流**

```
章节内容
    ↓
┌─────────────────────────────────────┐
│ 1. 章节级提取（LLM分析）            │
├─────────────────────────────────────┤
│ - 章节概要（200字）                 │
│ - 关键事件（3-5个）                 │
│ - 涉及角色                          │
│ - 情节进展                          │
│ - 冲突点                            │
│ - 伏笔                              │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 2. 卷级聚合（LLM聚合）              │
├─────────────────────────────────────┤
│ - 卷概要（200-300字）               │
│ - 主线情节                          │
│ - 支线情节                          │
│ - 角色弧光                          │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ 3. 作品级总结（LLM分析）            │
├─────────────────────────────────────┤
│ - 叙事结构识别                      │
│ - 总章节数                          │
│ - 总字数                            │
│ - 完整章节列表                      │
└─────────────────────────────────────┘
    ↓
OutlineStructure（符合模板格式）
```

---

## LLM 提示词设计

### **章节级提取提示词**

```
请分析以下章节内容，提取大纲信息：

章节标题：{chapter.title}
章节内容：
{chapter.content}

请提取以下信息（以JSON格式返回）：

1. summary: 章节概要（不超过200字，概括本章的核心内容）
2. key_events: 关键事件列表（3-5个主要事件）
3. characters: 涉及的主要角色列表
4. plot_progress: 情节进展（本章推进了哪些情节线）
5. conflicts: 冲突点列表（本章出现的矛盾冲突）
6. foreshadowing: 伏笔列表（本章埋下的伏笔）
```

**关键点**：
- ✅ 明确字数限制（200字）
- ✅ 结构化输出（JSON）
- ✅ 多维度提取（6个维度）
- ✅ 具体示例（帮助 LLM 理解）

### **卷级聚合提示词**

```
请分析以下卷的所有章节，聚合出卷级大纲：

卷标题：{volume.title}

章节概要：
第1章 暗影潜伏: 李墨在悬崖边修炼时遇到神秘人物...
第2章 师门危机: 李墨返回师门，发现师门正面临威胁...
...

请提取以下信息（以JSON格式返回）：

1. volume_summary: 卷概要（200-300字，概括本卷的核心内容）
2. main_plotline: 主线情节（本卷的主要情节发展）
3. sub_plotlines: 支线情节列表（本卷的次要情节线）
4. character_arcs: 角色弧光列表（本卷中角色的成长变化）
```

**关键点**：
- ✅ 输入章节概要（而非全文）
- ✅ 聚合而非重复
- ✅ 识别主线和支线
- ✅ 追踪角色成长

### **叙事结构识别提示词**

```
请分析以下作品的叙事结构：

作品名称：{work.work_name}
作品类型：{work.novel_genre}

卷概要：
1. 第一卷 风云初起: 本卷讲述李墨返回师门...
2. 第二卷 暗流涌动: 本卷讲述李墨调查真相...
...

请判断这部作品采用的叙事结构，从以下选项中选择最合适的：
1. 三幕式：开端、发展、高潮
2. 五幕式：开端、上升、高潮、下降、结局
3. 英雄之旅：启程、启蒙、归来
4. 多线叙事：多条情节线并行
5. 其他（请说明）

只返回结构名称，如"三幕式"或"英雄之旅"。
```

**关键点**：
- ✅ 提供明确选项
- ✅ 基于卷级概要（而非章节）
- ✅ 简洁输出（只要结构名）

---

## API 端点

### **1. 提取完整大纲**

```http
POST /api/outline-extraction/works/{work_id}/extract-outline
```

**参数**：
- `save_as_template`: 是否保存为大纲模板
- `template_title`: 模板标题（可选）

**返回**：
```json
{
    "success": true,
    "message": "大纲提取成功",
    "data": {
        "outline_structure": {
            "total_chapters": 50,
            "target_word_count": 150000,
            "narrative_structure": "三幕式",
            "chapters": [...]
        },
        "outline_id": "abc123",  // 如果保存为模板
        "saved_as_template": true
    }
}
```

### **2. 批量提取章节大纲**

```http
POST /api/outline-extraction/works/{work_id}/extract-outline-batch
```

**参数**：
- `chapter_ids`: 章节ID列表（可选，默认全部）

**返回**：
```json
{
    "success": true,
    "message": "成功提取 10 个章节的大纲",
    "data": {
        "total_chapters": 10,
        "chapters": [
            {
                "chapter_number": 1,
                "title": "第一章 暗影潜伏",
                "summary": "...",
                "word_count_target": 3500,
                "notes": "..."
            },
            ...
        ]
    }
}
```

### **3. 增量更新大纲**

```http
POST /api/outline-extraction/works/{work_id}/update-outline-incremental
```

**参数**：
- `changed_chapter_ids`: 变更的章节ID列表

**返回**：
```json
{
    "success": true,
    "message": "成功更新 3 个章节的大纲",
    "data": {
        "updated_chapters": 3,
        "chapters": [...]
    }
}
```

### **4. 提取单章节大纲**

```http
GET /api/outline-extraction/works/{work_id}/chapters/{chapter_id}/extract-outline
```

**返回**：
```json
{
    "success": true,
    "message": "章节大纲提取成功",
    "data": {
        "chapter_number": 1,
        "title": "第一章 暗影潜伏",
        "summary": "...",
        "word_count": 3500,
        "key_events": [...],
        "characters_involved": [...],
        "plot_progress": "...",
        "conflicts": [...],
        "foreshadowing": [...]
    }
}
```

---

## 使用场景

### **场景1：导入小说后提取大纲**

```
用户导入小说
    ↓
POST /works/{work_id}/extract-outline?save_as_template=true
    ↓
系统分析所有章节
    ↓
生成大纲模板
    ↓
用户可以基于此模板继续创作
```

**优势**：
- ✅ 快速理解已有内容
- ✅ 生成结构化大纲
- ✅ 便于后续扩展

### **场景2：写作过程中实时提取**

```
用户保存章节
    ↓
触发增量更新
    ↓
POST /works/{work_id}/update-outline-incremental
    ↓
只分析变更的章节
    ↓
更新大纲
```

**优势**：
- ✅ 实时更新
- ✅ 成本优化（只分析变更部分）
- ✅ 保持大纲与内容同步

### **场景3：单章节快速预览**

```
用户查看章节
    ↓
GET /works/{work_id}/chapters/{chapter_id}/extract-outline
    ↓
显示章节概要、关键事件等
    ↓
帮助用户快速回顾
```

**优势**：
- ✅ 快速预览
- ✅ 详细分析
- ✅ 辅助创作

---

## 与现有系统的集成

### **1. 与章节深度分析的关系**

```
章节保存
    ↓
┌─────────────────────────────────────┐
│ ChapterDeepAnalyzer                 │
│ - 7维度深度分析                     │
│ - 角色/情节/冲突/世界观...          │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│ OutlineExtractor                    │
│ - 提取大纲信息                      │
│ - 生成章节概要                      │
└─────────────────────────────────────┘
```

**协同工作**：
- `ChapterDeepAnalyzer` 提供深度分析数据
- `OutlineExtractor` 基于分析数据生成大纲
- 两者可以共享 LLM 调用结果

### **2. 与智能变更检测的关系**

```
章节变更检测
    ↓
SmartChangeDetector
    ↓
if change_ratio > 0.5:
    # 大改动：触发完整提取
    extract_chapter_outline()
elif change_ratio > 0.1:
    # 中等改动：增量更新
    update_outline_incremental()
else:
    # 小改动：跳过
    pass
```

**优势**：
- ✅ 避免不必要的提取
- ✅ 成本优化
- ✅ 智能触发

### **3. 与统一索引协调器的集成**

```python
# 在 unified_index_coordinator.py 中

async def on_chapter_saved(...):
    # ... 现有索引更新 ...
    
    # 触发大纲增量更新（可选）
    if strategy.get("update_outline"):
        from app.services.analysis.outline_extractor import get_outline_extractor
        extractor = get_outline_extractor()
        
        asyncio.create_task(
            extractor.update_outline_incremental(
                db, work_id, user_id, [chapter_id]
            )
        )
```

---

## 性能优化

### **1. 降级方案**

```python
# 当 LLM 不可用时，使用简单提取
def _extract_summary_simple(content: str) -> str:
    """
    简单提取概要（降级方案）
    取前200字作为概要
    """
    clean_content = ''.join(content.split())
    return clean_content[:200] + ('...' if len(clean_content) > 200 else '')
```

### **2. 批量处理**

```python
# 批量调用 LLM，减少网络开销
async def extract_outline_batch(...):
    # 一次性提取多个章节
    # 使用并行处理
    tasks = [extract_chapter_outline(ch) for ch in chapters]
    results = await asyncio.gather(*tasks)
```

### **3. 缓存策略**

```python
# 缓存章节分析结果
chapter_analysis_cache = {
    "chapter_id": {
        "content_hash": "abc123",
        "analysis": {...},
        "extracted_at": "2024-01-01"
    }
}

# 只在内容变更时重新提取
if cached_hash != current_hash:
    analysis = await extract_chapter_outline(chapter)
    cache[chapter_id] = analysis
```

---

## 成本估算

### **LLM Token 使用**

| 操作 | Token 消耗 | 成本（GPT-4） |
|------|-----------|--------------|
| 单章节提取 | ~2000 tokens | $0.06 |
| 卷级聚合 | ~1000 tokens | $0.03 |
| 叙事结构识别 | ~500 tokens | $0.015 |
| **完整作品（50章）** | **~105,000 tokens** | **~$3.15** |

### **优化后成本**

| 优化策略 | 节省 |
|---------|------|
| 增量更新（只更新变更章节） | 90%+ |
| 缓存分析结果 | 95%+ |
| 降级方案（简单提取） | 100% |

---

## 未来扩展

### **1. 智能大纲补全**

```
用户写了前10章
    ↓
提取大纲
    ↓
AI 基于大纲预测后续章节
    ↓
生成完整大纲建议
```

### **2. 大纲对比**

```
原始大纲 vs 实际内容提取的大纲
    ↓
对比差异
    ↓
提示用户：
- 哪些情节偏离了大纲
- 哪些伏笔没有回收
- 哪些角色没有出场
```

### **3. 多版本大纲**

```
保存多个版本的大纲
    ↓
用户可以对比不同版本
    ↓
回滚到历史版本
```

---

## 总结

### **核心优势**

1. **逆向提取**：从内容到大纲，而非从大纲到内容
2. **符合模板**：输出符合 `OutlineStructure` 格式
3. **多层次分析**：章节 → 卷 → 作品
4. **智能聚合**：使用 LLM 理解情节发展
5. **增量更新**：只更新变更部分，成本优化

### **适用场景**

- ✅ 导入小说后快速生成大纲
- ✅ 写作过程中实时更新大纲
- ✅ 单章节快速预览
- ✅ 大纲与内容同步

### **技术亮点**

- ✅ LLM 驱动的语义理解
- ✅ 结构化输出
- ✅ 降级方案
- ✅ 成本优化
- ✅ 与现有系统无缝集成

**这是真正的智能大纲提取系统！** 🎉
