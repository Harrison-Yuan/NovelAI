# 🔄 世界圣经 API 渐进式迁移策略

## 🎯 核心思路

**渐进式迁移**：新旧并存 → 逐步替换 → 最终废弃

```
阶段 1: 创建新 API（不影响现有功能）
    ↓
阶段 2: 前端逐步迁移（新旧并存）
    ↓
阶段 3: 废弃旧 API（完全迁移后）
```

---

## 📊 迁移路线图

### 阶段 1：创建新 API（1-2天）

**目标**：新 API 上线，旧 API 继续工作

```
现有 API（继续工作）:
/api/works/{work_id}/characters
/api/works/{work_id}/conflicts

新 API（同时上线）:
/api/world-bible/{project_path}/characters
/api/world-bible/{project_path}/conflicts
```

**实施**：
```bash
# 1. 创建新端点文件
backend/app/api/endpoints/world_bible.py

# 2. 注册路由
# backend/app/api/router.py
api_router.include_router(
    world_bible.router,
    prefix="/world-bible",
    tags=["world-bible"]
)

# 3. 旧端点保持不变
# characters.py, conflicts.py 继续工作
```

**结果**：
- ✅ 新 API 可用
- ✅ 旧 API 继续工作
- ✅ 互不影响

---

### 阶段 2：前端逐步迁移（1-2周）

**目标**：前端逐个模块迁移到新 API

#### 2.1 创建新的 API 客户端

```typescript
// frontend/src/api/world-bible.api.ts

export const worldBibleApi = {
  // 获取角色列表
  async getCharacters(projectPath: string) {
    return await apiClient.get(`/world-bible/${projectPath}/characters`);
  },
  
  // 创建角色
  async createCharacter(projectPath: string, data: any) {
    return await apiClient.post(`/world-bible/${projectPath}/characters`, data);
  },
  
  // 获取矛盾列表
  async getConflicts(projectPath: string) {
    return await apiClient.get(`/world-bible/${projectPath}/conflicts`);
  },
  
  // 从 L1 同步
  async syncFromL1(projectPath: string, chapterId: string, l1Data: any) {
    return await apiClient.post(`/world-bible/${projectPath}/sync`, {
      chapter_id: chapterId,
      l1_data: l1Data
    });
  },
};
```

---

#### 2.2 逐个模块迁移

**优先级排序**：

| 优先级 | 模块 | 原因 | 预计时间 |
|--------|------|------|---------|
| 🔴 P0 | 角色 | 使用最频繁 | 2天 |
| 🟠 P1 | 矛盾 | 核心功能 | 2天 |
| 🟡 P2 | 伏笔 | 重要功能 | 1天 |
| 🟢 P3 | 设定 | 辅助功能 | 1天 |
| 🔵 P4 | 大纲 | 独立功能 | 1天 |

---

#### 2.3 迁移示例：角色模块

**步骤 1：保留旧代码**

```typescript
// frontend/src/components/character/CharacterPanel.tsx

// 旧代码（保留）
const loadCharacters_OLD = async () => {
  const response = await api.get(`/works/${workId}/characters`);
  setCharacters(response.data);
};
```

**步骤 2：添加新代码**

```typescript
// 新代码（添加）
const loadCharacters_NEW = async () => {
  const response = await worldBibleApi.getCharacters(projectPath);
  setCharacters(response.data.characters);
};
```

**步骤 3：使用特性开关**

```typescript
// 使用特性开关控制
const USE_WORLD_BIBLE = true; // 可以通过配置控制

const loadCharacters = async () => {
  if (USE_WORLD_BIBLE) {
    return await loadCharacters_NEW();
  } else {
    return await loadCharacters_OLD();
  }
};
```

**步骤 4：测试验证**

```typescript
// 测试新 API
USE_WORLD_BIBLE = true;
// 验证功能正常

// 如果有问题，立即回滚
USE_WORLD_BIBLE = false;
```

**步骤 5：完全迁移**

```typescript
// 删除旧代码和特性开关
const loadCharacters = async () => {
  const response = await worldBibleApi.getCharacters(projectPath);
  setCharacters(response.data.characters);
};
```

---

#### 2.4 迁移进度追踪

```
角色模块:
  ✅ CharacterPanel.tsx
  ✅ CharacterEditor.tsx
  ✅ CharacterList.tsx
  ⏳ CharacterDetail.tsx
  ⏳ CharacterRelationship.tsx

矛盾模块:
  ⏳ ConflictPanel.tsx
  ⏳ ConflictEditor.tsx
  ⏳ ConflictList.tsx

伏笔模块:
  ⏳ ForeshadowingPanel.tsx
  ⏳ ForeshadowingEditor.tsx
```

---

### 阶段 3：废弃旧 API（迁移完成后）

**目标**：所有前端都使用新 API，废弃旧 API

#### 3.1 确认迁移完成

```bash
# 检查旧 API 的使用情况
grep -r "/works/.*/(characters|conflicts)" frontend/src/

# 如果没有结果，说明已完全迁移
```

#### 3.2 标记旧 API 为废弃

```python
# backend/app/api/endpoints/characters.py

from fastapi import APIRouter
from warnings import warn

router = APIRouter()

@router.get("/{work_id}/characters")
@deprecated("请使用 /world-bible/{project_path}/characters")
async def get_characters_deprecated(work_id: str):
    """
    ⚠️ 已废弃：请使用新的世界圣经 API
    
    新端点: GET /world-bible/{project_path}/characters
    """
    warn("此端点已废弃，请迁移到世界圣经 API", DeprecationWarning)
    
    # 继续工作，但返回警告
    return {
        "deprecated": True,
        "message": "请使用 /world-bible/{project_path}/characters",
        "data": [...]
    }
```

#### 3.3 设置废弃时间表

```
Week 1-2: 创建新 API
Week 3-4: 前端迁移（50%）
Week 5-6: 前端迁移（100%）
Week 7:   标记旧 API 为废弃
Week 8:   监控旧 API 使用情况
Week 9:   删除旧 API（如果无使用）
```

#### 3.4 最终删除旧 API

```python
# 删除旧端点文件
rm backend/app/api/endpoints/characters.py
rm backend/app/api/endpoints/conflicts.py

# 从路由中移除
# backend/app/api/router.py
# api_router.include_router(characters.router, ...)  # 删除
```

---

## 🎯 完整时间线

```
Week 1-2: Phase 1 - 创建新 API
  ├─ 实现 world_bible.py
  ├─ 注册路由
  └─ 测试验证

Week 3-4: Phase 2.1 - 迁移角色模块
  ├─ 创建 world-bible.api.ts
  ├─ 迁移 CharacterPanel
  ├─ 迁移 CharacterEditor
  └─ 测试验证

Week 5-6: Phase 2.2 - 迁移其他模块
  ├─ 迁移矛盾模块
  ├─ 迁移伏笔模块
  ├─ 迁移设定模块
  └─ 测试验证

Week 7: Phase 2.3 - 完成迁移
  ├─ 删除特性开关
  ├─ 删除旧代码
  └─ 全面测试

Week 8: Phase 3.1 - 标记废弃
  ├─ 标记旧 API 为废弃
  ├─ 添加废弃警告
  └─ 监控使用情况

Week 9: Phase 3.2 - 删除旧 API
  ├─ 确认无使用
  ├─ 删除旧端点
  └─ 清理代码
```

---

## 🛡️ 风险控制

### 1. 特性开关

```typescript
// 可以快速回滚
const USE_WORLD_BIBLE = process.env.REACT_APP_USE_WORLD_BIBLE === 'true';

if (USE_WORLD_BIBLE) {
  // 新 API
} else {
  // 旧 API（回滚）
}
```

### 2. 灰度发布

```typescript
// 只对部分用户启用新 API
const USE_WORLD_BIBLE = 
  user.id % 10 === 0 || // 10% 用户
  user.beta_tester;      // 或 beta 测试用户
```

### 3. 监控和日志

```python
# 记录 API 使用情况
@router.get("/{work_id}/characters")
async def get_characters_old(work_id: str):
    logger.warning(f"使用旧 API: /works/{work_id}/characters")
    # ...
```

---

## 📊 迁移检查清单

### 阶段 1：创建新 API
- [ ] 创建 world_bible.py
- [ ] 实现所有端点
- [ ] 注册路由
- [ ] 编写测试
- [ ] 部署上线

### 阶段 2：前端迁移
- [ ] 创建 world-bible.api.ts
- [ ] 迁移角色模块
- [ ] 迁移矛盾模块
- [ ] 迁移伏笔模块
- [ ] 迁移设定模块
- [ ] 迁移大纲模块
- [ ] 删除特性开关
- [ ] 删除旧代码

### 阶段 3：废弃旧 API
- [ ] 确认前端完全迁移
- [ ] 标记旧 API 为废弃
- [ ] 监控旧 API 使用情况
- [ ] 删除旧 API 端点
- [ ] 清理相关代码

---

## 🎉 总结

### 核心策略

**渐进式迁移**：
1. ✅ 创建新 API（不影响现有）
2. ✅ 前端逐步迁移（新旧并存）
3. ✅ 废弃旧 API（完全迁移后）

### 优势

1. ✅ **零风险**：旧功能继续工作
2. ✅ **可回滚**：随时切回旧 API
3. ✅ **可控制**：逐个模块迁移
4. ✅ **可监控**：追踪迁移进度
5. ✅ **可测试**：充分验证新 API

### 时间线

- Week 1-2: 创建新 API
- Week 3-6: 前端迁移
- Week 7-8: 标记废弃
- Week 9: 删除旧 API

**总计**：约 2 个月完成完整迁移

---

**推荐：渐进式迁移，稳妥可靠！** 🚀
