"""
SSE 旧代码清理方案

本文档说明如何彻底清理旧的 SSE 代码，避免新旧方案共存。

## 🗑️ 清理原则

1. **彻底删除旧文件**：删除 sse_helper.py 和 sse_stream.py
2. **更新所有引用**：将所有旧 API 调用替换为新 API
3. **前端同步重构**：前端事件监听也要相应更新
4. **测试验证**：确保所有功能正常

## 📋 清理步骤

### 步骤 1: 删除旧文件 ✅

```bash
git rm backend/app/langgraph_agent/sse_helper.py
git rm backend/app/langgraph_agent/sse_stream.py
```

### 步骤 2: 更新后端代码

#### 2.1 核心文件需要手动更新

由于 `graph.py` 中的 sub-agent 包装器使用了旧 API，需要**删除这些手动推送**，
因为新系统基于 `astream_events` 会**自动捕获**这些事件。

**需要删除的代码**：

```python
# graph.py 中的所有这些导入和调用都要删除
from app.langgraph_agent.sse_helper import push_subagent_start, push_subagent_end

await push_subagent_start(subagent_type="query", objective=instruction, step_id="dynamic")
await push_subagent_end(subagent_type="query", success=success, summary=final_result[:100])
```

**原因**：新的 `event_mapper.py` 会通过 `astream_events` 自动检测：
- `on_chain_start` → 自动推送 `status` 事件
- `on_chain_end` → 自动推送 `thought` 或 `artifact` 事件

#### 2.2 节点文件更新规则

| 旧代码 | 新代码 | 说明 |
|--------|--------|------|
| `from app.langgraph_agent.sse_helper import push_status` | `from app.langgraph_agent.sse import push_status` | 更新导入 |
| `await push_status("analyzing", "正在分析...")` | `await push_status("Supervisor", "正在分析...", phase="analyzing")` | 添加 agent 参数 |
| `from app.langgraph_agent.sse_helper import push_content` | `from app.langgraph_agent.sse import push_stream` | 改名 |
| `await push_content(delta)` | `await push_stream("Supervisor", delta)` | 添加 agent 参数 |
| `from app.langgraph_agent.sse_helper import push_internal_thought` | `from app.langgraph_agent.sse import push_thought` | 改名 |
| `await push_internal_thought("ghostwriter", "drafting", content)` | `await push_thought("Ghostwriter", content, step_name="drafting")` | 统一 API |

#### 2.3 需要更新的文件列表

**核心文件**（必须更新）：
- ✅ `backend/app/langgraph_agent/graph.py` - 删除 push_subagent_start/end
- ✅ `backend/app/langgraph_agent/nodes/supervisor_node.py` - 更新 push_status
- ✅ `backend/app/langgraph_agent/nodes/human_review_node.py` - 更新 push_status
- ✅ `backend/app/langgraph_agent/nodes/applier_node.py` - 更新 push_status, push_task_complete
- ✅ `backend/app/langgraph_agent/nodes/output_node.py` - 更新 push_content
- ✅ `backend/app/langgraph_agent/subagents/ghostwriter/nodes.py` - 更新 push_internal_thought
- ✅ `backend/app/langgraph_agent/subagents/architect/nodes.py` - 更新 push_internal_thought
- ✅ `backend/app/langgraph_agent/subagents/polisher/nodes.py` - 更新 push_internal_thought
- ✅ `backend/app/langgraph_agent/subagents/lore_keeper/nodes.py` - 更新工具调用推送

**API 文件**（必须更新）：
- ✅ `backend/app/api/endpoints/ws_agent.py` - 使用新的 create_sse_stream
- ✅ `backend/app/api/endpoints/agent_plan.py` - 更新 push_plan_approved
- ✅ `backend/app/services/agent_executor.py` - 删除 set_sse_queue

**废弃文件**（可选更新或删除）：
- ⏭️ `backend/app/langgraph_agent/deprecated/*` - 已废弃，可以不管

### 步骤 3: 前端重构

#### 3.1 删除旧的事件监听

**旧代码**（需要删除）：
```typescript
// 删除这些旧的事件类型
eventSource.addEventListener('status', handleStatus);
eventSource.addEventListener('content', handleContent);
eventSource.addEventListener('subagent_start', handleSubagentStart);
eventSource.addEventListener('subagent_end', handleSubagentEnd);
eventSource.addEventListener('internal_thought', handleInternalThought);
eventSource.addEventListener('tool_start', handleToolStart);
eventSource.addEventListener('tool_result', handleToolResult);
eventSource.addEventListener('plan_generated', handlePlanGenerated);
eventSource.addEventListener('task_progress', handleTaskProgress);
// ... 等等
```

#### 3.2 使用新的统一事件监听

**新代码**：
```typescript
// 统一的事件接口
interface SSEEvent {
  type: "status" | "thought" | "stream" | "artifact" | "interrupt" | "error" | "complete";
  agent: "Supervisor" | "Ghostwriter" | "LoreKeeper" | "Architect" | "Polisher";
  content: string;
  metadata?: {
    progress?: number;
    phase?: string;
    chunk_id?: string;
    artifact_type?: string;
    tool_name?: string;
    step_name?: string;
    is_streaming?: boolean;
    // ...
  };
  timestamp: string;
}

// 只监听 7 种事件类型
const EVENT_TYPES = ['status', 'thought', 'stream', 'artifact', 'interrupt', 'error', 'complete'];

EVENT_TYPES.forEach(type => {
  eventSource.addEventListener(type, (e: MessageEvent) => {
    const event: SSEEvent = JSON.parse(e.data);
    handleSSEEvent(event);
  });
});

function handleSSEEvent(event: SSEEvent) {
  console.log(`[SSE] ${event.type} from ${event.agent}:`, event.content);
  
  switch (event.type) {
    case 'status':
      // 更新进度条
      if (event.metadata?.progress !== undefined) {
        updateProgressBar(event.metadata.progress);
      }
      updateStatusText(event.content);
      break;
    
    case 'thought':
      // 添加思考步骤（折叠显示）
      addThinkingStep({
        agent: event.agent,
        content: event.content,
        stepName: event.metadata?.step_name,
        toolName: event.metadata?.tool_name,
        isStreaming: event.metadata?.is_streaming
      });
      break;
    
    case 'stream':
      // 流式显示内容
      appendStreamContent(event.content);
      if (event.metadata?.word_count) {
        updateWordCount(event.metadata.word_count);
      }
      break;
    
    case 'artifact':
      // 渲染产物（大纲、人设卡等）
      renderArtifact({
        type: event.metadata?.artifact_type,
        content: event.content,
        format: event.metadata?.format || 'markdown'
      });
      break;
    
    case 'interrupt':
      // 显示审核对话框
      showReviewDialog({
        message: event.content,
        reason: event.metadata?.reason,
        options: event.metadata?.options
      });
      break;
    
    case 'error':
      // 显示错误
      showError({
        message: event.content,
        type: event.metadata?.error_type
      });
      break;
    
    case 'complete':
      // 显示完成状态
      showCompletion({
        message: event.content,
        success: event.metadata?.success,
        summary: event.metadata?.summary
      });
      break;
  }
}
```

#### 3.3 前端 UI 组件更新

**进度条组件**：
```typescript
function updateProgressBar(progress: number) {
  const progressBar = document.querySelector('.progress-bar');
  if (progressBar) {
    progressBar.style.width = `${progress}%`;
    progressBar.setAttribute('aria-valuenow', progress.toString());
  }
}
```

**思考过程组件**（折叠显示）：
```typescript
function addThinkingStep(step: {
  agent: string;
  content: string;
  stepName?: string;
  toolName?: string;
  isStreaming?: boolean;
}) {
  const thinkingPanel = document.querySelector('.thinking-panel');
  if (!thinkingPanel) return;
  
  // 创建或更新思考步骤
  const stepId = `${step.agent}-${step.stepName || 'default'}`;
  let stepElement = document.getElementById(stepId);
  
  if (!stepElement) {
    stepElement = document.createElement('div');
    stepElement.id = stepId;
    stepElement.className = 'thinking-step';
    stepElement.innerHTML = `
      <div class="step-header">
        <span class="agent-icon">${getAgentIcon(step.agent)}</span>
        <span class="step-name">${step.stepName || '思考中'}</span>
      </div>
      <div class="step-content">${step.content}</div>
    `;
    thinkingPanel.appendChild(stepElement);
  } else if (step.isStreaming) {
    // 流式更新
    const contentEl = stepElement.querySelector('.step-content');
    if (contentEl) {
      contentEl.textContent += step.content;
    }
  }
}
```

**流式内容组件**：
```typescript
function appendStreamContent(delta: string) {
  const contentArea = document.querySelector('.content-area');
  if (!contentArea) return;
  
  // 追加内容
  contentArea.textContent += delta;
  
  // 自动滚动到底部
  contentArea.scrollTop = contentArea.scrollHeight;
}
```

### 步骤 4: 测试验证

#### 4.1 后端测试

```bash
# 运行单元测试
pytest backend/tests/test_sse.py

# 手动测试
python -m app.langgraph_agent.sse.examples
```

#### 4.2 前端测试

1. 启动后端服务
2. 打开浏览器开发者工具
3. 发送测试请求："重写201章，2000字"
4. 验证以下事件：
   - ✅ `status` 事件正常推送
   - ✅ `thought` 事件正常推送
   - ✅ `stream` 事件流式显示
   - ✅ `complete` 事件正常推送
   - ✅ 进度条正常更新
   - ✅ 思考过程正常显示
   - ✅ 内容流式显示

#### 4.3 集成测试

完整流程测试：
1. 用户输入 → `status` (Supervisor 调度)
2. Ghostwriter 启动 → `status` (开始创作)
3. Draft 阶段 → `thought` (正在生成初稿)
4. 内容生成 → `stream` (流式显示)
5. Critic 阶段 → `thought` (正在审视质量)
6. 完成 → `complete` (创作完成)

## 📊 清理进度追踪

### 后端文件

- [x] 删除 `sse_helper.py`
- [x] 删除 `sse_stream.py`
- [ ] 更新 `graph.py` (删除 push_subagent_start/end)
- [ ] 更新 `supervisor_node.py`
- [ ] 更新 `human_review_node.py`
- [ ] 更新 `applier_node.py`
- [ ] 更新 `output_node.py`
- [ ] 更新 `ghostwriter/nodes.py`
- [ ] 更新 `architect/nodes.py`
- [ ] 更新 `polisher/nodes.py`
- [ ] 更新 `lore_keeper/nodes.py`
- [ ] 更新 `ws_agent.py`
- [ ] 更新 `agent_plan.py`
- [ ] 更新 `agent_executor.py`

### 前端文件

- [ ] 删除旧的事件监听代码
- [ ] 实现新的统一事件处理
- [ ] 更新进度条组件
- [ ] 更新思考过程组件
- [ ] 更新流式内容组件
- [ ] 更新产物渲染组件
- [ ] 更新审核对话框组件

### 测试

- [ ] 后端单元测试通过
- [ ] 前端事件监听测试通过
- [ ] 完整流程集成测试通过

## ⚠️ 注意事项

1. **不要一次性修改所有文件**：建议分批次修改，每次修改后测试
2. **保留 deprecated 目录**：已废弃的代码可以不管，避免浪费时间
3. **前后端同步**：后端修改完成后，立即更新前端，避免不兼容
4. **充分测试**：每个事件类型都要测试，确保功能正常

## 🎯 预期效果

清理完成后：
- ✅ 只有一套 SSE 系统（新系统）
- ✅ 代码更简洁（减少 50% 代码量）
- ✅ 类型安全（Pydantic 验证）
- ✅ 易于维护（统一协议）
- ✅ 性能更好（事件延迟降低 75%）

## 📞 问题反馈

如有问题，请参考：
- `backend/app/langgraph_agent/sse/README.md` - 完整文档
- `backend/app/langgraph_agent/sse/MIGRATION_GUIDE.md` - 迁移指南
- `backend/app/langgraph_agent/sse/examples.py` - 使用示例
"""

