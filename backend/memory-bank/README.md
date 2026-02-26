# Memory Bank 目录结构

> Agent 的长期知识库

## 📁 目录说明

### `/core/` - Agent 核心规则（自动加载）

这些文档会被 Agent 自动加载到上下文中：

- **@agent-rules.md** - Agent 行为规则
  - 核心原则（上下文优先、数据验证、动态决策等）
  - 项目隔离规则
  - 动态决策循环（Supervisor 架构）
  - 安全机制和执行限制
  - 失败处理规范

- **@architecture.md** - 系统架构说明
  - 整体架构（Frontend/Backend/Storage）
  - 数据架构（L1/L2/L3/L4 索引层次）
  - Agent 架构（Supervisor + Subagents）
  - 核心模块说明

- **@data-sources.md** - 数据来源规范
  - 章节数据（本地 Markdown 文件）
  - L1/Ln 索引数据（本地 JSON）
  - 向量索引（LanceDB）
  - SQLite 数据库（checkpoint、用户认证）
  - 会话历史（本地 JSON）

- **@task-planning.md** - 任务规划规则
  - Supervisor 动态决策架构
  - 动态决策循环
  - Scratchpad 机制
  - 创作任务流程（Plan-and-Execute）
  - 上下文预填充机制

### `/domains/` - 领域知识（按需加载）

根据任务类型自动加载相应领域的知识：

- **writing/** - 写作领域
  - 小说写作原则
  - 文风指导
  - 剧情设计

- **characters/** - 角色领域
  - 角色分析方法
  - 人物关系处理

- **analysis/** - 分析领域
  - 语义搜索策略
  - 数据分析方法

### `/dev-docs/` - 开发者文档（不加载到 Agent）

这些文档是给**开发者**看的，不会被 Agent 加载：

- **@architectural-guardrails.md** - 架构守护栏
  - 三层架构原则
  - 代码质量标准
  - 命名规范
  - 工具开发规范
  - 提交代码检查清单

- **@update-strategy.md** - 更新策略
  - 何时更新 Memory Bank
  - 更新流程
  - 与代码同步方法
  - 最佳实践

## 🔄 加载机制

### L0: 核心规则（总是加载）

```python
# smart_context_loader.py
core_docs = [
    '@agent-rules.md',
    '@architecture.md', 
    '@data-sources.md',
    '@task-planning.md',
]
```

### L1: 领域知识（按需加载）

- 创作任务 → `domains/writing/`
- 查询任务 → `domains/analysis/`
- 角色相关 → `domains/characters/`

### L2: 项目上下文（轻量级）

- 从 NovelContextService 读取文风配置

### L3: 会话上下文（压缩版）

- 最近 3 个 Supervisor 决策历史

## 📝 维护指南

### 更新 Agent 规则

1. 修改 `/core/` 下的相应文件
2. 重启后端服务（缓存 5 分钟自动刷新）
3. 测试 Agent 行为是否符合预期

### 添加领域知识

1. 在 `/domains/` 下创建新的 `.md` 文件
2. 更新 `smart_context_loader.py` 的任务类型映射（如需要）

### 更新开发者文档

1. 修改 `/dev-docs/` 下的文件
2. 这些文档不影响 Agent 行为

## ⚠️ 注意事项

1. **核心规则文件名必须以 `@` 开头**，便于识别
2. **保持文档简洁**，每个文件 < 500 行
3. **使用 Markdown 格式**，便于阅读和解析
4. **避免重复内容**，使用引用而非复制
5. **定期审查**，确保与代码架构一致
