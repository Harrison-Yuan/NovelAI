# 前端 SSE 重构 - 待完成任务

## 当前状态

### ✅ 已完成
1. 创建新的 SSE 类型系统（`sse.types.ts`）
2. 创建新的 SSE 客户端（`sse.client.ts`）
3. 重构 `useChatStream` hook
4. 重构 `chat.api.ts`
5. 重构 `chat.types.ts`
6. 清理 `websocket.ts`

### ❌ 待完成

#### 1. 删除或重构旧文件

**`src/types/agent.ts` (需要删除或完全重构)**
- 包含大量旧的事件类型定义（15+ 种）
- 使用旧的事件处理逻辑
- 与新的 SSE 架构不兼容

**旧事件类型（需要删除）：**
```typescript
- session_start
- phase_start
- phase_complete
- reasoning_step
- tool_complete
- thinking_chunk
- planning_chunk
- final_summary_chunk
- task_list_update
- content_stream_start
- content_stream_chunk
- content_stream_end
- session_end
- subagent_start
- subagent_end
- internal_thought
- sub:tool_start
- sub:tool_result
- main:step_start
- main:step_complete
- main:all_steps_done
```

**`src/hooks/useAgentChat.ts` (需要删除或完全重构)**
- 依赖 `agent.ts` 的旧类型
- 使用旧的事件处理逻辑
- 与新的 `useChatStream` 功能重复

#### 2. 更新使用旧 Hook 的组件

**`src/components/chat/ChatPanel.tsx` (需要更新)**
- 当前使用 `useAgentChat`
- 需要迁移到 `useChatStream`

**迁移步骤：**
```typescript
// ❌ 旧的导入
import { useAgentChat } from '@/hooks/useAgentChat'

// ✅ 新的导入
import { useChatStream } from '@/hooks/useChatStream'

// ❌ 旧的使用
const { state, isStreaming, send, streamingMessage } = useAgentChat({
  onMessageComplete: (content, tokenStats) => {
    // ...
  }
})

// ✅ 新的使用
const {
  currentMessage,
  agentStatuses,
  thoughts,
  artifacts,
  isStreaming,
  send
} = useChatStream({
  onMessageComplete: (message) => {
    // message 包含完整的结构化数据
  }
})
```

#### 3. 检查其他可能使用旧类型的文件

需要搜索以下模式：
```bash
rg "agent\.ts|useAgentChat|SSEEventType|AgentState|agentReducer" frontend-electron/src
```

可能需要更新的文件：
- `src/components/agent/AgentMessageCard.tsx`
- `src/components/agent/AgentStatus.tsx`
- `src/components/agent/ThinkingProcess.tsx`
- 其他 agent 相关组件

## 迁移策略

### 方案 A：渐进式迁移（推荐）

1. **保留旧文件，标记为 deprecated**
   ```typescript
   // agent.ts
   /**
    * @deprecated 使用 sse.types.ts 替代
    * 此文件将在下一个版本中删除
    */
   ```

2. **创建适配层**
   - 在 `useChatStream` 中添加兼容模式
   - 将新事件转换为旧格式（临时）

3. **逐步更新组件**
   - 先更新 `ChatPanel.tsx`
   - 再更新其他组件
   - 最后删除旧文件

### 方案 B：一次性重构（激进）

1. **直接删除旧文件**
   ```bash
   rm frontend-electron/src/types/agent.ts
   rm frontend-electron/src/hooks/useAgentChat.ts
   ```

2. **更新所有使用旧类型的组件**
   - 一次性修改所有导入
   - 更新所有事件处理逻辑

3. **测试验证**
   - 端到端测试
   - 修复所有编译错误

## 推荐方案

**采用方案 B（一次性重构）**

理由：
1. 用户明确要求"禁止兼容代码"
2. 旧文件与新架构完全不兼容
3. 保留旧文件会造成混淆
4. 一次性重构更清晰

## 执行计划

### 第一步：删除旧文件
```bash
cd frontend-electron/src
rm types/agent.ts
rm hooks/useAgentChat.ts
```

### 第二步：更新 ChatPanel.tsx

**需要修改的地方：**

1. **导入更新**
```typescript
// ❌ 删除
import { useAgentChat } from '@/hooks/useAgentChat'

// ✅ 添加
import { useChatStream } from '@/hooks/useChatStream'
import { EventType, AgentType } from '@/types/sse.types'
```

2. **Hook 使用更新**
```typescript
// ❌ 旧的
const { state, isStreaming, send, streamingMessage } = useAgentChat({
  onMessageComplete: (content, tokenStats) => {
    // ...
  }
})

// ✅ 新的
const {
  currentMessage,
  agentStatuses,
  thoughts,
  artifacts,
  interruptRequest,
  streamContent,
  isStreaming,
  error,
  send,
  reset
} = useChatStream({
  onMessageComplete: (message) => {
    // message 包含完整的结构化数据
    addMessage({
      id: message.id,
      role: 'assistant',
      content: message.content,
      timestamp: message.timestamp,
      tokens_used: message.tokens_used,
      // ... 其他字段
    })
  },
  onError: (error) => {
    console.error('Chat error:', error)
  }
})
```

3. **状态访问更新**
```typescript
// ❌ 旧的
{state.waitingForApproval && (
  <div>等待批准...</div>
)}

// ✅ 新的
{interruptRequest && (
  <div>
    <p>{interruptRequest.reason}</p>
    {interruptRequest.options?.map(option => (
      <button key={option.id}>{option.label}</button>
    ))}
  </div>
)}
```

4. **消息渲染更新**
```typescript
// ❌ 旧的
{streamingMessage && (
  <AgentMessageCard message={streamingMessage} />
)}

// ✅ 新的
{currentMessage && (
  <div>
    <p>{currentMessage.content}</p>
    {/* 显示 Agent 状态 */}
    {agentStatuses.map(status => (
      <div key={status.timestamp}>
        {status.agent}: {status.content}
      </div>
    ))}
    {/* 显示思考过程 */}
    {thoughts.map(thought => (
      <div key={thought.id}>
        {thought.content}
      </div>
    ))}
  </div>
)}
```

### 第三步：检查其他组件

搜索所有使用旧类型的文件：
```bash
rg "from.*agent\.ts|useAgentChat" frontend-electron/src -l
```

逐个更新或删除。

### 第四步：测试验证

1. **编译检查**
```bash
cd frontend-electron
npm run build
```

2. **类型检查**
```bash
npm run type-check
```

3. **运行测试**
```bash
npm run test
```

4. **手动测试**
- 发送消息
- 查看流式输出
- 测试中断请求
- 测试错误处理

## 预期结果

### 删除的文件
- `src/types/agent.ts` (~800 行)
- `src/hooks/useAgentChat.ts` (~200 行)

### 更新的文件
- `src/components/chat/ChatPanel.tsx`
- 其他使用旧类型的组件

### 总计
- 删除 ~1000 行旧代码
- 更新 ~500 行组件代码

## 风险评估

### 高风险
- `ChatPanel.tsx` 是核心组件，修改可能影响用户体验
- 需要充分测试

### 中风险
- 其他组件可能依赖旧类型
- 需要逐个检查和更新

### 低风险
- 新的 SSE 架构已经过验证
- 类型系统更加清晰

## 下一步行动

1. ✅ 提交当前更改（新 SSE 架构）
2. ❌ 删除 `agent.ts` 和 `useAgentChat.ts`
3. ❌ 更新 `ChatPanel.tsx`
4. ❌ 检查并更新其他组件
5. ❌ 测试验证
6. ❌ 提交最终更改

---

**创建时间**: 2024-02-11  
**状态**: 进行中  
**优先级**: 高

