# 🔧 Ln 架构命名优化方案

## 📋 当前问题

### 现有命名方式

**L1 层**：
```
chapter_0001.json  ✅ 编号与章节一致
chapter_0002.json
chapter_0003.json
```

**L2 层**：
```
L2_arc_001.json  ❌ 无法知道包含哪些章节
L2_arc_002.json
L2_arc_003.json
```

**L3 层**：
```
L3_arc_001.json  ❌ 无法知道包含哪些 L2
L3_arc_002.json
```

**问题**：
- ❌ 无法从文件名知道其覆盖的章节范围
- ❌ 调试时需要打开文件才能看到范围
- ❌ 不利于快速定位和分析

---

## ✅ 优化方案

### 新命名规则

**原则**：文件名包含其覆盖的源单元范围

**L1 层**（不变）：
```
chapter_0001.json  # 第1章
chapter_0002.json  # 第2章
chapter_0003.json  # 第3章
```

**L2 层**（改进）：
```
L2_001-010.json  # 包含 L1: chapter_0001 ~ chapter_0010
L2_011-020.json  # 包含 L1: chapter_0011 ~ chapter_0020
L2_021-030.json  # 包含 L1: chapter_0021 ~ chapter_0030
```

**L3 层**（改进）：
```
L3_001-100.json   # 包含 L2: L2_001-010 ~ L2_091-100
L3_101-200.json   # 包含 L2: L2_101-110 ~ L2_191-200
```

**L4 层**（改进）：
```
L4_001-1000.json  # 包含 L3: L3_001-100 ~ L3_901-1000
```

---

## 🎯 命名格式

### 格式定义

```
L{层级}_{起始章节}-{结束章节}.json
```

**示例**：
- `L2_001-010.json` → L2 层，包含第 1-10 章
- `L3_001-100.json` → L3 层，包含第 1-100 章
- `L4_001-1000.json` → L4 层，包含第 1-1000 章

### 章节编号规则

**使用 3 位或 4 位补零**：
- 1-999 章：使用 3 位（001, 002, ..., 999）
- 1000+ 章：使用 4 位（1000, 1001, ...）

**自动判断**：
```python
def format_chapter_num(num: int, total_chapters: int) -> str:
    """格式化章节编号"""
    if total_chapters >= 1000:
        return f"{num:04d}"  # 4位
    else:
        return f"{num:03d}"  # 3位
```

---

## 💻 实施方案

### 修改位置

**文件**：`backend/app/services/summary/ln_recursive_builder.py`

**修改方法**：`_build_layer()`

### 代码改动

#### 1. 添加辅助方法

```python
def _get_chapter_range(self, source_units: List[Dict]) -> tuple:
    """
    获取源单元覆盖的章节范围
    
    Returns:
        (first_chapter, last_chapter)
    """
    if not source_units:
        return (0, 0)
    
    # 从第一个单元获取起始章节
    first_meta = source_units[0].get("metadata", {})
    first_chapter = first_meta.get("first_chapter", first_meta.get("chapter_num", 0))
    
    # 从最后一个单元获取结束章节
    last_meta = source_units[-1].get("metadata", {})
    last_chapter = last_meta.get("last_chapter", last_meta.get("chapter_num", 0))
    
    return (first_chapter, last_chapter)

def _format_chapter_num(self, num: int, total_chapters: int) -> str:
    """格式化章节编号（自动判断位数）"""
    if total_chapters >= 1000:
        return f"{num:04d}"
    else:
        return f"{num:03d}"

def _generate_unit_id(
    self, 
    layer: str, 
    first_chapter: int, 
    last_chapter: int,
    total_chapters: int
) -> str:
    """
    生成单元 ID
    
    Args:
        layer: 层级（如 "L2"）
        first_chapter: 起始章节号
        last_chapter: 结束章节号
        total_chapters: 总章节数（用于判断位数）
    
    Returns:
        单元 ID（如 "L2_001-010"）
    """
    first_str = self._format_chapter_num(first_chapter, total_chapters)
    last_str = self._format_chapter_num(last_chapter, total_chapters)
    return f"{layer}_{first_str}-{last_str}"
```

#### 2. 修改 `_build_layer()` 方法

```python
async def _build_layer(
    self,
    source_units: List[Dict],
    source_layer: str,
    target_layer: str,
    progress_callback: callable = None
) -> List[Dict]:
    """构建单层聚合（使用新命名规则）"""
    import asyncio
    
    # 分批
    batches = self._split_into_batches(source_units)
    target_units = []
    
    if not batches:
        return target_units
    
    # 🔥 获取总章节数（用于格式化）
    total_chapters = 0
    if source_units:
        last_meta = source_units[-1].get("metadata", {})
        total_chapters = last_meta.get("last_chapter", last_meta.get("chapter_num", 0))
    
    # 🔥 缓存预热：先提取第一批
    first_batch = batches[0]
    first_chapter, last_chapter = self._get_chapter_range(first_batch)
    first_unit_id = self._generate_unit_id(
        target_layer, 
        first_chapter, 
        last_chapter,
        total_chapters
    )
    
    logger.info(f"  🔥 缓存预热: {first_unit_id} ({len(first_batch)}个{source_layer})")
    
    try:
        first_unit = await self._extract_single_unit(
            first_batch,
            source_layer,
            target_layer,
            first_unit_id
        )
        target_units.append(first_unit)
        
        if progress_callback:
            progress_callback(f"完成{first_unit_id}", 1, len(batches))
        
        logger.info(f"  ✅ 缓存预热成功，开始并发提取剩余 {len(batches) - 1} 批")
        
    except Exception as e:
        logger.error(f"❌ 缓存预热失败: {first_unit_id}, {e}")
        target_units.append(self._create_empty_unit(first_unit_id, target_layer))
    
    # 🔥 并发提取剩余批次
    if len(batches) > 1:
        remaining_batches = batches[1:]
        
        async def extract_batch(batch_idx: int, batch: List[Dict]) -> Dict:
            # 🔥 使用新命名规则
            first_ch, last_ch = self._get_chapter_range(batch)
            unit_id = self._generate_unit_id(
                target_layer,
                first_ch,
                last_ch,
                total_chapters
            )
            
            logger.info(f"  📖 处理 {unit_id}: {len(batch)}个{source_layer}")
            
            try:
                result = await self._extract_single_unit(
                    batch,
                    source_layer,
                    target_layer,
                    unit_id
                )
                if progress_callback:
                    progress_callback(f"完成{unit_id}", batch_idx + 2, len(batches))
                return result
            except Exception as e:
                logger.error(f"❌ {unit_id}提取失败: {e}")
                return self._create_empty_unit(unit_id, target_layer)
        
        # 并发执行
        tasks = [extract_batch(i, batch) for i, batch in enumerate(remaining_batches)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"❌ 并发提取异常: {result}")
            else:
                target_units.append(result)
    
    return target_units
```

---

## 📊 效果对比

### 修改前

```
L2_arc_001.json  ❌ 不知道包含哪些章节
L2_arc_002.json
L2_arc_003.json

L3_arc_001.json  ❌ 不知道包含哪些 L2
L3_arc_002.json
```

### 修改后

```
L2_001-010.json  ✅ 一眼看出：第 1-10 章
L2_011-020.json  ✅ 一眼看出：第 11-20 章
L2_021-030.json  ✅ 一眼看出：第 21-30 章

L3_001-100.json  ✅ 一眼看出：第 1-100 章
L3_101-200.json  ✅ 一眼看出：第 101-200 章
```

---

## 🎯 优势

### 1. 可读性提升

**场景**：调试时查看索引文件

**修改前**：
```bash
ls ln_index/L2/
L2_arc_001.json  # ❌ 不知道是哪些章节
L2_arc_002.json
```

**修改后**：
```bash
ls ln_index/L2/
L2_001-010.json  # ✅ 第 1-10 章
L2_011-020.json  # ✅ 第 11-20 章
```

### 2. 快速定位

**场景**：想查看第 50 章所在的 L2 单元

**修改前**：
- ❌ 需要打开多个文件查看 metadata
- ❌ 或者查询数据库

**修改后**：
- ✅ 直接看文件名：`L2_041-050.json`

### 3. 范围清晰

**场景**：分析某个剧情弧的覆盖范围

**修改前**：
```
L3_arc_001.json  # ❌ 不知道包含多少章
```

**修改后**：
```
L3_001-100.json  # ✅ 包含 100 章
```

### 4. 便于脚本处理

**场景**：批量处理特定范围的索引

```python
# 修改后：可以直接从文件名解析范围
import re

def parse_unit_id(unit_id: str) -> tuple:
    """解析单元 ID 获取章节范围"""
    match = re.match(r'L\d+_(\d+)-(\d+)', unit_id)
    if match:
        return (int(match.group(1)), int(match.group(2)))
    return (0, 0)

# 示例
first, last = parse_unit_id("L2_001-010")
print(f"覆盖章节: {first} - {last}")  # 输出: 覆盖章节: 1 - 10
```

---

## 🔄 向后兼容

### 处理旧数据

**方案 1**：重新构建索引（推荐）
- 删除旧的 Ln 索引
- 使用新命名规则重新构建

**方案 2**：兼容读取
```python
def load_ln_unit(unit_id: str) -> Dict:
    """兼容新旧命名格式"""
    # 尝试新格式
    new_path = ln_dir / f"{unit_id}.json"
    if new_path.exists():
        return json.load(open(new_path))
    
    # 尝试旧格式（如 L2_arc_001）
    old_path = ln_dir / f"{unit_id.replace('_', '_arc_')}.json"
    if old_path.exists():
        return json.load(open(old_path))
    
    return None
```

---

## 📝 实施步骤

### Step 1：修改代码（30分钟）

1. 在 `ln_recursive_builder.py` 中添加辅助方法
2. 修改 `_build_layer()` 方法
3. 测试新命名逻辑

### Step 2：测试验证（15分钟）

```bash
# 删除旧索引
rm -rf .novelai/indexes/ln_index/L2
rm -rf .novelai/indexes/ln_index/L3

# 重新构建
# 在前端点击"重建索引"
```

### Step 3：验证结果（5分钟）

```bash
# 查看新文件名
ls .novelai/indexes/ln_index/L2/
# 应该看到：L2_001-010.json, L2_011-020.json, ...

ls .novelai/indexes/ln_index/L3/
# 应该看到：L3_001-100.json, L3_101-200.json, ...
```

---

## 🎉 总结

### 改进点

1. ✅ **可读性**：文件名直接显示章节范围
2. ✅ **可维护性**：调试时快速定位
3. ✅ **可扩展性**：支持任意章节数
4. ✅ **一致性**：L1-Ln 命名规则统一

### 命名规则

```
L1: chapter_0001.json, chapter_0002.json, ...
L2: L2_001-010.json, L2_011-020.json, ...
L3: L3_001-100.json, L3_101-200.json, ...
L4: L4_001-1000.json, ...
```

### 下一步

立即实施代码修改，预计 30 分钟完成！
