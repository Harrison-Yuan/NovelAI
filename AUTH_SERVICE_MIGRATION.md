# Auth-Service 迁移总结

## 完成的工作

### 1. ✅ 目录重命名

- **旧名称**: `backend-server`
- **新名称**: `auth-service`
- **语义**: 更清晰地表明这是一个独立的用户鉴权微服务

### 2. ✅ 用户 ID 改为 6 位 UUID

#### Auth-Service 修改

- **User 模型**: `id` 字段从 `Integer` 改为 `String(6)`
- **ID 生成**: 使用 `nanoid` 生成 6 位 UUID
- **字符集**: URL 安全字符集，避免容易混淆的字符（0, O, I, l）
- **示例 ID**: `"aB3xYz"`, `"K9mP2q"`

#### 代码更新

- ✅ `app/models/__init__.py` - User 模型定义
- ✅ `app/api/deps.py` - Token 验证逻辑
- ✅ `app/api/endpoints/users.py` - Token 生成逻辑
- ✅ `app/db/query_filters.py` - 类型注解更新
- ✅ `app/db/session.py` - 类型注解更新

#### Backend 修改

- ✅ `app/api/deps.py` - `TokenUser` 类型定义和验证逻辑
- ✅ `app/langgraph_agent/state.py` - `NovelContext.user_id` 类型
- ✅ `app/langgraph_agent/memory_store.py` - 所有函数签名
- ✅ `app/api/endpoints/ws_agent.py` - 所有函数签名
- ✅ `app/api/endpoints/payments.py` - 函数签名
- ✅ `app/api/endpoints/deepseek.py` - 函数签名
- ✅ `app/api/endpoints/works.py` - 函数签名
- ✅ `app/api/endpoints/chapters.py` - 函数签名

### 3. ✅ 文档更新

- ✅ 所有文档中的 `backend-server` 引用已更新为 `auth-service`
- ✅ README 更新为"用户鉴权微服务"
- ✅ 启动脚本提示信息更新

## ⚠️ 重要注意事项

### 数据库模型迁移

**Backend 的业务数据模型仍然使用 `Integer` 类型的 `user_id` 外键！**

这需要数据库迁移才能完全解决。当前状态：

- ✅ **Auth-Service**: 用户 ID 是 `String(6)` - 6 位 UUID
- ⚠️ **Backend**: 业务数据的 `user_id` 外键仍然是 `Integer`

**影响**:
- Token 中的用户 ID 是字符串（如 `"aB3xYz"`）
- Backend 数据库中的 `user_id` 外键是整数（如 `123`）
- 两者不匹配，会导致数据查询失败

**解决方案**:
1. **数据库迁移**: 将 backend 所有表的 `user_id` 外键改为 `String(6)`
2. **数据迁移**: 建立 Integer ID 到 6 位 UUID 的映射关系
3. **详细计划**: 参见 `backend/USER_ID_MIGRATION_TO_UUID.md`

### 临时解决方案

在完成数据库迁移之前，可以考虑：

1. **使用映射表**: 在 backend 中创建临时映射表
2. **API 适配层**: 在 API 层进行 ID 转换
3. **双写策略**: 同时支持两种 ID 格式

## 下一步

### 立即需要做的

1. **安装 nanoid 依赖**
   ```bash
   cd auth-service
   uv sync
   ```

2. **重新初始化数据库**
   - 删除旧的数据库
   - 运行 `scripts/init_database.sh`
   - 表结构会自动使用新的 String(6) ID

3. **测试验证**
   - 注册新用户
   - 验证用户 ID 是 6 位 UUID
   - 测试 token 生成和验证

### 后续工作

1. **数据库迁移**（如果有生产数据）
   - 创建 Alembic 迁移脚本
   - 迁移 backend 的 user_id 外键
   - 建立 ID 映射关系

2. **完整测试**
   - 端到端测试
   - 数据一致性验证

## 相关文件

- `auth-service/app/models/__init__.py` - User 模型（6 位 UUID）
- `backend/app/api/deps.py` - TokenUser 类型定义
- `backend/USER_ID_MIGRATION_TO_UUID.md` - 数据库迁移计划
- `auth-service/pyproject.toml` - 项目配置（已添加 nanoid 依赖）

## 验证

运行以下命令验证更改：

```bash
# 1. 检查 auth-service 的 User 模型
cd auth-service
python3 -c "from app.models import User; print(User.id.type)"

# 2. 检查 nanoid 是否安装
python3 -c "from nanoid import generate; print(generate('0123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz', 6))"

# 3. 检查 backend 的 TokenUser 类型
cd ../backend
python3 -c "from app.api.deps import TokenUser; import inspect; print(inspect.signature(TokenUser.__init__))"
```

