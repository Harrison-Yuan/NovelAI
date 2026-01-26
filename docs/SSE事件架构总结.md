# SSE 事件架构总结

## 📊 当前 SSE 事件分类

### 1. **Plan Stream（计划流）**
- `plan_generated` - 计划生成
- `plan_approved` - 计划批准

### 2. **Thought Stream（思考流）**
- `subagent_start` - 子代理启动
- `subagent_end` - 子代理完成
- `internal_thought` - 内部思考过程
- `sub:tool_start` - 工具调用开始
- `sub:tool_result` - 工具调用结果

### 3. **Content Stream（内容流）**
- `content` - 内容增量

### 4. **Control Stream（控制流）**
- `session_end` - 会话结束
- `error` - 错误
- `cancelled` - 取消
- `error_recovered` - 错误恢复

### 5. **Status Stream（状态流）** - 待添加
- `status` - 状态更新（analyzing, planning, executing, reviewing）

## 🎯 架构特点

1. **多流并发**：5 种不同类型的事件流
2. **结构化数据**：每个事件携带完整的结构化数据
3. **实时推送**：使用后台任务并发模式，确保实时性
4. **可扩展性**：易于添加新的事件类型

## 📝 命名建议

从"三流架构"升级为：**"多流结构化 SSE 架构"** 或 **"分层 SSE 事件架构"**

