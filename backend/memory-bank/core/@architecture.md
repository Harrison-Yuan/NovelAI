# 系统架构说明

> 版本：v2.0
> 更新时间：2026-02-25

## 整体架构

```
NovelAI 小说编辑器
├── Frontend (Electron + React)
├── Backend (FastAPI + Python)
│   ├── API Layer
│   ├── Service Layer
│   ├── Data Layer
│   └── Agent Layer (Supervisor + Subagents)
└── Local Storage
    ├── 项目文件 (chapters/*.md)
    ├── 索引数据 (.novelai/indexes/)
    └── SQLite (checkpoint, 用户认证)
```

## 数据架构

### 数据层次（Ln 索引体系）
```
L0: 原始文本 (chapters/*.md)
  ↓
L1: 章节索引 (.novelai/indexes/l1_index/*.json)
    - 事件、角色、关系、伏笔、冲突
  ↓
L2: 剧情弧 (.novelai/indexes/ln_index/L2/*.json)
    - 10章聚合摘要
  ↓
L3: 篇章 (.novelai/indexes/ln_index/L3/*.json)
  ↓
L4: 全局大纲 (.novelai/indexes/ln_index/L4/*.json)
```

### 数据流向
```
用户操作
  ↓
Frontend
  ↓
API (FastAPI)
  ↓
Service Layer (NovelContextService)
  ↓
Data Layer (L1/Ln 索引 + 本地文件)
  ↓
返回结果
```

## Agent 架构（Supervisor + Subagents）

### 星形拓扑
```
                  用户输入
                     ↓
                intent_router
                     ↓
                 Supervisor ⭐ (唯一大脑)
                     ↓
        ┌────────────┼────────────┐
        ↓            ↓            ↓
   LoreKeeper  Ghostwriter  Architect  Polisher
   (查询)       (创作)       (大纲)     (润色)
        ↓            ↓            ↓
        └────────────┼────────────┘
                     ↓
                  output
```

### 核心特点
- **Supervisor**: 唯一决策者，动态调度 Workers
- **Subagents**: 独立子图，完成后回到 Supervisor
- **Scratchpad**: Workers 间通过 scratchpad 传递数据
- **智能上下文**: 分层加载（L0-L3），按需注入

## 核心模块

### 1. 项目管理
- **位置**: `app/services/project/`
- **职责**: 管理项目上下文（project_context 单例）
- **存储**: 本地文件 + SQLite checkpoint

### 2. 索引系统
- **位置**: `app/services/summary/`
- **职责**: L1/Ln 索引提取和查询
- **核心服务**: `NovelContextService`（统一查询门面）
- **数据**: 本地 JSON 文件

### 3. 搜索系统
- **位置**: `app/services/search/`
- **职责**: 向量搜索、混合搜索
- **数据**: LanceDB 向量索引

### 4. Agent 系统
- **位置**: `app/langgraph_agent/`
- **架构**: Supervisor + 4 个 Subagents
- **上下文**: smart_context_loader（分层按需加载）
- **持久化**: AsyncSqliteSaver (checkpoint)

## 关键原则

1. **本地优先**: 项目数据存储在本地文件系统
2. **混合存储**: 
   - 项目数据 → 本地文件
   - Checkpoint → SQLite
   - 用户认证 → SQLite
3. **上下文驱动**: 基于 memory-bank + 智能上下文加载
4. **分层清晰**: 数据/服务/API 分离
5. **动态决策**: Supervisor 每走一步看一步
