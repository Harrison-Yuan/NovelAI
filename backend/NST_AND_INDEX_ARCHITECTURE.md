# NST 抽象与索引架构全面解析

## 📋 目录

1. [NST 抽象系统](#nst-抽象系统)
2. [索引架构](#索引架构)
3. [数据流转](#数据流转)
4. [核心组件](#核心组件)
5. [使用场景](#使用场景)

---

## 🎯 NST 抽象系统

### 1.1 什么是 NST

**NST (Narrative Structure Tree)** 是一个标准化的三层结构 Schema，用于指导 LLM 对小说章节进行关键数据抽象和解读。

**核心定位**：
- ✅ **Schema 定义**：告诉 LLM 应该提取哪些信息
- ✅ **标准格式**：LLM 按照这个标准返回数据
- ✅ **数据验证**：验证 LLM 返回的数据是否符合规范
- ❌ **不是解析工具**：NST 本身不做任何解析或代码处理
- ❌ **不是编译工具**：不是用来"编译"或"处理"小说的工具

**重要理解**：
- **NST 是规范**：告诉 LLM "你应该提取这些字段"
- **LLM 是执行者**：按照 NST Schema 进行关键数据抽象和解读
- **NST 不处理文章**：它只是告诉 LLM 如何理解和提取信息

### 1.2 NST 三层结构

```
NST 结构
├─ Narrative Layer（叙事层）- 情节在整体叙事中的位置
│  ├─ plot_point: 核心情节点
│  ├─ conflict: 主要冲突
│  ├─ turning_point: 转折点（可选）
│  ├─ progression: 情节推进方向
│  └─ stakes: 利害关系/赌注（可选）
│
├─ Story Layer（故事层）- 具体场景和事件
│  ├─ scene: 主要场景描述
│  ├─ characters: 出场人物列表
│  ├─ location: 地点
│  ├─ time: 时间
│  ├─ atmosphere: 氛围
│  └─ props: 重要道具（可选）
│
└─ Text Layer（文本层）- 表现手法
   ├─ mood: 语气（枚举：紧张/轻松/悲伤/欢乐/神秘/浪漫/恐怖/史诗）
   ├─ pace: 节奏（枚举：快速/中等/缓慢）
   ├─ style: 叙事风格（枚举：对话为主/描写为主/动作为主/内心独白为主/混合）
   ├─ pov: 视角（枚举：第一人称/第三人称限知/第三人称全知/第二人称）
   ├─ techniques: 写作技巧（可选）
   ├─ dialogue_count: 对话数量
   └─ scene_count: 场景数量
```

### 1.3 关键元素（Key Elements）

用于搜索和索引的核心信息：

```python
KeyElements:
  - characters: List[str]      # 主要人物
  - locations: List[str]       # 主要地点
  - events: List[str]          # 关键事件
  - emotions: List[str]        # 主要情感
  - objects: List[str]         # 重要物品
  - foreshadowing: List[str]   # 伏笔
  - themes: List[str]          # 主题
```

### 1.4 知识图谱（Knowledge Graph）

NST 还包含知识图谱信息：

```python
- entities: List[Entity]      # 实体（人物、地点、物品等）
- relations: List[Relation]    # 关系（遇见、冲突、合作等）
- events: List[Event]          # 事件（包含参与者、地点、重要性等）
```

### 1.5 NST 数据结构

**完整 NST 结构** (`NSTStructure`):

```python
{
    # 三层结构
    "narrative_layer": NarrativeLayer,
    "story_layer": StoryLayer,
    "text_layer": TextLayer,
    
    # 关键元素
    "key_elements": KeyElements,
    
    # 知识图谱
    "entities": List[Entity],
    "relations": List[Relation],
    "events": List[Event],
    
    # 元信息
    "summary": str,              # 章节摘要（100字以内）
    "keywords": List[str],       # 关键词（3-5个）
    
    # 质量标记
    "version": str,              # NST 版本
    "source": str,               # 生成来源：llm/rule/manual
    "confidence": float          # 置信度（0-1）
}
```

---

## 🔧 索引架构

### 2.1 索引系统层次

```
索引系统
├─ 统一抽象索引中枢 (UnifiedAbstractIndex) - 统一使用 NST
│  ├─ 使用 NST + LLM 进行章节分析
│  ├─ 统一索引数据存储
│  └─ 为各功能模块提供数据访问接口
│
├─ NST 统一索引服务 (NSTUnifiedIndex)
│  ├─ 使用 NST + LLM 进行索引
│  ├─ 存储 NST 结构到 Faiss
│  └─ 提供 NST 查询接口
│
├─ NST 索引管理器 (NSTIndexManager)
│  ├─ 处理结构化抽象的存储和检索
│  └─ 构建搜索上下文
│
└─ Faiss 本地搜索 (FaissLocalSearch)
   ├─ 向量索引存储
   ├─ SQLite 元数据存储
   └─ 混合搜索（BM25 + 向量）
```

**重要说明**：
- ✅ `UnifiedAbstractIndex` 已完全迁移到 NST 系统
- ❌ 不再兼容旧系统（ChapterAnalyzer）
- ✅ 统一使用 NST + LLM 进行章节抽象分析

### 2.2 存储架构

**Faiss 索引**：
- **算法**：HNSW (Hierarchical Navigable Small World)
- **维度**：1536（OpenAI embedding）
- **存储**：本地文件系统（`~/.novelai/faiss_index/`）

**SQLite 数据库**：
- **表名**：`vector_entries`
- **字段**：
  - `chapter_id`: 章节ID
  - `work_id`: 作品ID
  - `user_id`: 用户ID
  - `content`: 章节内容
  - `content_hash`: 内容哈希（用于增量更新）
  - `vector_id`: Faiss 向量ID
  - `metadata`: JSON 格式的元数据（包含 NST）
  - `created_at`, `updated_at`: 时间戳

**元数据结构** (`metadata`):

```python
{
    # 基础信息
    "chapter_id": str,
    "work_id": str,
    "user_id": int,
    "title": str,
    "word_count": int,
    "updated_at": str,
    
    # 分析数据（包含 NST）
    "analysis": {
        # 兼容旧格式
        "summary": str,
        "characters": List[str],
        "locations": List[str],
        "events": List[str],
        "keywords": List[str],
        "dialogue_count": int,
        "scene_count": int,
        "content_type": str,
        
        # NST 增强数据
        "nst": {
            "narrative_layer": {...},
            "story_layer": {...},
            "text_layer": {...},
            "key_elements": {...}
        },
        
        # 元信息
        "nst_version": str,
        "nst_source": str,
        "nst_confidence": float
    },
    
    # 知识图谱
    "entities": List[Dict],
    "relations": List[Dict],
    "kg_events": List[Dict],
    
    # 快速访问字段
    "characters": List[str],
    "locations": List[str],
    "events": List[str],
    "keywords": List[str],
    "mood": str,
    "content_type": str
}
```

### 2.3 索引流程

#### 2.3.1 章节索引流程

```
章节内容保存
    ↓
触发索引（异步）
    ↓
UnifiedAbstractIndex（统一使用 NST Schema）
    ↓
NSTCompiler（将 NST Schema 作为系统提示词）
    ↓
LLM 按照 NST Schema 提取关键信息
    ↓
生成 NSTStructure（LLM 提取的结果）
    ↓
adapt_nst_to_index 适配
    ↓
FaissIndexAdapter 构建 metadata
    ↓
存储到 Faiss + SQLite
```

**重要说明**：
- **NST 是 Schema/规范**：告诉 LLM 应该提取哪些信息
- **LLM 是执行者**：按照 NST Schema 进行关键数据抽象和解读
- **NST 本身不做解析**：它只是指导 LLM 如何理解和提取信息
- ✅ 统一使用 NST Schema 指导 LLM，不再有旧系统兼容
- ✅ 所有索引都通过 LLM + NST Schema 进行
- ✅ 保持数据格式统一和高质量

#### 2.3.2 智能更新策略

系统使用 `SmartIndexUpdater` 进行智能判断：

```python
# 检查是否需要重新索引
should_reindex, strategy, change_info = smart_updater.should_reindex(
    old_content,      # 旧内容
    new_content,      # 新内容
    old_abstract      # 旧抽象数据
)

# 策略类型：
# - "skip": 跳过（内容未变化或变化很小）
# - "incremental": 增量更新（部分字段更新）
# - "full": 完全重新索引（内容大幅变化）
```

---

## 🔄 数据流转

### 3.1 章节生成 → 索引

```python
# 1. 章节生成（LLM 按照 NST Schema 提取关键信息）
from app.services.creation.structured_chapter_generator import StructuredChapterGenerator

generator = StructuredChapterGenerator(llm_provider)
result = await generator.generate_chapter_with_abstract(...)

# result = {
#     "content": "章节正文...",
#     "nst": NSTStructure  # LLM 按照 NST Schema 提取的关键信息
# }

# 2. 保存章节
chapter.content = result["content"]
db.commit()

# 3. 索引章节（使用 LLM 已提取的 NST 数据）
from app.services.core.nst_unified_index import get_nst_unified_index

nst_index = await get_nst_unified_index()
await nst_index.index_chapter_with_nst(
    chapter_id=chapter.id,
    work_id=work.id,
    user_id=user.id,
    title=chapter.title,
    content=chapter.content,
    word_count=len(chapter.content),
    nst=result["nst"]  # 使用 LLM 已提取的 NST 数据，避免二次调用
)
```

### 3.2 章节更新 → 重新索引

```python
# 1. 章节内容更新
chapter.content = new_content
db.commit()

# 2. 触发重新索引（LLM 按照 NST Schema 提取关键信息）
from app.services.core.unified_abstract_index import get_unified_abstract_index

unified_index = await get_unified_abstract_index()
await unified_index.index_chapter(
    chapter_id=chapter.id,
    work_id=work.id,
    user_id=user.id,
    title=chapter.title,
    content=chapter.content,
    word_count=len(chapter.content),
    force_reindex=False  # 智能判断是否需要重新索引
)
# LLM 会按照 NST Schema 提取关键信息
```

### 3.3 查询 NST 数据

```python
# 方式1：从 NSTUnifiedIndex 获取
from app.services.core.nst_unified_index import get_nst_unified_index

nst_index = await get_nst_unified_index()
nst = await nst_index.get_chapter_nst(chapter_id, user_id)

# 方式2：从章节内容工具获取（已集成）
from app.novel_tools.chapter_tools import get_chapter_content_tool

result = await get_chapter_content_tool(
    work_id=work_id,
    chapter_id=chapter_id,
    db=db,
    user=user
)

# result.data 包含 nst_abstract 字段
nst_abstract = result.data.get("nst_abstract")
```

---

## 🧩 核心组件

### 4.1 NST 模块 (`app/nst/`)

#### 4.1.1 NSTCompiler（NST Schema 指导器）

**功能**：使用 NST Schema 指导 LLM 提取章节关键信息

**重要理解**：
- NSTCompiler 不是"编译器"，而是将 NST Schema 作为系统提示词
- LLM 按照 NST Schema 进行关键数据抽象和解读
- NST 本身不做任何解析或代码处理

```python
from app.nst import NSTCompiler

compiler = NSTCompiler(llm_provider)  # 必须提供 LLM provider
nst = await compiler.compile(
    content="章节内容...",
    title="第一章",
    context={"work_name": "...", "genre": "..."}  # 可选上下文
)
```

**工作流程**：
1. 构建系统提示词（包含 NST Schema 说明，告诉 LLM 应该提取哪些信息）
2. 构建用户提示词（章节内容 + 上下文）
3. 调用 LLM，LLM 按照 NST Schema 提取关键信息
4. 解析 LLM 返回的 JSON 响应
5. 验证并返回 NSTStructure（LLM 提取的结果）

#### 4.1.2 NSTDecompiler（反编译器）

**功能**：将 NST 结构反编译为可读文本

```python
from app.nst import NSTDecompiler

decompiler = NSTDecompiler()

# 自然语言描述
text = decompiler.decompile_to_text(nst, format="natural")

# Markdown 文档
markdown = decompiler.decompile_to_text(nst, format="markdown")

# 搜索索引文本
search_text = decompiler.decompile_to_text(nst, format="search")

# 紧凑格式（用于 AI 上下文）
compact = decompiler.decompile_to_text(nst, format="compact")
# 输出：情节：主角发现真相 | 冲突：内心挣扎 | 场景：密室对话 | ...
```

#### 4.1.3 NSTValidator（验证器）

**功能**：验证 NST 结构完整性和质量

```python
from app.nst import NSTValidator

validator = NSTValidator()

# 基本验证
is_valid = validator.validate(nst, strict=False)

# 严格验证
is_valid = validator.validate(nst, strict=True)

# 质量报告
report = validator.get_quality_report(nst)
```

#### 4.1.4 适配器（Adapters）

**ProjectIndexAdapter**：将 NST 转换为项目索引格式

```python
from app.nst import ProjectIndexAdapter

# 转换为 ChapterAnalyzer 格式（兼容旧系统）
analyzer_format = ProjectIndexAdapter.to_chapter_analyzer_format(nst)

# 转换为统一索引格式
unified_format = ProjectIndexAdapter.to_unified_index_format(nst)

# 转换为搜索元数据格式
search_metadata = ProjectIndexAdapter.to_search_metadata(nst)

# 转换为 Agent 工具格式
agent_format = ProjectIndexAdapter.to_agent_tool_format(nst)
```

**FaissIndexAdapter**：构建 Faiss 索引的 metadata

```python
from app.nst import FaissIndexAdapter

metadata = FaissIndexAdapter.build_metadata(
    nst=nst,
    chapter_id=chapter_id,
    work_id=work_id,
    user_id=user_id,
    title=title,
    word_count=word_count
)
```

### 4.2 索引服务模块 (`app/services/core/`)

#### 4.2.1 UnifiedAbstractIndex（统一抽象索引中枢）

**功能**：
- 使用 LLM 按照 NST Schema 提取章节关键信息
- 统一索引数据存储
- 为各功能模块提供数据访问接口

**重要理解**：
- **NST 是 Schema/规范**：告诉 LLM 应该提取哪些信息
- **LLM 是执行者**：按照 NST Schema 进行关键数据抽象和解读
- **NST 本身不做解析**：它只是指导 LLM 如何理解和提取信息

**特点**：
- ✅ **统一使用 NST Schema 指导 LLM**（不再兼容旧系统）
- ✅ 支持智能更新（SmartIndexUpdater）
- ✅ 提供多种数据访问接口
- ✅ 自动创建默认 LLM provider（DeepSeek）

**主要方法**：
```python
# 索引章节（使用 LLM + NST Schema）
await unified_index.index_chapter(
    chapter_id=chapter_id,
    work_id=work_id,
    user_id=user_id,
    title=title,
    content=content,
    word_count=word_count,
    force_reindex=False,
    context=None,  # 可选上下文
    llm_provider=None  # 可选，不提供则使用默认
)
# LLM 会按照 NST Schema 提取关键信息，返回 NSTStructure
```

#### 4.2.2 NSTUnifiedIndex（NST 统一索引服务）

**功能**：
- 使用 NST + LLM 进行索引
- 存储 NST 结构到 Faiss
- 提供 NST 查询接口

**主要方法**：
```python
# 索引章节（使用 LLM + NST Schema）
await nst_index.index_chapter(
    chapter_id, work_id, user_id, title, content, word_count, context
)

# 使用预生成的 NST 直接索引（跳过 LLM 抽象）
await nst_index.index_chapter_with_nst(
    chapter_id, work_id, user_id, title, content, word_count, nst
)

# 获取章节的 NST 结构
nst = await nst_index.get_chapter_nst(chapter_id, user_id)

# 获取作品所有章节的 NST 列表
nst_list = await nst_index.get_work_nst_list(work_id, user_id)
```

#### 4.2.3 NSTIndexManager（NST 索引管理器）

**功能**：
- 处理结构化抽象的存储和检索
- 构建搜索上下文

**主要方法**：
```python
# 保存结构化抽象到索引
await manager.save_structured_abstract(
    chapter_id, work_id, user_id, title, content, abstract, word_count
)

# 获取章节的 NST 抽象
abstract = await manager.get_nst_abstract(chapter_id, user_id)

# 从 NST 抽象构建搜索上下文
context = manager.build_search_context_from_nst(nst_abstracts)
```

### 4.3 搜索服务模块 (`app/services/search/`)

#### 4.3.1 FaissLocalSearch（Faiss 本地搜索）

**功能**：
- 向量索引存储（HNSW 算法）
- SQLite 元数据存储
- 混合搜索（BM25 + 向量）

**主要方法**：
```python
# 添加或更新内容
await faiss_search.add_or_update_content(
    chapter_id=chapter_id,
    work_id=work_id,
    user_id=user_id,
    content=content,
    metadata=metadata
)

# 搜索相似内容
results = await faiss_search.search_similar(
    query=query,
    work_id=work_id,
    user_id=user_id,
    limit=10,
    score_threshold=0.3
)
```

#### 4.3.2 CursorLikeIndexer（类似 Cursor 的索引器）

**功能**：
- 轻量级索引系统
- 本地优先，不依赖 Redis
- 增量索引算法
- 智能预测和预加载

**特点**：
- 使用 Merkle Tree 检测变更
- 定期同步（每10分钟）
- 用户查询模式学习
- 空闲时间优化

---

## 🎬 使用场景

### 5.1 场景1：章节生成时一次性获取抽象

```python
from app.nst import NSTCompiler
from app.services.core.nst_unified_index import get_nst_unified_index

# 1. 生成章节内容
content = await generate_chapter_content(...)

# 2. 编译 NST
compiler = NSTCompiler(llm_provider)
nst = await compiler.compile(
    content=content,
    title=chapter.title,
    context={"work_name": work.name, "genre": work.genre}
)

# 3. 保存章节
chapter.content = content
db.commit()

# 4. 索引章节（使用预生成的 NST）
nst_index = await get_nst_unified_index()
await nst_index.index_chapter_with_nst(
    chapter_id=chapter.id,
    work_id=work.id,
    user_id=user.id,
    title=chapter.title,
    content=content,
    word_count=len(content),
    nst=nst  # 使用预生成的 NST，避免二次调用 LLM
)
```

### 5.2 场景2：搜索时使用 NST 上下文

```python
from app.nst import NSTDecompiler
from app.services.core.nst_unified_index import get_nst_unified_index

async def search_with_nst_context(query: str, work_id: str, user_id: int):
    # 1. 获取所有章节的 NST
    nst_index = await get_nst_unified_index()
    nst_list = await nst_index.get_work_nst_list(work_id, user_id)
    
    # 2. 构建紧凑上下文
    decompiler = NSTDecompiler()
    context = decompiler.build_search_context(nst_list)
    
    # 3. 提供给 AI
    prompt = f"""
    作品上下文：
    {context}
    
    用户查询：{query}
    
    请根据上下文回答用户的问题。
    """
    
    return await llm_search(prompt)
```

### 5.3 场景3：Agent 工具查询章节信息

```python
# 在 get_chapter_content_tool 中已集成
from app.novel_tools.chapter_tools import get_chapter_content_tool

result = await get_chapter_content_tool(
    work_id=work_id,
    chapter_id=chapter_id,
    db=db,
    user=user
)

# result.data 包含：
# {
#     "chapter_id": "...",
#     "title": "...",
#     "content": "...",
#     "nst_abstract": {  # NST 抽象数据
#         "plot_point": "...",
#         "conflict": "...",
#         "scene": "...",
#         "characters": [...],
#         "location": "...",
#         "events": [...],
#         "emotions": [...],
#         "summary": "...",
#         "keywords": [...]
#     }
# }
```

### 5.4 场景4：章节内容更新后重新索引

```python
# 章节内容更新
chapter.content = new_content
db.commit()

# 触发重新索引（智能判断是否需要）
from app.services.core.unified_abstract_index import get_unified_abstract_index

unified_index = await get_unified_abstract_index()
result = await unified_index.index_chapter(
    chapter_id=chapter.id,
    work_id=work.id,
    user_id=user.id,
    title=chapter.title,
    content=chapter.content,
    word_count=len(chapter.content),
    force_reindex=False  # 智能判断
)

# result 可能包含：
# {
#     "success": True,
#     "skipped": True,  # 如果内容未变化
#     "reason": "内容未变化，跳过索引"
# }
# 或
# {
#     "success": True,
#     "reindexed": True,  # 如果重新索引
#     "abstract_data": {...}
# }
```

---

## 📊 数据映射关系

### NST 字段 → 索引字段映射

| 索引需求字段 | NST 来源 | 映射路径 |
|------------|---------|---------|
| summary | NSTStructure | `nst.summary` |
| characters | KeyElements | `nst.key_elements.characters` |
| locations | KeyElements | `nst.key_elements.locations` |
| events | KeyElements | `nst.key_elements.events` |
| keywords | NSTStructure | `nst.keywords` |
| dialogue_count | TextLayer | `nst.text_layer.dialogue_count` |
| scene_count | TextLayer | `nst.text_layer.scene_count` |
| content_type | TextLayer | `nst.text_layer.style` → 转换 |
| emotions | KeyElements | `nst.key_elements.emotions` |
| objects | KeyElements | `nst.key_elements.objects` |
| themes | KeyElements | `nst.key_elements.themes` |
| foreshadowing | KeyElements | `nst.key_elements.foreshadowing` |

### NST 额外提供的信息

| 字段 | 描述 | 用途 |
|------|------|------|
| plot_point | 核心情节点 | 情节分析、大纲生成 |
| conflict | 主要冲突 | 冲突系统、剧情张力 |
| turning_point | 转折点 | 情节结构分析 |
| progression | 推进方向 | 情节发展预测 |
| scene | 场景描述 | 场景连贯性检查 |
| atmosphere | 氛围 | 情绪连贯性 |
| mood | 语气 | 风格一致性 |
| pace | 节奏 | 节奏控制 |
| pov | 视角 | 视角一致性检查 |

---

## 🔍 关键设计决策

### 1. 为什么 NST 必须使用 LLM？

- **NST 是 Schema/规范**：告诉 LLM 应该提取哪些信息
- **LLM 是执行者**：按照 NST Schema 进行关键数据抽象和解读
- **小说文本不规则**：规则无法准确提取信息
- **规则提取质量低**：准确度 < 60%，不如不用
- **NST 的价值在于 LLM 的理解能力**：准确度 90%+
- **NST 本身不做解析**：它只是指导 LLM 如何理解和提取信息

### 2. 为什么 UnifiedAbstractIndex 统一使用 NST？

- **简化架构**：移除旧系统兼容，降低维护成本
- **统一标准**：所有索引都使用 NST，保证数据一致性
- **高质量**：NST + LLM 提供 90%+ 准确度
- **智能更新**：避免不必要的重新索引

### 3. 为什么使用 HNSW 算法？

- **性能**：查询速度快，适合实时搜索
- **内存效率**：相比暴力搜索，内存占用更合理
- **类似 Cursor**：参考 Cursor 的索引策略

### 4. 为什么使用 SQLite + Faiss 双存储？

- **Faiss**：向量搜索（语义相似度）
- **SQLite**：元数据存储（结构化查询）
- **混合搜索**：BM25（关键词）+ 向量（语义）

---

## 🚀 性能指标

| 操作 | LLM 编译 | 规则编译（已移除） |
|------|---------|------------------|
| **速度** | 3-5秒 | < 100ms |
| **质量** | 90%+ | 60-70% |
| **离线** | 否 | 是 |
| **成本** | 有 API 成本 | 零成本 |

**建议**：
- ✅ 新章节生成：使用 NST (LLM)
- ✅ 章节更新：智能判断是否需要重新索引
- ✅ 搜索查询：使用 NST 上下文提升准确性

---

## 📝 总结

### NST 抽象系统优势

1. **完全兼容**：支持所有现有索引字段
2. **信息更丰富**：三层结构化分析，情节、场景、风格全覆盖
3. **质量更高**：LLM 生成，准确度 90%+
4. **可扩展**：独立模块，易于维护和扩展

### 索引架构优势

1. **统一抽象**：一次分析，多处使用
2. **智能更新**：避免不必要的重新索引
3. **混合搜索**：BM25 + 向量，兼顾关键词和语义
4. **本地优先**：不依赖外部服务，响应快速

### 最佳实践

1. **章节生成时**：一次性获取 NST，避免二次调用 LLM
2. **章节更新时**：使用智能更新策略，避免全量重新索引
3. **搜索查询时**：使用 NST 上下文，提升 AI 理解准确性
4. **Agent 工具**：直接使用 NST 抽象数据，无需重新分析

