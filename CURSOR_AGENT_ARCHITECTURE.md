# Cursor 风格 AI Agent 架构文档

## 🎯 项目概述

本项目实现了一个类似 Cursor 的 AI Agent 对话系统，专门用于小说创作辅助。前端采用 Electron + React + TipTap，后端基于 FastAPI + LangGraph，提供实时的 AI 编辑建议和小说创作支持。

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                     Frontend (Electron)                      │
├─────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │ NovelEditor  │  │  ChatPanel   │  │ EditOperation│      │
│  │  (TipTap)    │  │ (Cursor UI)  │  │    Card      │      │
│  └──────────────┘  └──────────────┘  └──────────────┘      │
│         │                  │                  │              │
│  ┌──────────────────────────────────────────────────┐      │
│  │           Zustand Store (State Management)        │      │
│  │  • ChatStore  • EditorStore  • NovelStore        │      │
│  └──────────────────────────────────────────────────┘      │
│         │                  │                  │              │
│  ┌──────────────────────────────────────────────────┐      │
│  │              API Layer (Axios + WebSocket)        │      │
│  │  • chat.api.ts  • websocket.ts  • novel.api.ts   │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
                              │
                    HTTP / WebSocket / SSE
                              │
┌─────────────────────────────────────────────────────────────┐
│                    Backend (FastAPI)                         │
├─────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────┐      │
│  │           WebSocket & SSE Endpoints               │      │
│  │  • /api/ws-agent/chat (SSE)                      │      │
│  │  • /api/ws-agent/ws/{session_id} (WebSocket)     │      │
│  └──────────────────────────────────────────────────┘      │
│         │                                                    │
│  ┌──────────────────────────────────────────────────┐      │
│  │          LangGraph Agent (State Machine)          │      │
│  │  ┌────────────┐  ┌────────────┐  ┌────────────┐ │      │
│  │  │  Intent    │→ │   Task     │→ │   Tool     │ │      │
│  │  │  Analyzer  │  │  Planner   │  │  Executor  │ │      │
│  │  └────────────┘  └────────────┘  └────────────┘ │      │
│  │         │               │               │         │      │
│  │  ┌────────────┐  ┌────────────┐  ┌────────────┐ │      │
│  │  │  Output    │← │  Result    │← │ Reflector  │ │      │
│  │  │  Streamer  │  │  Reviewer  │  │            │ │      │
│  │  └────────────┘  └────────────┘  └────────────┘ │      │
│  └──────────────────────────────────────────────────┘      │
│         │                                                    │
│  ┌──────────────────────────────────────────────────┐      │
│  │              Novel Tools (Tool Registry)          │      │
│  │  • edit_text    • insert_text                    │      │
│  │  • replace_text • delete_text                    │      │
│  │  • generate_content • analyze_text               │      │
│  └──────────────────────────────────────────────────┘      │
│         │                                                    │
│  ┌──────────────────────────────────────────────────┐      │
│  │           LLM Provider (DeepSeek/OpenAI)          │      │
│  └──────────────────────────────────────────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

## 📂 项目结构

### Frontend (frontend-electron/)

```
frontend-electron/
├── src/
│   ├── components/
│   │   ├── chat/
│   │   │   ├── ChatPanel.tsx          # 主对话面板 (Cursor 风格)
│   │   │   ├── EditOperationCard.tsx  # 编辑操作卡片
│   │   │   └── chat-panel.css         # 自定义样式和动画
│   │   ├── editor/
│   │   │   ├── NovelEditor.tsx        # TipTap 编辑器
│   │   │   └── EditorToolbar.tsx      # 编辑器工具栏
│   │   └── ui/                         # Shadcn UI 组件
│   ├── stores/
│   │   ├── chat.store.ts              # Chat 状态管理
│   │   ├── editor.store.ts            # 编辑器状态管理
│   │   └── novel.store.ts             # 小说状态管理
│   ├── hooks/
│   │   └── useChat.ts                 # Chat Hook
│   ├── api/
│   │   ├── chat.api.ts                # Chat API 接口
│   │   ├── websocket.ts               # WebSocket 客户端
│   │   ├── client.ts                  # Axios 客户端
│   │   └── novel.api.ts               # Novel API 接口
│   └── types/                          # TypeScript 类型定义
```

### Backend (backend/)

```
backend/
├── app/
│   ├── api/
│   │   └── endpoints/
│   │       └── ws_agent.py            # WebSocket & SSE 端点
│   ├── langgraph_agent/
│   │   ├── graph.py                   # LangGraph 状态图
│   │   ├── state.py                   # 状态定义
│   │   ├── nodes/                     # 节点实现
│   │   │   ├── intent_analyzer.py
│   │   │   ├── task_planner.py
│   │   │   ├── tool_executor.py
│   │   │   ├── output_streamer.py
│   │   │   ├── result_reviewer.py
│   │   │   └── reflector.py
│   │   └── edges/                     # 边和路由逻辑
│   │       └── routing.py
│   ├── novel_tools/
│   │   ├── editor_tools.py            # 编辑工具
│   │   ├── generator_tools.py         # 生成工具
│   │   ├── analyzer_tools.py          # 分析工具
│   │   └── register_tools.py          # 工具注册
│   ├── streaming/
│   │   ├── websocket_manager.py       # WebSocket 管理器
│   │   └── protocols.py               # 消息协议
│   ├── llm/
│   │   ├── base.py                    # LLM 基类
│   │   ├── deepseek.py                # DeepSeek 实现
│   │   ├── openai.py                  # OpenAI 实现
│   │   └── factory.py                 # LLM 工厂
│   └── tools/
│       ├── base.py                    # 工具基类
│       ├── decorators.py              # 工具装饰器
│       └── registry.py                # 工具注册表
```

## 🔄 数据流

### 1. 用户发送消息

```
User Input
    │
    ├─→ Frontend: ChatPanel
    │       │
    │       ├─→ useChat Hook
    │       │       │
    │       │       └─→ chat.api.sendMessage()
    │       │
    │       └─→ ChatStore (添加用户消息)
    │
    └─→ Backend: POST /api/ws-agent/chat (SSE)
            │
            └─→ sse_event_generator()
                    │
                    ├─→ LangGraph Agent.astream()
                    │       │
                    │       ├─→ analyze_intent_node
                    │       ├─→ plan_tasks_node
                    │       ├─→ execute_tools_node
                    │       ├─→ review_results_node
                    │       ├─→ stream_output_node
                    │       └─→ reflect_node
                    │
                    └─→ SSE Events (流式发送)
                            │
                            ├─→ type: "chunk"     (文本块)
                            ├─→ type: "tool_call" (工具调用)
                            ├─→ type: "edit"      (编辑操作)
                            ├─→ type: "status"    (状态更新)
                            └─→ type: "complete"  (完成)
```

### 2. SSE 事件处理

```
SSE Event Stream
    │
    └─→ Frontend: chat.api.sendMessage() onEvent callback
            │
            ├─→ type: "chunk"
            │       └─→ ChatStore.appendToMessage()
            │
            ├─→ type: "tool_call"
            │       └─→ ChatStore.updateMessageMetadata()
            │
            ├─→ type: "edit"
            │       └─→ ChatStore.addEditOperation()
            │               │
            │               └─→ ChatPanel 显示 EditOperationCard
            │
            └─→ type: "complete"
                    └─→ ChatStore.setMessageStreaming(false)
```

### 3. 编辑操作应用

```
EditOperationCard
    │
    ├─→ User clicks "Apply"
    │       │
    │       └─→ EditorStore.applyEditOperation()
    │               │
    │               ├─→ insert_text()
    │               ├─→ replace_text()
    │               └─→ delete_text()
    │                       │
    │                       └─→ TipTap Editor (更新内容)
    │
    └─→ User clicks "Reject"
            └─→ Hide card (不做任何操作)
```

### 4. WebSocket 状态通知

```
Backend: WebSocket Manager
    │
    ├─→ connection_manager.send_status()
    ├─→ connection_manager.send_tool_call()
    └─→ connection_manager.send_edit_operation()
            │
            └─→ Frontend: WebSocket Client
                    │
                    └─→ useChat Hook
                            │
                            └─→ ChatStore (更新状态)
```

## 🎨 UI 设计规范 (Cursor 风格)

### 颜色系统

```css
/* 主色调 */
--primary: hsl(221, 83%, 53%)      /* 蓝色 */
--success: hsl(142, 76%, 36%)      /* 绿色 */
--danger: hsl(0, 84%, 60%)         /* 红色 */
--warning: hsl(38, 92%, 50%)       /* 橙色 */

/* 背景 */
--background: hsl(0, 0%, 100%)     /* 白色 */
--muted: hsl(210, 40%, 96%)        /* 浅灰 */

/* 文本 */
--foreground: hsl(222, 47%, 11%)   /* 深灰 */
--muted-foreground: hsl(215, 16%, 47%)  /* 中灰 */
```

### 组件尺寸

```
ChatPanel 宽度: 400px
消息字体大小: 13px
用户消息: max-width 85%, 圆角 16px
AI 消息: 无背景, 左对齐
输入框最小高度: 44px
按钮高度: 32px (h-8)
工具标签高度: 24px (h-6)
```

### 动画时长

```css
淡入: 0.3s ease-out
滑入: 0.2s ease-out
悬停: 0.15s ease
点击: 0.1s ease
打字光标: 1s infinite
```

## 🔧 核心技术

### 前端技术栈

- **Electron**: 桌面应用框架
- **React 18**: UI 框架
- **TypeScript**: 类型系统
- **Vite**: 构建工具
- **TipTap**: 富文本编辑器
- **Zustand**: 状态管理
- **Tailwind CSS**: 样式框架
- **Shadcn UI**: 组件库
- **Axios**: HTTP 客户端
- **Lucide React**: 图标库

### 后端技术栈

- **FastAPI**: Web 框架
- **LangGraph**: Agent 状态机
- **LangChain**: LLM 抽象层
- **WebSocket**: 实时通信
- **SSE**: 流式响应
- **PostgreSQL**: 数据库
- **SQLAlchemy**: ORM
- **Pydantic**: 数据验证

## 📡 API 接口

### SSE Chat 端点

```
POST /api/ws-agent/chat

Request Body:
{
  "message": "用户输入",
  "session_id": "session_123",
  "context": {
    "work_id": "work_123",
    "current_chapter": 1,
    "selected_text": "...",
    "current_position": { "offset": 100 },
    "writing_style": "现代都市",
    "novel_genre": "都市言情"
  }
}

Response: text/event-stream

data: {"type":"start","timestamp":"2024-01-01T12:00:00"}

data: {"type":"chunk","content":"让我","timestamp":"..."}
data: {"type":"chunk","content":"帮你","timestamp":"..."}

data: {"type":"tool_call","tool":"edit_text","parameters":{...},"status":"completed","result":{...}}

data: {"type":"edit","operation":{"type":"replace","old_text":"...","new_text":"...","reasoning":"..."}}

data: {"type":"complete","summary":{...},"timestamp":"..."}
```

### WebSocket 端点

```
WS /api/ws-agent/ws/agent/{session_id}?token={jwt_token}

Client -> Server:
{
  "type": "message",
  "content": "用户输入",
  "context": {...}
}

Server -> Client:
{
  "type": "status",
  "status": "processing",
  "message": "正在思考..."
}

{
  "type": "tool_call",
  "tool": "edit_text",
  "parameters": {...},
  "status": "completed",
  "result": {...}
}

{
  "type": "edit",
  "operation": {...}
}
```

### 会话管理端点

```
POST /api/ws-agent/sessions
创建新会话

GET /api/ws-agent/sessions/{session_id}/history
获取会话历史

DELETE /api/ws-agent/sessions/{session_id}
删除会话
```

## 🚀 部署指南

### 开发环境

1. **启动后端**:
```bash
cd backend
./start-dev.sh
# 默认端口: 8888
```

2. **启动前端**:
```bash
cd frontend-electron
pnpm install
pnpm run dev
# Vite: http://localhost:5173
# Electron: 自动启动
```

### 生产环境

1. **后端部署**:
```bash
cd backend
docker-compose -f docker/docker-compose.local.yml up -d
uv run uvicorn app.main:app --host 0.0.0.0 --port 8888
```

2. **前端打包**:
```bash
cd frontend-electron
pnpm run build
pnpm run build:electron
```

## 🔐 安全性

- JWT Token 认证
- WebSocket 连接验证
- 用户数据隔离
- CORS 配置
- 输入验证
- XSS 防护

## 📊 性能优化

- SSE 流式响应 (减少延迟)
- WebSocket 复用连接
- 消息批量处理
- 虚拟滚动 (大量消息)
- 防抖输入
- 懒加载组件
- 代码分割

## 🐛 故障排除

### 前端常见问题

1. **WebSocket 连接失败**
   - 检查后端是否启动
   - 确认 Token 有效
   - 查看 VITE_WS_URL 配置

2. **SSE 无响应**
   - 检查网络代理
   - 确认 API 地址正确
   - 查看浏览器控制台

3. **编辑操作无效**
   - 确认编辑器已初始化
   - 检查 EditorStore.editor 不为 null

### 后端常见问题

1. **LangGraph 执行失败**
   - 检查 DEEPSEEK_API_KEY
   - 查看日志文件
   - 确认工具已注册

2. **数据库连接失败**
   - 检查 PostgreSQL 服务
   - 确认端口 5433
   - 运行 Alembic 迁移

## 📝 开发指南

### 添加新的工具

1. 在 `backend/app/novel_tools/` 创建工具文件
2. 使用 `@tool` 装饰器定义工具
3. 在 `register_tools.py` 注册工具
4. 在前端定义对应的类型

### 添加新的节点

1. 在 `backend/app/langgraph_agent/nodes/` 创建节点
2. 实现节点函数 (接收 `AgentState`)
3. 在 `graph.py` 添加节点和边
4. 在 `edges/routing.py` 添加路由逻辑

### 自定义 UI 样式

1. 在 `frontend-electron/src/components/chat/chat-panel.css` 添加样式
2. 使用 Tailwind CSS 类名
3. 遵循 Cursor 设计规范

## 🎯 未来优化

- [ ] 语音输入支持
- [ ] 图片生成集成
- [ ] 协作编辑功能
- [ ] 历史版本对比
- [ ] 自定义工具市场
- [ ] 多语言支持
- [ ] 离线模式
- [ ] 性能监控

## 📄 License

MIT License

## 👥 贡献者

- 开发者: AI Assistant
- 架构设计: LangGraph + FastAPI + React
- UI 设计: Cursor 风格

---

**最后更新**: 2024-11-10
**版本**: 1.0.0

