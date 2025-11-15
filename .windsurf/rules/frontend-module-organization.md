---
trigger: model_decision
description: 
globs: 
---
# 前端功能模块组织结构规范

在AINovel项目中，前端代码组织采用**功能模块化**的结构，即同一个功能模块的所有相关组件、页面和资源都应放在同一个文件夹下，以保持代码的高内聚低耦合。

## 基本原则

1. **按功能划分**：将代码按照业务功能划分为不同的模块
2. **模块自治**：每个模块都应该相对独立，减少跨模块依赖
3. **内部清晰**：模块内部结构应清晰可辨，使用子文件夹进一步组织

## 目录结构示例

以创建小说作品功能为例，目录结构应该如下：

```
src/
└── features/
    └── workCreation/                  # 作品创建功能模块
        ├── index.ts                   # 导出模块内容å
        ├── workCreationRoutes.tsx     # 模块内路由配置
        ├── types.ts                   # 模块内类型定义
        ├── hooks/                     # 模块特定钩子
        │   ├── useWorkForm.ts
        │   └── useWorkValidation.ts
        ├── components/                # 模块共享组件
        │   ├── WorkProgressBar.tsx
        │   └── WorkStepNavigation.tsx
        ├── services/                  # 模块服务
        │   └── workCreationApi.ts
        ├── inspiration/               # 配置灵感子模块
        │   ├── InspirationPage.tsx    # 灵感页面组件
        │   ├── components/            # 灵感相关组件
        │   │   ├── InspirationForm.tsx
        │   │   ├── InspirationCanvas.tsx
        │   │   └── AIPromptGenerator.tsx
        │   └── hooks/                 # 灵感相关钩子
        │       └── useInspirationSuggestions.ts
        ├── genre/                     # 小说类型子模块
        │   ├── GenrePage.tsx          # 类型页面组件
        │   ├── components/            # 类型相关组件
        │   │   ├── GenreSelector.tsx
        │   │   ├── StyleOptions.tsx
        │   │   └── GenreDescription.tsx
        │   └── data/                  # 类型相关数据
        │       └── genreList.ts
        └── worldbuilding/             # 世界观子模块
            ├── WorldbuildingPage.tsx  # 世界观页面组件
            ├── components/            # 世界观相关组件
            │   ├── WorldElements.tsx
            │   ├── RuleSystem.tsx
            │   └── CharacterRelations.tsx
            └── hooks/                 # 世界观相关钩子
                └── useWorldElements.ts
```

## 命名约定

- 主功能模块使用**小驼峰**命名：`workCreation`, `characterDesign`
- 子功能模块也使用**小驼峰**命名：`inspiration`, `genre`, `worldbuilding`
- 页面组件使用**大驼峰+Page**后缀：`InspirationPage.tsx`, `GenrePage.tsx`
- 页面内组件使用**大驼峰**命名：`InspirationForm.tsx`, `GenreSelector.tsx`

## 模块间共享

如果某些组件、钩子或工具需要在多个功能模块间共享，应将它们提取到共享目录中：

```
src/
├── features/             # 功能模块
├── components/           # 全局共享组件
├── hooks/                # 全局共享钩子
└── utils/                # 全局共享工具函数
```

## 数据流

- 模块内数据流尽量保持在模块内部
- 模块间的数据通信应通过全局状态管理（如Jotai）或组件属性传递
- 避免模块间直接导入其他模块的内部组件或状态

## 路由结构

路由结构应与模块结构保持一致：

```
/works/create                  # 作品创建主页
/works/create/inspiration      # 配置灵感页
/works/create/genre            # 小说类型页
/works/create/worldbuilding    # 世界观页
```

## 模块导出

每个模块应在根目录有一个`index.ts`文件，明确导出模块对外提供的内容，作为模块的公共API：

```typescript
// workCreation/index.ts
export { default as WorkCreationPage } from './WorkCreationPage';
export { workCreationRoutes } from './workCreationRoutes';
export type { WorkCreationForm } from './types';
```

遵循这种模块化的组织结构，有助于代码的维护和扩展，同时使开发者能够快速找到并理解相关代码。
