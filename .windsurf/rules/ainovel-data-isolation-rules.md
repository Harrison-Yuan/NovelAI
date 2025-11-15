---
trigger: always_on
description: 用户数据隔离规范，确保用户数据完全隔离
globs: ["backend/**/*.py", "frontend/src/**/*.ts", "frontend/src/**/*.tsx"]
---

# AINovel 用户数据隔离规范

本规范确保所有用户数据完全隔离，每个用户的数据不会影响其他用户的数据。

## 1. 数据库层面的隔离

- **用户ID关联**: 所有用户相关的数据表必须包含`user_id`外键字段
- **查询过滤**: 所有查询必须包含用户ID过滤条件，禁止不带用户ID的全表查询
- **ORM层约束**: 在ORM模型定义中，强制使用`query_filter`限制查询范围
- **多租户策略**: 使用Row-Level Security (RLS) 确保数据库层面的隔离
- **存储过程和触发器**: 确保所有存储过程和触发器都考虑到用户隔离

## 2. API接口隔离

- **身份验证**: 所有API端点必须进行身份验证（除公开接口外）
- **授权检查**: 在每个API处理函数中，必须验证当前用户是否有权访问请求的资源
- **参数验证**: 验证所有输入参数，确保不会跨越用户边界
- **响应过滤**: 所有响应数据必须经过过滤，只返回当前用户有权访问的数据
- **批量操作限制**: 批量操作必须在同一用户的资源范围内执行

## 3. 前端状态管理

- **用户状态**: 用户状态存储在Redux/Context中，并在每次切换用户时完全清除
- **本地存储**: localStorage和sessionStorage中的用户数据必须在退出登录时清除
- **数据缓存**: 前端缓存策略必须考虑用户隔离，避免用户间数据泄露
- **URL参数**: 避免在URL中包含敏感用户数据，必须使用用户无关的ID或哈希

## 4. 文件存储隔离

- **路径隔离**: 用户上传的文件必须存储在独立路径中，如`/storage/{user_id}/`
- **权限控制**: 文件系统权限必须确保用户只能访问自己的文件
- **元数据隔离**: 文件元数据必须包含所有者信息，并在API层进行权限验证
- **公共资源**: 共享资源必须明确标记为公共，并通过专门的授权机制管理

## 5. 后端服务隔离

- **会话管理**: 用户会话不得共享，每个会话必须验证用户身份
- **缓存策略**: Redis或其他缓存系统中的用户数据必须使用包含用户ID的键
- **后台任务**: 异步任务必须携带用户上下文，确保在正确的用户空间执行
- **第三方集成**: 与外部服务集成时必须传递用户上下文，确保数据隔离

## 6. 安全审计与检查

- **代码审查**: 所有涉及用户数据的代码必须进行安全审查，确认隔离措施有效
- **自动化测试**: 编写测试用例验证数据隔离，包括尝试越权访问的测试
- **日志记录**: 所有数据访问操作必须记录日志，包括用户ID、操作类型和时间戳
- **定期审计**: 定期审查日志和数据访问模式，检测潜在的隔离问题

## 7. 错误处理

- **安全错误信息**: 错误信息不得泄露其他用户的信息
- **资源不存在**: 当请求不存在或无权访问的资源时，返回统一的404错误，不区分两种情况
- **批量操作失败**: 批量操作中的部分失败不应泄露其他用户的资源信息

## 实现示例

### 后端API身份验证与授权

```python
@router.get("/works/{work_id}")
async def get_work(work_id: int, current_user: User = Depends(get_current_user)):
    work = await db.works.get(id=work_id)
    
    # 验证资源所有权
    if not work or work.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Work not found")
        
    return work
```

### 前端数据请求

```typescript
// 正确示例：获取用户自己的作品
const fetchUserWorks = async () => {
  const response = await api.get('/api/works', {
    headers: { Authorization: `Bearer ${userToken}` }
  });
  return response.data;
};

// 错误示例：直接指定用户ID
const fetchWorksWrong = async (userId: number) => {
  // 错误：不应允许通过参数指定查询其他用户的作品
  const response = await api.get(`/api/users/${userId}/works`);
  return response.data;
};
```

遵循以上规范可确保AINovel系统中的用户数据完全隔离，防止数据泄露和越权访问。
