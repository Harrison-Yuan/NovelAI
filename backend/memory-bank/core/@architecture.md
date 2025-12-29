# 系统架构说明

## 整体架构

```
NovelAI 小说编辑器
├── Frontend (Electron + React)
├── Backend (FastAPI + Python)
│   ├── API Layer
│   ├── Service Layer
│   ├── Data Layer
│   └── Agent Layer
└── Local Storage
    ├── 项目文件
    └── 索引数据
```

## 数据架构

### 数据层次
```
L0: 原始文本 (chapters/*.md)
  ↓
L1: 章节索引 (事件、角色、关系)
  ↓
L2: 剧情弧 (10章聚合)
  ↓
L3: 篇章 (多个L2聚合)
  ↓
L4: 全局大纲
```

### 数据流向
```
用户操作
  ↓
Frontend
  ↓
API (FastAPI)
  ↓
Service Layer
  ↓
Data Layer (本地文件)
  ↓
返回结果
```

## 核心模块

### 1. 项目管理
- **位置**: `app/services/project/`
- **职责**: 管理项目上下文
- **不依赖**: 数据库

### 2. 索引系统
- **位置**: `app/services/summary/`
- **职责**: L1/L2/L3/L4 索引提取
- **数据**: 本地JSON文件

### 3. 搜索系统
- **位置**: `app/services/search/`
- **职责**: 向量搜索、混合搜索
- **数据**: Faiss索引

### 4. Agent系统
- **位置**: `app/langgraph_agent/`
- **职责**: AI助手功能
- **依赖**: memory-bank上下文

## 关键原则

1. **本地优先**: 所有数据存储在本地
2. **文件为主**: 不依赖数据库
3. **上下文驱动**: 基于memory-bank工作
4. **分层清晰**: 数据/服务/API分离
