# 🔄 世界圣经 API 端点改造方案

## 📋 现状分析

### 现有端点

```
backend/app/api/endpoints/
├── characters.py          # 角色 API（基于数据库）
├── conflicts.py           # 矛盾 API（基于数据库）
├── character_relationships.py
├── conflict_systems.py
└── outline_import.py
```

### 现有实现特点

```python
# 现有实现：基于数据库
@router.get("/{work_id}/conflicts")
def get_conflicts(
    work_id: str,
    db: Session = Depends(get_db),  # 数据库依赖
    current_user: TokenUser = Depends(get_current_user)
):
    # 从数据库查询
    conflicts = db.query(Conflict).filter(
        Conflict.work_id == work_id,
        Conflict.user_id == current_user.id
    ).all()
    
    return conflicts
```

### 世界圣经实现特点

```python
# 世界圣经：基于文件
from app.services.world_bible import WorldBibleManager

@router.get("/{project_path}/conflicts")
def get_conflicts(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    # 从文件加载
    wb = WorldBibleManager.get_instance(project_path)
    conflicts = wb.conflicts.conflicts
    
    return conflicts
```

---

## 🎯 改造方案

### 方案 1：创建新端点（推荐）✅

**优势**：
- ✅ 不影响现有功能
- ✅ 清晰的职责分离
- ✅ 易于维护

**实现**：
```
backend/app/api/endpoints/
├── characters.py          # 旧：数据库版本
├── conflicts.py           # 旧：数据库版本
└── world_bible.py         # 新：世界圣经统一端点 ⭐
```

**端点设计**：
```python
# 统一的世界圣经端点
/api/world-bible/{project_path}/meta          # 元数据
/api/world-bible/{project_path}/outline       # 大纲
/api/world-bible/{project_path}/characters    # 角色
/api/world-bible/{project_path}/conflicts     # 矛盾
/api/world-bible/{project_path}/foreshadowing # 伏笔
/api/world-bible/{project_path}/worldbuilding # 设定
/api/world-bible/{project_path}/sync          # 同步
```

---

### 方案 2：改造现有端点（不推荐）❌

**劣势**：
- ❌ 破坏现有功能
- ❌ 需要大量重构
- ❌ 可能影响其他模块

---

## 🏗️ 推荐实现：统一端点

### 文件结构

```python
# backend/app/api/endpoints/world_bible.py

from fastapi import APIRouter, Depends, HTTPException
from pathlib import Path

from app.api.deps import get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.services.world_bible import (
    WorldBibleManager,
    WorldBibleSyncService
)

router = APIRouter()

# ==================== 元数据 ====================

@router.get("/{project_path:path}/meta")
async def get_meta(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取世界圣经元数据"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    return ApiResponse(success=True, data=wb.meta.dict())

# ==================== 大纲 ====================

@router.get("/{project_path:path}/outline")
async def get_outline(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取大纲"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    return ApiResponse(success=True, data=wb.outline.dict())

@router.put("/{project_path:path}/outline")
async def update_outline(
    project_path: str,
    outline_data: dict,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新大纲"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    # 更新逻辑
    wb.save_module("outline")
    return ApiResponse(success=True, message="更新成功")

# ==================== 角色 ====================

@router.get("/{project_path:path}/characters")
async def get_characters(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取角色列表"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    return ApiResponse(
        success=True,
        data={
            "characters": [c.dict() for c in wb.characters.characters],
            "total": len(wb.characters.characters)
        }
    )

@router.post("/{project_path:path}/characters")
async def create_character(
    project_path: str,
    character_data: dict,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建角色"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    # 创建逻辑
    wb.save_module("characters")
    return ApiResponse(success=True, message="创建成功")

# ==================== 矛盾 ====================

@router.get("/{project_path:path}/conflicts")
async def get_conflicts(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取矛盾列表"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    return ApiResponse(
        success=True,
        data={
            "conflicts": [c.dict() for c in wb.conflicts.conflicts],
            "total": len(wb.conflicts.conflicts)
        }
    )

# ==================== 伏笔 ====================

@router.get("/{project_path:path}/foreshadowing")
async def get_foreshadowing(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取伏笔列表"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    return ApiResponse(
        success=True,
        data={
            "foreshadowing": [f.dict() for f in wb.foreshadowing.foreshadowing],
            "total": len(wb.foreshadowing.foreshadowing)
        }
    )

# ==================== 设定 ====================

@router.get("/{project_path:path}/worldbuilding")
async def get_worldbuilding(
    project_path: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取世界设定"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    return ApiResponse(success=True, data=wb.worldbuilding.dict())

# ==================== 同步 ====================

@router.post("/{project_path:path}/sync")
async def sync_from_l1(
    project_path: str,
    sync_data: dict,
    current_user: TokenUser = Depends(get_current_user)
):
    """从 L1 同步数据"""
    sync_service = WorldBibleSyncService(Path(project_path))
    
    await sync_service.sync_from_l1(
        chapter_id=sync_data["chapter_id"],
        l1_data=sync_data["l1_data"]
    )
    
    return ApiResponse(success=True, message="同步成功")

@router.post("/{project_path:path}/sync-batch")
async def sync_batch(
    project_path: str,
    batch_data: dict,
    current_user: TokenUser = Depends(get_current_user)
):
    """批量同步"""
    sync_service = WorldBibleSyncService(Path(project_path))
    
    await sync_service.sync_batch(batch_data["chapters"])
    
    return ApiResponse(success=True, message="批量同步成功")

# ==================== 上下文 ====================

@router.get("/{project_path:path}/context")
async def get_context(
    project_path: str,
    max_chars: int = 8000,
    current_user: TokenUser = Depends(get_current_user)
):
    """获取 Agent 上下文"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    context = wb.to_context(max_chars=max_chars)
    
    return ApiResponse(
        success=True,
        data={"context": context}
    )
```

---

## 📊 对比分析

### 现有端点 vs 世界圣经端点

| 维度 | 现有端点 | 世界圣经端点 |
|------|---------|-------------|
| **存储** | 数据库 | 文件系统 |
| **绑定** | work_id | project_path |
| **依赖** | SQLAlchemy | Pydantic + JSON |
| **查询** | SQL | 文件读取 |
| **性能** | 中 | 高（内存缓存） |
| **版本控制** | 无 | 有 |
| **离线** | 否 | 是 |

---

## 🎯 实施建议

### 阶段 1：创建新端点（1天）

```bash
# 创建文件
backend/app/api/endpoints/world_bible.py

# 注册路由
# backend/app/api/router.py
api_router.include_router(
    world_bible.router,
    prefix="/world-bible",
    tags=["world-bible"]
)
```

### 阶段 2：保留旧端点（向后兼容）

```python
# 旧端点继续工作
/api/works/{work_id}/characters  # 数据库版本
/api/works/{work_id}/conflicts   # 数据库版本

# 新端点
/api/world-bible/{project_path}/characters  # 文件版本
/api/world-bible/{project_path}/conflicts   # 文件版本
```

### 阶段 3：前端逐步迁移

```typescript
// 前端可以选择使用哪个端点

// 旧方式（数据库）
const characters = await api.get(`/works/${workId}/characters`);

// 新方式（世界圣经）
const characters = await api.get(`/world-bible/${projectPath}/characters`);
```

---

## 🎉 推荐方案总结

### ✅ 创建新的统一端点

**优势**：
1. ✅ 不影响现有功能
2. ✅ 清晰的职责分离
3. ✅ 易于维护和扩展
4. ✅ 支持向后兼容
5. ✅ 前端可以逐步迁移

**端点设计**：
```
/api/world-bible/{project_path}/
├── meta              # GET
├── outline           # GET, PUT
├── characters        # GET, POST, PUT, DELETE
├── conflicts         # GET, POST, PUT, DELETE
├── foreshadowing     # GET, POST, PUT, DELETE
├── worldbuilding     # GET, PUT
├── sync              # POST
├── sync-batch        # POST
└── context           # GET
```

**实施步骤**：
1. 创建 `world_bible.py` 端点文件
2. 注册路由到 `router.py`
3. 前端逐步迁移
4. 旧端点保留（向后兼容）

---

**建议：创建新端点，保留旧端点，逐步迁移！** 🚀
