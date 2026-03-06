# 🚀 简化方案：直接 API 重构（无数据迁移）

## 💡 核心思路

**不迁移旧数据，直接重构 API**

- ❌ 不做数据迁移（旧数据作用不大）
- ✅ 直接重构 API
- ✅ 前端适配新 API
- ✅ 用户从零开始使用世界圣经

---

## 🏗️ 最终架构

```
前端
  ↓
新 API
  /characters?project_path=xxx
  ↓
WorldBibleManager
  ↓
世界圣经存储（JSON）
  .novelai/world_bible/
```

**简单、清晰、没有历史包袱**

---

## 🔧 实施方案

### 阶段 1：API 重构（1周）

**需要重构的模块**：
1. ✅ 角色 API（characters）
2. ✅ 矛盾 API（conflicts）
3. ✅ 伏笔 API（foreshadowing）
4. ✅ 设定 API（worldbuilding）
5. ✅ 大纲 API（outline）

#### 1.1 统一参数：projectPath

```python
# backend/app/api/endpoints/characters.py

@router.get("/characters")
async def get_characters(
    project_path: str = Query(..., description="项目路径"),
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

@router.post("/characters")
async def create_character(
    project_path: str = Query(...),
    character_data: CharacterCreateRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建角色"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    new_character = Character(
        id=f"char_{uuid.uuid4().hex[:8]}",
        name=character_data.name,
        personality=Personality(
            traits=character_data.personality_traits or [],
            description=character_data.personality_description or ""
        ),
        basic_info=BasicInfo(
            age=character_data.age,
            gender=character_data.gender,
            occupation=character_data.occupation
        ),
        background=Background(),
        current_state=CurrentState(status="active"),
        source=DataSource.USER,
        created_at=datetime.now(),
        updated_at=datetime.now()
    )
    
    wb.characters.characters.append(new_character)
    wb.save_module("characters")
    
    return ApiResponse(success=True, data=new_character.dict())

@router.put("/characters/{character_id}")
async def update_character(
    character_id: str,
    project_path: str = Query(...),
    character_data: CharacterUpdateRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新角色"""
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
    if character_data.personality_traits is not None:
        character.personality.traits = character_data.personality_traits
    if character_data.personality_description is not None:
        character.personality.description = character_data.personality_description
    if character_data.age is not None:
        character.basic_info.age = character_data.age
    if character_data.gender is not None:
        character.basic_info.gender = character_data.gender
    if character_data.occupation is not None:
        character.basic_info.occupation = character_data.occupation
    
    character.updated_at = datetime.now()
    
    wb.save_module("characters")
    
    return ApiResponse(success=True, data=character.dict())

@router.delete("/characters/{character_id}")
async def delete_character(
    character_id: str,
    project_path: str = Query(...),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除角色"""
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

#### 1.2 矛盾 API

```python
# backend/app/api/endpoints/conflicts.py

@router.get("/conflicts")
async def get_conflicts(
    project_path: str = Query(...),
    status_filter: Optional[str] = Query(None),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取矛盾列表"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    conflicts = wb.conflicts.conflicts
    
    # 过滤状态
    if status_filter:
        conflicts = [c for c in conflicts if c.status.value == status_filter]
    
    return ApiResponse(
        success=True,
        data={
            "conflicts": [c.dict() for c in conflicts],
            "total": len(conflicts)
        }
    )

@router.post("/conflicts")
async def create_conflict(
    project_path: str = Query(...),
    conflict_data: ConflictCreateRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建矛盾"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    from app.services.world_bible.models import Conflict, ConflictType, ConflictStatus
    
    new_conflict = Conflict(
        id=f"conflict_{uuid.uuid4().hex[:8]}",
        name=conflict_data.name,
        type=ConflictType[conflict_data.type],
        description=conflict_data.description,
        status=ConflictStatus.PLANNING,
        intensity=5,
        participants=[],
        timeline=[],
        source=DataSource.USER,
        created_at=datetime.now(),
        updated_at=datetime.now()
    )
    
    wb.conflicts.conflicts.append(new_conflict)
    wb.save_module("conflicts")
    
    return ApiResponse(success=True, data=new_conflict.dict())
```

#### 1.3 伏笔 API

```python
# backend/app/api/endpoints/foreshadowing.py

@router.get("/foreshadowing")
async def get_foreshadowing(
    project_path: str = Query(...),
    status_filter: Optional[str] = Query(None),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取伏笔列表"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    foreshadowing = wb.foreshadowing.foreshadowing
    
    # 过滤状态
    if status_filter:
        foreshadowing = [f for f in foreshadowing if f.status.value == status_filter]
    
    return ApiResponse(
        success=True,
        data={
            "foreshadowing": [f.dict() for f in foreshadowing],
            "total": len(foreshadowing)
        }
    )

@router.post("/foreshadowing")
async def create_foreshadowing(
    project_path: str = Query(...),
    foreshadowing_data: ForeshadowingCreateRequest,
    current_user: TokenUser = Depends(get_current_user)
):
    """创建伏笔"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    from app.services.world_bible.models import Foreshadowing, ForeshadowingStatus
    
    new_foreshadowing = Foreshadowing(
        id=f"hook_{uuid.uuid4().hex[:8]}",
        title=foreshadowing_data.title,
        description=foreshadowing_data.description,
        planted_at=foreshadowing_data.planted_at,
        planted_context=foreshadowing_data.planted_context or "",
        status=ForeshadowingStatus.ACTIVE,
        importance=foreshadowing_data.importance or 5,
        hints=[],
        source=DataSource.USER,
        created_at=datetime.now(),
        updated_at=datetime.now()
    )
    
    wb.foreshadowing.foreshadowing.append(new_foreshadowing)
    wb.save_module("foreshadowing")
    
    return ApiResponse(success=True, data=new_foreshadowing.dict())
```

#### 1.4 设定 API

```python
# backend/app/api/endpoints/worldbuilding.py

@router.get("/worldbuilding")
async def get_worldbuilding(
    project_path: str = Query(...),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取世界设定"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    return ApiResponse(
        success=True,
        data=wb.worldbuilding.dict()
    )

@router.put("/worldbuilding")
async def update_worldbuilding(
    project_path: str = Query(...),
    worldbuilding_data: dict,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新世界设定"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    from app.services.world_bible.models import Worldbuilding
    wb._worldbuilding = Worldbuilding(**worldbuilding_data)
    
    wb.save_module("worldbuilding")
    
    return ApiResponse(success=True, message="更新成功")
```

#### 1.5 大纲 API

```python
# backend/app/api/endpoints/outline.py

@router.get("/outline")
async def get_outline(
    project_path: str = Query(...),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取大纲"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    return ApiResponse(
        success=True,
        data=wb.outline.dict()
    )

@router.put("/outline")
async def update_outline(
    project_path: str = Query(...),
    outline_data: dict,
    current_user: TokenUser = Depends(get_current_user)
):
    """更新大纲"""
    wb = WorldBibleManager.get_instance(Path(project_path))
    
    from app.services.world_bible.models import Outline
    wb._outline = Outline(**outline_data)
    
    wb.save_module("outline")
    
    return ApiResponse(success=True, message="更新成功")
```

---

### 阶段 2：前端适配（1周）

#### 2.1 获取 projectPath

```typescript
// frontend/src/stores/project.store.ts

export const useProjectStore = defineStore('project', {
  state: () => ({
    currentProject: {
      id: '',
      path: '',  // projectPath
      title: ''
    }
  }),
  
  actions: {
    setCurrentProject(project: Project) {
      this.currentProject = project;
    }
  }
});
```

#### 2.2 更新 API 调用

```typescript
// frontend/src/api/character.api.ts

import { useProjectStore } from '@/stores/project.store';

export async function getCharacters() {
  const projectStore = useProjectStore();
  const projectPath = projectStore.currentProject.path;
  
  return await api.get('/characters', {
    params: { project_path: projectPath }
  });
}

export async function createCharacter(data: CharacterCreateData) {
  const projectStore = useProjectStore();
  const projectPath = projectStore.currentProject.path;
  
  return await api.post('/characters', data, {
    params: { project_path: projectPath }
  });
}

export async function updateCharacter(id: string, data: CharacterUpdateData) {
  const projectStore = useProjectStore();
  const projectPath = projectStore.currentProject.path;
  
  return await api.put(`/characters/${id}`, data, {
    params: { project_path: projectPath }
  });
}

export async function deleteCharacter(id: string) {
  const projectStore = useProjectStore();
  const projectPath = projectStore.currentProject.path;
  
  return await api.delete(`/characters/${id}`, {
    params: { project_path: projectPath }
  });
}
```

#### 2.3 更新组件

```typescript
// frontend/src/components/character/CharacterPanel.tsx

// 旧代码
const loadCharacters = async () => {
  const response = await api.get(`/works/${workId}/characters`);
  setCharacters(response.data.items);
};

// 新代码
const loadCharacters = async () => {
  const response = await getCharacters();
  setCharacters(response.data.characters);  // 注意字段名变化
};
```

---

### 阶段 3：清理旧代码（3天）

#### 3.1 删除旧 API 端点

```bash
# 备份旧文件（可选）
mv backend/app/api/endpoints/characters.py backend/app/api/endpoints/characters_old.py.bak

# 或直接删除
rm backend/app/api/endpoints/characters_old.py
```

#### 3.2 删除数据库表（可选）

```python
# 如果确定不需要旧数据，可以删除数据库表
# alembic revision -m "remove_old_character_tables"

def upgrade():
    op.drop_table('characters')
    op.drop_table('character_categories')
```

#### 3.3 更新文档

```markdown
# API 文档

## 角色 API

### 获取角色列表
GET /characters?project_path={projectPath}

### 创建角色
POST /characters?project_path={projectPath}

### 更新角色
PUT /characters/{id}?project_path={projectPath}

### 删除角色
DELETE /characters/{id}?project_path={projectPath}
```

---

## 📊 数据格式对比

### 旧格式（数据库）

```typescript
{
  id: string
  name: string
  category_id: string
  description: string
  personality: string  // 逗号分隔
  background: string
}
```

### 新格式（世界圣经）

```typescript
{
  id: string
  name: string
  basic_info: {
    age?: number
    gender?: string
    occupation?: string
  }
  personality: {
    traits: string[]  // 数组
    description: string
  }
  background: {
    birthplace?: string
    family?: string
    education?: string
  }
  current_state: {
    status: string
    last_appearance?: number
  }
}
```

### 前端适配

```typescript
// 显示性格特征
const personalityStr = character.personality.traits.join(", ");

// 编辑性格特征
const traits = personalityStr.split(",").map(t => t.trim());
```

---

## 🎯 关键决策

### 1. 旧数据怎么办？

**方案 A**：完全丢弃 ✅（推荐）
- 用户从零开始
- 最简单

**方案 B**：提供导出功能
- 用户可以导出旧数据
- 手动迁移到新系统

**方案 C**：提供一键迁移按钮
- 用户点击按钮迁移
- 后台执行迁移脚本

**建议**：如果旧数据真的不重要，选择方案 A

---

### 2. 如何处理分类功能？

**旧系统**：有分类功能（category_id）
**新系统**：没有分类功能

**方案 A**：去掉分类功能 ✅（推荐）
- 简化系统
- 用户可以用标签代替

**方案 B**：前端模拟分类
- 前端维护分类信息
- 不存储到后端

**建议**：选择方案 A，简化系统

---

### 3. 如何处理关系图？

**旧系统**：有关系图功能
**新系统**：关系在 worldbuilding 中

**方案 A**：暂时去掉关系图 ✅（推荐）
- 等世界圣经完善后再加

**方案 B**：迁移到 worldbuilding
- 需要额外开发

**建议**：选择方案 A，逐步完善

---

## 📅 实施时间表

```
Week 1: API 重构（后端）
  Day 1: 角色 API
  Day 2: 矛盾 API
  Day 3: 伏笔 API
  Day 4: 设定 API
  Day 5: 大纲 API

Week 2: 前端适配
  Day 1: 角色模块
  Day 2: 矛盾模块
  Day 3: 伏笔模块
  Day 4: 设定模块
  Day 5: 大纲模块

Week 3: 测试和清理
  Day 1-2: 全面测试
  Day 3: 删除旧代码
  Day 4: 更新文档
  Day 5: 最终验证

总计: 3周
```

---

## 🎉 核心优势

### 1. 简单直接

```
前端 → 新 API → WorldBibleManager → JSON
```

- ✅ 没有适配层
- ✅ 没有格式转换
- ✅ 没有数据迁移
- ✅ 没有历史包袱

---

### 2. 快速实施

- 3周完成
- 不需要数据迁移
- 不需要维护两套系统

---

### 3. 长期可维护

- 统一的数据格式
- 清晰的架构
- 没有技术债务

---

## 🚀 总结

### ✅ 推荐方案：直接 API 重构

**核心步骤**：
1. API 重构（1周）
2. 前端适配（1周）
3. 清理和文档（1周）

**总时间**：3周

**核心优势**：
- ✅ 简单直接
- ✅ 快速实施
- ✅ 长期可维护
- ✅ 没有历史包袱

**关键决策**：
- ❌ 不迁移旧数据
- ✅ 用户从零开始
- ✅ 简化功能（去掉分类、关系图）
- ✅ 逐步完善

---

**建议：直接重构，3周完成，简单高效！** 🚀
