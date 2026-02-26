# Memory Bank 更新策略

> 版本：v1.0
> 更新时间：2026-01-04

## 📋 Memory Bank 是什么

Memory Bank 是 Agent 的**长期知识库**，包含：
- **核心规则** - Agent 行为准则
- **架构约束** - 系统设计规范
- **工具契约** - 工具使用规范
- **领域知识** - 写作/角色/分析专业知识

## 🔄 何时更新 Memory Bank

### 1. 必须立即更新 ⚡

| 触发条件 | 更新内容 | 示例 |
|---------|---------|------|
| 新增工具 | @tool-contracts.md | 添加 `create_volume` 工具契约 |
| 工具参数变更 | @tool-contracts.md | `get_chapter_detail` 添加新参数 |
| 架构变更 | @architecture.md | 新增 L5 全书索引层 |
| 新增安全规则 | @agent-rules.md | 添加 Human-in-the-Loop 规则 |
| 数据源变更 | @data-sources.md | 新增 KuzuDB 图数据库 |

### 2. 定期审查更新 📅

| 周期 | 检查内容 | 责任人 |
|------|---------|-------|
| 每周 | 工具契约是否与代码一致 | 开发者 |
| 每月 | 架构文档是否过时 | 架构师 |
| 每季度 | 全面审查所有文档 | 团队 |

### 3. 发现问题时更新 🐛

| 问题类型 | 更新方式 |
|---------|---------|
| Agent 编造数据 | 加强 @agent-rules.md 禁止规则 |
| 工具调用失败 | 更新 @tool-contracts.md 失败处理 |
| 架构违规 | 强化 @architectural-guardrails.md |

---

## 📁 目录结构

```
memory-bank/
├── core/                          # 核心知识（必须加载）
│   ├── @agent-rules.md           # Agent 行为规则
│   ├── @architecture.md          # 系统架构
│   ├── @architectural-guardrails.md  # 架构守护栏
│   ├── @data-sources.md          # 数据来源规范
│   ├── @tool-contracts.md        # 工具契约
│   └── @update-strategy.md       # 更新策略（本文档）
│
├── domains/                       # 领域知识（按需加载）
│   ├── writing/                  # 写作领域
│   ├── characters/               # 角色领域
│   └── analysis/                 # 分析领域
│
├── projects/                      # 项目特定知识
│   └── {project_id}/             # 每个项目一个目录
│
└── sessions/                      # 会话记忆
    └── {session_id}/             # 每个会话一个目录
```

---

## 📝 更新流程

### Step 1: 识别变更类型

```mermaid
graph TD
    A[发现需要更新] --> B{变更类型?}
    B -->|新增工具| C[更新 @tool-contracts.md]
    B -->|架构变更| D[更新 @architecture.md]
    B -->|规则变更| E[更新 @agent-rules.md]
    B -->|数据源变更| F[更新 @data-sources.md]
    C --> G[验证一致性]
    D --> G
    E --> G
    F --> G
    G --> H[测试 Agent 行为]
```

### Step 2: 编写更新内容

**格式要求**：
- ✅ 使用 Markdown 格式
- ✅ 包含示例代码
- ✅ 标注版本和日期
- ✅ 保持简洁（< 500 行）

### Step 3: 验证更新

```bash
# 检查 memory-bank 加载
python -c "from app.langgraph_agent.smart_context_loader import load_hierarchical_context; import asyncio; print(asyncio.run(load_hierarchical_context({'core': {'user_input': 'test'}})))"

# 运行 Agent 测试
pytest tests/agent/ -v
```

---

## 🔗 与代码同步

### 工具契约同步

**触发条件**：`tools_center.py` 变更

**检查清单**：
- [ ] 工具名称一致
- [ ] 参数名称一致
- [ ] 返回格式一致
- [ ] 失败处理一致

**自动化检查**（建议）：
```python
# tools_center.py 中添加验证
def validate_tool_contracts():
    """验证工具契约与 memory-bank 一致"""
    contracts = load_memory_bank("@tool-contracts.md")
    for tool in registered_tools:
        assert tool.name in contracts, f"工具 {tool.name} 未在契约中定义"
```

### 架构文档同步

**触发条件**：
- 新增/删除模块
- 数据流变更
- 依赖关系变更

---

## ⚠️ 常见错误

### 1. 忘记更新契约
```
❌ 添加了新工具但未更新 @tool-contracts.md
→ Agent 不知道如何使用新工具
```

### 2. 文档与代码不一致
```
❌ 代码中参数为 chapter_order，契约中为 chapter_id
→ Agent 可能传错参数
```

### 3. 规则过于模糊
```
❌ "尽量避免编造数据"
→ Agent 仍可能编造

✅ "绝对禁止编造数据，必须返回明确错误"
→ Agent 行为明确
```

---

## 📊 更新日志模板

```markdown
## [日期] 更新

### 变更内容
- 更新了 @tool-contracts.md
  - 新增 `create_volume` 工具契约
  - 更新 `get_chapter_detail` 参数说明

### 原因
- 新增了卷管理功能

### 影响
- Agent 现在可以创建卷

### 验证
- [x] 本地测试通过
- [x] Agent 行为正常
```

---

## 🎯 最佳实践

### 1. 保持简洁
- 每个文档 < 500 行
- 避免重复内容
- 使用引用而非复制

### 2. 结构化
- 使用标题层级
- 使用表格和列表
- 使用代码块

### 3. 可验证
- 提供具体示例
- 提供检查清单
- 提供测试方法

### 4. 版本管理
- 记录更新时间
- 记录变更原因
- 保留历史版本
