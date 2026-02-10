"""
# SSE 推送系统重构方案

基于 LangGraph 的 `astream_events` API，实现分层可观测性的统一 SSE 推送系统。

## 🎯 设计目标

1. **统一通信协议**：所有 SSE 消息遵循统一的 JSON Schema
2. **事件映射规则**：智能过滤和转换 LangChain 底层事件
3. **噪声过滤**：只推送用户可理解的业务事件
4. **异步处理**：基于 asyncio.Queue 的并发架构

## 📦 架构概览

```
┌─────────────────────────────────────────────────────────────┐
│                      FastAPI Endpoint                        │
│                  create_sse_stream()                         │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────┐
│                   SSEStreamService                           │
│  ┌──────────────────┐         ┌──────────────────────┐     │
│  │  Graph Executor  │────────▶│   Event Mapper       │     │
│  │  (astream_events)│         │  (Filter & Convert)  │     │
│  └──────────────────┘         └──────────────────────┘     │
│           │                              │                   │
│           │                              │                   │
│           ▼                              ▼                   │
│  ┌─────────────────────────────────────────────────┐       │
│  │            asyncio.Queue                         │       │
│  │  (Unified SSE Event Queue)                      │       │
│  └─────────────────────────────────────────────────┘       │
│           │                              ▲                   │
│           │                              │                   │
│           │                    ┌─────────┴─────────┐       │
│           │                    │  Manual Push      │       │
│           │                    │  (from nodes)     │       │
│           │                    └───────────────────┘       │
│           ▼                                                  │
│  ┌─────────────────────────────────────────────────┐       │
│  │         SSE Stream Generator                     │       │
│  │  (Yield formatted SSE messages)                 │       │
│  └─────────────────────────────────────────────────┘       │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
                   Frontend (EventSource)
```

## 📋 核心组件

### 1. Schema (`sse/schema.py`)

定义统一的事件格式：

```python
class SSEEvent(BaseModel):
    type: EventType  # status | thought | stream | artifact | interrupt | error | complete
    agent: AgentType  # Supervisor | Ghostwriter | LoreKeeper | Architect | Polisher
    content: str  # 用户可读的文本
    metadata: Optional[Dict[str, Any]]  # 附加元数据
    timestamp: str
```

### 2. Event Mapper (`sse/event_mapper.py`)

将 LangGraph 底层事件映射为业务事件：

- **on_chain_start** → `status` 事件（节点启动）
- **on_chat_model_stream** → `stream` 事件（内容生成）或 `thought` 事件（思考过程）
- **on_tool_start/end** → `thought` 事件（工具调用）
- **on_chain_end** → `artifact` 事件（产物交付）

**关键过滤**：
- ✅ 推送：Sub-agent 的内容生成
- ❌ 过滤：Supervisor 的 JSON 路由决策
- ❌ 过滤：底层的 `on_llm_start` 等技术细节

### 3. Service (`sse/service.py`)

提供统一的 SSE 流服务：

- **自动推送**：基于 `astream_events` 自动映射事件
- **手动推送**：提供便捷函数供节点内部调用
- **队列管理**：统一管理所有 SSE 事件

## 🚀 快速开始

### 安装依赖

```bash
pip install pydantic fastapi
```

### FastAPI 集成

```python
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from app.langgraph_agent.sse import create_sse_stream

app = FastAPI()

@app.post("/agent/stream")
async def agent_stream(request: dict):
    return StreamingResponse(
        create_sse_stream(graph, initial_state, context, config),
        media_type="text/event-stream"
    )
```

### 节点内部推送

```python
from app.langgraph_agent.sse import push_status, push_thought, push_stream

async def my_node(state):
    # 推送状态
    await push_status("Ghostwriter", "正在创作...", progress=50)
    
    # 推送思考
    await push_thought("Ghostwriter", "正在构思情节...", step_name="Draft")
    
    # 推送流式内容
    for chunk in generate_content():
        await push_stream("Ghostwriter", chunk)
    
    return state
```

## 📊 事件类型说明

### 🚦 Status（状态切换）

用于更新前端顶部进度条：

```python
await push_status(
    agent="Supervisor",
    content="正在调度任务...",
    progress=25,
    phase="dispatching"
)
```

前端效果：
```
[████████░░░░░░░░] 25% 正在调度任务...
```

### 🧠 Thought（思考日志）

用于展示折叠的思考过程：

```python
await push_thought(
    agent="Ghostwriter",
    content="正在分析章节结构...",
    step_name="结构分析"
)
```

前端效果：
```
▼ Ghostwriter 思考过程
  ├─ 结构分析: 正在分析章节结构...
  ├─ Draft: 正在生成初稿...
  └─ Critic: 评分 88/100
```

### 🌊 Stream（正文流）

用于流式显示生成的小说内容：

```python
for chunk in content_chunks:
    await push_stream("Ghostwriter", chunk)
```

前端效果：
```
第201章 转折

夜幕降临，城市的灯火逐渐亮起...█
```

### 📄 Artifact（产物交付）

用于侧边栏渲染结构化产物：

```python
await push_artifact(
    agent="Architect",
    content=outline_markdown,
    artifact_type="outline",
    format="markdown"
)
```

前端效果：
```
┌─────────────────┐
│ 📋 章节大纲     │
├─────────────────┤
│ ## 场景1        │
│ - 李明思考     │
│ ## 场景2        │
│ - 张华来访     │
└─────────────────┘
```

### ⏸️ Interrupt（中断等待）

用于等待用户输入：

```python
await push_interrupt(
    agent="Supervisor",
    content="请审核执行结果",
    reason="需要用户确认",
    options=[
        {"id": "approve", "label": "批准"},
        {"id": "reject", "label": "拒绝"}
    ]
)
```

前端效果：
```
⏸️ 等待用户审核

请审核执行结果

[✅ 批准]  [❌ 拒绝]
```

### ❌ Error（错误事件）

用于显示错误信息：

```python
await push_error(
    agent="Supervisor",
    content="执行失败：参数错误",
    error_type="ValueError"
)
```

### ✅ Complete（任务完成）

用于显示完成状态：

```python
await push_complete(
    agent="Ghostwriter",
    content="内容创作完成",
    success=True,
    summary="生成了 2000 字内容"
)
```

## 🔄 与旧系统的对比

| 特性 | 旧系统 | 新系统 |
|------|--------|--------|
| 事件格式 | 不统一，多种格式混杂 | 统一的 SSEEvent schema |
| 事件推送 | 手动推送所有事件 | 自动映射 + 手动补充 |
| 类型安全 | 无类型检查 | Pydantic 模型验证 |
| 噪声过滤 | 无过滤，推送所有事件 | 智能过滤底层事件 |
| 代码量 | ~1000 行 | ~500 行（减少 50%）|
| 维护性 | 分散在多个文件 | 集中在 sse/ 目录 |

## 📚 API 参考

### 推送函数

```python
# 状态事件
await push_status(agent, content, progress=None, phase=None)

# 思考事件
await push_thought(agent, content, step_name=None, is_streaming=False)

# 流式内容
await push_stream(agent, content, chunk_id=None, is_final=False)

# 产物交付
await push_artifact(agent, content, artifact_type, artifact_id=None)

# 中断等待
await push_interrupt(agent, content, reason, options=None)

# 错误事件
await push_error(agent, content, error_type=None)

# 完成事件
await push_complete(agent, content, success=True, summary=None)
```

### Agent 类型

```python
AgentType = Literal[
    "Supervisor",   # 调度层
    "Ghostwriter",  # 内容创作
    "LoreKeeper",   # 知识查询
    "Architect",    # 结构设计
    "Polisher"      # 风格润色
]
```

### 事件类型

```python
EventType = Literal[
    "status",      # 状态切换
    "thought",     # 思考日志
    "stream",      # 正文流
    "artifact",    # 产物交付
    "interrupt",   # 中断等待
    "error",       # 错误事件
    "complete"     # 任务完成
]
```

## 🧪 测试

运行示例代码：

```bash
python -m app.langgraph_agent.sse.examples
```

## 📖 文档

- [迁移指南](./MIGRATION_GUIDE.md) - 从旧系统迁移到新系统
- [使用示例](./examples.py) - 各种场景的使用示例

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

## 📄 许可

MIT License
"""

