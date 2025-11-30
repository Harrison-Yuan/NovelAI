# TokenUser 迁移说明

## 概述

由于 `backend-server` 现在是一个独立的用户鉴权系统，使用独立的数据库，`backend` 服务不再在自己的数据库中查询用户信息。所有用户验证现在基于 JWT token，从 token 中解析用户信息。

## 主要变更

### 1. 新增 `TokenUser` 类

在 `app/api/deps.py` 中新增了 `TokenUser` 类，用于表示从 JWT token 中解析的用户信息：

```python
@dataclass
class TokenUser:
    """从 JWT token 中解析的用户信息，不查询数据库"""
    id: int
    email: Optional[str] = None
    name: Optional[str] = None
```

### 2. 更新 `get_current_user` 函数

`get_current_user` 函数现在：
- 只验证 JWT token 的有效性
- 从 token payload 中提取用户信息（`sub`、`email`、`name`）
- 返回 `TokenUser` 对象，不再查询数据库

### 3. 更新所有端点类型注解

所有使用 `current_user: User = Depends(get_current_user)` 的端点都已更新为：
```python
current_user: TokenUser = Depends(get_current_user)
```

### 4. 更新 `AgentContext`

`app/langgraph_agent/context.py` 中的 `AgentContext` 现在使用 `TokenUser` 而不是 `User`。

### 5. 更新 WebSocket 验证

`ws_agent.py` 中的 `verify_websocket_token` 函数现在返回 `TokenUser`，不再查询数据库。

## 注意事项

1. **用户信息限制**：`TokenUser` 只包含 token 中的基本信息（`id`、`email`、`name`），不包含 `created_at`、`updated_at`、`is_active` 等字段。

2. **`/api/users/me` 端点**：现在只返回 token 中包含的信息。如需完整用户信息，应调用 `backend-server` 的 `/api/users/me` 接口。

3. **业务逻辑兼容性**：所有业务逻辑现在只使用 `user.id` 进行用户数据隔离，这是安全的，因为：
   - Token 由 `backend-server` 使用相同的 `SECRET_KEY` 签名
   - Token 中的 `sub` 字段包含用户ID
   - 业务数据仍然通过 `user_id` 外键关联

4. **数据库查询**：`backend` 服务不再查询 `users` 表来验证用户身份，但仍保留 `User` 模型定义，因为其他表（如 `works`、`chapters` 等）通过外键引用它。

## 迁移的文件列表

- `app/api/deps.py` - 新增 `TokenUser`，更新所有依赖函数
- `app/api/endpoints/users.py` - 更新 `/me` 端点
- `app/api/endpoints/*.py` - 所有端点文件（24个文件）的类型注解
- `app/langgraph_agent/context.py` - 更新 `AgentContext`
- `app/api/endpoints/ws_agent.py` - 更新 WebSocket 验证逻辑

## 验证

确保以下功能正常工作：
1. ✅ Token 验证（JWT 签名验证）
2. ✅ 用户数据隔离（通过 `user_id` 过滤）
3. ✅ WebSocket 连接验证
4. ✅ Agent 运行时上下文传递

## 后续工作

如果需要获取完整的用户信息（如 `created_at`、`updated_at` 等），可以考虑：
1. 在 token payload 中包含更多字段
2. 调用 `backend-server` 的 API 获取完整用户信息
3. 在 `backend` 中缓存用户信息（需要处理缓存失效）

