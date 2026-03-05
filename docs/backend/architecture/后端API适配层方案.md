# 🎯 正确的改造方案：后端 API 适配层

## 💡 核心思路

**不改前端，改后端**：
- ✅ 前端继续使用旧 API（`/works/{workId}/characters`）
- ✅ 后端旧 API 内部调用世界圣经存储
- ✅ 数据存储到世界圣经（JSON 文件）
- ✅ 前端无感知，零改动

---

## 🏗️ 架构设计

```
前端
  ↓
旧 API 端点（保持不变）
  /works/{workId}/characters
  ↓
适配层（新增）
  - workId → projectPath 转换
  - 数据格式转换
  ↓
世界圣经存储（JSON 文件）
  .novelai/world_bible/characters.json
```

---

## 🔧 实施方案

### 步骤 1：创建适配层

```python
# backend/app/api/endpoints/characters.py

from app.services.world_bible import WorldBibleManager
from app.models import Work

@router.get("/{work_id}/characters")
async def get_characters(
    work_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取角色列表（适配到世界圣经）"""
    
    # 1. 从 work_id 获取 project_path
    work = db.query(Work).filter(Work.id == work_id).first()
    if not work:
        raise HTTPException(404, "作品不存在")
    
    project_path = work.project_path  # 假设 Work 表有 project_path 字段
    
    # 2. 从世界圣经加载角色
    wb = WorldBibleManager.get_instance(Path(project_path))
    wb_characters = wb.characters.characters
    
    # 3. 转换为旧格式
    items = []
    for char in wb_characters:
        items.append({
            "id": char.id,
            "name": char.name,
            "category_id": "default",  # 默认分类
            "description": char.personality.description,
            "personality": ", ".join(char.personality.traits),
            "background": char.background.family or "",
            "appearance": char.basic_info.occupation or "",
            "other": "",
            "character_relationship": "",
            "character_status": char.current_state.status,
            "chapter_ids": []
        })
    
    return ApiResponse(
        success=True,
        data={"items": items, "total": len(items)}
    )
```

---

### 步骤 2：创建角色

```python
@router.post("/create")
async def create_character(
    character_data: CharacterCreateRequest,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """创建角色（适配到世界圣经）"""
    
    # 1. 获取 project_path
    work = db.query(Work).filter(Work.id == character_data.work_id).first()
    if not work:
        raise HTTPException(404, "作品不存在")
    
    project_path = work.project_path
    
    # 2. 创建世界圣经角色
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    import uuid
    from datetime import datetime
    from app.services.world_bible.models import (
        Character, BasicInfo, Personality, Background, CurrentState, DataSource
    )
    
    new_character = Character(
        id=f"char_{uuid.uuid4().hex[:8]}",
        name=character_data.name,
        aliases=[],
        basic_info=BasicInfo(),
        personality=Personality(description=""),
        background=Background(),
        current_state=CurrentState(status="active"),
        source=DataSource.USER,
        created_at=datetime.now(),
        updated_at=datetime.now()
    )
    
    wb.characters.characters.append(new_character)
    wb.save_module("characters")
    
    # 3. 返回旧格式
    return ApiResponse(
        success=True,
        data={
            "id": new_character.id,
            "name": new_character.name,
            "category_id": character_data.category_id or "default"
        }
    )
```

---

### 步骤 3：更新角色

```python
@router.put("/{character_id}")
async def update_character(
    character_id: str,
    character_data: CharacterUpdateRequest,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """更新角色（适配到世界圣经）"""
    
    # 1. 获取 project_path（从 character_id 反查）
    # 这里需要一个映射表或者从请求中传递 work_id
    
    # 2. 更新世界圣经角色
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    character = next(
        (c for c in wb.characters.characters if c.id == character_id),
        None
    )
    
    if not character:
        raise HTTPException(404, "角色不存在")
    
    # 更新字段
    if character_data.name:
        character.name = character_data.name
    if character_data.description:
        character.personality.description = character_data.description
    
    character.updated_at = datetime.now()
    
    wb.save_module("characters")
    
    return ApiResponse(success=True, message="更新成功")
```

---

### 步骤 4：删除角色

```python
@router.delete("/{character_id}")
async def delete_character(
    character_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除角色（适配到世界圣经）"""
    
    # 1. 获取 project_path
    # ...
    
    # 2. 从世界圣经删除
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    character = next(
        (c for c in wb.characters.characters if c.id == character_id),
        None
    )
    
    if not character:
        raise HTTPException(404, "角色不存在")
    
    wb.characters.characters.remove(character)
    wb.save_module("characters")
    
    return ApiResponse(success=True, message="删除成功")
```

---

## 🔑 关键问题：workId → projectPath 映射

### 问题
旧 API 使用 `workId`，但世界圣经需要 `projectPath`

### 解决方案 1：Work 表添加 project_path 字段

```python
# backend/app/models/work.py

class Work(Base):
    __tablename__ = "works"
    
    id = Column(String, primary_key=True)
    title = Column(String)
    project_path = Column(String)  # 新增字段
    # ...
```

**优势**：
- ✅ 简单直接
- ✅ 查询快速

**劣势**：
- ❌ 需要数据库迁移
- ❌ 需要更新现有数据

---

### 解决方案 2：从 work_id 推导 project_path

```python
def get_project_path_from_work_id(work_id: str) -> Path:
    """从 work_id 推导 project_path"""
    
    # 假设项目路径规则：~/Documents/novels/{work_id}
    base_dir = Path.home() / "Documents" / "novels"
    return base_dir / work_id
```

**优势**：
- ✅ 不需要数据库迁移
- ✅ 简单

**劣势**：
- ❌ 假设固定的目录结构
- ❌ 不灵活

---

### 解决方案 3：全局映射表（推荐）✅

```python
# backend/app/services/project_mapping.py

class ProjectMapping:
    """workId 和 projectPath 的映射"""
    
    _mapping: Dict[str, str] = {}
    
    @classmethod
    def register(cls, work_id: str, project_path: str):
        """注册映射"""
        cls._mapping[work_id] = project_path
    
    @classmethod
    def get_project_path(cls, work_id: str) -> Optional[str]:
        """获取 project_path"""
        return cls._mapping.get(work_id)
    
    @classmethod
    def load_from_db(cls, db: Session):
        """从数据库加载映射"""
        works = db.query(Work).all()
        for work in works:
            if work.project_path:
                cls._mapping[work.id] = work.project_path
```

**使用**：
```python
# 启动时加载
@app.on_event("startup")
async def startup():
    db = next(get_db())
    ProjectMapping.load_from_db(db)

# API 中使用
project_path = ProjectMapping.get_project_path(work_id)
if not project_path:
    raise HTTPException(404, "项目路径未找到")
```

**优势**：
- ✅ 灵活
- ✅ 可以从多个来源加载
- ✅ 内存缓存，查询快

---

## 📊 数据格式转换

### 世界圣经 → 旧格式

```python
def wb_character_to_old_format(char: Character) -> dict:
    """世界圣经角色 → 旧格式"""
    return {
        "id": char.id,
        "name": char.name,
        "category_id": "default",
        "description": char.personality.description,
        "personality": ", ".join(char.personality.traits),
        "background": char.background.family or "",
        "appearance": char.basic_info.occupation or "",
        "other": "",
        "character_relationship": "",
        "character_status": char.current_state.status,
        "chapter_ids": []
    }
```

### 旧格式 → 世界圣经

```python
def old_format_to_wb_character(data: dict) -> Character:
    """旧格式 → 世界圣经角色"""
    return Character(
        id=data.get("id") or f"char_{uuid.uuid4().hex[:8]}",
        name=data["name"],
        aliases=[],
        basic_info=BasicInfo(
            occupation=data.get("appearance")
        ),
        personality=Personality(
            traits=data.get("personality", "").split(", ") if data.get("personality") else [],
            description=data.get("description", "")
        ),
        background=Background(
            family=data.get("background")
        ),
        current_state=CurrentState(
            status=data.get("character_status", "active")
        ),
        source=DataSource.USER,
        created_at=datetime.now(),
        updated_at=datetime.now()
    )
```

---

## 🎉 最终方案

### ✅ 推荐实施步骤

1. **添加 project_path 映射**（1天）
   - Work 表添加 project_path 字段
   - 或使用全局映射表

2. **改造旧 API 端点**（2天）
   - 修改 characters.py
   - 内部调用世界圣经
   - 数据格式转换

3. **测试验证**（1天）
   - 测试所有 API
   - 验证数据正确性

**总计**：4天

---

## 🎯 核心优势

1. ✅ **前端零改动**：继续使用旧 API
2. ✅ **数据统一**：存储到世界圣经
3. ✅ **渐进式迁移**：逐步替换后端实现
4. ✅ **向后兼容**：旧功能继续工作

---

**这才是正确的做法！改后端，不改前端！** 🚀
