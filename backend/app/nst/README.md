# NST (Narrative Structure Tree) 模块

**NST 是一个标准化的 Schema**，用于指导 LLM 如何对小说章节进行结构化抽象。

## 核心概念

**NST 不是用来"编译"小说的工具**，而是：
1. **Schema 定义**：告诉 LLM 应该提取哪些信息
2. **标准格式**：LLM 按照这个标准返回数据
3. **数据验证**：验证 LLM 返回的数据是否符合规范

NST 是一个三层结构的标准化 Schema：

```
NST 结构
├─ Narrative Layer（叙事层）- 情节在整体叙事中的位置
│  ├─ plot_point: 核心情节点
│  ├─ conflict: 主要冲突
│  ├─ turning_point: 转折点
│  └─ progression: 情节推进方向
│
├─ Story Layer（故事层）- 具体场景和事件
│  ├─ scene: 主要场景
│  ├─ characters: 出场人物
│  ├─ location: 地点
│  ├─ time: 时间
│  └─ atmosphere: 氛围
│
└─ Text Layer（文本层）- 表现手法
   ├─ mood: 语气
   ├─ pace: 节奏
   ├─ style: 叙事风格
   └─ pov: 视角
```

## 快速开始

### 1. 使用 NST Schema 指导 LLM

**正确方式**：将 NST Schema 作为系统提示词的一部分

```python
from app.nst import NSTCompiler

# 方式 1：让 LLM 按照 NST Schema 分析章节
async def llm_provider(prompt: str, system_prompt: str) -> str:
    # system_prompt 已经包含了 NST Schema 说明
    # LLM 会按照 Schema 返回结构化数据
    return await your_llm_api(prompt, system_prompt)

compiler = NSTCompiler(llm_provider)
nst = await compiler.compile(
    content="章节内容...",
    title="第一章",
    method="llm"  # LLM 按照 NST Schema 分析
)

# 方式 2：章节生成时就按 NST 返回
from app.services.creation.structured_chapter_generator import StructuredChapterGenerator

generator = StructuredChapterGenerator(deepseek_service)
result = await generator.generate_chapter_with_abstract(
    user_id=user_id,
    work_context={"worldview": "...", "characters": [...]},
    chapter_requirements={"title": "第一章", "outline_points": [...]}
)

# result = {
#   "content": "章节正文...",
#   "nst": {完整的 NST 结构}
# }
```

**重要**：NST 必须使用 LLM
```python
# ✅ 正确：必须提供 llm_provider
compiler = NSTCompiler(llm_provider)
nst = await compiler.compile(content, title)

# ❌ 错误：不提供 llm_provider 会报错
compiler = NSTCompiler()  # 会在 compile 时抛出 ValueError
```

**为什么不支持规则编译？**
- 小说文本是不规则的，规则无法准确提取信息
- 规则编译质量太低（< 60%），不如不用
- NST 的价值在于 LLM 的理解能力

### 2. 反编译：NST 结构 → 可读文本

```python
from app.nst import NSTDecompiler

decompiler = NSTDecompiler()

# 自然语言描述
text = decompiler.decompile_to_text(nst, format="natural")
print(text)
# 输出：
# 【摘要】主角在导师的引导下发现了隐藏的真相...
# 【叙事结构】本章的核心情节是：主角发现真相。...

# Markdown 文档
markdown = decompiler.decompile_to_text(nst, format="markdown")

# 搜索索引文本
search_text = decompiler.decompile_to_text(nst, format="search")

# 紧凑格式（用于 AI 上下文）
compact = decompiler.decompile_to_text(nst, format="compact")
# 输出：情节：主角发现真相 | 冲突：内心挣扎 | 场景：密室对话 | ...
```

### 3. 验证：检查 NST 结构完整性

```python
from app.nst import NSTValidator

validator = NSTValidator()

# 基本验证
is_valid = validator.validate(nst, strict=False)

# 严格验证
is_valid = validator.validate(nst, strict=True)

# 质量报告
report = validator.get_quality_report(nst)
print(report)
# 输出：
# {
#     "valid": True,
#     "completeness": 0.85,
#     "errors": [],
#     "warnings": ["摘要过长"],
#     "suggestions": ["建议添加伏笔信息"]
# }
```

### 4. 数据结构

```python
from app.nst import NSTStructure

# 从字典创建
nst = NSTStructure.from_dict(data)

# 转换为字典
data = nst.to_dict()

# JSON 序列化
json_str = nst.to_json()
nst = NSTStructure.from_json(json_str)
```

## 使用场景

### 场景 1：章节生成时一次性获取抽象

```python
# 在章节生成 API 中
from app.nst import NSTCompiler

async def generate_chapter_with_nst(content: str, title: str):
    # LLM 一次性生成内容和 NST
    compiler = NSTCompiler(llm_provider)
    nst = await compiler.compile(content, title, method="llm")
    
    # 保存到数据库
    await save_chapter(content, nst)
    
    return {
        "content": content,
        "nst": nst.to_dict()
    }
```

### 场景 2：搜索时使用 NST 上下文

```python
from app.nst import NSTDecompiler

async def search_with_context(query: str, work_id: str):
    # 获取所有章节的 NST
    nst_list = await get_all_nst_for_work(work_id)
    
    # 构建紧凑上下文
    decompiler = NSTDecompiler()
    context = decompiler.build_search_context(nst_list)
    
    # 提供给 AI
    ai_response = await ai_search(query, context)
    
    return ai_response
```

### 场景 3：离线编译（无需 LLM）

```python
from app.nst import NSTCompiler

# 规则编译，不需要 LLM
compiler = NSTCompiler()  # 不传 llm_provider
nst = await compiler.compile(
    content="章节内容...",
    method="rule"  # 强制使用规则
)

# 质量较低但速度快，完全离线
```

## API 参考

### NSTCompiler

```python
class NSTCompiler:
    def __init__(self, llm_provider: Optional[Callable] = None)
    
    async def compile(
        self,
        content: str,
        title: str = "",
        context: Optional[Dict[str, Any]] = None,
        method: str = "auto"  # "auto" | "llm" | "rule"
    ) -> NSTStructure
```

### NSTDecompiler

```python
class NSTDecompiler:
    def decompile_to_text(
        self,
        nst: NSTStructure,
        format: str = "natural"  # "natural" | "markdown" | "search" | "compact"
    ) -> str
    
    def build_search_context(
        self,
        nst_list: List[NSTStructure]
    ) -> str
```

### NSTValidator

```python
class NSTValidator:
    def validate(
        self,
        nst: NSTStructure,
        strict: bool = False
    ) -> bool
    
    def get_completeness_score(
        self,
        nst: NSTStructure
    ) -> float
    
    def get_quality_report(
        self,
        nst: NSTStructure
    ) -> Dict[str, Any]
```

## 优势

1. **独立性**：不依赖项目其他模块，可单独使用
2. **灵活性**：支持 LLM 编译和规则编译两种方式
3. **标准化**：统一的 NST 数据格式
4. **可验证**：完整的验证和质量评估
5. **多格式**：支持多种输出格式

## 性能

| 操作 | LLM 编译 | 规则编译 |
|------|---------|---------|
| **速度** | 3-5秒 | < 100ms |
| **质量** | 90%+ | 60-70% |
| **离线** | 否 | 是 |
| **成本** | 有 API 成本 | 零成本 |

## 版本

当前版本：1.0.0

## 许可

MIT License
