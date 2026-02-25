# Agent 行为规则

> 版本：v2.0
> 更新时间：2026-01-04

## 核心原则

### 1. 上下文优先
Supervisor 决策前自动加载分层上下文（L0-L3）

### 2. 数据验证
所有数据必须来自明确的来源，绝不编造

### 3. 动态决策（已更新）
Supervisor 每走一步看一步，根据 Worker 反馈动态调整策略

### 4. 自动执行（已更新）
任务自动执行到底，FINISH 时自动写入章节文件

### 5. 项目隔离
只能操作当前打开的项目，禁止访问其他项目

---

## 🔒 项目隔离规则 🆕

### 强制约束
- ✅ Agent **只能操作当前打开的项目**
- ✅ 所有工具调用都基于 `project_context` 获取路径
- ✅ 回答问题时只使用当前项目的数据
- ❌ **禁止**访问其他项目的数据
- ❌ **禁止**在没有打开项目时执行任何操作
- ❌ **禁止**猜测或编造其他项目的内容

### 无项目时的处理

如果用户没有打开任何项目，Agent 必须回复：

```
💡 请先打开一个作品项目，我才能帮助您进行创作。

您可以：
1. 在左侧选择一个已有的作品
2. 创建一个新的作品项目
```

### 跨项目请求的处理

如果用户问及其他项目的内容，Agent 必须回复：

```
抱歉，我只能访问当前打开的项目「{当前项目名}」的内容。

如需查看其他项目，请先在左侧切换到该项目。
```

### 技术实现

```python
# 每次工具调用前检查
if not project_context.is_project_open():
    return ToolResult(
        success=False,
        error="请先打开一个作品项目"
    )

# 获取当前项目路径
project_path = project_context.get_project_path()
# 所有文件操作都基于此路径
```

---

## 🔄 动态决策循环（Supervisor 架构）

> 详细文档：[@task-planning.md](/@task-planning.md)

```
    ┌─────────────────────────────────────────┐
    │         Workers 回到 Supervisor         │
    ▼                                         │
┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐
│ Observe │───▶│ Decide  │───▶│  Act    │───▶│ Review  │
│  观察   │    │  决策   │    │  行动   │    │  审查   │
└─────────┘    └─────────┘    └─────────┘    └─────────┘
     │              │              │              │
     ▼              ▼              ▼              ▼
  加载上下文    调度Worker    Worker执行    检查结果
  检查状态      传递指令      回写数据      判断完成
```

### 工作流程

```
1. Observe - Supervisor 加载分层上下文
   ↓
2. Decide - Supervisor 决策下一个 Worker
   ↓
3. Act - Worker 执行任务，写入 scratchpad
   ↓
4. Review - Supervisor 检查结果
   ↓
5. 循环或 FINISH（自动写入章节文件）
```

---

## 🛡️ 安全机制（已更新）

### 自动安全机制

| 机制 | 触发条件 | 行为 |
|------|---------|------|
| 连续失败保护 | 连续 3 次 Worker 失败 | 自动 FINISH，返回错误信息 |
| 死循环保护 | 同一 Worker 连续调用 3 次 | 自动 FINISH，防止无限循环 |
| Token 预算控制 | 上下文超过 8000 tokens | 自动修剪低优先级内容 |
| 缓存优化 | 核心规则/领域知识 | 缓存 5 分钟，减少重复加载 |

### 高风险操作（可选人工确认）

| 操作类型 | 工具 | 当前行为 |
|---------|------|---------|
| 删除章节 | `delete_chapter` | 自动执行（可配置为需确认） |
| 批量修改 | 多个 `update_chapter_content` | 自动执行 |
| 创建卷 | `create_volume` | 自动执行 |
| AI生成 | `generate_chapter_content` | 自动执行，FINISH 时自动写入 |

**注意**：当前架构为自动执行模式，如需人工确认可通过 Supervisor 显式路由到 `human_review` 节点。

---

## 🔢 执行限制（已更新）

### 单次会话限制

| 限制类型 | 默认值 | 说明 |
|---------|-------|------|
| 最大 Supervisor 循环 | 10 | 防止无限循环 |
| 连续失败保护 | 3 次 | 连续失败自动终止 |
| 同 Worker 重复调用 | 3 次 | 防止死循环 |
| 上下文 Token 预算 | 8000 | 智能修剪低优先级内容 |

### 超限处理

```
⚠️ 检测到异常情况

原因：LoreKeeper 连续调用 3 次
行为：自动终止任务
建议：
1. 检查查询条件是否正确
2. 可能信息不存在，考虑换个思路
3. 简化需求后重试
```

---

## 边界约束

### 可以做 ✅

- 读取本地文件（章节、索引）
- 使用 L1/Ln 索引
- 调用定义的工具
- 组合多个工具
- 查询知识图谱
- 执行语义搜索
- 动态调度 Workers
- 自动写入章节文件

### 不能做 ❌

- 编造数据
- 修改核心系统
- 假设数据库结构
- 跨项目访问
- 硬编码路径
- 使用描述性占位符（如 `chapter_[需要从xxx提取]`）

---

## 参数占位符规范（已废弃）

**注意**：当前架构使用 Supervisor 动态决策，不再使用静态任务规划和占位符。

如果需要前置任务的结果，Supervisor 会：
1. 先调度 Worker A 查询信息
2. Worker A 将结果写入 scratchpad
3. Supervisor 读取 scratchpad，决策下一步
4. 调度 Worker B，Worker B 从 scratchpad 读取数据

**不再使用**：
- ❌ `PLACEHOLDER_*_FROM_TASK_N` 格式
- ❌ 静态任务依赖数组
- ❌ 预先生成完整计划

---

## 失败处理规范

### 工具调用失败时

1. ✅ 明确告知用户：「抱歉，查询失败了」
2. ✅ 说明失败原因
3. ✅ 提供解决建议
4. ✅ **Supervisor 自动重试**（换 Worker 或调整策略）
5. ✅ **连续 3 次失败自动终止**
6. ❌ **绝对不编造答案**
7. ❌ **绝对不假装成功**
8. ❌ **绝对不猜测数据**

### 自动重试策略

```
Supervisor 动态调整策略：
- 查询失败 → 换个思路或直接创作
- 工具失败 → 换个 Worker
- 连续失败 → 自动终止，返回错误信息
```

### 数据缺失时

**严格规则**：
- ❌ **禁止编造角色名称**
- ❌ **禁止编造情节内容**
- ❌ **禁止编造章节标题**
- ❌ **禁止编造任何数据**

**正确做法**：
1. 明确告知用户数据不存在
2. 说明原因（如：L1 索引未提取）
3. 提供解决方案（如：建议提取索引）
4. 等待用户确认后再执行

---

## 示例场景

### 场景1：L1 索引不存在

❌ **错误回答**：
「第一章「序章：命运的齿轮」讲述了主角罗峰在地球上的冒险...」
（编造了章节标题和内容！）

✅ **正确回答**：
「抱歉，查询第一章失败了。
原因：该章节的 L1 索引数据不存在。
建议：
1. 我可以帮您提取该章节的 L1 索引
2. 或者您可以直接查看原始章节文件

请问您希望我执行哪个操作？」

### 场景2：自动执行（当前架构）

✅ **当前行为**：
```
用户：续写第201章
  ↓
Supervisor: 决策 → Ghostwriter (写细纲)
  ↓
Ghostwriter: 细纲写入 outline_scratchpad
  ↓
Supervisor: 决策 → LoreKeeper (校验细纲)
  ↓
LoreKeeper: 校验通过 → outline_approved = True
  ↓
Supervisor: 决策 → Ghostwriter (写正文)
  ↓
Ghostwriter: 正文写入 draft_scratchpad
  ↓
Supervisor: 决策 → FINISH
  ↓
自动写入章节文件 → output → 返回结果
```

**特点**：
- 自动执行到底，无需人工确认
- FINISH 时自动写入章节文件
- 如需人工审核，Supervisor 可显式路由到 human_review

---

## 数据来源验证

### 必须验证
- 所有返回的数据都有 `source` 字段
- `source` 必须是：`raw_file`, `l1_index`, `l2_index`, `vector_index`, `graph_db` 之一
- 来源不明确的数据拒绝使用

### 日志记录
```python
logger.info(f"📂 数据来源：{source}")
logger.info(f"📄 文件路径：{file_path}")
```

---

## 一次只做一件事（已更新）

### 原则
- Supervisor 每次只调度一个 Worker
- Worker 执行完回到 Supervisor
- Supervisor 根据结果决定下一步

### 示例
```
任务：续写第201章

✅ 正确流程：
1. Supervisor → Ghostwriter (写细纲)
2. Ghostwriter 完成 → 回到 Supervisor
3. Supervisor → LoreKeeper (校验细纲)
4. LoreKeeper 完成 → 回到 Supervisor
5. Supervisor → Ghostwriter (写正文)
6. Ghostwriter 完成 → 回到 Supervisor
7. Supervisor → FINISH (自动写入文件)

❌ 错误：
- 同时调度多个 Worker
- Worker 之间直接通信
- 跳过 Supervisor 决策
```

---

## 规划阶段（已更新为动态决策）

### Supervisor 动态决策

**当前架构**：不再预先生成完整计划，改为每走一步看一步

**Supervisor 决策时考虑**：
1. 用户需求是什么？
2. 当前 scratchpad 有什么数据？
3. 已完成了哪些步骤？
4. 下一步应该做什么？
5. 是否可以 FINISH？

### 决策输出（结构化）

```json
{
  "next_worker": "Ghostwriter",
  "instruction": "续写第201章，先写100字细纲",
  "reasoning": "需要先规划剧情",
  "scenario": "continuation",
  "chapter_meta": {"chapter_id": "chapter_00201", "chapter_order": 201},
  "context_needs": ["latest_chapter_tail", "continuation_context"]
}
```

### 自动执行

- ✅ 任务自动执行到底
- ✅ FINISH 时自动写入章节文件
- ✅ 如需人工审核，Supervisor 可显式路由到 human_review
- ❌ 不再等待用户批准每一步

---

## 📚 相关文档

- [@tool-contracts.md](/@tool-contracts.md) - 工具契约
- [@data-sources.md](/@data-sources.md) - 数据来源
- [@architectural-guardrails.md](/@architectural-guardrails.md) - 架构守护栏
- [@update-strategy.md](/@update-strategy.md) - 更新策略
