# Token 统计显示位置分析

## 问题
为什么 Token 统计在两处显示？理论上每次对话结束统计一次即可。

---

## 当前架构分析

### 数据流

```
用户发送消息
    ↓
后端处理 (SSE 流式返回)
    ↓
前端接收事件
    ├─→ state.content (流式内容)
    ├─→ state.subagentLogs (执行日志)
    └─→ state.tokenStats (Token 统计) ← session_end 事件
    ↓
流式结束
    ↓
onMessageComplete 回调
    ↓
添加到 messages 数组 (历史消息)
```

### 两处显示的原因

#### 位置 1: ChatPanel 中的流式消息区域
**代码位置**: `ChatPanel.tsx` 第 470-485 行
```tsx
{/* Token 统计信息 */}
{state.tokenStats && (
  <div className="bg-gray-50 border rounded-lg p-3">
    <TokenStats {...state.tokenStats} />
  </div>
)}
```

**数据来源**: `state.tokenStats` (来自 `useAgentChat` hook)
**显示时机**: 流式消息完成后，`session_end` 事件触发
**生命周期**: 临时显示，直到下一次对话开始（state 被 RESET）

#### 位置 2: MessageCard 中的历史消息
**代码位置**: `MessageCard.tsx` 第 120-130 行
```tsx
<TokenStats
  tokens_used={tokens_used}
  prompt_tokens={prompt_tokens}
  ...
/>
```

**数据来源**: `message` props (来自 `messages` 数组)
**显示时机**: 消息被添加到历史后
**生命周期**: 永久显示（历史消息）

---

## 问题根源

### 🔴 核心问题：数据流断层

```
流式阶段                     历史阶段
┌─────────────┐            ┌─────────────┐
│ state       │            │ messages    │
│ ├─ content  │            │ ├─ message1 │
│ ├─ logs     │  ❌断层❌  │ ├─ message2 │
│ └─ tokenStats│           │ └─ message3 │
└─────────────┘            └─────────────┘
     ↓                           ↓
  显示位置1                   显示位置2
```

### 问题分析

1. **流式阶段** (`state.tokenStats`)
   - 数据存在于 `useAgentChat` 的 state 中
   - 显示在 ChatPanel 的流式消息区域
   - 当 `session_end` 事件到达时显示

2. **历史阶段** (`message.tokens_used`)
   - 数据存在于 `messages` 数组中
   - 显示在 MessageCard 中
   - 从后端加载历史消息时包含

3. **断层问题**
   - ❌ `onMessageComplete` 回调**没有传递 Token 统计数据**
   - ❌ 流式消息转为历史消息时，Token 数据丢失
   - ❌ 导致需要在两处分别显示

---

## 当前逻辑流程

### 流式消息完成时

```typescript
// useAgentChat.ts
const send = useCallback(async (message, context) => {
  // ...
  await chatApi.sendMessage(message, context, (event) => {
    if (event.type === 'session_end') {
      setIsStreaming(false);
      
      // ❌ 问题：只传递了 content，没有传递 tokenStats
      if (options.onMessageComplete) {
        options.onMessageComplete(event.content || '');
      }
    }
  });
}, []);
```

### ChatPanel 中的处理

```typescript
// ChatPanel.tsx
const { state, isStreaming, send } = useAgentChat({
  onMessageComplete: (content) => {
    // ❌ 问题：只接收到 content，没有 tokenStats
    setMessages(prev => [...prev, {
      id: `msg_${Date.now()}`,
      role: 'assistant',
      content,
      timestamp: new Date().toISOString()
      // ❌ 缺少：tokens_used, prompt_tokens, 等等
    }])
  }
})
```

---

## 解决方案

### 方案 1: 修复数据流（推荐）✅

**修改 `useAgentChat` 的回调**:
```typescript
interface UseAgentChatOptions {
  onMessageComplete?: (content: string, tokenStats?: TokenStats) => void;
  onError?: (error: Error) => void;
}

// 在 session_end 时传递完整数据
if (event.type === 'session_end') {
  setIsStreaming(false);
  if (options.onMessageComplete) {
    options.onMessageComplete(
      state.content,  // 内容
      state.tokenStats  // Token 统计
    );
  }
}
```

**修改 ChatPanel 的处理**:
```typescript
const { state, isStreaming, send } = useAgentChat({
  onMessageComplete: (content, tokenStats) => {
    setMessages(prev => [...prev, {
      id: `msg_${Date.now()}`,
      role: 'assistant',
      content,
      timestamp: new Date().toISOString(),
      // ✅ 添加 Token 统计
      tokens_used: tokenStats?.tokens_used || 0,
      prompt_tokens: tokenStats?.prompt_tokens || 0,
      completion_tokens: tokenStats?.completion_tokens || 0,
      cache_hit_tokens: tokenStats?.cache_hit_tokens || 0,
      cache_hit_rate: tokenStats?.cache_hit_rate || 0,
      tokens_saved: tokenStats?.tokens_saved || 0,
    }])
  }
})
```

**删除 ChatPanel 中的临时显示**:
```typescript
// ❌ 删除这部分（不再需要）
{state.tokenStats && (
  <div className="bg-gray-50 border rounded-lg p-3">
    <TokenStats {...state.tokenStats} />
  </div>
)}
```

**效果**:
- ✅ 只在 MessageCard 中显示一次
- ✅ 历史消息和新消息统一显示
- ✅ 数据流完整，无断层

---

### 方案 2: 保持现状（不推荐）❌

**理由**:
- ❌ 重复显示，用户体验差
- ❌ 数据流不清晰
- ❌ 维护成本高

---

## 推荐实现

### 修改优先级
1. **高优先级**: 修复 `useAgentChat` 的回调，传递完整数据
2. **高优先级**: 修改 ChatPanel 的 `onMessageComplete` 处理
3. **高优先级**: 删除 ChatPanel 中的临时 Token 统计显示

### 预期效果

**修复前**:
```
流式消息区域:
  [内容]
  [Token 统计] ← 位置 1

历史消息区域:
  [消息1 + Token 统计] ← 位置 2
  [消息2 + Token 统计]
```

**修复后**:
```
历史消息区域:
  [消息1 + Token 统计] ← 唯一位置
  [消息2 + Token 统计]
  [消息3 + Token 统计] ← 新消息也在这里
```

---

## 总结

### 问题根源
- ❌ `onMessageComplete` 回调只传递 `content`，不传递 `tokenStats`
- ❌ 流式消息转为历史消息时，Token 数据丢失
- ❌ 被迫在两处分别显示

### 解决方案
- ✅ 修复 `useAgentChat` 回调，传递完整数据
- ✅ 删除 ChatPanel 中的临时显示
- ✅ 统一在 MessageCard 中显示

### 优势
- ✅ 数据流清晰
- ✅ 用户体验一致
- ✅ 代码更简洁
- ✅ 维护成本低

---

**分析完成时间**: 2026-01-25 00:10  
**建议**: 立即修复数据流，删除重复显示

