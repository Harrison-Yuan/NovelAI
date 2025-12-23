# TXT 导入内容丢失问题诊断

## 🔍 问题现象

**症状**: 导入 TXT 后，某些章节之间内容不连贯，可能有内容丢失

## 📊 可能的原因分析

### 1. **分桶边界切分问题** ⭐ 最可能

**位置**: `_split_into_buckets` 函数（第 580-678 行）

**问题**:
- 大文本被分成多个 50 万字的桶
- 在桶边界处寻找章节标题来切分
- **如果在边界附近找不到章节标题**，会在段落边界（双换行）切分
- **这可能导致一个章节被切成两半**，分别在两个桶中

**代码片段**:
```python
# 在 end_pos 附近寻找章节标题（前后10万字范围）
search_start = max(end_pos - 100000, current_pos)
search_end = min(end_pos + 100000, len(content))

# 如果找不到标题，在段落边界切分
paragraph_pos = search_text_para.find('\\n\\n')
if paragraph_pos != -1:
    end_pos = search_start_para + paragraph_pos  # ⚠️ 可能切断章节
```

**后果**:
- 章节 A 的后半部分在桶 1
- 章节 B 的前半部分在桶 2
- 如果章节 A 的后半部分没有标题，可能被识别为独立章节或被丢弃

### 2. **过短章节被移除** ⭐ 很可能

**位置**: `_validate_and_fix_chapters` 函数（第 751-819 行）

**问题**:
- 少于 1500 字的章节会被认为是"误识别"
- 这些章节会被直接删除，不会添加到最终结果

**代码片段**:
```python
MIN_NORMAL_LENGTH = 1500   # 少于1500字认为异常

# 检测过短章节
elif chapter_len < MIN_NORMAL_LENGTH:
    logger.warning(f"⚠️  章节 {i} '{chapter['title']}' 过短: {chapter_len}字")
    removed_count += 1
    # 不添加到结果中，相当于删除  ⚠️ 内容丢失！
```

**后果**:
- 如果一个章节被桶边界切断，后半部分可能只有几百字
- 这部分会被认为是"过短章节"而被删除
- **导致内容丢失**

### 3. **排序问题** ⚠️ 可能性较小

**位置**: `_split_by_chapters_only` 函数（第 571 行）

**问题**:
- 章节按 `global_position` 排序
- 如果 `global_position` 计算错误，章节顺序可能混乱

**代码片段**:
```python
# 按全局位置排序
all_chapters.sort(key=lambda x: x.get("global_position", 0))
```

**后果**:
- 章节顺序错乱
- 看起来像内容不连贯，但实际上内容都在，只是顺序错了

## 🎯 最可能的问题场景

### 场景 1: 桶边界切断章节 + 过短片段被删除

```
原始文本:
  [章节 A: 4000字]
  [章节 B: 5000字]  ← 在这里被桶边界切断
  [章节 C: 3000字]

分桶后:
  桶 1: [章节 A: 4000字] + [章节 B 前半部分: 2500字]
  桶 2: [章节 B 后半部分: 2500字] + [章节 C: 3000字]

识别结果:
  桶 1: 
    - 章节 A (4000字) ✅
    - 章节 B (2500字) ✅ 但只有前半部分
  桶 2:
    - 无标题片段 (2500字) ← 被识别为独立章节或被删除
    - 章节 C (3000字) ✅

质量验证:
  - 章节 A (4000字) ✅ 保留
  - 章节 B (2500字) ✅ 保留（但内容不完整）
  - 无标题片段 (2500字) ❌ 被删除（少于1500字阈值）
  - 章节 C (3000字) ✅ 保留

最终结果:
  - 章节 A ✅
  - 章节 B ⚠️ 只有前半部分
  - 章节 C ✅
  
用户看到: 章节 B 结尾和章节 C 开头不连贯！
```

## 🔧 建议的修复方案

### 方案 1: 禁用过短章节删除（快速修复）

**修改**: `_validate_and_fix_chapters` 函数

```python
# 不要删除过短章节，而是保留并标记
elif chapter_len < MIN_NORMAL_LENGTH:
    logger.warning(f"⚠️  章节 {i} '{chapter['title']}' 过短: {chapter_len}字")
    chapter['is_short'] = True  # 标记但保留
    fixed_chapters.append(chapter)  # ✅ 保留而不是删除
```

### 方案 2: 改进分桶策略（根本修复）

**修改**: `_split_into_buckets` 函数

```python
# 扩大章节标题搜索范围
search_start = max(end_pos - 200000, current_pos)  # 从10万扩大到20万
search_end = min(end_pos + 200000, len(content))

# 如果找不到章节标题，不要切分，而是扩大桶
if not matches:
    logger.warning(f"桶 {bucket_num} 找不到章节标题，扩大桶大小")
    end_pos = min(current_pos + bucket_size * 2, len(content))  # 扩大到100万字
```

### 方案 3: 合并碎片章节（智能修复）

**新增**: 在 `_validate_and_fix_chapters` 之后添加合并逻辑

```python
async def _merge_fragment_chapters(self, chapters):
    """合并可能被切断的碎片章节"""
    merged = []
    i = 0
    
    while i < len(chapters):
        current = chapters[i]
        
        # 如果当前章节没有标题且过短，尝试合并到前一个章节
        if not current.get('title') and len(current['content']) < 1500:
            if merged:
                merged[-1]['content'] += '\n\n' + current['content']
                merged[-1]['length'] += current['length']
                logger.info(f"✅ 合并碎片到前一章节")
                i += 1
                continue
        
        merged.append(current)
        i += 1
    
    return merged
```

## 🧪 诊断步骤

### 1. 检查日志

查看导入日志，寻找以下关键信息：

```
⚠️  章节 X '...' 过短: XXX字
   可能是标题误识别，跳过该章节
```

如果看到这个警告，说明有章节被删除了。

### 2. 检查桶边界

查看日志中的桶信息：

```
📦 桶 1: 0-500000 (500000 字)
📦 桶 2: 500000-1000000 (500000 字)
```

检查桶边界是否正好在某个章节中间。

### 3. 对比原文

- 找到不连贯的章节
- 在原始 TXT 文件中搜索这两个章节
- 检查中间是否有内容被遗漏

## 📝 临时解决方案

在修复代码之前，可以：

1. **减小文件大小**: 如果 TXT 文件很大（>100万字），先手动分成几个小文件导入
2. **检查章节标题**: 确保每个章节都有明确的标题（如"第X章"）
3. **手动补充**: 发现丢失内容后，手动复制粘贴补充

## 🎯 推荐修复优先级

1. **立即修复**: 禁用过短章节删除（方案 1）
2. **短期修复**: 改进分桶策略（方案 2）
3. **长期优化**: 添加碎片合并逻辑（方案 3）
