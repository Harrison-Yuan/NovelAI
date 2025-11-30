# Backend User ID 迁移到 6 位 UUID 计划

## 概述

由于 `auth-service` 现在使用 6 位 UUID 字符串作为用户 ID，`backend` 的业务数据模型需要将 `user_id` 外键从 `Integer` 改为 `String(6)` 以保持一致。

## 当前状态

### Auth-Service（用户鉴权服务）

- **用户 ID 类型**: `String(6)` - 6 位 UUID（使用 nanoid 生成）
- **示例**: `"aB3xYz"`, `"K9mP2q"`

### Backend（业务服务）

- **用户 ID 类型**: `Integer` - 整数类型
- **问题**: 业务数据模型（Work, Chapter, Character 等）的 `user_id` 外键仍然是 `Integer`

## 需要修改的内容

### 1. 数据库模型（需要数据库迁移）

所有包含 `user_id` 外键的模型都需要修改：

```python
# 修改前
user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

# 修改后
user_id = Column(String(6), ForeignKey("users.id"), nullable=False, index=True)
```

**影响的模型**（约 30+ 个表）:
- `Work`
- `Chapter`
- `Volume`
- `Character`
- `CharacterCategory`
- `Material`
- `Outline`
- `ChapterAbstract`
- `VolumeAbstract`
- `WorkAbstract`
- `PlotStructureIndex`
- 以及其他所有包含 `user_id` 的表

### 2. 函数签名更新

所有使用 `user_id: int` 的函数需要改为 `user_id: str`：

**已更新的文件**:
- ✅ `app/api/deps.py` - `get_current_user_id()` 返回类型
- ✅ `app/langgraph_agent/state.py` - `NovelContext.user_id`
- ✅ `app/langgraph_agent/memory_store.py` - 所有函数签名
- ✅ `app/api/endpoints/ws_agent.py` - 所有函数签名
- ✅ `app/api/endpoints/payments.py` - `create_payment()`

**需要更新的文件**:
- ⚠️ `app/api/endpoints/deepseek.py` - `cancel_user_tasks(user_id: int)`
- ⚠️ `app/api/endpoints/works.py` - `_trigger_work_index(..., user_id: int)`
- ⚠️ `app/api/endpoints/chapters.py` - `reorder_volumes(..., user_id: int)`
- ⚠️ 其他所有使用 `user_id: int` 的地方

### 3. 数据库迁移脚本

需要创建 Alembic 迁移脚本：

```python
# alembic/versions/xxxx_migrate_user_id_to_string.py
def upgrade():
    # 1. 添加新的 String 列
    op.add_column('works', sa.Column('user_id_new', sa.String(6), nullable=True))
    # ... 为所有表添加新列
    
    # 2. 数据迁移（将 Integer ID 映射到 6 位 UUID）
    # 注意：这需要从 auth-service 获取用户 ID 映射
    # ...
    
    # 3. 删除旧列，重命名新列
    op.drop_column('works', 'user_id')
    op.alter_column('works', 'user_id_new', new_column_name='user_id')
    # ...
```

## 迁移步骤

### 阶段 1: 代码更新（当前进行中）

1. ✅ 更新 `TokenUser` 类型定义
2. ✅ 更新 token 验证逻辑
3. ✅ 更新函数签名（部分完成）
4. ⚠️ 更新所有业务逻辑中的 `user_id` 类型注解

### 阶段 2: 数据库迁移

1. 创建 Alembic 迁移脚本
2. 添加新的 `String(6)` 列
3. 数据迁移（需要与 auth-service 协调）
4. 删除旧的 `Integer` 列

### 阶段 3: 测试验证

1. 单元测试更新
2. 集成测试
3. 数据一致性验证

## 注意事项

### ⚠️ 数据迁移挑战

由于 `auth-service` 和 `backend` 使用不同的数据库，需要：

1. **建立用户 ID 映射关系**
   - 从 auth-service 获取所有用户的 ID（6 位 UUID）
   - 从 backend 获取所有用户的旧 ID（Integer）
   - 建立映射关系（可能需要通过 email 关联）

2. **迁移策略**
   - 方案 A: 一次性迁移（停机维护）
   - 方案 B: 双写策略（同时写入新旧列，逐步迁移）
   - 方案 C: 使用映射表（临时存储 ID 映射关系）

### ⚠️ 兼容性考虑

在迁移期间，可能需要：
- 支持新旧两种 ID 格式
- 提供 ID 转换工具
- 确保 API 向后兼容

## 临时解决方案

在完成数据库迁移之前，可以考虑：

1. **使用映射表**: 在 backend 中创建临时映射表，存储 Integer ID 到 6 位 UUID 的映射
2. **API 适配层**: 在 API 层进行 ID 转换
3. **双写策略**: 同时支持两种 ID 格式

## 相关文件

- `backend/app/models/__init__.py` - 所有业务模型定义
- `backend/app/models/abstracts.py` - 抽象索引模型
- `backend/alembic/versions/` - 数据库迁移脚本目录

## 建议

**对于新系统**（还没有生产数据）:
- 直接修改模型定义
- 重新初始化数据库
- 使用新的 6 位 UUID

**对于已有生产数据**:
- 需要仔细规划迁移策略
- 创建完整的迁移脚本
- 进行充分的测试
- 准备回滚方案

