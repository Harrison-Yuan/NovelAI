# 内容重复和 Token 统计显示问题修复

## 修复时间
2026-01-25 00:35

---

## 🔍 问题描述

### 问题 1: 回复内容重复显示
**现象**: 同样的回复内容出现了两次

**截图分析**:
```
[回复内容 1] ← 流式消息区域
[回复内容 2] ← 历史消息区域（完全相同）
```

### 问题 2: Token 统计没有显示
**现象**: 消息底部应该显示 Token 统计（🪙 ↑450 ↓109 = 559），但没有显示

---

## 🔍 根本原因分析

### 原因 1: 流式消息区域没有在完成后隐藏

**问题代码**:
```typescript
// ❌ 错误：流式结束后仍然显示
{(() => {
  const shouldRender = isStreaming ||  // ← 问题：即使 isStreaming=false 也可能显示
    (state.generatedPlan && state.generatedPlan.length > 0) ||
    state.subagentLogs.length > 0 ||
    state.content;  // ← state.content 在流式结束后仍然存在
  
  return shouldRender && (
    <div>
      {/* 流式消息内容 */}
      {state.content && <MessageCard content={state.content} />}
    </div>
  )
})()}
```

**问题分析**:
1. 流式进行中：`state.content` 有内容，显示在流式区域 ✅
2. 流式结束：`onMessageComplete` 被调用，内容添加到 `messages` 数组 ✅
3. **问题**：`state.content` 仍然存在，流式区域继续显示 ❌
4. **结果**：同样的内容在两处显示（流式区域 + 历史消息区域）

### 原因 2: 流式消息没有 Token 统计数据

**问题代码**:
```typescript
{state.content && (
  <MessageCard
    message={{
      id: 'streaming',
      role: 'assistant',
      content: state.content,
      timestamp: new Date().toISOString(),
      isStreaming: isStreaming
      // ❌ 缺少：tokens_used, prompt_tokens, 等等
    }}
  />
)}
```

**TokenStats 组件逻辑**:
```typescript
export function TokenStats({ tokens_used, ... }) {
  if (tokens_used === 0) {
    return null;  // ← 如果为 0，不显示
  }
  // ...
}
```

**问题分析**:
1. 流式消息的 `message` 对象没有 `tokens_used` 字段
2. `TokenStats` 组件判断 `tokens_used === 0`，返回 `null`
3. **结果**：Token 统计不显示

---

## ✅ 修复方案

### 修复 1: 只在流式进行中显示流式区域

**修改前**:
```typescript
{(() => {
  const shouldRender = isStreaming ||  // ❌ 问题
    (state.generatedPlan && state.generatedPlan.length > 0) ||
    state.subagentLogs.length > 0 ||
    state.content;
  
  return shouldRender && (/* 流式内容 */)
})()}
```

**修改后**:
```typescript
{isStreaming && (() => {  // ✅ 只在流式进行中显示
  const shouldRender = (state.generatedPlan && state.generatedPlan.length > 0) ||
    state.subagentLogs.length > 0 ||
    state.content;
  
  return shouldRender && (/* 流式内容 */)
})()}
```

**效果**:
- ✅ 流式进行中：显示流式区域
- ✅ 流式结束后：隐藏流式区域，只显示历史消息
- ✅ 避免内容重复

### 修复 2: Token 统计在历史消息中显示

**数据流**:
```
后端 session_end 事件
    ↓
state.tokenStats 更新
    ↓
onMessageComplete(content, tokenStats)  // ✅ 传递完整数据
    ↓
添加到 messages 数组（包含 tokens_used 等）
    ↓
MessageCard 显示（包含 TokenStats）  // ✅ 正确显示
```

**效果**:
- ✅ 流式结束后，Token 统计显示在历史消息中
- ✅ 使用图标样式：🪙 ↑450 ↓109 = 559 🔄85% ≈ ¥0.0028

---

## 📊 修复效果对比

### 修复前
```
流式进行中:
  [流式内容] ← 实时更新
  
流式结束后:
  [流式内容] ← 仍然显示（问题1）
  [历史消息 - 相同内容] ← 重复显示
  [没有 Token 统计] ← 问题2
```

### 修复后
```
流式进行中:
  [流式内容] ← 实时更新
  
流式结束后:
  [历史消息 - 内容] ← 唯一显示
  [Token 统计: 🪙 ↑450 ↓109 = 559] ← 正确显示
```

---

## 🔧 代码变更

### 修改文件 (1)
- ✅ `frontend-electron/src/components/chat/ChatPanel.tsx`

### 关键修改
```typescript
// 修改前
{(() => {
  const shouldRender = isStreaming || ...;
  return shouldRender && (/* 流式内容 */)
})()}

// 修改后
{isStreaming && (() => {  // ← 关键修改
  const shouldRender = ...;
  return shouldRender && (/* 流式内容 */)
})()}
```

---

## ✅ 验证结果

### TypeScript 编译
```bash
npx tsc --noEmit
```
**结果**: ✅ 通过（只有 1 个未使用变量警告）

### 预期效果
1. ✅ 流式进行中：显示实时内容
2. ✅ 流式结束后：
   - 流式区域隐藏
   - 内容添加到历史消息
   - Token 统计正确显示
3. ✅ 不再有内容重复

---

## 🎯 测试验证

### 测试步骤
1. 启动前端和后端
2. 发送一条消息
3. 观察流式过程
4. 等待流式结束

### 预期结果
- ✅ 流式进行中：看到实时内容更新
- ✅ 流式结束后：
  - 内容只显示一次（在历史消息中）
  - Token 统计显示在消息底部
  - 格式：`🪙 ↑450 ↓109 = 559 🔄85% ≈ ¥0.0028`

---

## 📝 相关修复

本次修复是 Token 统计优化系列的一部分：

1. ✅ [Token统计组件重构](./Token统计组件重构.md) - 统一组件
2. ✅ [Token统计修复完成](./Token统计修复完成.md) - 数据流修复
3. ✅ **本次修复** - 显示逻辑修复

---

## 🎉 总结

### 问题
- ❌ 内容重复显示
- ❌ Token 统计不显示

### 原因
- ❌ 流式区域在完成后没有隐藏
- ❌ 流式消息缺少 Token 数据

### 修复
- ✅ 只在 `isStreaming=true` 时显示流式区域
- ✅ Token 统计在历史消息中正确显示

### 效果
- ✅ 内容不再重复
- ✅ Token 统计正确显示
- ✅ 用户体验一致

---

**修复完成时间**: 2026-01-25 00:35  
**修复人员**: AI Assistant (Claude Sonnet 4.5)  
**状态**: ✅ 完成，等待测试验证

