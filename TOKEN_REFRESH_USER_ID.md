# Token 刷新与用户 ID 一致性说明

## 问题

当用户 token 过期并刷新后，后端是否还能正确解析出该用户对应的数据（如作品、章节等）？

## 答案：**可以，只要用户 ID 保持一致**

## 工作原理

### 1. Token 生成（登录时）

在 `backend-server` 登录时，token 的 `sub` 字段使用**用户 ID**：

```python
# backend-server/app/api/endpoints/users.py
access_token = create_access_token(
    data={"sub": str(user.id)},  # 使用用户 ID
    expires_delta=access_token_expires
)
```

### 2. Token 刷新（如果实现）

如果实现了 token 刷新端点，刷新时也应该使用**相同的用户 ID**：

```python
# 刷新 token 时，从旧 token 中提取用户 ID
payload = jwt.decode(refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
user_id = payload.get("sub")  # 获取用户 ID

# 生成新 token，使用相同的用户 ID
new_access_token = create_access_token(
    data={"sub": str(user_id)},  # 保持相同的用户 ID
    expires_delta=access_token_expires
)
```

### 3. Token 验证（backend）

在 `backend` 验证 token 时，从 `sub` 字段提取用户 ID：

```python
# backend/app/api/deps.py
payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
sub = payload.get("sub")  # 获取用户 ID
user_id = int(sub)  # 转换为整数

# 创建 TokenUser 对象
token_user = TokenUser(id=user_id, email=email, name=name)
```

### 4. 数据过滤（业务逻辑）

所有业务逻辑都使用 `current_user.id` 来过滤数据：

```python
# 示例：获取用户的作品列表
@router.get("/works/list")
def list_works(
    current_user: TokenUser = Depends(get_current_user)
):
    works = db.query(Work).filter(Work.user_id == current_user.id).all()
    return works
```

## 关键点

### ✅ 用户 ID 保持不变

- Token 中的 `sub` 字段始终是**用户 ID**（`user.id`）
- 用户 ID 是数据库中的主键，**不会改变**
- 即使 token 刷新，只要 `sub` 字段保持相同的用户 ID，后端就能正确识别用户

### ✅ 数据隔离机制

- 所有业务数据都通过 `user_id` 外键关联
- 查询时使用 `current_user.id` 过滤，确保数据隔离
- 只要用户 ID 正确，就能找到该用户的所有数据

## 示例流程

### 场景：用户 token 过期并刷新

1. **初始登录**
   ```
   User ID: 123
   Token: {"sub": "123", "exp": ...}
   ```

2. **Token 过期**
   ```
   Token 过期，前端收到 401 错误
   ```

3. **刷新 Token**（如果实现）
   ```
   使用 refresh_token 获取新 token
   新 Token: {"sub": "123", "exp": ...}  # 用户 ID 保持不变
   ```

4. **使用新 Token 访问 API**
   ```
   Backend 解析 token → user_id = 123
   查询: SELECT * FROM works WHERE user_id = 123
   ✅ 正确返回用户的所有作品
   ```

## 注意事项

### ⚠️ 如果 token 刷新端点未实现

如果 `backend-server` 还没有实现 token 刷新端点，用户需要重新登录。但即使重新登录：

- 只要用户 ID 不变（通常不会变），新 token 中的 `sub` 仍然是相同的用户 ID
- Backend 仍然能正确识别用户并返回对应的数据

### ⚠️ 用户 ID 改变的情况（极少发生）

只有在以下情况下，用户 ID 才会改变：

1. **用户被删除并重新创建**（新用户会有新的 ID）
2. **数据库迁移导致 ID 变化**（生产环境不应发生）

在这些情况下，旧 token 将无法找到对应的用户数据，这是**预期的安全行为**。

## 验证方法

### 测试 Token 刷新后的用户识别

```python
# 1. 登录获取 token
response = login(email, password)
token1 = response["access_token"]

# 2. 使用 token1 获取用户信息
user_info1 = get_user_info(token1)
user_id1 = user_info1["id"]

# 3. 刷新 token（如果实现）
token2 = refresh_token(refresh_token)

# 4. 使用 token2 获取用户信息
user_info2 = get_user_info(token2)
user_id2 = user_info2["id"]

# 5. 验证用户 ID 是否一致
assert user_id1 == user_id2  # 应该相等

# 6. 使用 token2 获取作品列表
works = get_works(token2)
# 应该返回该用户的所有作品
```

## 总结

**只要 token 中的 `sub` 字段（用户 ID）保持一致，后端就能正确解析出用户对应的所有数据。**

- ✅ Token 刷新时，用户 ID 保持不变
- ✅ Backend 从 token 中提取用户 ID
- ✅ 业务逻辑使用用户 ID 过滤数据
- ✅ 数据隔离机制确保用户只能访问自己的数据

因此，**token 刷新不会影响后端对用户数据的识别和访问**。

