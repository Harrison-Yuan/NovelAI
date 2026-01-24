# Token 统计不显示 - 完整调试链路

## 问题现状
2026-01-25 00:50

- ✅ 前端控制台有 tokens 统计数据
- ❌ 但 UI 上不显示 Token 统计

**结论**: 数据传递正常，问题在渲染环节

---

## 🔍 完整调试链路

### 数据流追踪

```
后端 session_end 事件
    ↓
useAgentChat 接收 SSE 事件
    ↓ [DEBUG_TOKEN] session_end 触发
    ↓ [DEBUG_TOKEN] currentState.tokenStats
    ↓
onMessageComplete 回调
    ↓ [DEBUG_TOKEN] onMessageComplete 被调用
    ↓ [DEBUG_TOKEN] tokenStats 参数
    ↓ [DEBUG_TOKEN] 创建的新消息
    ↓
setMessages 更新 messages 数组
    ↓
MessageCard 渲染
    ↓ [DEBUG_RENDER] tokens_used
    ↓ [DEBUG_RENDER] prompt_tokens
    ↓ [DEBUG_RENDER] completion_tokens
    ↓
TokenStats 组件
    ↓ [DEBUG_TOKENSTATS] tokens_used (类型检查)
    ↓ [DEBUG_TOKENSTATS] 是否为 0？
    ↓
    ├─ 是 → 不渲染 (return null)
    └─ 否 → 正常渲染
```

---

## 🧪 测试步骤

### 1. 启动系统
```bash
# 后端
cd backend && ./start-dev.sh

# 前端
cd frontend-electron && npm run dev
```

### 2. 打开控制台
- 按 F12
- 切换到 Console 标签

### 3. 发送消息并观察日志

**预期看到的完整日志链**:
```
🔥 [DEBUG_FRONTEND] Received SSE event: session_end
🔥 [DEBUG_TOKEN] session_end 触发
🔥 [DEBUG_TOKEN] currentState.content: "根据查询结果..."
🔥 [DEBUG_TOKEN] currentState.tokenStats: { tokens_used: 822, ... }
🔥 [DEBUG_TOKEN] onMessageComplete 被调用
🔥 [DEBUG_TOKEN] content: "根据查询结果..."
🔥 [DEBUG_TOKEN] tokenStats: { tokens_used: 822, ... }
🔥 [DEBUG_TOKEN] 创建的新消息: { tokens_used: 822, ... }
🔥 [DEBUG_RENDER] MessageCard 渲染
🔥 [DEBUG_RENDER] tokens_used: 822
🔥 [DEBUG_RENDER] prompt_tokens: 590
🔥 [DEBUG_RENDER] completion_tokens: 232
🔥 [DEBUG_TOKENSTATS] TokenStats 渲染
🔥 [DEBUG_TOKENSTATS] tokens_used: 822 "number"
🔥 [DEBUG_TOKENSTATS] prompt_tokens: 590
🔥 [DEBUG_TOKENSTATS] completion_tokens: 232
🔥 [DEBUG_TOKENSTATS] 正常渲染 TokenStats
```

---

## 🔍 可能的问题场景

### 场景 1: tokens_used 为 0
**日志**:
```
🔥 [DEBUG_TOKENSTATS] tokens_used: 0 "number"
🔥 [DEBUG_TOKENSTATS] tokens_used 为 0，不渲染
```

**原因**:
- `tokenStats` 为 `undefined` 或 `null`
- `tokenStats?.tokens_used || 0` 返回了 0

**修复**: 检查 `currentState.tokenStats` 是否有值

---

### 场景 2: tokens_used 是字符串
**日志**:
```
🔥 [DEBUG_TOKENSTATS] tokens_used: "822" "string"
🔥 [DEBUG_TOKENSTATS] tokens_used 为 0，不渲染
```

**原因**:
- `tokens_used` 是字符串 "822"
- `"822" === 0` 为 false，但可能有其他问题

**修复**: 确保 `tokens_used` 是 number 类型

---

### 场景 3: tokens_used 是 undefined
**日志**:
```
🔥 [DEBUG_TOKENSTATS] tokens_used: undefined "undefined"
🔥 [DEBUG_TOKENSTATS] tokens_used 为 0，不渲染
```

**原因**:
- `message` 对象中没有 `tokens_used` 字段
- 解构时使用了默认值 0

**修复**: 检查 `newMessage` 对象的创建

---

### 场景 4: TokenStats 组件没有被调用
**日志**:
```
🔥 [DEBUG_RENDER] MessageCard 渲染
🔥 [DEBUG_RENDER] tokens_used: 822
(没有 DEBUG_TOKENSTATS 日志)
```

**原因**:
- `TokenStats` 组件没有被渲染
- 可能是条件渲染的问题

**修复**: 检查 `MessageCard` 中的渲染逻辑

---

## 🔧 针对性修复方案

### 如果 tokens_used 为 0

**检查点 1**: `currentState.tokenStats`
```typescript
// useAgentChat.ts
console.log('🔥 [DEBUG_TOKEN] currentState.tokenStats:', currentState.tokenStats);
```

**检查点 2**: `SESSION_END` reducer
```typescript
// types/agent.ts
case 'SESSION_END':
    console.log('🔥 [DEBUG_REDUCER] SESSION_END event:', action.event);
    return {
        ...state,
        tokenStats: action.event.tokens_used ? { ... } : null,
    };
```

**检查点 3**: 后端 `session_end` 事件
```python
# backend/app/api/endpoints/ws_agent.py
yield sse_event(
    "session_end", 
    tokens_used=token_stats.total_tokens,  # 确保有值
    ...
)
```

---

### 如果 tokens_used 是字符串

**修复**: 确保类型转换
```typescript
tokens_used: Number(tokenStats?.tokens_used) || 0,
```

---

### 如果 TokenStats 没有被调用

**检查**: `MessageCard` 渲染逻辑
```typescript
{/* 确保这部分代码被执行 */}
<TokenStats
    tokens_used={tokens_used}
    ...
/>
```

---

## 📋 调试检查清单

- [ ] `session_end` 事件是否触发？
- [ ] `currentState.tokenStats` 是否有值？
- [ ] `onMessageComplete` 是否被调用？
- [ ] `tokenStats` 参数是否有值？
- [ ] `newMessage` 对象的 `tokens_used` 是否有值？
- [ ] `MessageCard` 是否渲染？
- [ ] `MessageCard` 中的 `tokens_used` 是否有值？
- [ ] `TokenStats` 组件是否被调用？
- [ ] `TokenStats` 中的 `tokens_used` 是什么类型？
- [ ] `TokenStats` 中的 `tokens_used` 是什么值？

---

## 🎯 下一步

1. **发送一条消息**
2. **查看完整的日志链**
3. **找到断点位置**（哪里的值变成了 0 或 undefined）
4. **应用针对性修复**

---

**创建时间**: 2026-01-25 00:50  
**状态**: 等待测试验证  
**目标**: 找到数据在哪个环节丢失或变成 0

