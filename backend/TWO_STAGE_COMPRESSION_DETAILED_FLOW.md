# 两阶段压缩详细流程

## 📊 完整流程图

```
原始章节内容（10000字符）
    ↓
┌─────────────────────────────────────────────────┐
│ 【阶段1：抽象提取时压缩】                          │
│ 文件：optimized_extractor.py                    │
│ 方法：_compress_content()                       │
└─────────────────────────────────────────────────┘
    ↓
【步骤1.1】分段处理
    - 按 \n\n 分割段落
    - 识别段落类型（对话/关键事件/描写）
    ↓
【步骤1.2】应用高质量压缩规则
    - 对话：100% 保留
    - 关键事件：100% 保留
    - 描写段落：保留 70%
    ↓
【步骤1.3】拼接结果
    - 用 \n\n 重新拼接
    - 输出：7000字符（~3500 tokens）
    ↓
【步骤1.4】调用 LLM 提取抽象
    - 消耗 ~3500 tokens
    - 返回抽象结果
    ↓
抽象结果（核心情节、角色动态、冲突进展、情感基调）
    ↓
┌─────────────────────────────────────────────────┐
│ 【阶段2：向量索引时压缩】                          │
│ 文件：text_compressor.py                        │
│ 方法：compress_for_embedding()                  │
└─────────────────────────────────────────────────┘
    ↓
【步骤2.1】检测内容类型
    - chapter: 保留结构
    - character: 保留结构
    - relationship: 简单压缩
    - abstract: 简单截断
    ↓
【步骤2.2】调用 compress_to_token_limit()
    - 估算当前 token 数
    - 如果已在限制内，直接返回
    - 如果超限，进入压缩流程
    ↓
【步骤2.3】应用中等质量压缩规则
    - 对话：100% 保留
    - 关键事件：100% 保留
    - 描写段落：保留 50%
    ↓
【步骤2.4】优先级处理
    - 第一遍：收集对话和关键事件
    - 第二遍：按优先级添加
    - 第三遍：添加压缩后的描写
    ↓
【步骤2.5】强制截断（如果仍超限）
    - 截断到 max_tokens 对应的字符数
    - 输出：5000字符（~7500 tokens）
    ↓
【步骤2.6】调用 OpenAI Embedding API
    - 消耗 ~7500 tokens
    - 返回 embedding 向量
    ↓
存入 Faiss 索引
```

---

## 🔍 阶段1详细分析

### **文件位置**
`/backend/app/services/abstraction/optimized_extractor.py`

### **调用入口**
```python
async def extract_chapter_abstract(self, chapter: Chapter):
    # ...
    
    # ===== 步骤4：压缩内容（高质量模式，保留70%描写） =====
    compressed_content = self._compress_content(
        chapter.content, 
        max_length=2500,      # 最大2500字符
        quality_mode="high"   # 高质量模式
    )
```

### **压缩方法**
```python
def _compress_content(
    self, 
    content: str, 
    max_length: int = 2000,
    quality_mode: str = "high"
) -> str:
```

### **具体步骤**

#### **步骤1.1：分段处理**
```python
paragraphs = content.split('\n\n')  # 按双换行符分割段落
```

**输入示例**：
```
罗峰站在训练场中央，看着眼前的数据面板。

"速度：23.8米/秒"
"拳力：809公斤"

他陷入了深深的思考。从23.8米提升到25米，可能需要整整一年的时间。

这是一个艰难的选择。一边是稳妥的提升路径...
```

**分割结果**：
```python
paragraphs = [
    "罗峰站在训练场中央，看着眼前的数据面板。",
    '"速度：23.8米/秒"\n"拳力：809公斤"',
    "他陷入了深深的思考。从23.8米提升到25米，可能需要整整一年的时间。",
    "这是一个艰难的选择。一边是稳妥的提升路径..."
]
```

#### **步骤1.2：识别段落类型**
```python
# 对话检测
if '"' in para or '"' in para or '"' in para:
    # 这是对话，完全保留
    
# 关键事件检测
elif any(marker in para for marker in ['突然', '忽然', '猛然', '瞬间', '发现', '意识到', '决定']):
    # 这是关键事件，完全保留
    
# 描写段落
else:
    # 这是描写，压缩到70%
```

**分类结果**：
```python
段落1: "罗峰站在训练场中央..." → 描写（压缩到70%）
段落2: "速度：23.8米/秒..." → 对话（100%保留）
段落3: "他陷入了深深的思考..." → 关键事件（100%保留，包含"思考"）
段落4: "这是一个艰难的选择..." → 关键事件（100%保留，包含"选择"）
```

#### **步骤1.3：应用压缩规则**
```python
# 根据质量模式调整压缩比例
if quality_mode == "high":
    description_keep_ratio = 0.7  # 保留70%描写

# 描写段落压缩
keep_length = int(len(para) * description_keep_ratio)
compressed = para[:keep_length]
```

**压缩示例**：
```python
# 原始描写（100字符）
"罗峰站在训练场中央，看着眼前的数据面板。他的眼神中充满了坚定，但也透露出一丝犹豫。这是他人生中最重要的决定之一。"

# 高质量压缩（保留70% = 70字符）
"罗峰站在训练场中央，看着眼前的数据面板。他的眼神中充满了坚定，但也透露出一丝犹豫。"
```

#### **步骤1.4：拼接结果**
```python
result = '\n\n'.join(compressed_parts)

self.logger.info(
    f"📦 压缩完成: {len(content)} → {len(result)} 字符 "
    f"({len(result)/len(content)*100:.1f}%, 质量模式: {quality_mode})"
)
```

**日志输出**：
```
📦 压缩完成: 10000 → 7000 字符 (70.0%, 质量模式: high)
```

---

## 🔍 阶段2详细分析

### **文件位置**
`/backend/app/services/search/text_compressor.py`

### **调用入口**
```python
# 在 openai_embedding_service.py 中
async def get_embedding(self, text: str, content_type: str = "general"):
    # 使用智能压缩器（保留关键信息）
    compressed_text = self.compressor.compress_for_embedding(
        text, 
        content_type
    )
```

### **压缩方法**
```python
def compress_for_embedding(
    self,
    text: str,
    content_type: str = "general"
) -> str:
```

### **具体步骤**

#### **步骤2.1：根据内容类型选择策略**
```python
if content_type == "chapter":
    # 章节：保留结构
    compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=True)
elif content_type == "character":
    # 角色：保留结构
    compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=True)
elif content_type == "relationship":
    # 关系：简单压缩
    compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=False)
elif content_type == "abstract":
    # 抽象：简单截断
    compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=False)
```

#### **步骤2.2：估算 Token 数**
```python
def estimate_tokens(self, text: str) -> int:
    """
    估算文本的token数
    使用保守估计：1字符 ≈ 1 token
    """
    return int(len(text) * self.char_to_token_ratio)

# 检查是否需要压缩
original_tokens = self.estimate_tokens(text)

if original_tokens <= self.max_tokens:
    logger.info(f"文本已在限制内: {original_tokens} tokens")
    return text, original_tokens, original_tokens
```

**日志输出**：
```
文本已在限制内: 6923 tokens  ← 从你的日志中看到的
```

#### **步骤2.3：压缩流程（如果超限）**
```python
def _compress_with_structure(self, text: str) -> str:
    """
    保留结构的压缩
    
    策略：
    1. 完全保留对话
    2. 完全保留关键事件
    3. 压缩描写段落（保留前半部分）
    4. 移除纯空白段落
    """
```

#### **步骤2.4：优先级处理**
```python
# 第一遍：收集对话和关键事件
priority_parts = []  # 高优先级（对话、关键事件）
normal_parts = []    # 普通段落（描写）

for para in paragraphs:
    # 对话：完全保留
    if self.is_dialogue(para):
        priority_parts.append(('dialogue', para, para_tokens))
    # 关键事件：完全保留
    elif self.is_key_event(para):
        priority_parts.append(('key_event', para, para_tokens))
    # 普通段落
    else:
        normal_parts.append(('normal', para, para_tokens))

# 第二遍：按优先级添加
# 1. 添加所有对话和关键事件
for part_type, para, para_tokens in priority_parts:
    if current_tokens + para_tokens <= target_tokens:
        compressed_parts.append(para)
        current_tokens += para_tokens

# 2. 添加普通段落（压缩）
for part_type, para, para_tokens in normal_parts:
    # 压缩普通段落（保留前半部分）
    if para_tokens > 200:
        compressed_para = para[:len(para)//2]  # 保留50%
        para = compressed_para
    
    if current_tokens + para_tokens <= target_tokens:
        compressed_parts.append(para)
        current_tokens += para_tokens
```

#### **步骤2.5：强制截断（如果仍超限）**
```python
def _force_truncate(self, text: str) -> str:
    """强制截断到目标长度"""
    target_chars = int(self.max_tokens / self.char_to_token_ratio)
    return text[:target_chars]
```

---

## 📊 实际运行示例

### **从你的日志中看到的**

```
2025-11-28 15:25:38.343 | DEBUG | app.services.search.faiss_local_search:add_or_update_content:279 | 
章节分析完成: 危局 - 本章节《危局》，共6862字，描述了一场战斗，开篇：窜出这休息厅舱室，飞到依旧有着爆炸余波的虚空中。...

2025-11-28 15:25:38.343 | INFO | app.services.search.text_compressor:compress_to_token_limit:86 | 
文本已在限制内: 6923 tokens
```

**分析**：
- 原始章节：6862 字符
- 估算 tokens：6923 tokens
- 判断：已在 8000 tokens 限制内
- 结果：**不需要压缩，直接返回**

### **如果章节更长（10000字符）**

```
【阶段1：抽象提取】
原文：10000字符
  ↓
高质量压缩（保留70%描写）
  ↓
压缩后：7000字符（~3500 tokens）
  ↓
调用 LLM API（消耗 ~3500 tokens）
  ↓
抽象结果

【阶段2：向量索引】
抽象内容：7000字符
  ↓
检测 token 数：~7000 tokens
  ↓
判断：已在限制内
  ↓
不需要压缩，直接返回
  ↓
调用 Embedding API（消耗 ~7000 tokens）
  ↓
向量索引
```

### **如果抽象内容也很长（15000字符）**

```
【阶段2：向量索引】
抽象内容：15000字符
  ↓
检测 token 数：~15000 tokens
  ↓
判断：超过 8000 tokens 限制
  ↓
开始压缩（中等质量，保留50%描写）
  ↓
压缩后：10000字符（~10000 tokens）
  ↓
仍超限，强制截断
  ↓
最终：8000字符（~8000 tokens）
  ↓
调用 Embedding API（消耗 ~8000 tokens）
  ↓
向量索引
```

---

## 🎯 两阶段的关键区别

| 特性 | 阶段1（抽象提取） | 阶段2（向量索引） |
|------|-----------------|-----------------|
| **文件** | `optimized_extractor.py` | `text_compressor.py` |
| **方法** | `_compress_content()` | `compress_for_embedding()` |
| **质量模式** | `high`（保留70%） | 自动判断（通常50%） |
| **目标** | 保证LLM理解质量 | 保证不超token限制 |
| **对话保留** | 100% | 100% |
| **关键事件保留** | 100% | 100% |
| **描写保留** | 70% | 50% |
| **最大长度** | 2500字符 | 8000 tokens |
| **是否必须压缩** | 是 | 否（如果已在限制内） |

---

## 📝 总结

### **阶段1做了什么**
1. ✅ 分段处理（按 \n\n 分割）
2. ✅ 识别段落类型（对话/关键事件/描写）
3. ✅ 应用高质量压缩（保留70%描写）
4. ✅ 拼接结果
5. ✅ 输出日志

### **阶段2做了什么**
1. ✅ 估算 token 数
2. ✅ 判断是否需要压缩
3. ✅ 如果需要，应用中等质量压缩（保留50%描写）
4. ✅ 优先级处理（对话 > 关键事件 > 描写）
5. ✅ 强制截断（如果仍超限）
6. ✅ 输出日志

### **关键点**
- ✅ 两阶段都是**纯本地算法**，不消耗额外 token
- ✅ 只有 **LLM API** 和 **Embedding API** 调用时才消耗 token
- ✅ 如果内容已在限制内，**阶段2不会压缩**（从你的日志可以看到）
- ✅ 压缩是**渐进式**的：70% → 50% → 强制截断

**这就是两阶段压缩的完整流程！** 🚀
