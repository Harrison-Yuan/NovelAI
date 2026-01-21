# Deprecated LangGraph Architecture Files

本目录包含已废弃的原主图架构（Legacy Graph Architecture）相关文件。

## 废弃日期
2026-01-21

## 废弃原因
原有的6节点LangGraph架构已被基于Subagent的新架构所取代。新架构提供：

1. **更清晰的职责分离**: Planner → Executor → Subagent Loop → Human Review → Applier
2. **模块化的Subagent系统**: 通过SubagentRegistry管理不同类型的子代理
3. **更好的扩展性**: 易于添加新的Subagent而不影响核心流程
4. **人工审查机制**: 内置Human Review节点支持Diff View和用户审批

## 废弃的文件

### 核心图文件
- `graph.py` - 原主图定义，包含6节点流程

### 节点文件 (nodes/)
- `understand_context.py` - 上下文理解节点
- `analyze_and_plan.py` - 分析和规划节点
- `tool_executor.py` - 工具执行节点
- `validate_and_review.py` - 验证和审查节点
- `output_streamer.py` - 输出流节点
- `reflect_and_improve.py` - 反思和改进节点

### 边文件 (edges/)
- `routing.py` - 路由边定义
- `__init__.py` - 边模块导出

### Checkpointer文件
- `minimal_checkpointer.py` - 最小化检查点
- `safe_checkpointer.py` - 安全检查点
- `selective_checkpointer.py` - 选择性检查点

## 新架构

新架构位于以下位置：

### 核心节点
- `nodes/executor_node.py` - Executor节点，作为Subagent调度器
- `nodes/human_review_node.py` - Human Review节点，支持用户审批
- `nodes/applier_node.py` - Applier节点，应用审批后的结果

### Subagent系统
- `subagents/base.py` - BaseSubagent接口定义
- `subagents/registry.py` - SubagentRegistry注册中心
- `subagents/query_subagent.py` - 查询子代理实现
- 更多Subagent可按需添加...

## 迁移指南

如果需要参考旧架构的业务逻辑：

1. **规划逻辑**: 参考 `deprecated/nodes/analyze_and_plan.py`
2. **工具执行**: 参考 `deprecated/nodes/tool_executor.py`
3. **上下文处理**: 参考 `deprecated/nodes/understand_context.py`

## 相关会话

详见会话记录：
- Conversation ID: 8e377041-c923-4f51-a578-8824b120e608
- Title: "Refactor LangGraph Subagent Architecture"
