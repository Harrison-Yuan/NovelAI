# 🔴 角色接口 ERR_BAD_REQUEST 问题诊断

## 问题描述

前端调用角色接口时返回 `ERR_BAD_REQUEST` 错误

---

## 🔍 可能的原因

### 1. 后端服务未启动 🔴
**症状**：
- 所有接口都返回连接错误
- 浏览器控制台显示 `ERR_CONNECTION_REFUSED` 或 `ERR_BAD_REQUEST`

**检查方法**：
```bash
curl http://localhost:8000/api/characters/categories/list
```

**解决方案**：
```bash
cd /Users/harrison/myDocument/novelai/backend
./start-dev.sh
```

---

### 2. 认证问题 🔴
**症状**：
- 返回 401 Unauthorized
- 或者 400 Bad Request（token 无效）

**原因**：
- 角色接口需要登录认证
- Token 过期或无效
- 未登录

**检查代码**：
```python
# characters.py
@router.post("/categories/create")
def create_category(
    current_user: TokenUser = Depends(get_current_user)  # ⚠️ 需要认证
):
```

**解决方案**：
1. 确保用户已登录
2. 检查 localStorage 中的 token
3. 重新登录

---

### 3. 数据库连接问题 🔴
**症状**：
- 返回 500 Internal Server Error
- 或者 400 Bad Request（数据库操作失败）

**原因**：
- SQLite 数据库文件不存在
- 数据库连接失败
- 表结构不匹配

**检查方法**：
```bash
# 检查数据库文件
ls -la backend/*.db

# 检查数据库连接配置
cat backend/.env | grep DATABASE
```

---

### 4. 请求参数问题 ⚠️
**症状**：
- 返回 422 Validation Error
- 或者 400 Bad Request（参数验证失败）

**前端调用**：
```typescript
// character.api.ts
export const createCategory = async (data: CreateCategoryRequest) => {
  const response = await apiClient.post('/api/characters/categories/create', null, {
    params: data  // ⚠️ 使用 query params
  })
  return response.data?.data
}
```

**后端期望**：
```python
@router.post("/categories/create")
def create_category(
    name: str,           # Query parameter
    work_id: Optional[str] = None,
    order: int = 0,
    ...
):
```

**问题**：前端使用 `params` 传递参数（query string），后端也期望 query parameters，应该是匹配的。

---

### 5. 项目上下文问题 ⚠️
**症状**：
- 返回 400 "没有打开的项目"

**原因**：
- 某些接口（如 settings）需要项目上下文
- 但 characters 接口不需要项目上下文

**检查代码**：
```python
# characters.py - 不需要项目上下文 ✅
@router.post("/categories/create")
def create_category(
    name: str,
    work_id: Optional[str] = None,  # work_id 是可选的
    ...
):
```

---

## 🔧 诊断步骤

### 步骤 1：检查后端服务状态

```bash
# 检查服务是否运行
curl http://localhost:8000/health 2>&1

# 如果失败，启动服务
cd /Users/harrison/myDocument/novelai/backend
./start-dev.sh
```

---

### 步骤 2：检查认证状态

**打开浏览器控制台**：
```javascript
// 检查 token
console.log('Token:', localStorage.getItem('authToken'))

// 检查用户信息
console.log('User:', localStorage.getItem('user'))
```

**如果没有 token**：
1. 点击登录按钮
2. 输入用户名密码
3. 登录成功后重试

---

### 步骤 3：检查网络请求

**打开浏览器开发者工具 → Network 标签**：

1. 刷新页面
2. 点击角色面板
3. 查看失败的请求

**检查项**：
- Request URL: 是否正确
- Request Method: 应该是 POST
- Request Headers: 是否包含 Authorization
- Response: 查看具体错误信息

---

### 步骤 4：查看后端日志

```bash
# 查看后端日志
tail -f /Users/harrison/myDocument/novelai/backend/logs/app.log

# 或者查看终端输出
```

**关注的错误**：
- 数据库连接错误
- 认证失败
- 参数验证错误

---

## 🎯 快速修复方案

### 方案 1：重启服务并重新登录

```bash
# 1. 停止后端服务（如果在运行）
# Ctrl+C

# 2. 启动后端服务
cd /Users/harrison/myDocument/novelai/backend
./start-dev.sh

# 3. 等待服务启动（约 10 秒）
sleep 10

# 4. 测试接口
curl -X GET http://localhost:8000/api/characters/categories/list \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**前端操作**：
1. 刷新页面
2. 重新登录
3. 打开项目
4. 点击角色面板

---

### 方案 2：检查数据库

```bash
# 检查数据库文件
cd /Users/harrison/myDocument/novelai/backend
ls -la *.db

# 如果没有数据库文件，需要初始化
# （通常在首次启动时自动创建）
```

---

### 方案 3：修复前端 API 调用（如果参数格式有问题）

**当前代码**：
```typescript
// character.api.ts
export const createCategory = async (data: CreateCategoryRequest) => {
  const response = await apiClient.post('/api/characters/categories/create', null, {
    params: data  // Query parameters
  })
  return response.data?.data
}
```

**如果后端期望 body 参数，修改为**：
```typescript
export const createCategory = async (data: CreateCategoryRequest) => {
  const response = await apiClient.post('/api/characters/categories/create', data)  // Body
  return response.data?.data
}
```

**但根据后端代码，当前方式是正确的** ✅

---

## 📋 完整的测试流程

### 1. 启动后端服务
```bash
cd /Users/harrison/myDocument/novelai/backend
./start-dev.sh
```

### 2. 等待服务启动
```bash
# 等待 10 秒
sleep 10

# 测试健康检查
curl http://localhost:8000/health
```

### 3. 测试角色分类接口（无需认证的测试）
```bash
# 如果接口需要认证，这个会返回 401
curl http://localhost:8000/api/characters/categories/list
```

### 4. 前端测试
1. 打开浏览器
2. 访问 http://localhost:5173（或前端端口）
3. 登录
4. 打开项目
5. 点击右侧工具栏的"角色"按钮
6. 查看是否正常加载

### 5. 查看错误信息
- 浏览器控制台（Console）
- 网络请求（Network）
- 后端日志

---

## 🔍 具体错误信息分析

### ERR_BAD_REQUEST 可能的含义

1. **400 Bad Request**
   - 参数验证失败
   - 缺少必需参数
   - 参数格式错误

2. **401 Unauthorized**
   - 未登录
   - Token 无效或过期

3. **403 Forbidden**
   - 没有权限访问资源

4. **404 Not Found**
   - 路由不存在
   - 资源不存在

5. **500 Internal Server Error**
   - 服务器内部错误
   - 数据库错误
   - 代码异常

---

## 💡 建议

### 立即执行
1. **启动后端服务**
2. **重新登录**
3. **查看具体错误信息**（浏览器 Network 标签）

### 调试技巧
1. 打开浏览器开发者工具
2. 切换到 Network 标签
3. 刷新页面
4. 点击失败的请求
5. 查看 Response 内容

### 常见解决方案
- 90% 的情况：后端服务未启动
- 5% 的情况：未登录或 token 过期
- 5% 的情况：其他问题（数据库、参数等）

---

**下一步：请提供具体的错误信息（浏览器 Network 标签中的 Response）** 🔍
