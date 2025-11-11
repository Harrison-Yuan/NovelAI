# 开发指南

## 🎯 开发流程

### 1. 首次启动

```bash
# 1. 安装依赖
npm install

# 2. 配置环境变量
cp env.example .env

# 3. 启动开发服务器
npm run dev
```

### 2. 项目架构说明

#### Electron 架构

```
┌─────────────────────────────────────┐
│         Electron Main Process        │
│  (electron/main.js)                  │
│  - 创建窗口                          │
│  - 系统级别操作                      │
│  - IPC 通信                          │
└──────────────┬──────────────────────┘
               │
               │ IPC
               │
┌──────────────▼──────────────────────┐
│      Electron Preload Script         │
│  (electron/preload.js)               │
│  - 安全的 API 暴露                   │
│  - 桥接主进程和渲染进程              │
└──────────────┬──────────────────────┘
               │
               │
┌──────────────▼──────────────────────┐
│     Electron Renderer Process        │
│  (React Application)                 │
│  - UI 渲染                           │
│  - 用户交互                          │
│  - 业务逻辑                          │
└─────────────────────────────────────┘
```

#### React 应用架构

```
src/
├── api/                 # API 层
│   ├── client.ts       # Axios 配置
│   └── novel.api.ts    # 业务 API
├── components/          # 组件层
│   ├── editor/         # 编辑器相关
│   ├── layout/         # 布局组件
│   └── ui/             # UI 组件
├── stores/             # 状态管理
│   └── novel.store.ts  # Zustand Store
├── lib/                # 工具库
│   └── utils.ts        # 通用工具函数
├── App.tsx             # 根组件
└── main.tsx            # 入口文件
```

## 🛠️ 核心功能开发

### 1. 添加新的编辑器扩展

TipTap 提供了丰富的扩展生态：

```typescript
// src/components/editor/NovelEditor.tsx
import { useEditor } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Highlight from '@tiptap/extension-highlight'  // 新增高亮扩展

const editor = useEditor({
  extensions: [
    StarterKit,
    Highlight.configure({
      multicolor: true,
    }),
  ],
})
```

### 2. 扩展状态管理

```typescript
// src/stores/novel.store.ts
interface NovelState {
  // 新增状态
  recentWorks: Novel[]
  
  // 新增 Action
  addRecentWork: (work: Novel) => void
}

export const useNovelStore = create<NovelState>()(
  devtools(
    persist(
      (set) => ({
        recentWorks: [],
        
        addRecentWork: (work) =>
          set((state) => ({
            recentWorks: [work, ...state.recentWorks.slice(0, 9)],
          })),
      }),
      { name: 'novel-storage' }
    )
  )
)
```

### 3. 添加新的 API 接口

```typescript
// src/api/novel.api.ts
export const novelApi = {
  // 新增 API
  async searchWorks(keyword: string): Promise<Novel[]> {
    const response = await apiClient.get('/api/works/search', {
      params: { keyword },
    })
    return response.data
  },
}
```

### 4. 创建新的 UI 组件

使用 Shadcn UI 风格：

```typescript
// src/components/ui/dialog.tsx
import * as React from 'react'
import * as DialogPrimitive from '@radix-ui/react-dialog'
import { cn } from '@/lib/utils'

const Dialog = DialogPrimitive.Root
const DialogTrigger = DialogPrimitive.Trigger

const DialogContent = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content>
>(({ className, children, ...props }, ref) => (
  <DialogPrimitive.Portal>
    <DialogPrimitive.Overlay className="fixed inset-0 bg-black/50" />
    <DialogPrimitive.Content
      ref={ref}
      className={cn(
        'fixed left-[50%] top-[50%] translate-x-[-50%] translate-y-[-50%]',
        'bg-background p-6 shadow-lg rounded-lg',
        className
      )}
      {...props}
    >
      {children}
    </DialogPrimitive.Content>
  </DialogPrimitive.Portal>
))

export { Dialog, DialogTrigger, DialogContent }
```

## 🔌 Electron IPC 通信

### 主进程 → 渲染进程

```javascript
// electron/main.js
mainWindow.webContents.send('message-from-main', { data: 'Hello' })
```

### 渲染进程 → 主进程

```typescript
// src/App.tsx
const result = await window.electronAPI.ping()
console.log(result) // 'pong'
```

### 添加新的 IPC 处理器

```javascript
// electron/main.js
ipcMain.handle('save-file', async (event, content) => {
  const { dialog } = require('electron')
  const { filePath } = await dialog.showSaveDialog({
    title: '保存文件',
    defaultPath: 'novel.txt',
  })
  
  if (filePath) {
    const fs = require('fs')
    fs.writeFileSync(filePath, content)
    return { success: true, path: filePath }
  }
  return { success: false }
})
```

```typescript
// electron/preload.js
contextBridge.exposeInMainWorld('electronAPI', {
  saveFile: (content) => ipcRenderer.invoke('save-file', content),
})
```

```typescript
// src/App.tsx
const handleSave = async () => {
  const result = await window.electronAPI.saveFile(content)
  if (result.success) {
    console.log('保存成功:', result.path)
  }
}
```

## 🎨 样式开发

### Tailwind CSS 使用

```tsx
// 基础用法
<div className="flex items-center gap-2 p-4 rounded-lg bg-gray-100">
  <span className="text-lg font-semibold">标题</span>
</div>

// 响应式
<div className="w-full md:w-1/2 lg:w-1/3">内容</div>

// 暗色模式
<div className="bg-white dark:bg-gray-900 text-black dark:text-white">
  内容
</div>
```

### CSS 变量 (Shadcn UI 风格)

```css
/* src/index.css */
:root {
  --primary: 222.2 47.4% 11.2%;
  --secondary: 210 40% 96.1%;
  --accent: 210 40% 96.1%;
}

.dark {
  --primary: 210 40% 98%;
  --secondary: 217.2 32.6% 17.5%;
}
```

## 🧪 调试技巧

### 1. React DevTools

开发模式下自动开启 DevTools。

### 2. Electron DevTools

```javascript
// electron/main.js
mainWindow.webContents.openDevTools()
```

### 3. 日志调试

```typescript
// 开发环境日志
if (import.meta.env.DEV) {
  console.log('Debug:', data)
}
```

### 4. Zustand DevTools

```typescript
import { devtools } from 'zustand/middleware'

export const useNovelStore = create<NovelState>()(
  devtools((set) => ({
    // state
  }), {
    name: 'NovelStore',
  })
)
```

## 📦 打包发布

### 本地打包

```bash
# 构建 Web 资源
npm run build

# 打包应用
npm run build:electron
```

### 配置签名 (macOS)

```json
{
  "build": {
    "mac": {
      "identity": "Developer ID Application: Your Name (TEAM_ID)",
      "hardenedRuntime": true,
      "gatekeeperAssess": false,
      "entitlements": "build/entitlements.mac.plist"
    }
  }
}
```

### 配置自动更新

```javascript
// electron/main.js
const { autoUpdater } = require('electron-updater')

autoUpdater.checkForUpdatesAndNotify()
```

## 🔒 安全最佳实践

### 1. Context Isolation

```javascript
// electron/main.js
webPreferences: {
  contextIsolation: true,  // ✅ 必须开启
  nodeIntegration: false,  // ✅ 必须关闭
}
```

### 2. 使用 Preload 脚本

```javascript
// ❌ 不要这样做
webPreferences: {
  nodeIntegration: true,
}

// ✅ 应该这样做
webPreferences: {
  preload: path.join(__dirname, 'preload.js'),
}
```

### 3. CSP 策略

```html
<!-- index.html -->
<meta http-equiv="Content-Security-Policy" 
      content="default-src 'self'; script-src 'self'">
```

## 🚀 性能优化

### 1. 代码分割

```typescript
// 使用 React.lazy
const Settings = React.lazy(() => import('./components/Settings'))

// 使用 Suspense
<Suspense fallback={<Loading />}>
  <Settings />
</Suspense>
```

### 2. 虚拟列表

```typescript
// 对于长列表使用虚拟化
import { FixedSizeList } from 'react-window'

<FixedSizeList
  height={600}
  itemCount={chapters.length}
  itemSize={50}
>
  {({ index, style }) => (
    <div style={style}>{chapters[index].title}</div>
  )}
</FixedSizeList>
```

### 3. 防抖和节流

```typescript
import { debounce } from 'lodash-es'

const handleSearch = debounce((keyword: string) => {
  // 搜索逻辑
}, 300)
```

## 📚 推荐资源

- [Electron 官方文档](https://www.electronjs.org/docs)
- [TipTap 文档](https://tiptap.dev/)
- [Zustand 文档](https://docs.pmnd.rs/zustand)
- [Tailwind CSS 文档](https://tailwindcss.com/)
- [Shadcn UI](https://ui.shadcn.com/)

