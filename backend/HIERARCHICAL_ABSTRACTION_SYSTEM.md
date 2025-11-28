# 分层抽象索引系统设计方案

## 🎯 核心理念

**从具体到抽象的分层索引**：
```
章节（具体内容）
    ↓ 抽象提取
卷级摘要（卷的核心）
    ↓ 聚合抽象
作品级摘要（整体概要）
    ↓ 结构化抽象
情节进展索引（开端/发展/高潮/结局）
    ↓ 全局抽象
全文抽象索引（创作上下文）
```

**创作时使用**：
```
全文抽象（知道整体） + 当前位置（知道进度） + 局部细节（知道前文）
    ↓
生成新内容（符合全局，承接前文）
```

---

## 🏗️ 分层抽象架构

### **L1: 章节级抽象**
```
章节内容（5000字）
    ↓ LLM提取
章节抽象（300字）
├─ 核心情节：本章发生了什么
├─ 角色动作：角色做了什么
├─ 矛盾推进：矛盾如何发展
├─ 情感基调：本章的情感氛围
└─ 承上启下：与前后章的关系
```

**示例**：
```json
{
  "chapter_number": 5,
  "abstract": {
    "core_plot": "李墨在师父指导下突破境界，领悟剑意",
    "character_actions": {
      "李墨": "闭关修炼，突破境界",
      "师父": "传授心法，点拨关键"
    },
    "conflict_progress": {
      "师徒矛盾": "缓和（师父展现关怀）"
    },
    "emotional_tone": "紧张、兴奋、感动",
    "connection": {
      "from_previous": "承接第4章的挫折",
      "to_next": "为第6章的试炼做准备"
    }
  }
}
```

---

### **L2: 卷级抽象**
```
卷内所有章节抽象
    ↓ LLM聚合
卷级抽象（800字）
├─ 卷主题：这一卷讲什么
├─ 主要情节线：核心故事线发展
├─ 角色成长：角色在本卷的变化
├─ 矛盾演变：矛盾的起承转合
├─ 关键转折：本卷的重要节点
└─ 卷的作用：在全书中的位置
```

**示例**：
```json
{
  "volume_number": 1,
  "title": "初入江湖",
  "chapters": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
  "abstract": {
    "theme": "少年初入江湖，经历挫折与成长",
    "main_storyline": "李墨离开师门 → 遭遇危机 → 获得奇遇 → 实力提升",
    "character_growth": {
      "李墨": "从懵懂少年成长为初窥门径的修炼者"
    },
    "conflict_evolution": {
      "师徒矛盾": "埋下 → 初现 → 缓和",
      "外部危机": "引入 → 激化 → 暂时解决"
    },
    "key_turning_points": [
      "第3章：李墨离开师门",
      "第7章：获得神秘传承"
    ],
    "role_in_story": "开端期，建立世界观和角色基础"
  }
}
```

---

### **L3: 作品级抽象**
```
所有卷级抽象
    ↓ LLM整合
作品级抽象（1500字）
├─ 整体概要：全书讲什么
├─ 核心主题：作品的核心思想
├─ 主要角色：角色及其弧光
├─ 主要矛盾：矛盾体系全貌
├─ 世界观：设定和规则
└─ 叙事结构：整体结构
```

**示例**：
```json
{
  "work_id": "work_123",
  "title": "剑道至尊",
  "abstract": {
    "overall_summary": "少年李墨从平凡修炼者成长为剑道至尊的传奇故事",
    "core_themes": ["成长", "坚持", "师徒情"],
    "main_characters": {
      "李墨": {
        "role": "主角",
        "arc": "懵懂少年 → 剑道天才 → 至尊强者",
        "key_traits": ["坚韧", "天赋", "重情"]
      },
      "师父": {
        "role": "导师",
        "arc": "严厉师父 → 慈父形象 → 牺牲",
        "key_traits": ["严格", "智慧", "牺牲"]
      }
    },
    "main_conflicts": {
      "内部矛盾": {
        "师徒矛盾": "贯穿全文，最终和解",
        "自我怀疑": "成长过程中的心理挣扎"
      },
      "外部矛盾": {
        "宗门危机": "主线矛盾",
        "魔道威胁": "终极矛盾"
      }
    },
    "worldbuilding": {
      "修炼体系": "炼气 → 筑基 → 金丹 → 元婴 → 化神",
      "地理设定": "东域、西荒、北疆、南海",
      "势力分布": "正道五宗、魔道三派"
    },
    "narrative_structure": "三幕式（开端/发展/高潮）"
  }
}
```

---

### **L4: 情节进展索引**
```
作品级抽象 + 章节进度
    ↓ 结构化分析
情节进展索引
├─ 开端期（1-20章）
├─ 发展期（21-60章）
├─ 高潮期（61-80章）
└─ 结局期（81-100章）
```

**示例**：
```json
{
  "plot_structure": {
    "opening": {
      "chapters": [1, 20],
      "stage": "开端期",
      "summary": "建立世界观，引入主角和主要矛盾",
      "key_events": [
        "李墨拜师",
        "初次修炼",
        "师徒矛盾埋下"
      ],
      "character_state": {
        "李墨": "懵懂少年，刚开始修炼"
      },
      "conflict_state": {
        "师徒矛盾": "埋下伏笔"
      }
    },
    "development": {
      "chapters": [21, 60],
      "stage": "发展期",
      "summary": "角色成长，矛盾激化，情节推进",
      "key_events": [
        "李墨突破境界",
        "师徒矛盾爆发",
        "外部危机出现"
      ],
      "character_state": {
        "李墨": "快速成长，面临选择"
      },
      "conflict_state": {
        "师徒矛盾": "激化",
        "外部危机": "引入并发展"
      }
    },
    "climax": {
      "chapters": [61, 80],
      "stage": "高潮期",
      "summary": "矛盾达到顶点，关键决战",
      "key_events": [
        "师徒和解",
        "终极对决",
        "师父牺牲"
      ],
      "character_state": {
        "李墨": "成熟强者，承担责任"
      },
      "conflict_state": {
        "师徒矛盾": "和解",
        "外部危机": "决战"
      }
    },
    "ending": {
      "chapters": [81, 100],
      "stage": "结局期",
      "summary": "矛盾解决，故事收尾",
      "key_events": [
        "击败魔道",
        "成为至尊",
        "传承延续"
      ],
      "character_state": {
        "李墨": "剑道至尊，完成蜕变"
      },
      "conflict_state": {
        "所有矛盾": "解决"
      }
    }
  },
  "current_position": {
    "chapter": 35,
    "stage": "发展期",
    "progress": 35,
    "stage_progress": "37.5%（发展期的15/40章）"
  }
}
```

---

### **L5: 全文抽象索引（创作上下文）**
```
情节进展索引 + 作品级抽象 + 当前位置
    ↓ 智能组合
全文抽象索引
├─ 全局概要（知道整体）
├─ 当前阶段（知道进度）
├─ 已完成部分（知道前文）
├─ 待完成部分（知道方向）
└─ 创作指引（知道要求）
```

**示例（创作第36章时）**：
```json
{
  "global_context": {
    "work_summary": "少年李墨从平凡修炼者成长为剑道至尊的传奇故事",
    "core_themes": ["成长", "坚持", "师徒情"],
    "narrative_structure": "三幕式"
  },
  "current_stage": {
    "stage": "发展期",
    "chapters": [21, 60],
    "progress": "37.5%（15/40章）",
    "stage_summary": "角色成长，矛盾激化，情节推进"
  },
  "completed_part": {
    "opening_summary": "李墨拜师学艺，初入修炼，师徒矛盾埋下",
    "development_so_far": "李墨快速成长，突破境界，师徒矛盾开始显现，外部危机引入",
    "key_events": [
      "第3章：李墨拜师",
      "第7章：初次突破",
      "第25章：师徒矛盾初现",
      "第30章：外部危机引入"
    ],
    "character_state": {
      "李墨": "已突破至筑基期，正在快速成长",
      "师父": "对李墨的态度开始软化"
    },
    "conflict_state": {
      "师徒矛盾": "已显现，尚未激化",
      "外部危机": "已引入，正在发展"
    }
  },
  "upcoming_part": {
    "development_remaining": "师徒矛盾将激化，外部危机将加剧",
    "key_events_to_come": [
      "师徒矛盾爆发",
      "李墨面临重大选择",
      "外部危机威胁宗门"
    ],
    "target_state": {
      "李墨": "将成长为金丹期修炼者",
      "师徒矛盾": "将在高潮期和解"
    }
  },
  "creation_guidance": {
    "chapter_36_position": "发展期中段",
    "should_do": [
      "继续推进李墨的成长",
      "逐步加深师徒矛盾",
      "展现外部危机的威胁"
    ],
    "should_not_do": [
      "不要让师徒矛盾立即爆发（留到后面）",
      "不要让李墨成长过快（保持节奏）",
      "不要解决外部危机（留到高潮期）"
    ],
    "tone": "紧张、成长、矛盾积累",
    "pacing": "中速推进，为后续爆发蓄力"
  }
}
```

---

## 🔄 抽象提取流程

### **阶段1：章节保存时提取章节抽象**

```python
async def extract_chapter_abstract(chapter: Chapter) -> ChapterAbstract:
    """
    从章节内容提取抽象
    
    LLM Prompt:
    - 核心情节（100字）
    - 角色动作（每个角色50字）
    - 矛盾推进（每个矛盾50字）
    - 情感基调（20字）
    - 承上启下（50字）
    """
    prompt = f"""
请从以下章节中提取核心抽象信息：

章节：第{chapter.order}章 {chapter.title}
内容：{chapter.content}

请以JSON格式返回：
{{
  "core_plot": "核心情节（100字以内）",
  "character_actions": {{
    "角色名": "该角色的主要动作（50字以内）"
  }},
  "conflict_progress": {{
    "矛盾名": "矛盾如何发展（50字以内）"
  }},
  "emotional_tone": "情感基调（20字以内）",
  "connection": {{
    "from_previous": "承接前文（50字以内）",
    "to_next": "引出后文（50字以内）"
  }}
}}
"""
    
    result = await llm_service.analyze(prompt)
    
    # 存储到 chapter_abstracts 表
    return ChapterAbstract(**result)
```

---

### **阶段2：卷完成时聚合卷级抽象**

```python
async def aggregate_volume_abstract(volume: Volume) -> VolumeAbstract:
    """
    从卷内所有章节抽象聚合卷级抽象
    
    输入：卷内所有章节的抽象
    输出：卷级抽象（800字）
    """
    # 获取卷内所有章节抽象
    chapter_abstracts = db.query(ChapterAbstract).filter(
        ChapterAbstract.volume_id == volume.id
    ).all()
    
    # 构建聚合提示词
    abstracts_text = "\n\n".join([
        f"第{abs.chapter_number}章：{abs.core_plot}"
        for abs in chapter_abstracts
    ])
    
    prompt = f"""
请从以下章节抽象中聚合出卷级抽象：

卷：第{volume.order}卷 {volume.title}
章节抽象：
{abstracts_text}

请以JSON格式返回：
{{
  "theme": "卷主题（50字以内）",
  "main_storyline": "主要情节线（200字以内）",
  "character_growth": {{
    "角色名": "角色在本卷的变化（100字以内）"
  }},
  "conflict_evolution": {{
    "矛盾名": "矛盾的起承转合（100字以内）"
  }},
  "key_turning_points": ["关键转折点"],
  "role_in_story": "在全书中的位置（100字以内）"
}}
"""
    
    result = await llm_service.analyze(prompt)
    
    # 存储到 volume_abstracts 表
    return VolumeAbstract(**result)
```

---

### **阶段3：定期更新作品级抽象**

```python
async def update_work_abstract(work: Work) -> WorkAbstract:
    """
    从所有卷级抽象整合作品级抽象
    
    触发时机：
    - 每完成一卷
    - 每10章
    - 手动触发
    """
    # 获取所有卷级抽象
    volume_abstracts = db.query(VolumeAbstract).filter(
        VolumeAbstract.work_id == work.id
    ).all()
    
    # 构建整合提示词
    volumes_text = "\n\n".join([
        f"第{abs.volume_number}卷：{abs.theme}\n{abs.main_storyline}"
        for abs in volume_abstracts
    ])
    
    prompt = f"""
请从以下卷级抽象中整合出作品级抽象：

作品：{work.title}
卷级抽象：
{volumes_text}

请以JSON格式返回：
{{
  "overall_summary": "整体概要（300字以内）",
  "core_themes": ["主题1", "主题2"],
  "main_characters": {{
    "角色名": {{
      "role": "角色定位",
      "arc": "角色弧光（100字以内）",
      "key_traits": ["特质1", "特质2"]
    }}
  }},
  "main_conflicts": {{
    "内部矛盾": {{}},
    "外部矛盾": {{}}
  }},
  "worldbuilding": {{
    "修炼体系": "...",
    "地理设定": "...",
    "势力分布": "..."
  }},
  "narrative_structure": "叙事结构"
}}
"""
    
    result = await llm_service.analyze(prompt)
    
    # 存储到 work_abstracts 表
    return WorkAbstract(**result)
```

---

### **阶段4：实时生成情节进展索引**

```python
async def generate_plot_structure_index(
    work: Work,
    current_chapter: int
) -> PlotStructureIndex:
    """
    基于作品级抽象和大纲生成情节进展索引
    
    输入：
    - 作品级抽象
    - 大纲
    - 当前章节
    
    输出：
    - 开端/发展/高潮/结局的划分
    - 每个阶段的摘要
    - 当前位置
    """
    work_abstract = db.query(WorkAbstract).filter(
        WorkAbstract.work_id == work.id
    ).first()
    
    outline = db.query(Outline).filter(
        Outline.id == work.outline_template_id
    ).first()
    
    prompt = f"""
请基于作品抽象和大纲，生成情节进展索引：

作品抽象：
{work_abstract.overall_summary}

大纲：
{outline.structure}

当前章节：{current_chapter}

请将全书划分为开端/发展/高潮/结局四个阶段，并以JSON格式返回：
{{
  "plot_structure": {{
    "opening": {{
      "chapters": [起始章节, 结束章节],
      "stage": "开端期",
      "summary": "阶段摘要（200字以内）",
      "key_events": ["关键事件"],
      "character_state": {{}},
      "conflict_state": {{}}
    }},
    "development": {{}},
    "climax": {{}},
    "ending": {{}}
  }},
  "current_position": {{
    "chapter": {current_chapter},
    "stage": "当前阶段",
    "progress": "百分比",
    "stage_progress": "阶段内进度"
  }}
}}
"""
    
    result = await llm_service.analyze(prompt)
    
    return PlotStructureIndex(**result)
```

---

### **阶段5：创作时组合全文抽象索引**

```python
async def build_creation_context(
    work_id: str,
    chapter_number: int,
    user_id: int
) -> CreationContext:
    """
    创作新章节时，组合全文抽象索引
    
    输入：作品ID、章节号
    输出：创作上下文（全文抽象）
    """
    # 1. 获取作品级抽象
    work_abstract = db.query(WorkAbstract).filter(
        WorkAbstract.work_id == work_id
    ).first()
    
    # 2. 生成情节进展索引
    plot_index = await generate_plot_structure_index(
        work, chapter_number
    )
    
    # 3. 获取前3章抽象
    recent_abstracts = db.query(ChapterAbstract).filter(
        ChapterAbstract.work_id == work_id,
        ChapterAbstract.chapter_number < chapter_number
    ).order_by(ChapterAbstract.chapter_number.desc()).limit(3).all()
    
    # 4. 组合创作上下文
    context = {
        "global_context": {
            "work_summary": work_abstract.overall_summary,
            "core_themes": work_abstract.core_themes,
            "narrative_structure": work_abstract.narrative_structure
        },
        "current_stage": plot_index.current_position,
        "completed_part": {
            "opening_summary": plot_index.plot_structure['opening']['summary'],
            "development_so_far": "...",
            "key_events": [...],
            "character_state": {...},
            "conflict_state": {...}
        },
        "upcoming_part": {
            "development_remaining": "...",
            "key_events_to_come": [...],
            "target_state": {...}
        },
        "creation_guidance": {
            "chapter_position": f"{plot_index.current_position['stage']}中段",
            "should_do": [...],
            "should_not_do": [...],
            "tone": "...",
            "pacing": "..."
        }
    }
    
    return CreationContext(**context)
```

---

## 💾 数据库表设计

### **章节抽象表**
```sql
CREATE TABLE chapter_abstracts (
    id INTEGER PRIMARY KEY,
    chapter_id VARCHAR(6) UNIQUE,
    work_id VARCHAR(6),
    volume_id VARCHAR(6),
    chapter_number INTEGER,
    user_id INTEGER,
    
    -- 抽象内容
    core_plot TEXT,
    character_actions JSON,
    conflict_progress JSON,
    emotional_tone VARCHAR(100),
    connection JSON,
    
    -- 元数据
    created_at DATETIME,
    updated_at DATETIME
);
```

### **卷级抽象表**
```sql
CREATE TABLE volume_abstracts (
    id INTEGER PRIMARY KEY,
    volume_id VARCHAR(6) UNIQUE,
    work_id VARCHAR(6),
    volume_number INTEGER,
    user_id INTEGER,
    
    -- 抽象内容
    theme TEXT,
    main_storyline TEXT,
    character_growth JSON,
    conflict_evolution JSON,
    key_turning_points JSON,
    role_in_story TEXT,
    
    -- 元数据
    created_at DATETIME,
    updated_at DATETIME
);
```

### **作品级抽象表**
```sql
CREATE TABLE work_abstracts (
    id INTEGER PRIMARY KEY,
    work_id VARCHAR(6) UNIQUE,
    user_id INTEGER,
    
    -- 抽象内容
    overall_summary TEXT,
    core_themes JSON,
    main_characters JSON,
    main_conflicts JSON,
    worldbuilding JSON,
    narrative_structure VARCHAR(100),
    
    -- 元数据
    created_at DATETIME,
    updated_at DATETIME
);
```

### **情节进展索引表**
```sql
CREATE TABLE plot_structure_indexes (
    id INTEGER PRIMARY KEY,
    work_id VARCHAR(6) UNIQUE,
    user_id INTEGER,
    
    -- 情节结构
    plot_structure JSON,  -- 开端/发展/高潮/结局
    
    -- 元数据
    created_at DATETIME,
    updated_at DATETIME
);
```

---

## 📊 Token使用优化

### **创作时的Token分配**

```
总预算：120K tokens

分配：
├─ 全文抽象索引：5K (4%)  ← 核心！
│  ├─ 全局概要：1K
│  ├─ 当前阶段：1K
│  ├─ 已完成部分：1.5K
│  ├─ 待完成部分：1K
│  └─ 创作指引：0.5K
│
├─ 前3章抽象：2K (2%)
│  ├─ 第N-1章抽象：0.7K
│  ├─ 第N-2章抽象：0.7K
│  └─ 第N-3章抽象：0.6K
│
├─ 前3章完整内容：50K (42%)
│  └─ 用于承接细节
│
├─ 大纲要求：3K (2.5%)
│  └─ 本章大纲
│
└─ 其他：60K (50%)
    └─ 预留

实际使用：约60K tokens
节省：60K tokens（50%）
```

---

## 🎯 核心优势

### **1. 分层抽象**
```
章节 → 卷 → 作品 → 情节进展 → 全文抽象
具体 → 抽象 → 更抽象 → 结构化 → 创作上下文
```

### **2. 理解全文**
```
全文抽象索引包含：
✅ 整体概要（知道全书讲什么）
✅ 当前阶段（知道现在在哪）
✅ 已完成部分（知道前文做了什么）
✅ 待完成部分（知道后面要做什么）
✅ 创作指引（知道本章该怎么写）
```

### **3. 高效提取**
```
章节保存 → 提取章节抽象（300字）
卷完成 → 聚合卷级抽象（800字）
定期 → 更新作品级抽象（1500字）
创作时 → 组合全文抽象索引（5K tokens）
```

### **4. 智能指引**
```
创作指引包含：
✅ 应该做什么（推进哪些内容）
✅ 不应该做什么（避免哪些问题）
✅ 基调和节奏（如何把控）
```

---

## 🔄 完整工作流程

```
1. 章节保存
    ↓
提取章节抽象（300字）
    ↓
存储到 chapter_abstracts 表
    ↓
2. 卷完成
    ↓
聚合卷级抽象（800字）
    ↓
存储到 volume_abstracts 表
    ↓
3. 定期更新
    ↓
整合作品级抽象（1500字）
    ↓
存储到 work_abstracts 表
    ↓
4. 创作新章节
    ↓
查询全文抽象索引
├─ 作品级抽象
├─ 情节进展索引
├─ 前3章抽象
└─ 大纲要求
    ↓
组合创作上下文（5K tokens）
    ↓
生成创作提示词
    ↓
AI创作
    ↓
保存章节
    ↓
提取章节抽象
    ↓
循环
```

---

## 🎊 总结

**分层抽象索引系统**：

```
章节内容（5000字）
    ↓ 抽象
章节抽象（300字）
    ↓ 聚合
卷级抽象（800字）
    ↓ 整合
作品级抽象（1500字）
    ↓ 结构化
情节进展索引
    ↓ 组合
全文抽象索引（5K tokens）
    ↓ 创作
新章节内容
```

**核心价值**：
1. ✅ **理解全文**：通过抽象索引理解整体
2. ✅ **高效提取**：分层抽象，逐级聚合
3. ✅ **智能指引**：明确告诉AI该做什么
4. ✅ **Token优化**：只用5K tokens理解全文
5. ✅ **自动更新**：章节保存时自动提取
6. ✅ **结构清晰**：开端/发展/高潮/结局
7. ✅ **承上启下**：知道前文，知道后文

**这是真正有效的全文理解方案！** 🎉
