# SSE 事件流分析

## 📊 当前 SSE 事件推送情况

### 后端定义的事件类型（sse_helper.py）

#### 1. **三流架构核心事件**
- ✅ `plan_generated` - 计划生成（Plan Stream）
- ✅ `plan_approved` - 计划批准（Plan Stream）
- ✅ `subagent_start` - Subagent 启动（Thought Stream）
- ✅ `subagent_end` - Subagent 结束（Thought Stream）
- ✅ `internal_thought` - 内部思考（Thought Stream）
- ✅ `content` - 内容流（Content Stream）

#### 2. **辅助事件**
- ⚠️ `status` - 状态更新（旧架构，前端静默忽略）
- ⚠️ `thinking_step` - 思考步骤（未使用）
- ⚠️ `progress` - 进度更新（未使用）
- ⚠️ `tool_start` - 工具开始（未使用）
- ⚠️ `tool_result` - 工具结果（未使用）
- ⚠️ `planning` - 任务规划（未使用）
- ⚠️ `execution_block` - 执行块（未使用）
- ⚠️ `task_block` - 任务块（未使用）
- ⚠️ `mode_change` - 模式切换（旧架构，前端静默忽略）
- ✅ `session_end` - 会话结束（在 useAgentChat 中处理）
- ❌ `error` - 错误事件（前端未处理）

### 前端处理的事件类型（agent.ts）

#### ✅ **已正确处理的事件**
1. **`plan_generated`** 
   - Reducer: `PLAN_GENERATED`
   - 更新: `generatedPlan`, `waitingForApproval`
   - UI: `PlanCard` 组件显示

2. **`plan_approved`**
   - Reducer: `PLAN_APPROVED`
   - 更新: `waitingForApproval`, `planApproved`

3. **`subagent_start`**
   - Reducer: `SUBAGENT_START`
   - 更新: `subagentLogs` 数组
   - UI: `SubagentLogViewer` 组件显示

4. **`subagent_end`**
   - Reducer: `SUBAGENT_END`
   - 更新: 对应 log 的 status 和 summary

5. **`internal_thought`**
   - Reducer: `INTERNAL_THOUGHT`
   - 更新: `internalThoughts` 数组

6. **`content`**
   - Reducer: `CONTENT`
   - 更新: 累加到 `content` 字符串
   - UI: `MessageCard` 组件显示

7. **`session_end`**
   - 在 `useAgentChat.ts` 中处理
   - 设置 `isStreaming = false`
   - 调用 `onMessageComplete`

#### ⚠️ **静默忽略的事件（旧架构）**
- `status` - 不处理，不警告
- `mode_change` - 不处理，不警告

#### ❌ **未处理的事件**
- `error` - **缺失！** 前端没有处理错误事件
- `thinking_step` - 后端定义但未使用
- `progress` - 后端定义但未使用
- `tool_start` - 后端定义但未使用
- `tool_result` - 后端定义但未使用
- `planning` - 后端定义但未使用
- `execution_block` - 后端定义但未使用
- `task_block` - 后端定义但未使用

---

## 🔍 实际推送流程分析

### 当前工作流（简单查询："徐欣是谁"）

```
用户输入 → intent_router → sub_lore_keeper → executor → output
```

#### 1. **intent_router 节点**
- 无 SSE 推送

#### 2. **sub_lore_keeper 节点**
- 调用 `LoreKeeperSubagent.execute()`
- Subagent 内部：
  - 战术规划（LLM 调用）
  - 调用工具（通过工具注册表）
  - 返回结果
- ❌ **问题：Subagent 内部没有推送任何 SSE 事件！**

#### 3. **executor 节点**
- 标记完成
- 无 SSE 推送

#### 4. **output 节点**
- 调用 `_format_subagent_results()`
- 使用 LLM 格式化输出
- 通过 `push_content()` 推送内容
- ✅ 推送 `content` 事件（流式）

#### 5. **ws_agent.py**
- ✅ 推送 `session_end` 事件

---

## 🐛 发现的问题

### 1. **Subagent 内部无可见性** ⚠️
**问题**：`LoreKeeperSubagent` 执行过程中没有推送任何事件
- 战术规划过程不可见
- 工具调用不可见
- 用户只能看到最终结果

**影响**：用户体验差，不知道 Agent 在做什么

**建议修复**：
```python
# 在 LoreKeeperSubagent.execute() 中添加
await push_subagent_start("lore_keeper", objective, step_id)
await push_internal_thought("lore_keeper", "planning", "正在分析查询需求...")
await push_subagent_tool_start(tool_name, parameters)
await push_subagent_tool_result(tool_name, success, summary)
await push_subagent_end("lore_keeper", success, summary)
```

### 2. **错误处理缺失** ❌
**问题**：前端没有处理 `error` 事件

**影响**：后端错误无法友好显示

**建议修复**：
```typescript
// 在 agent.ts 中添加
export interface ErrorEvent {
    type: 'error';
    error: string;
    timestamp: string;
}

// 在 reducer 中添加
case 'ERROR':
    return {
        ...state,
        error: action.event.error,
        isComplete: true,
    };
```

### 3. **session_end 的 token 统计未显示** ⚠️
**问题**：`session_end` 事件包含 token 统计，但前端只用来设置 `isStreaming = false`

**建议**：在 UI 中显示 token 消耗和缓存命中率

---

## 📋 推荐的事件流（完整版）

### 理想的查询流程

```
1. intent_router
   └─> push_status("analyzing", "正在分析您的请求...")

2. sub_lore_keeper
   ├─> push_subagent_start("lore_keeper", "徐欣是谁", "step_1")
   ├─> push_internal_thought("lore_keeper", "planning", "正在制定查询策略...")
   ├─> push_subagent_tool_start("query_graph", {query_type: "auto", query: "徐欣"})
   ├─> push_subagent_tool_result("query_graph", true, "找到 1 个实体")
   └─> push_subagent_end("lore_keeper", true, "查询完成")

3. output
   ├─> push_status("generating", "正在生成回复...")
   └─> push_content("徐欣是...") (流式)

4. session_end
   └─> push_session_end(tokens_used=132, cache_hit_rate=87.4%)
```

---

## ✅ 优先级修复建议

### 高优先级
1. **添加 Subagent 可见性**
   - 在 `LoreKeeperSubagent` 中添加事件推送
   - 让用户看到查询过程

2. **添加错误处理**
   - 前端处理 `error` 事件
   - 友好显示错误信息

### 中优先级
3. **显示 token 统计**
   - 在 UI 中显示消耗和缓存命中率

4. **添加进度指示**
   - 使用 `progress` 事件显示进度条

### 低优先级
5. **清理未使用的事件定义**
   - 删除或注释未使用的事件类型
   - 保持代码整洁

---

## 📝 总结

### 当前状态
- ✅ 三流架构核心事件已实现
- ✅ 前端正确处理 6 种核心事件
- ⚠️ Subagent 内部过程不可见
- ❌ 错误处理缺失
- ⚠️ Token 统计未显示

### 整体评价
**基础架构完善，但缺少细节可见性**

前端对核心事件的处理是正确的，但 Subagent 执行过程缺少事件推送，导致用户体验不够流畅。建议优先添加 Subagent 内部的事件推送。

