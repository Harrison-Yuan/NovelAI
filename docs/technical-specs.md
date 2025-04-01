# 智能小说创作平台 - 技术规范文档

## 1. 系统架构

### 1.1 技术栈选型

#### 前端技术栈
- React (v19.0.0)
- TypeScript
- Vite (v6.2.0)
- MUI (Material-UI v5)
- Headless UI
- Tailwind CSS
- React Router (v7.4.0)
- Axios
- React Query
- React Hook Form + Zod
- Jotai (状态管理)
- Google reCAPTCHA
#### 后端技术栈
- Python
- FastAPI
- PostgreSQL
- SQLAlchemy
- JWT认证
- OpenAI API集成
- 短信服务：互亿无线

### 1.2 系统架构图```
前端应用 <-> API网关 <-> 后端服务 <-> 数据库/缓存
                          |
                          v
                     AI服务/存储```

### 1.3 目录结构

```
/frontend
|-- src/
|-- |-- api/          # API接口文件
|   |-- assets/       # 静态资源文件
|   |-- components/   # 可复用组件
|   |-- hooks/        # 自定义hooks
|   |-- layouts/      # 布局组件
|   |-- pages/        # 页面组件
|   |   |-- auth/     # 认证相关页面
|   |   |-- workspace/    # 工作台相关页面
|   |-- store/       # 状态管理
|   |-- router/       # 路由配置
|   |-- styles/       # 样式文件
|   |-- types/        # 类型定义
|   |-- utils/        # 工具函数
|   |   |-- requests.ts/     # 请求封装
|   |-- App.tsx       # 主应用组件
|   |-- main.tsx      # 入口文件
|-- public/           # 公共资源
|-- package.json      # 依赖管理
|-- vite.config.ts    # Vite配置文件
|-- tsconfig.json     # TypeScript配置

/backend
|-- app/              # 应用代码
|   |-- api/          # API路由
|   |-- core/         # 核心配置
|   |-- db/          # 数据库模型和会话
|   |-- models/      # Pydantic模型
|   |-- services/    # 业务逻辑服务
|   |-- utils/       # 工具函数
|   |-- main.py      # 应用入口
|-- requirements.txt  # 依赖管理
|-- alembic/         # 数据库迁移
```

## 2. API规范

### 2.1 基础规范

#### 请求格式
- 使用RESTful风格API
- 请求体使用JSON格式
- 请求头包含：
  - Content-Type: application/json
  - Authorization: Bearer {token}

#### 响应格式
```json
{
  "success": boolean,  // 请求是否成功
  "code": number,      // 状态码
  "message": string,   // 消息说明
  "data": any | null   // 响应数据
}
```

### 2.2 API接口定义

#### 用户认证API
- POST /api/auth/register - 用户注册
- POST /api/auth/login - 用户登录
- POST /api/auth/logout - 用户登出
- GET /api/auth/me - 获取当前用户信息
- PUT /api/auth/me - 更新用户信息
- POST /api/auth/password - 更改密码
- POST /api/auth/forgot-password - 忘记密码

#### 作品管理API
- GET /api/works - 获取作品列表
- POST /api/works - 创建新作品
- GET /api/works/{id} - 获取单个作品详情
- PUT /api/works/{id} - 更新作品
- DELETE /api/works/{id} - 删除作品
- GET /api/works/{id}/stats - 获取作品统计数据

#### AI功能API
- POST /api/ai/outline - 生成故事大纲
- POST /api/ai/character - 生成角色设定
- POST /api/ai/continue - 内容续写
- POST /api/works/{id}/suggestions - 获取AI写作建议

## 3. 数据库设计

### 3.1 数据库表结构

#### users表
```sql
CREATE TABLE users (
    id UUID PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
```



## 4. 前端实现规范

### 4.1 组件开发规范


#### 状态管理
- 使用React Jotai 官方稳定轻量库


### 4.2 样式规范

#### MUI主题配置
```typescript
// src/styles/theme.ts
const theme = {
  colors: {
    brand: {
      50: "#f0f9ff",
      // ...其他色阶
      500: "#0ea5e9",
    }
  },
  fonts: {
    heading: "'Inter', sans-serif",
    body: "'Inter', sans-serif",
  },
  components: {
    Button: {
      // 按钮样式配置
    },
    // 其他组件样式
  }
};
```

#### 响应式设计
```typescript
// 响应式样式示例
const styles = {
  container: {
    width: { base: "100%", md: "80%", lg: "1200px" },
    padding: { base: 4, md: 6, lg: 8 },
  }
};
```

## 5. 后端实现规范

### 5.1 代码组织

#### 路由定义
```python
# app/api/endpoints/works.py
from fastapi import APIRouter, Depends
from app.services import works
from app.models import Work

router = APIRouter()

@router.get("/{work_id}")
async def get_work(work_id: str):
    return await works.get_work(work_id)
```

#### 服务层实现
```python
# app/services/works.py
from app.models import Work
from app.db import database

async def get_work(work_id: str) -> Work:
    query = works.select().where(works.c.id == work_id)
    return await database.fetch_one(query)
```

### 5.2 错误处理

#### 全局异常处理
```python
# app/core/errors.py
from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse

async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "code": exc.status_code,
            "message": exc.detail,
            "data": None
        }
    )
```

## 6. 部署规范 服务器部署使用docker部署

### 6.1 环境配置

#### 开发环境
```bash
# 前端开发环境
npm install
npm run dev

# 后端开发环境
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

#### 生产环境
```bash
# 前端构建
npm run build

# 后端部署
docker-compose up -d
```

### 6.2 CI/CD配置 使用jenkins

#### GitHub Actions工作流
```yaml
name: CI/CD

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - name: Run tests
        run: |
          npm install
          npm test
  
  deploy:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to production
        if: github.ref == 'refs/heads/main'
        run: |
          # 部署脚本
```

## 7. 监控与日志

### 7.1 日志配置

#### 后端日志
```python
# app/core/logger.py
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)
```

#### 前端日志
```typescript
// src/utils/logger.ts
const logger = {
  info: (message: string, ...args: any[]) => {
    console.log(message, ...args);
  },
  error: (message: string, ...args: any[]) => {
    console.error(message, ...args);
  }
};
```

