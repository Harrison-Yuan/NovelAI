# Agent 文件系统操作指南

## 架构设计

```
┌─────────────────┐
│   React UI      │  用户界面
└────────┬────────┘
         │
         v
┌─────────────────┐
│   Agent Core    │  AI Agent 决策
└────────┬────────┘
         │
         v
┌─────────────────┐
│  FileSystem     │  文件操作工具
│     Tools       │  (前端封装)
└────────┬────────┘
         │
         v (IPC)
┌─────────────────┐
│  Electron Main  │  主进程
│    Process      │  (安全层)
└────────┬────────┘
         │
         v
┌─────────────────┐
│   File System   │  本地文件系统
└─────────────────┘
```

## 安全机制

### 1. **IPC 隔离**
- 渲染进程无法直接访问文件系统
- 所有文件操作通过 IPC 通道
- 主进程验证和执行

### 2. **用户确认**
- 敏感操作（创建/删除）弹窗确认
- 用户可以选择保存位置
- 支持取消操作

### 3. **路径限制**
- 自动保存限制在用户数据目录
- 防止访问系统关键目录
- 路径规范化和验证

### 4. **操作日志**
- 所有文件操作可记录
- 便于审计和回滚

## 使用方法

### 在 React 组件中使用

```typescript
import { FileSystemTools } from '@/utils/fileSystemTools'

// 创建章节
const handleCreateChapter = async () => {
  const result = await FileSystemTools.createChapter({
    novelTitle: '我的小说',
    chapterNumber: 1,
    chapterTitle: '开端',
    content: '这是第一章的内容...',
    needConfirm: true, // 用户选择保存位置
  })
  
  if (result.success) {
    console.log('文件已保存:', result.filePath)
  } else {
    console.error('保存失败:', result.error)
  }
}

// 保存草稿（自动保存）
const handleSaveDraft = async () => {
  const result = await FileSystemTools.saveDraft({
    title: '第一章草稿',
    content: editor.getContent(),
  })
  
  if (result.success) {
    toast.success('草稿已自动保存')
  }
}

// 导出整本小说
const handleExportNovel = async () => {
  const result = await FileSystemTools.exportNovel({
    novelTitle: '我的小说',
    chapters: allChapters,
    format: 'md', // 或 'txt'
  })
  
  if (result.success) {
    toast.success('小说已导出')
  }
}
```

### 在 Agent Tool 中使用

```typescript
// 后端定义工具
{
  name: 'create_chapter_file',
  description: '将生成的章节内容保存为本地文件',
  parameters: {
    novelTitle: { type: 'string' },
    chapterNumber: { type: 'number' },
    chapterTitle: { type: 'string' },
    content: { type: 'string' },
  },
  execute: async (params) => {
    // 通过 WebSocket 发送指令给前端
    return {
      action: 'file_operation',
      operation: 'create_chapter',
      params: params,
    }
  }
}

// 前端监听 WebSocket
wsRef.current?.on('file_operation', async (data) => {
  if (data.operation === 'create_chapter') {
    const result = await FileSystemTools.createChapter(data.params)
    // 将结果发送回 Agent
    wsRef.current?.send({
      type: 'file_operation_result',
      result: result,
    })
  }
})
```

## Agent 对话示例

### 示例 1：创建章节

```
User: 帮我创建第一章的文件
Agent: 
  🔍 识别意图: create_chapter
  📋 规划任务:
     1. 生成章节内容
     2. 创建本地文件
  🔧 执行工具: create_chapter
     参数:
       - novelTitle: "当前小说"
       - chapterNumber: 1
       - chapterTitle: "开端"
       - content: "..."
  ✅ 完成: 文件已创建在 /Users/.../第1章_开端.txt
```

### 示例 2：自动保存草稿

```
User: 我写了一些内容，帮我保存一下
Agent:
  🔍 识别意图: save_draft
  🔧 执行工具: save_draft
     参数:
       - title: "草稿"
       - content: "..."
  ✅ 完成: 草稿已保存
```

### 示例 3：导出整本小说

```
User: 把我的小说导出成 Markdown 文件
Agent:
  🔍 识别意图: export_novel
  📋 收集章节: 找到 15 章
  🔧 执行工具: export_novel
     参数:
       - novelTitle: "我的小说"
       - chapters: [...]
       - format: "md"
  ✅ 完成: 小说已导出
```

## 不需要沙盒的原因

### ✅ 安全设计
1. **IPC 隔离** - 渲染进程无法直接操作文件
2. **用户确认** - 关键操作需要用户授权
3. **路径限制** - 只能访问安全目录
4. **类型安全** - TypeScript 类型检查

### ✅ vs 沙盒方案

| 特性 | Electron IPC | Node.js 沙盒 |
|------|-------------|-------------|
| 安全性 | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ |
| 用户控制 | ✅ 完全 | ❌ 有限 |
| 实现复杂度 | 🟢 简单 | 🔴 复杂 |
| 逃逸风险 | ❌ 无 | ⚠️ 有 |
| 平台兼容 | ✅ 跨平台 | ⚠️ 依赖 |

### ✅ 最佳实践

1. **敏感操作需确认**
   ```typescript
   needConfirm: true  // 用户选择位置
   ```

2. **自动操作限制目录**
   ```typescript
   needConfirm: false  // 保存到用户数据目录
   ```

3. **记录操作日志**
   ```typescript
   console.log('File operation:', operation, result)
   ```

4. **错误处理**
   ```typescript
   if (!result.success) {
     showError(result.error)
   }
   ```

## 系统命令执行（高级）

如果需要执行系统命令（不推荐），可以这样做：

```javascript
// electron/main.js
const { exec } = require('child_process')

ipcMain.handle('system:exec', async (event, { command, needConfirm }) => {
  if (needConfirm) {
    const result = await dialog.showMessageBox(mainWindow, {
      type: 'warning',
      title: '执行系统命令',
      message: `确定要执行命令吗？\n${command}`,
      buttons: ['取消', '执行'],
      defaultId: 0,
    })
    
    if (result.response !== 1) {
      return { success: false, error: '用户取消' }
    }
  }
  
  return new Promise((resolve) => {
    exec(command, (error, stdout, stderr) => {
      if (error) {
        resolve({ success: false, error: error.message })
      } else {
        resolve({ success: true, output: stdout })
      }
    })
  })
})
```

**⚠️ 警告**: 执行系统命令有严重安全风险，仅在绝对必要时使用！

## 测试

```bash
# 重启 Electron
cd frontend-electron
pnpm run dev

# 在浏览器控制台测试
window.electronAPI.file.create({
  filename: 'test.txt',
  content: 'Hello World',
  needConfirm: true
})
```

## 总结

✅ **推荐方案**: Electron IPC
- 安全
- 用户可控
- 跨平台
- 易维护

❌ **不推荐**: 
- Node.js vm 沙盒（复杂且有风险）
- 直接执行系统命令（危险）
- 给 Agent 完全文件系统权限（不安全）

🎯 **关键原则**: 
- 用户始终掌控
- 最小权限原则
- 操作可撤销
- 日志可追溯

