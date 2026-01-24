# Token 统计不显示问题 - 调试指南

## 问题描述
2026-01-25 00:45

新消息的 Token 统计没有显示，但上一次对话的 Token 统计正常显示。

---

## 🔍 调试步骤

### 1. 添加了调试日志

**位置 1**: `frontend-electron/src/hooks/useAgentChat.ts`
```typescript
if (event.type === 'session_end') {
    console.log('🔥 [DEBUG_TOKEN] session_end 触发');
    console.log('🔥 [DEBUG_TOKEN] currentState.content:', currentState.content);
    console.log('🔥 [DEBUG_TOKEN] currentState.tokenStats:', currentState.tokenStats);
    // ...
}
```

**位置 2**: `frontend-electron/src/components/chat/ChatPanel.tsx`
```typescript
onMessageComplete: (content, tokenStats) => {
    console.log('🔥 [DEBUG_TOKEN] onMessageComplete 被调用');
    console.log('🔥 [DEBUG_TOKEN] content:', content?.substring(0, 50));
    console.log('🔥 [DEBUG_TOKEN] tokenStats:', tokenStats);
    // ...
}
```

---

## 🧪 测试步骤

### 1. 启动系统
```bash
# 后端
cd backend
./start-dev.sh

# 前端（新终端）
cd frontend-electron
npm run dev
```

### 2. 打开浏览器控制台
- 按 F12 打开开发者工具
- 切换到 Console 标签

### 3. 发送一条消息
- 在聊天界面输入任意消息
- 点击发送

### 4. 观察控制台输出

**预期看到的日志**:
```
🔥 [DEBUG_FRONTEND] useAgentChat.send() called
🔥 [DEBUG_FRONTEND] Received SSE event: content
🔥 [DEBUG_FRONTEND] Received SSE event: session_end
🔥 [DEBUG_TOKEN] session_end 触发
🔥 [DEBUG_TOKEN] currentState.content: "根据查询结果..."
🔥 [DEBUG_TOKEN] currentState.tokenStats: { tokens_used: 822, ... }
🔥 [DEBUG_TOKEN] onMessageComplete 被调用
🔥 [DEBUG_TOKEN] content: "根据查询结果..."
🔥 [DEBUG_TOKEN] tokenStats: { tokens_used: 822, ... }
```

---

## 🔍 可能的问题

### 问题 1: session_end 事件没有触发
**症状**: 看不到 `🔥 [DEBUG_TOKEN] session_end 触发`

**原因**: 
- 后端没有发送 `session_end` 事件
- SSE 连接中断

**检查**:
1. 查看后端日志，确认是否推送了 `session_end`
2. 查看网络面板，确认 SSE 连接状态

### 问题 2: tokenStats 为 null 或 undefined
**症状**: 看到 `🔥 [DEBUG_TOKEN] currentState.tokenStats: null`

**原因**:
- `SESSION_END` action 没有正确更新 state
- `session_end` 事件中没有 token 数据

**检查**:
1. 查看 `types/agent.ts` 中的 `SESSION_END` reducer
2. 查看后端 `session_end` 事件的数据结构

### 问题 3: onMessageComplete 没有被调用
**症状**: 看不到 `🔥 [DEBUG_TOKEN] onMessageComplete 被调用`

**原因**:
- `options.onMessageComplete` 为 undefined
- 回调函数没有正确传递

**检查**:
1. 确认 `ChatPanel` 中正确传递了 `onMessageComplete`
2. 确认 `useAgentChat` 正确接收了 options

---

## 🔧 可能的修复方案

### 方案 1: 检查 session_end 事件数据

**检查后端代码**:
```python
# backend/app/api/endpoints/ws_agent.py
yield sse_event(
    "session_end", 
    tokens_used=token_stats.total_tokens,
    prompt_tokens=token_stats.prompt_tokens,
    completion_tokens=token_stats.completion_tokens,
    cache_hit_tokens=token_stats.cache_hit_tokens,
    cache_miss_tokens=token_stats.cache_miss_tokens,
    cache_hit_rate=round(token_stats.cache_hit_rate, 1),
    tokens_saved=token_stats.tokens_saved
)
```

**确认字段名称一致**:
- 后端: `tokens_used`, `prompt_tokens`, ...
- 前端: `tokens_used`, `prompt_tokens`, ...

### 方案 2: 检查 reducer 逻辑

**检查 `types/agent.ts`**:
```typescript
case 'SESSION_END':
    return {
        ...state,
        isComplete: true,
        tokenStats: action.event.tokens_used ? {
            tokens_used: action.event.tokens_used,
            prompt_tokens: action.event.prompt_tokens || 0,
            completion_tokens: action.event.completion_tokens || 0,
            cache_hit_tokens: action.event.cache_hit_tokens || 0,
            cache_miss_tokens: action.event.cache_miss_tokens || 0,
            cache_hit_rate: action.event.cache_hit_rate || 0,
            tokens_saved: action.event.tokens_saved || 0,
        } : null,
    };
```

**确认条件判断**:
- `action.event.tokens_used` 必须 > 0
- 否则 `tokenStats` 会是 `null`

### 方案 3: 添加更多调试信息

**在 handleSSEEvent 中添加日志**:
```typescript
export function handleSSEEvent(event: MessageEvent, dispatch: React.Dispatch<AgentAction>): void {
    try {
        const data: SSEEvent = JSON.parse(event.data);
        console.log('🔥 [DEBUG_SSE] 收到事件:', data.type, data);
        
        switch (data.type) {
            case 'session_end':
                console.log('🔥 [DEBUG_SSE] session_end 数据:', data);
                dispatch({ type: 'SESSION_END', event: data });
                break;
            // ...
        }
    } catch (error) {
        console.error('Failed to parse SSE event:', error);
    }
}
```

---

## 📋 调试检查清单

- [ ] 前端控制台是否显示 `session_end 触发`？
- [ ] `currentState.tokenStats` 是否有值？
- [ ] `onMessageComplete` 是否被调用？
- [ ] `tokenStats` 参数是否有值？
- [ ] 后端是否正确推送了 `session_end` 事件？
- [ ] `session_end` 事件是否包含 token 数据？
- [ ] `SESSION_END` reducer 是否正确更新了 state？

---

## 🎯 下一步

1. **启动系统并测试**
2. **查看控制台日志**
3. **根据日志输出定位问题**
4. **应用相应的修复方案**

---

**创建时间**: 2026-01-25 00:45  
**状态**: 等待测试验证

