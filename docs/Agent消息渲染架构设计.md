# Agent 消息渲染架构设计

## 问题背景

在实现会话历史回显时，发现存在以下问题：

### 原有架构的问题

```
实时流式显示（ChatPanel.tsx）
├── PlanCard（计划卡片）
├── SubagentLogViewer（执行日志）
└── MessageCard（内容输出）

历史消息回显（MessageCard.tsx）
├── 自定义的计划渲染
├── 自定义的日志渲染
└── 内容渲染
```

**问题**：
- ❌ 两处渲染逻辑不同，样式可能不一致
- ❌ 顺序可能不一致（实时是分散的，历史是集中的）
- ❌ 维护困难（修改一处要同步另一处）
- ❌ 扩展性差（新增数据类型要改两处）

## 解决方案：统一渲染架构

### 核心思想

**单一数据源 + 单一渲染组件 = 完全一致的展示**

```
┌─────────────────────────────────────────────┐
│           useAgentChat Hook                 │
│  ┌───────────────────────────────────────┐  │
│  │  实时 SSE 事件流                      │  │
│  │  ↓                                    │  │
│  │  AgentState (reducer)                │  │
│  │  ↓                                    │  │
│  │  streamingMessage (useMemo)          │  │
│  │  - 转换为 ChatMessage 格式            │  │
│  │  - plan, subagent_logs, tool_calls   │  │
│  └───────────────────────────────────────┘  │
└─────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────┐
│        AgentMessageCard 组件                │
│  ┌───────────────────────────────────────┐  │
│  │  统一渲染逻辑（固定顺序）             │  │
│  │  1. 计划卡片 (PlanCard)              │  │
│  │  2. 执行日志 (SubagentLogViewer)     │  │
│  │  3. 进度条                            │  │
│  │  4. 内容输出 (Markdown)              │  │
│  │  5. Token统计                         │  │
│  └───────────────────────────────────────┘  │
└─────────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────────┐
│            ChatPanel 组件                   │
│  ┌───────────────────────────────────────┐  │
│  │  历史消息：                           │  │
│  │  messages.map(msg =>                 │  │
│  │    <AgentMessageCard message={msg} />│  │
│  │  )                                   │  │
│  │                                      │  │
│  │  实时消息：                           │  │
│  │  <AgentMessageCard                   │  │
│  │    message={streamingMessage} />     │  │
│  └───────────────────────────────────────┘  │
└─────────────────────────────────────────────┘
```

## 实现细节

### 1. 数据转换层（useAgentChat）

```typescript
// 将实时状态转换为统一的 ChatMessage 格式
const streamingMessage = useMemo<ChatMessage | null>(() => {
  if (!isStreaming && !state.waitingForApproval) {
    return null;
  }

  return {
    id: 'streaming',
    role: 'assistant',
    content: state.content,
    timestamp: new Date().toISOString(),
    isStreaming: isStreaming,
    // 🔥 结构化数据
    plan: state.generatedPlan,
    subagent_logs: state.subagentLogs.map(...),
    tool_calls: state.toolCalls.map(...),
    internal_thoughts: state.internalThoughts.map(...)
  };
}, [state, isStreaming]);
```

**优势**：
- ✅ 实时状态自动转换为标准格式
- ✅ 与历史消息使用相同的数据结构
- ✅ 使用 useMemo 优化性能

### 2. 统一渲染层（AgentMessageCard）

```typescript
export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  // 🔥 固定的渲染顺序
  return (
    <div>
      {/* 1. 计划卡片 */}
      {plan && <PlanCard plan={plan} />}
      
      {/* 2. 执行日志 + 工具调用 */}
      {subagentLogs.length > 0 && (
        <SubagentLogViewer logs={subagentLogs} toolCalls={toolCallLogs} />
      )}
      
      {/* 3. 进度条 */}
      {plan && subagentLogs.length > 0 && <ProgressBar />}
      
      {/* 4. 内容输出 */}
      {content && <ContentRenderer content={content} isStreaming={isStreaming} />}
      
      {/* 5. Token统计 */}
      <TokenStats {...tokenStats} />
    </div>
  );
};
```

**优势**：
- ✅ 单一渲染逻辑，保证一致性
- ✅ 固定顺序，易于理解
- ✅ 复用现有组件（PlanCard, SubagentLogViewer）
- ✅ 易于扩展（新增数据类型只需修改这里）

### 3. 使用层（ChatPanel）

```typescript
// 历史消息
{messages.map(message => (
  <AgentMessageCard message={message} />
))}

// 实时消息
{streamingMessage && (
  <AgentMessageCard message={streamingMessage} />
)}
```

**优势**：
- ✅ 代码简洁，逻辑清晰
- ✅ 实时和历史使用相同的组件
- ✅ 无需关心内部渲染细节

## 数据流

### 实时消息流

```
用户输入 "重写201章"
    ↓
SSE 事件流
    ↓
AgentState (reducer)
    ├── generatedPlan: [...]
    ├── subagentLogs: [...]
    ├── toolCalls: [...]
    └── content: "..."
    ↓
streamingMessage (useMemo)
    ├── plan: [...]
    ├── subagent_logs: [...]
    ├── tool_calls: [...]
    └── content: "..."
    ↓
AgentMessageCard
    ├── PlanCard
    ├── SubagentLogViewer
    ├── ProgressBar
    ├── ContentRenderer
    └── TokenStats
```

### 历史消息流

```
刷新页面
    ↓
加载会话历史
    ↓
ChatMessage[]
    ├── plan: [...]
    ├── subagent_logs: [...]
    ├── tool_calls: [...]
    └── content: "..."
    ↓
AgentMessageCard
    ├── PlanCard
    ├── SubagentLogViewer
    ├── ProgressBar
    ├── ContentRenderer
    └── TokenStats
```

**关键点**：两个流程使用**完全相同**的 `AgentMessageCard` 组件！

## 架构优势

### 1. 数据一致性 ✅
- 实时显示 = 历史回显
- 相同的数据结构
- 相同的渲染逻辑

### 2. 顺序一致性 ✅
- 固定的渲染顺序
- 计划 → 执行日志 → 内容 → Token统计
- 无论实时还是历史，顺序完全一致

### 3. 样式一致性 ✅
- 使用相同的组件
- 使用相同的样式类
- 视觉效果完全一致

### 4. 易于维护 ✅
- 单一数据源（ChatMessage）
- 单一渲染组件（AgentMessageCard）
- 修改一处，所有地方生效

### 5. 可扩展性 ✅
- 新增数据类型：
  1. 在 `ChatMessage` 类型中添加字段
  2. 在 `useAgentChat` 中转换数据
  3. 在 `AgentMessageCard` 中渲染
- 只需修改三处，逻辑清晰

### 6. 类型安全 ✅
- 统一的 `ChatMessage` 类型定义
- TypeScript 类型检查
- 减少运行时错误

## 扩展示例

### 添加新的数据类型（如：错误信息）

#### 1. 扩展类型定义

```typescript
// frontend-electron/src/types/chat.types.ts
export interface ChatMessage {
  // ... 现有字段
  errors?: Array<{
    type: string;
    message: string;
    timestamp: string;
  }>;
}
```

#### 2. 数据转换

```typescript
// frontend-electron/src/hooks/useAgentChat.ts
const streamingMessage = useMemo<ChatMessage | null>(() => {
  return {
    // ... 现有字段
    errors: state.errors?.map(err => ({
      type: err.type,
      message: err.message,
      timestamp: err.timestamp
    }))
  };
}, [state, isStreaming]);
```

#### 3. 渲染逻辑

```typescript
// frontend-electron/src/components/agent/AgentMessageCard.tsx
export const AgentMessageCard: React.FC<AgentMessageCardProps> = ({ message }) => {
  return (
    <div>
      {/* ... 现有渲染 */}
      
      {/* 🔥 新增：错误信息 */}
      {message.errors && message.errors.length > 0 && (
        <ErrorList errors={message.errors} />
      )}
    </div>
  );
};
```

**完成！** 只需修改三处，新功能即可在实时和历史中同时生效。

## 对比总结

| 维度 | 旧架构 | 新架构 |
|------|--------|--------|
| 渲染组件 | 2个（实时 + 历史） | 1个（AgentMessageCard） |
| 数据格式 | 不统一 | 统一（ChatMessage） |
| 维护成本 | 高（改两处） | 低（改一处） |
| 一致性保证 | 手动同步 | 自动保证 |
| 扩展难度 | 困难 | 简单 |
| 代码行数 | ~200行 | ~150行 |
| 类型安全 | 部分 | 完全 |

## 最佳实践

### 1. 保持数据结构一致
- 实时状态和历史数据使用相同的类型定义
- 避免在渲染层做数据转换

### 2. 固定渲染顺序
- 在 `AgentMessageCard` 中定义固定的渲染顺序
- 不要让外部控制渲染顺序

### 3. 组件复用
- 复用现有的子组件（PlanCard, SubagentLogViewer）
- 避免重复实现相同的功能

### 4. 性能优化
- 使用 `useMemo` 缓存转换后的数据
- 避免不必要的重新渲染

### 5. 类型安全
- 使用 TypeScript 严格模式
- 为所有数据定义明确的类型

## 总结

通过**统一数据源 + 统一渲染组件**的架构设计，我们实现了：

✅ **数据一致性**：实时 = 历史  
✅ **顺序一致性**：固定的渲染顺序  
✅ **样式一致性**：相同的组件和样式  
✅ **易于维护**：单一数据源，单一渲染逻辑  
✅ **可扩展性**：新增功能只需修改三处  
✅ **类型安全**：完整的 TypeScript 类型定义  

这是一个**可维护、可扩展、类型安全**的架构设计，为后续功能开发奠定了坚实的基础。

