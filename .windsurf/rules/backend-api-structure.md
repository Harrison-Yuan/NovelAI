---
trigger: model_decision
description: 
globs: 
---
# 后端API路由结构规范

## 新的路由组织结构

1. **路由实现位置**: 所有API路由实现必须直接放在 `backend/app/api/endpoints/` 目录下
2. **禁止使用版本前缀**: 不使用v1等版本前缀，直接在endpoints目录下组织路由
3. **移除旧路径**: 所有之前在 `backend/app/api/v1/endpoints/` 目录下的路由实现必须移动到 `backend/app/api/endpoints/` 目录

## 路由注册规范

1. **集中注册点**: 所有路由必须在 [backend/app/api/router.py](mdc:backend/app/api/router.py) 中注册（需要创建此文件）
2. **禁止分散注册**: 严禁在多个文件中注册或配置路由
3. **删除旧注册点**: 必须删除 `backend/app/api/v1/api.py` 文件，将其功能移至 `backend/app/api/router.py`

## 路由迁移步骤

1. 将所有 `backend/app/api/v1/endpoints/*.py` 文件移动到 `backend/app/api/endpoints/` 目录
2. 创建新的 `backend/app/api/router.py` 文件，将 `backend/app/api/v1/api.py` 的内容迁移过来
3. 修改 [backend/app/main.py](mdc:backend/app/main.py) 中的路由注册代码，指向新的路由文件
4. 修改前端API请求路径，移除v1前缀

## API路由新结构

```
/api                           # 基础API前缀
├── /works                     # 作品相关API
├── /users                     # 用户相关API
├── /materials                 # 素材相关API
├── /outlines                  # 大纲相关API
├── /characters                # 角色相关API
├── /worldbuilding             # 世界观相关API
├── /payment                   # 支付相关API
└── /storage                   # 存储相关API
```

## 前端API调整指南

1. 修改 [frontend/src/api](mdc:frontend/src/api) 目录下所有API调用文件
2. 将请求路径从 `/api/v1/xxx` 改为 `/api/xxx`
3. 确保所有前端组件都使用更新后的API路径

## 文件结构变更

### 之前的结构
```
backend/app/api/
└── v1/
    ├── api.py                 # 路由注册点
    └── endpoints/             # 路由实现
        ├── works.py
        ├── users.py
        ├── ...
```

### 新的结构
```
backend/app/api/
├── router.py                  # 新的路由注册点
└── endpoints/                 # 路由实现
    ├── works.py
    ├── users.py
    ├── ...
```

## 注意事项

- 此变更是结构性重构，需要同步修改前后端代码
- 确保前端API请求路径与后端路由一致
- 移除所有与v1版本相关的代码和引用
