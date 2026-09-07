# AINovel Editor - 桌面端编辑器

> 基于 Electron + React + TipTap 构建的现代化小说编辑器

## ✨ 技术栈

- **应用框架**: Electron 33.x - 跨平台桌面应用
- **UI 框架**: React 18.x + TypeScript
- **构建工具**: Vite 5.x
- **编辑器**: TipTap 2.x (基于 ProseMirror)
- **UI 组件**: Tailwind CSS + Shadcn UI
- **状态管理**: Zustand
- **图标库**: Lucide React
- **HTTP 客户端**: Axios

## 🚀 快速开始

### 环境要求

- Node.js 18+
- npm 或 yarn

### 安装依赖

```bash
cd frontend-electron
npm install
```

### 配置环境变量

```bash
cp env.example .env
```

编辑 `.env` 文件配置后端 API 地址：

```env
VITE_API_BASE_URL=http://localhost:18888
```

### 开发模式

```bash
npm run dev
```

这将同时启动：
1. Vite 开发服务器 (http://localhost:5173)
2. Electron 应用窗口

#### 开发环境后端启动说明

**重要**：开发模式**默认不自动启动后端服务**，需要手动启动。

**手动启动后端服务**：

```bash
# 在 backend 目录下
cd ../backend
./start-dev.sh
# 或
uv run uvicorn app.main:app --host 127.0.0.1 --port 18888
```

**如果需要 Electron 自动启动后端**（不推荐）：

在 `.env` 文件中添加：
```env
ENABLE_AUTO_BACKEND=true
```

然后重启 Electron 应用。

**注意**：
- 确保已安装 `uv`：`curl -LsSf https://astral.sh/uv/install.sh | sh`
- 确保后端依赖已安装：在 `backend` 目录运行 `uv sync`
- 确保后端路径正确：`frontend-electron/electron/backend-manager.js` 中的路径配置

### 构建生产版本

```bash
# 构建 Web 资源
npm run build

# 打包 Electron 应用
npm run build:electron
```

打包后的应用位于 `dist-electron` 目录。

## 📁 项目结构

```
frontend-electron/
├── electron/              # Electron 主进程
│   ├── main.js           # 主进程入口
│   └── preload.js        # 预加载脚本
├── src/
│   ├── api/              # API 接口层
│   │   ├── client.ts     # Axios 客户端配置
│   │   └── novel.api.ts  # 小说相关 API
│   ├── components/       # React 组件
│   │   ├── editor/       # 编辑器组件
│   │   │   ├── NovelEditor.tsx
│   │   │   └── EditorToolbar.tsx
│   │   ├── layout/       # 布局组件
│   │   │   └── Sidebar.tsx
│   │   └── ui/           # UI 基础组件
│   │       └── button.tsx
│   ├── stores/           # Zustand 状态管理
│   │   └── novel.store.ts
│   ├── lib/              # 工具函数
│   │   └── utils.ts
│   ├── App.tsx           # 应用根组件
│   ├── main.tsx          # React 入口
│   └── index.css         # 全局样式
├── package.json
├── vite.config.ts
├── tailwind.config.js
└── tsconfig.json
```

## 🎨 核心功能

### 1. 富文本编辑器 (TipTap)

- ✅ 基础格式：粗体、斜体、删除线
- ✅ 标题：H1、H2、H3
- ✅ 列表：有序列表、无序列表
- ✅ 引用块
- ✅ 字数统计
- ✅ 撤销/重做
- ✅ 自定义占位符

### 2. AI Agent 对话框 🆕

- ✅ 类 Cursor 风格的右侧面板
- ✅ WebSocket 实时通信
- ✅ SSE 流式响应显示
- ✅ 多会话管理
- ✅ 消息历史记录
- ✅ 自动滚动和打字效果
- ✅ 连接状态实时显示
- ✅ 上下文感知 (当前作品/章节)

### 3. 状态管理 (Zustand)

```typescript
// 使用示例
import { useNovelStore } from '@/stores/novel.store'

function Component() {
  const { currentNovel, setCurrentNovel } = useNovelStore()
  // ...
}
```

### 3. API 对接

```typescript
import { novelApi, aiApi } from '@/api/novel.api'

// 获取作品列表
const works = await novelApi.getWorks()

// 创建章节
const chapter = await novelApi.createChapter(workId, {
  title: '第一章',
  content: '...',
})

// AI 生成内容
const content = await aiApi.generateContent('写一段开场白')
```

### 4. 自动保存

编辑器内容会在停止输入 3 秒后自动保存到后端。

## 🎯 开发指南

### 添加新的 UI 组件

使用 Shadcn UI 风格：

```tsx
// src/components/ui/card.tsx
import { cn } from '@/lib/utils'

export function Card({ className, ...props }) {
  return <div className={cn('rounded-lg border bg-card', className)} {...props} />
}
```

### 扩展编辑器功能

TipTap 支持丰富的扩展：

```typescript
import { useEditor } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Image from '@tiptap/extension-image'

const editor = useEditor({
  extensions: [
    StarterKit,
    Image.configure({
      inline: true,
    }),
  ],
})
```

### 添加新的状态

在 `novel.store.ts` 中扩展：

```typescript
interface NovelState {
  // 添加新状态
  isDarkMode: boolean
  setDarkMode: (mode: boolean) => void
}
```

## 📦 构建配置

### Electron Builder 配置

在 `package.json` 中的 `build` 字段配置打包选项：

```json
{
  "build": {
    "appId": "com.ainovel.editor",
    "productName": "AINovel Editor",
    "mac": {
      "category": "public.app-category.productivity",
      "target": ["dmg", "zip"]
    },
    "win": {
      "target": ["nsis", "portable"]
    }
  }
}
```

### 环境变量

- `VITE_API_BASE_URL`: 后端 API 地址
- `VITE_AUTH_API_BASE_URL`: 认证接口地址（微信扫码 / 设备授权）
- `VITE_COMMUNITY_API_BASE_URL`: 社区接口地址
- `VITE_WEB_BASE_URL`: Web 端地址（登录回跳）

## 🔧 常见问题

### 1. Electron 窗口不显示

确保 Vite 开发服务器已启动：

```bash
# 检查 5173 端口
lsof -i :5173
```

### 2. API 请求失败

检查后端服务是否运行：

```bash
curl http://localhost:18888/health
```

### 3. 编辑器不显示

检查浏览器控制台错误，确保 TipTap 依赖已正确安装。

## 📝 开发规范

### 代码风格

使用 Prettier 和 ESLint：

```bash
# 格式化代码
npm run format

# 检查代码
npm run lint
```

### 组件命名

- 使用 PascalCase: `NovelEditor`
- 文件名与组件名一致: `NovelEditor.tsx`
- 目录按功能分类: `components/editor/`

### 类型定义

优先使用 TypeScript 类型：

```typescript
interface Chapter {
  id: number
  title: string
  content: string
}
```

## 🚢 部署

### macOS

```bash
npm run build:electron
# 输出: dist-electron/AINovel Editor-1.0.0.dmg
```

### Windows

```bash
npm run build:electron
# 输出: dist-electron/AINovel Editor Setup 1.0.0.exe
```

### Linux

```bash
npm run build:electron
# 输出: dist-electron/ainovel-editor-1.0.0.AppImage
```

## 🤝 与后端对接

### WebSocket 连接（计划中）

```typescript
// 实时协作编辑
import { io } from 'socket.io-client'

const socket = io('ws://localhost:18888')
socket.on('content-update', (data) => {
  // 处理实时更新
})
```

### AI Agent 集成

```typescript
import { aiApi } from '@/api/novel.api'

// 使用 LangGraph Agent
const response = await aiApi.chat('帮我生成一个角色设定', {
  workId: currentNovel.id,
  chapterId: currentChapter.id,
})
```

## 📄 许可证

MIT License

---

**开发团队**: AINovel Team  
**技术支持**: 查看 [后端 API 文档](../backend/README.md)

