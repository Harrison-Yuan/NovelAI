# 作品保存功能使用说明

## 功能概述

实现了前端点击保存作品基本信息时对接后端API的完整功能，支持作品基本信息和世界观构建的保存与更新。

## 实现内容

### 1. 后端API支持
- ✅ **作品创建接口**: `POST /api/works/create`
- ✅ **作品更新接口**: `PUT /api/works/{work_id}`
- ✅ **作品列表接口**: `GET /api/works/list`
- ✅ **作品详情接口**: `GET /api/works/{work_id}`
- ✅ **数据结构**: 支持基本信息 + 世界观构建的完整数据模型

### 2. 前端功能实现

#### 作品基本信息页面 (GenrePage)
- ✅ **保存按钮**: 点击"保存并继续"调用API
- ✅ **数据验证**: 必填字段验证（作品名称、类型、风格）
- ✅ **加载状态**: 保存中显示加载动画
- ✅ **错误处理**: 完善的错误提示和异常处理
- ✅ **状态管理**: 全局状态同步和localStorage持久化

#### 世界观构建页面 (WorldbuildingPage)
- ✅ **完整保存**: 保存基本信息 + 世界观设定
- ✅ **智能更新**: 自动检测是创建还是更新作品
- ✅ **数据持久化**: 作品ID的localStorage存储
- ✅ **状态同步**: 与全局状态管理器同步

### 3. 数据流程

```
用户输入 → 全局状态 → API数据转换 → 后端保存 → 响应处理 → 状态更新
```

#### 数据转换映射
```typescript
前端数据 → 后端API格式
workTitle → work_name
selectedGenre → novel_genre  
selectedStyle → writing_style
environment → environment_setting
society → social_structure
rules → rule_system
history → historical_background
```

### 4. 技术特点

#### 类型安全
- ✅ **TypeScript接口**: `WorkCreateData` 类型定义
- ✅ **Schema验证**: 后端Pydantic模型验证
- ✅ **数据转换**: 严格的类型检查和转换

#### 错误处理
- ✅ **网络错误**: 连接超时、服务器错误
- ✅ **验证错误**: 字段缺失、格式错误
- ✅ **用户反馈**: 友好的错误提示信息

#### 状态管理
- ✅ **Jotai原子化**: 细粒度状态管理
- ✅ **持久化**: localStorage保存关键数据
- ✅ **同步机制**: 页面间数据一致性

## 使用方法

### 1. 基本信息保存

1. 在作品类型与风格页面填写：
   - 作品名称 (必填)
   - 小说类型 (必填)
   - 写作风格 (必填)

2. 点击"保存并继续"按钮

3. 系统自动：
   - 验证必填字段
   - 调用API保存数据
   - 显示保存状态
   - 跳转到下一页面

### 2. 世界观设定保存

1. 在世界观构建页面填写：
   - 环境设定
   - 社会结构
   - 规则体系
   - 历史背景

2. 点击"完成创建"按钮

3. 系统自动：
   - 合并基本信息和世界观数据
   - 判断创建或更新模式
   - 调用相应API接口
   - 处理响应结果

### 3. 测试功能

访问测试页面验证保存功能：
```typescript
// 导入测试组件
import TestWorkSave from '@/pages/TestWorkSave';

// 在路由中添加测试页面
{
  path: '/test-work-save',
  element: <TestWorkSave />
}
```

## API接口详情

### 创建作品
```http
POST /api/works/create
Content-Type: application/json
Authorization: Bearer {token}

{
  "work_name": "作品名称",
  "novel_genre": "小说类型", 
  "writing_style": "写作风格",
  "basic_info_extra": {},
  "worldbuilding": {
    "environment_setting": "环境设定",
    "social_structure": "社会结构", 
    "rule_system": "规则体系",
    "historical_background": "历史背景",
    "worldbuilding_extra": {}
  }
}
```

### 响应格式
```json
{
  "success": true,
  "message": "作品创建成功",
  "data": {
    "id": "abc123",
    "work_name": "作品名称",
    "novel_genre": "小说类型",
    "writing_style": "写作风格", 
    "worldbuilding": {
      "environment_setting": "环境设定",
      "social_structure": "社会结构",
      "rule_system": "规则体系", 
      "historical_background": "历史背景"
    },
    "created_at": "2024-01-01T00:00:00",
    "updated_at": "2024-01-01T00:00:00"
  }
}
```

## 数据流时序图

```mermaid
sequenceDiagram
    participant U as 用户
    participant F as 前端页面  
    participant S as 状态管理
    participant A as API层
    participant B as 后端API
    participant D as 数据库

    U->>F: 填写表单
    F->>S: 更新状态
    U->>F: 点击保存
    F->>F: 验证数据
    F->>A: 调用createWork
    A->>B: POST /api/works/create
    B->>D: 保存到数据库
    D-->>B: 返回保存结果
    B-->>A: API响应
    A-->>F: 处理响应
    F->>S: 更新状态
    F->>F: 显示结果
    F-->>U: 用户反馈
```

## 注意事项

1. **认证要求**: 所有API调用需要有效的用户token
2. **数据验证**: 前端和后端都有完整的数据验证
3. **错误处理**: 网络异常、服务器错误都有相应处理
4. **状态一致**: 页面间跳转时数据状态保持一致
5. **用户体验**: 保存过程有明确的加载和反馈状态

## 故障排除

### 常见问题

1. **保存失败 - 认证错误**
   - 检查用户是否已登录
   - 验证token是否有效

2. **保存失败 - 验证错误** 
   - 检查必填字段是否完整
   - 验证字段格式是否正确

3. **保存失败 - 网络错误**
   - 检查后端服务是否启动
   - 验证API接口是否可访问

4. **状态不同步**
   - 清除localStorage缓存
   - 刷新页面重新初始化

### 调试方法

1. **开发者工具**
   - 查看Network面板的API请求
   - 检查Console的错误日志

2. **后端日志**
   - 查看服务器日志文件
   - 检查数据库连接状态

3. **状态检查**
   - 使用Redux DevTools查看状态
   - 检查localStorage存储内容

## 未来扩展

1. **离线保存**: 网络断开时的本地缓存
2. **自动保存**: 定时自动保存草稿
3. **版本控制**: 作品修改历史记录
4. **协作编辑**: 多用户同时编辑支持
5. **数据导出**: 支持多种格式导出作品数据 