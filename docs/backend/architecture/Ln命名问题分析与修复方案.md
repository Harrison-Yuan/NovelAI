# 🐛 Ln 命名问题分析与修复方案

## 📋 问题描述

### 发现的问题

**L2 层**：✅ 正确
```
L2_001-010.json
L2_011-020.json
L2_021-030.json
...
```

**L3 层**：⚠️ 部分错误
```
L3_001-000.json  ❌ 错误：结束章节是 000
L3_101-200.json  ✅ 正确
L3_201-204.json  ✅ 正确
```

**L4 层**：❌ 错误
```
L4_000-000.json  ❌ 错误：都是 000
```

---

## 🔍 根本原因

### 问题 1：L2 单元的 metadata 不完整

**当前 L2 单元结构**：
```json
{
  "unit_id": "L2_001-010",
  "metadata": {
    "source_count": 10,
    "first_chapter": 1,
    "last_chapter": 10
  }
}
```

**问题**：
- ✅ L2 单元有正确的 `first_chapter` 和 `last_chapter`
- ❌ 但某些 L2 单元可能缺失这些字段

---

### 问题 2：`_get_chapter_range()` 逻辑不完善

**当前代码**：
```python
def _get_chapter_range(self, source_units: List[Dict]) -> tuple:
    if not source_units:
        return (0, 0)
    
    # 从第一个单元获取起始章节
    first_meta = source_units[0].get("metadata", {})
    first_chapter = first_meta.get("first_chapter", first_meta.get("chapter_num", 0))
    
    # 从最后一个单元获取结束章节
    last_meta = source_units[-1].get("metadata", {})
    last_chapter = last_meta.get("last_chapter", last_meta.get("chapter_num", 0))
    
    return (first_chapter, last_chapter)
```

**问题**：
- 如果 `first_chapter` 或 `last_chapter` 不存在，返回 0
- 没有从 `unit_id` 解析作为备用方案

---

## 🔧 修复方案

### 修复 1：增强 `_get_chapter_range()` 方法

```python
def _get_chapter_range(self, source_units: List[Dict]) -> tuple:
    """
    获取源单元覆盖的章节范围（增强版）
    
    优先级：
    1. metadata.first_chapter / last_chapter
    2. 从 unit_id 解析（如 L2_001-010）
    3. metadata.chapter_num（L1 单元）
    4. 返回 (0, 0)
    """
    if not source_units:
        return (0, 0)
    
    # 尝试从第一个单元获取起始章节
    first_meta = source_units[0].get("metadata", {})
    first_chapter = first_meta.get("first_chapter", 0)
    
    # 如果没有，尝试从 unit_id 解析
    if first_chapter == 0:
        first_unit_id = source_units[0].get("unit_id", "")
        first_chapter = self._parse_chapter_from_unit_id(first_unit_id, position="first")
    
    # 如果还是没有，尝试 chapter_num（L1 单元）
    if first_chapter == 0:
        first_chapter = first_meta.get("chapter_num", 0)
    
    # 尝试从最后一个单元获取结束章节
    last_meta = source_units[-1].get("metadata", {})
    last_chapter = last_meta.get("last_chapter", 0)
    
    # 如果没有，尝试从 unit_id 解析
    if last_chapter == 0:
        last_unit_id = source_units[-1].get("unit_id", "")
        last_chapter = self._parse_chapter_from_unit_id(last_unit_id, position="last")
    
    # 如果还是没有，尝试 chapter_num（L1 单元）
    if last_chapter == 0:
        last_chapter = last_meta.get("chapter_num", 0)
    
    return (first_chapter, last_chapter)

def _parse_chapter_from_unit_id(self, unit_id: str, position: str = "first") -> int:
    """
    从 unit_id 解析章节号
    
    Args:
        unit_id: 单元 ID（如 "L2_001-010" 或 "chapter_0001"）
        position: "first" 或 "last"
    
    Returns:
        章节号，解析失败返回 0
    """
    import re
    
    # 尝试匹配 Ln 格式：L2_001-010
    match = re.match(r'L\d+_(\d+)-(\d+)', unit_id)
    if match:
        if position == "first":
            return int(match.group(1))
        else:
            return int(match.group(2))
    
    # 尝试匹配 L1 格式：chapter_0001
    match = re.match(r'chapter_0*(\d+)', unit_id)
    if match:
        return int(match.group(1))
    
    return 0
```

---

### 修复 2：确保 metadata 完整性

**在 `_build_unified_structure()` 中**：
```python
def _build_unified_structure(
    self,
    extracted_data: Dict,
    unit_id: str,
    layer: str,
    source_units: List[Dict]
) -> Dict:
    """构建统一的Ln结构（与L1一致）"""
    
    # 🔥 增强：确保 first_chapter 和 last_chapter 正确
    first_chapter, last_chapter = self._get_chapter_range(source_units)
    
    # 如果还是 0，尝试从 unit_id 解析
    if first_chapter == 0 or last_chapter == 0:
        parsed_first = self._parse_chapter_from_unit_id(unit_id, "first")
        parsed_last = self._parse_chapter_from_unit_id(unit_id, "last")
        if parsed_first > 0:
            first_chapter = parsed_first
        if parsed_last > 0:
            last_chapter = parsed_last
    
    return {
        "unit_id": unit_id,
        "layer": layer,
        
        # 元数据
        "metadata": {
            "source_count": len(source_units),
            "first_chapter": first_chapter,  # 🔥 确保有值
            "last_chapter": last_chapter,    # 🔥 确保有值
            "extracted_at": datetime.now().isoformat()
        },
        
        # tree_data 和 graph_data...
    }
```

---

## 🎯 实施步骤

### Step 1：更新代码

修改 `backend/app/services/summary/ln_recursive_builder.py`：
1. 增强 `_get_chapter_range()` 方法
2. 新增 `_parse_chapter_from_unit_id()` 方法
3. 更新 `_build_unified_structure()` 确保 metadata 完整

### Step 2：重建索引

```bash
# 删除旧的 L3, L4 索引
rm -rf .novelai/indexes/ln_index/L3
rm -rf .novelai/indexes/ln_index/L4

# 通过前端重建索引
# 或使用脚本
python scripts/rebuild_ln_simple.py '<项目路径>'
```

### Step 3：验证结果

```bash
# 查看文件名
ls .novelai/indexes/ln_index/L3/
# 应该看到：L3_001-100.json, L3_101-200.json, L3_201-204.json

ls .novelai/indexes/ln_index/L4/
# 应该看到：L4_001-204.json

# 检查 metadata
cat .novelai/indexes/ln_index/L3/L3_001-100.json | jq '.metadata'
# 应该看到：
# {
#   "first_chapter": 1,
#   "last_chapter": 100,
#   ...
# }
```

---

## 📊 预期效果

### 修复前

```
L3_001-000.json  ❌ 错误
L3_101-200.json  ✅ 正确
L3_201-204.json  ✅ 正确
L4_000-000.json  ❌ 错误
```

### 修复后

```
L3_001-100.json  ✅ 正确
L3_101-200.json  ✅ 正确
L3_201-204.json  ✅ 正确
L4_001-204.json  ✅ 正确
```

---

## 🎉 总结

### 问题根源

1. ❌ 某些 L2 单元的 metadata 缺少 `first_chapter` / `last_chapter`
2. ❌ `_get_chapter_range()` 没有备用解析方案
3. ❌ 导致 L3, L4 命名错误

### 解决方案

1. ✅ 增强 `_get_chapter_range()` 支持多种解析方式
2. ✅ 新增 `_parse_chapter_from_unit_id()` 从 ID 解析
3. ✅ 确保 `_build_unified_structure()` 生成完整 metadata

### 优先级

⭐⭐⭐⭐⭐ 高优先级

**原因**：
- 影响文件命名可读性
- 影响后续查询和定位
- 需要尽快修复

---

**建议立即实施修复！** 🚀
