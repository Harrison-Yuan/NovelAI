# 废弃文件使用说明

## ⚠️ 此文件包含旧架构的图定义测试

此文件 `verify_state.py` 是用于测试已废弃的原LangGraph主图架构。

### 影响的函数
- `test_graph_creation()` - 引用了 `app.langgraph_agent.graph.create_agent_graph`
- `test_checkpointer()` - 引用了已废弃的 `selective_checkpointer`

### 建议
如需测试新架构，请创建新的测试文件，测试以下组件：
1. Subagent系统 (`subagents/`)
2. 新节点 (`nodes/executor_node.py`, `nodes/human_review_node.py`, `nodes/applier_node.py`)
3. 新状态管理 (`state.py` 中的新架构支持)

### 保留原因
此文件用于验证旧架构状态管理，暂时保留作为参考。
