# AINovel项目 - Cursor规则文件

## 1. 项目概述

AINovel是一个面向网文创作者的智能辅助创作平台，帮助作者进行小说构思、大纲管理、角色塑造、世界观建设和内容创作。项目遵循前后端分离架构，前端使用React+TypeScript，后端使用Python+FastAPI。

## 2. 项目功能模块说明

### 2.1 前端功能模块

AINovel前端采用了新版的三大支柱功能模块设计：

1. **世界观构建系统 (Worldbuilding OS)** 
   - 路径: `/workspace/worldbuilding-os`
   - 文件: `src/pages/workspace-new/worldbuilding-os/`
   - 核心页面: `MysteryEntropyPage.tsx`
   - 功能: 提供创作者构建故事世界的工具，包括世界观设定、地理环境、文化体系等

2. **角色矩阵 (Character Matrix)**
   - 路径: `/workspace/character-matrix`
   - 文件: `src/pages/workspace-new/character-matrix/`
   - 核心页面: `PersonalitySpectrumPage.tsx`
   - 功能: 帮助创作者塑造丰富立体的角色，构建角色关系网络，定义角色特性

3. **叙事引擎 (Narrative Engine)**
   - 路径: `/workspace/narrative-engine`
   - 文件: `src/pages/workspace-new/narrative-engine/`
   - 核心页面: `EmotionalValvePage.tsx`
   - 功能: 辅助创作者设计故事结构，管理情节，创建吸引人的叙事流程

4. **作品管理 (Works)**
   - 路径: `/workspace/works`
   - 文件: `src/pages/workspace-new/WorksPage/`
   - 功能: 管理作者的所有创作作品，包括创建、编辑、删除和组织作品

5. **素材库 (Materials)**
   - 路径: `/workspace/materials`
   - 文件: `src/pages/workspace-new/MaterialsPage/`
   - 功能: 存储和管理创作素材，如参考资料、图片、文字片段等

6. **大纲管理 (Outlines)**
   - 路径: `/workspace/outlines`
   - 文件: `src/pages/workspace-new/OutlinesPage/`
   - 功能: 创建和管理作品大纲，组织章节结构

7. **角色管理 (Characters)**
   - 路径: `/workspace/characters`
   - 文件: `src/pages/workspace-new/CharactersPage/`
   - 功能: 管理角色档案，定义角色属性和关系

8. **临时占位模块 (World Builder)**
   - 路径: `/workspace/` (各个功能模块路径)
   - 文件: `src/pages/world-builder/`
   - 功能: 作为临时占位页面，在新版模块完成前提供基本界面

### 2.2 后端功能模块

后端API通过`app/api/v1`提供以下功能接口：

1. **用户管理**
   - 文件: `app/api/v1/endpoints/users.py`
   - 功能: 用户注册、登录、密码重置、个人资料管理

2. **作品管理**
   - 文件: `app/api/v1/endpoints/works.py`
   - 功能: 创建、查询、更新、删除作品

3. **素材管理**
   - 文件: `app/api/v1/endpoints/materials.py`
   - 功能: 上传、分类、检索创作素材

4. **大纲管理**
   - 文件: `app/api/v1/endpoints/outlines.py`
   - 功能: 创建、组织作品大纲和章节结构

5. **角色管理**
   - 文件: `app/api/v1/endpoints/characters.py`
   - 功能: 创建、编辑角色信息和属性

6. **世界观构建**
   - 文件: `app/api/v1/endpoints/worldbuilding.py`
   - 功能: 管理世界观元素和设定

7. **支付功能**
   - 文件: `app/api/v1/endpoints/payments.py`
   - 功能: 处理订阅和支付相关操作

8. **认证服务**
   - 文件: `app/api/v1/auth.py`
   - 功能: 提供JWT认证和令牌刷新功能

### 2.3 路由结构说明

前端路由使用React Router v6的createBrowserRouter API，结构如下：

1. **根布局** - 包含HeaderBar，适用于所有页面
2. **主布局** - 适用于公开页面，如首页、功能介绍、定价
3. **工作区布局** - 适用于登录后的创作工作台
4. **认证布局** - 适用于登录、注册等认证页面

**唯一有效的路由配置文件：** `router/index.tsx`

**已废弃的路由文件**（如果存在，应删除）：
- `routes.tsx`
- `router.tsx`
- 其他重复的路由配置文件

### 2.4 旧版模块与新版映射关系

为避免创建重复的功能文件，下面说明旧版模块与新版模块的对应关系：

| 旧版模块 | 新版模块 | 说明 |
|---------|---------|------|
| content-pipeline | narrative-engine | 叙事引擎代替了旧版内容流水线 |
| story-architect | worldbuilding-os | 世界观构建系统代替了旧版故事构造师 |
| character-factory | character-matrix | 角色矩阵代替了旧版角色工厂 |
| world-builder | 临时占位组件 | 作为过渡期使用的临时世界构建页面 |

## 3. 文件命名规范

### 3.1 前端文件命名规范

#### 3.1.1 组件文件
- **页面组件**：`[Name]Page.tsx`
  - 例：`LoginPage.tsx`, `WorksPage.tsx`
- **布局组件**：`[Name]Layout.tsx`
  - 例：`MainLayout.tsx`, `WorkspaceLayout.tsx`
- **通用组件**：`[Name].tsx`
  - 例：`Button.tsx`, `Modal.tsx`
- **表单组件**：`[Name]Form.tsx`
  - 例：`LoginForm.tsx`, `RegisterForm.tsx`
- **弹窗组件**：`[Name]Modal.tsx`
  - 例：`CreateWorkModal.tsx`, `ConfirmDeleteModal.tsx`
- **卡片组件**：`[Name]Card.tsx`
  - 例：`WorkCard.tsx`, `CharacterCard.tsx`
- **列表组件**：`[Name]List.tsx`
  - 例：`WorksList.tsx`, `CharactersList.tsx`
- **列表项组件**：`[Name]Item.tsx`
  - 例：`WorkItem.tsx`, `CharacterItem.tsx`

#### 3.1.2 钩子文件
- 自定义钩子命名：`use[Name].ts`
  - 例：`useAuth.ts`, `useWorks.ts`

#### 3.1.3 工具函数文件
- 工具函数模块命名：采用动词或功能描述，使用小写
  - 例：`request.ts`, `formatter.ts`, `validator.ts`

#### 3.1.4 类型定义文件
- 类型定义文件：`[domain].ts`
  - 例：`api.ts`, `work.ts`, `character.ts`

#### 3.1.5 API接口文件
- API模块命名：对应后端资源命名
  - 例：`auth.ts`, `works.ts`, `characters.ts`

#### 3.1.6 样式文件
- 组件样式：`[Name].css` 或 `[Name].module.css`
  - 例：`Button.css`, `Modal.module.css`

### 3.2 后端文件命名规范

#### 3.2.1 API路由文件
- 路由模块：小写，复数形式
  - 例：`users.py`, `works.py`, `characters.py`

#### 3.2.2 模型文件
- 数据模型：单数形式，驼峰命名
  - 例：`User.py`, `Work.py`, `Character.py`

#### 3.2.3 模式文件
- Pydantic模式：对应模型名称 + `Schema`
  - 例：`user_schema.py`, `work_schema.py`

#### 3.2.4 服务文件
- 服务模块：对应资源 + `_service`
  - 例：`user_service.py`, `work_service.py`

#### 3.2.5 工具函数文件
- 工具函数模块：功能描述，小写下划线命名
  - 例：`auth_utils.py`, `file_utils.py`

## 4. 函数命名规范

### 4.1 前端函数命名规范

#### 4.1.1 组件函数
- 使用PascalCase命名，与文件名保持一致
  - 例：`function LoginPage() {...}`, `function WorkCard() {...}`

#### 4.1.2 事件处理函数
- 使用`handle`前缀 + 事件名
  - 例：`handleSubmit`, `handleChange`, `handleClick`

#### 4.1.3 API请求函数
- 使用HTTP方法作为动词前缀
  - 获取列表：`getWorks`, `getCharacters`
  - 获取单个资源：`getWork`, `getCharacter`
  - 创建资源：`createWork`, `createCharacter`
  - 更新资源：`updateWork`, `updateCharacter`
  - 删除资源：`deleteWork`, `deleteCharacter`

#### 4.1.4 工具函数
- 使用动词开头，清晰表达功能
  - 例：`formatDate`, `validateEmail`, `calculateWordCount`

#### 4.1.5 自定义钩子
- 使用`use`前缀，遵循React钩子命名规范
  - 例：`useWorks`, `useCharacters`, `useAuth`

### 4.2 后端函数命名规范

#### 4.2.1 API端点函数
- 使用小写下划线命名，表明操作和资源
  - 例：`get_works`, `create_work`, `update_work`, `delete_work`

#### 4.2.2 服务层函数
- 使用动词开头，清晰表达功能
  - 例：`get_work_by_id`, `create_new_work`, `update_work_details`

#### 4.2.3 工具函数
- 使用动词开头，小写下划线命名
  - 例：`verify_token`, `hash_password`, `generate_unique_slug`

#### 4.2.4 数据库操作函数
- 使用动词开头，表明数据库操作
  - 例：`get_user_by_email`, `create_work_record`, `update_character_data`

## 5. 统一接口规范

### 5.1 API响应格式

所有API响应应统一采用以下格式：

```json
{
  "success": true/false,
  "message": "操作成功/失败的消息",
  "data": {...},  // 可选，响应数据
  "code": 200     // 可选，状态码
}
```

错误响应格式：

```json
{
  "success": false,
  "message": "错误消息",
  "error_code": "ERROR_CODE",
  "details": {
    "field": "错误字段",
    "error": "错误详情"
  }
}
```

分页响应格式：

```json
{
  "success": true,
  "message": "操作成功",
  "data": {
    "items": [...],
    "total": 100,
    "page": 1,
    "page_size": 20,
    "total_pages": 5
  }
}
```

### 5.2 RESTful API路径命名规则

- 使用资源的复数形式表示集合
- 使用HTTP方法表示操作（GET, POST, PUT, DELETE）
- 使用嵌套路径表示资源关系

示例：
- GET `/api/v1/works` - 获取作品列表
- GET `/api/v1/works/{id}` - 获取单个作品
- POST `/api/v1/works` - 创建新作品
- PUT `/api/v1/works/{id}` - 更新作品
- DELETE `/api/v1/works/{id}` - 删除作品
- GET `/api/v1/works/{id}/chapters` - 获取作品的章节列表

### 5.3 请求参数规范

#### 5.3.1 查询参数

分页参数：
- `page`: 页码，默认1
- `size`: 每页条数，默认20
- `sort_by`: 排序字段
- `order`: 排序方向，`asc`或`desc`
- `search`: 搜索关键词

筛选参数：
- 使用字段名直接作为参数
- 例：`status=published`, `author_id=123`

#### 5.3.2 请求体参数

- 使用JSON格式
- 字段名使用camelCase（前端）或snake_case（后端）
- 严格类型校验
- 必选字段和可选字段明确标注

### 5.4 请求头规范

认证令牌：
- `Authorization: Bearer {token}`

内容类型：
- `Content-Type: application/json`

## 6. 前后端统一参数规范

### 6.1 命名风格统一

- 前端：使用camelCase风格
  - 例：`userId`, `workTitle`, `createdAt`

- 后端：使用snake_case风格
  - 例：`user_id`, `work_title`, `created_at`

### 6.2 参数转换处理

- 前端发送请求时，将camelCase转为snake_case
- 后端返回数据时，保持snake_case格式
- 前端收到响应后，将snake_case转为camelCase

### 6.3 通用参数名称

| 前端参数名 | 后端参数名 | 描述 |
|-----------|-----------|------|
| id | id | 资源唯一标识符 |
| userId | user_id | 用户ID |
| workId | work_id | 作品ID |
| characterId | character_id | 角色ID |
| chapterId | chapter_id | 章节ID |
| createdAt | created_at | 创建时间 |
| updatedAt | updated_at | 更新时间 |
| pageSize | page_size | 分页大小 |
| currentPage | current_page | 当前页码 |

### 6.4 枚举值规范

- 使用全大写下划线格式定义枚举键
- 使用小写格式作为实际值
- 前后端保持一致

示例：
```typescript
// 前端
export enum NovelStatus {
  DRAFT = 'draft',
  PUBLISHED = 'published',
  COMPLETED = 'completed',
  ARCHIVED = 'archived'
}

# 后端
class NovelStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    COMPLETED = "completed"
    ARCHIVED = "archived"
```

## 7. 代码风格规范

### 7.1 前端代码风格

- 使用ESLint和Prettier保持一致的代码风格
- 使用TypeScript严格模式
- 组件使用函数式组件和React Hooks
- 使用Tailwind的组合实用工具优先开发
- 复杂UI组件使用HeadlessUI库

### 7.2 后端代码风格

- 使用Black和isort保持一致的代码风格
- 使用类型注解
- 使用Pydantic进行数据验证
- API路由使用依赖注入

## 8. 注释规范

### 8.1 前端注释规范

- 组件头部添加描述注释
```typescript
/**
 * WorkCard组件 - 展示作品卡片
 * @param work - 作品信息
 * @param onEdit - 编辑回调
 * @param onDelete - 删除回调
 */
```

- 复杂逻辑添加内联注释
```typescript
// 根据作品状态设置不同的样式
const cardStyle = work.status === 'published' 
  ? 'border-green-500' 
  : 'border-gray-300';
```

### 8.2 后端注释规范

- 函数使用DocString
```python
def get_work_by_id(work_id: int) -> Work:
    """
    根据ID获取作品
    
    Args:
        work_id: 作品ID
    
    Returns:
        Work: 作品对象
    
    Raises:
        HTTPException: 当作品不存在时
    """
```

- 复杂逻辑添加内联注释
```python
# 检查用户是否有权限修改该作品
if work.author_id != current_user.id and not current_user.is_admin:
    raise HTTPException(status_code=403, detail="没有权限")
```

## 9. 项目文件夹结构说明

### 9.1 前端文件夹结构

```
frontend/
├── public/                  # 静态资源
├── src/
│   ├── api/                 # API调用封装
│   │   ├── auth.ts          # 认证相关API
│   │   ├── payment.ts       # 支付相关API
│   │   └── chapter.ts       # 章节相关API
│   ├── assets/              # 图片、SVG等资源文件
│   ├── components/          # 共享组件
│   │   ├── common/          # 通用组件(Logo等)
│   │   ├── ui/              # UI组件库
│   │   ├── auth/            # 认证相关组件
│   │   └── works/           # 作品相关组件
│   ├── hooks/               # 自定义React Hooks
│   ├── layouts/             # 布局组件
│   │   ├── AuthLayout.tsx   # 认证页面布局
│   │   ├── MainLayout.tsx   # 主页面布局
│   │   ├── HeaderBar.tsx    # 顶部导航栏
│   │   └── WorkspaceLayout.tsx # 工作区布局
│   ├── lib/                 # 通用库和工具函数
│   ├── pages/               # 页面组件
│   │   ├── auth/            # 认证相关页面
│   │   ├── world-builder/   # 临时占位用的世界构建页面
│   │   └── workspace-new/   # 新版工作区页面
│   │       ├── WorksPage/         # 作品管理页面
│   │       ├── MaterialsPage/     # 素材库页面
│   │       ├── OutlinesPage/      # 大纲管理页面
│   │       ├── CharactersPage/    # 角色管理页面
│   │       ├── WorldbuildingPage/ # 世界观管理页面
│   │       ├── worldbuilding-os/  # 世界观构建系统
│   │       ├── character-matrix/  # 角色矩阵
│   │       ├── narrative-engine/  # 叙事引擎
│   │       └── components/        # 工作区共享组件
│   ├── router/               # 路由配置
│   │   └── index.tsx         # 统一路由文件
│   ├── store/                # 全局状态管理
│   ├── styles/               # 全局样式
│   ├── theme/                # 主题配置
│   ├── types/                # TypeScript类型定义
│   ├── utils/                # 工具函数
│   │   └── request.ts        # 网络请求工具
│   ├── App.tsx               # 应用入口组件
│   └── main.tsx              # 应用入口文件
```

### 9.2 后端文件夹结构

```
backend/
├── alembic/                 # 数据库迁移
├── app/                     # 应用代码
│   ├── api/                 # API路由
│   │   ├── deps.py          # 依赖函数
│   │   └── v1/              # API版本1
│   │       ├── api.py       # API路由注册
│   │       └── endpoints/   # API端点
│   │           ├── users.py        # 用户相关
│   │           ├── works.py        # 作品相关
│   │           ├── materials.py    # 素材相关
│   │           ├── outlines.py     # 大纲相关
│   │           ├── characters.py   # 角色相关
│   │           ├── worldbuilding.py # 世界观相关
│   │           └── payments.py     # 支付相关
│   ├── core/                # 核心配置
│   │   ├── config.py        # 应用配置
│   │   ├── security.py      # 安全相关
│   │   └── settings.py      # 设置
│   ├── db/                  # 数据库
│   │   ├── base.py          # 基础模型
│   │   └── session.py       # 会话管理
│   ├── models/              # 数据模型
│   ├── payment/             # 支付相关
│   ├── schemas/             # Pydantic模式
│   │   └── base.py          # 基础模式
│   ├── services/            # 业务逻辑服务
│   │   ├── email_service.py # 邮件服务
│   │   └── verification_service.py # 验证服务
│   ├── utils/               # 工具函数
│   │   └── auth.py          # 认证工具
│   ├── config.py            # 配置
│   ├── database.py          # 数据库
│   ├── main.py              # 应用入口
│   └── models.py            # 数据模型
├── run.py                   # 启动脚本
└── requirements.txt         # 依赖列表
```

## 10. 重要规范说明

### 10.1 路由系统规范

- 前端使用React Router v6的createBrowserRouter API
- 统一使用`router/index.tsx`作为唯一的路由定义文件
- 不要创建如`routes.tsx`或其他重复路由配置文件
- 根布局组件(RootLayout)必须包含HeaderBar和Outlet
- 路由结构采用嵌套式，利用Outlet组件组织布局

### 10.2 API调用规范

- 前端统一使用`utils/request.ts`中的封装函数发起请求
- API模块按资源类型划分，存放在`src/api/`目录下
- 后端API统一使用`app/api/v1/endpoints/`下的模块提供服务
- 支付相关API使用`app/api/v1/endpoints/payments.py`而非`app/routes/payment.py`
- API响应格式必须遵循5.1节定义的统一格式

### 10.3 文件创建规范

- 创建新组件前，先检查是否有类似组件可复用
- 新功能模块应遵循现有的目录结构和命名规范
- 不要在`src/pages`目录下创建重复的功能模块
- 组件应按功能模块分类存放，避免散乱放置
- 已弃用的旧页面模块应删除，避免占用空间和造成混淆

### 10.4 导入路径规范

- 使用`@/`作为src目录的别名前缀
- 导入组件时优先使用相对路径，其次使用别名路径
- 导入顺序：React相关 > 第三方库 > 项目组件 > 工具函数 > 类型和常量

### 10.5 状态管理规范

- 简单状态使用React内置hooks
- 跨组件状态使用Jotai进行管理
- 用户认证状态存储在全局状态
- 工作区相关状态使用专门的store管理

### 10.6 后端路由规范

- 所有API端点应放置在`app/api/v1/endpoints/`目录下
- 旧版路由(`app/routes/payment.py`等)应移至api目录结构中
- 确保在`app/api/v1/api.py`中正确注册所有路由
- 使用依赖注入方式处理认证和权限

### 10.7 避免重复功能模块规范

以下是需要特别注意的重复功能创建情况：

1. **不要创建重复的路由系统**
   - 所有路由必须定义在`src/router/index.tsx`
   - 禁止创建`src/routes.tsx`或其他路由定义文件

2. **避免创建重复的页面模块**
   - 新工作区页面应放在`src/pages/workspace-new/`下
   - 不要在`src/pages`根目录创建与工作区相关的页面

3. **禁止创建与三大支柱功能重复的模块**
   - 世界观构建相关功能统一使用`worldbuilding-os`
   - 角色管理相关功能统一使用`character-matrix`
   - 叙事相关功能统一使用`narrative-engine`

4. **避免重复API端点**
   - 支付功能必须使用`app/api/v1/endpoints/payments.py`
   - 不要创建`app/routes/payment.py`之外的支付接口

5. **临时占位模块使用规范**
   - `world-builder`仅作为临时占位组件
   - 新功能应按照对应的新版模块位置创建

## 11. 单元测试规范

### 11.1 前端测试规范

- 使用Vitest进行单元测试
- 文件命名：`[Name].test.tsx` 或 `[Name].spec.tsx`
- 测试覆盖关键业务逻辑和组件

### 11.2 后端测试规范

- 使用pytest进行单元测试
- 文件命名：`test_[name].py`
- 测试覆盖API端点、服务层和工具函数

## 12. 版本控制和协作规范

### 12.1 Git分支管理

- `main`: 主分支，用于生产环境
- `develop`: 开发分支，用于集成开发成果
- `feature/*`: 功能分支，用于开发新功能
- `bugfix/*`: 修复分支，用于修复bug
- `release/*`: 发布分支，用于准备发布

### 12.2 提交信息规范

使用Angular提交规范：
- `feat`: 新功能
- `fix`: 修复bug
- `docs`: 文档更新
- `style`: 代码格式调整
- `refactor`: 代码重构
- `perf`: 性能优化
- `test`: 添加或修改测试
- `chore`: 构建过程或辅助工具的变动