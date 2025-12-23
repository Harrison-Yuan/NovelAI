# 本地项目章节操作修改指南

## 已完成的后端 API

✅ 已在 `/Users/harrison/myDocument/novelai/backend/app/api/endpoints/project.py` 添加：

1. `POST /api/project/chapters/save` - 保存章节内容
2. `DELETE /api/project/chapters/{chapter_id}` - 删除章节
3. `PUT /api/project/chapters/rename` - 重命名章节

✅ 已在 `/Users/harrison/myDocument/novelai/frontend-electron/src/api/project.api.ts` 添加对应方法

## 需要修改的前端函数

### 1. App.tsx - 自动保存逻辑 (第 54-106 行)

**当前逻辑**：调用 `novelApi.saveChapterContent`

**需要修改为**：
```typescript
// 检查是否是本地项目
const isLocalProject = !currentNovel.volumes || currentNovel.volumes.length === 0

if (isLocalProject) {
  // 本地项目：保存到本地文件
  const { projectApi } = await import('@/api/project.api')
  const response = await projectApi.saveChapter(currentChapter.id, content)
  const backendWordCount = response.word_count || 0
  // ... 更新状态
} else {
  // 服务器项目：原有逻辑
  const response = await novelApi.saveChapterContent(...)
  // ...
}
```

### 2. novel.store.ts - deleteChapter (第 273-313 行)

**当前逻辑**：调用 `novelApi.deleteChapter`

**需要修改为**：
```typescript
// 检查是否是本地项目
const isLocalProject = !state.currentNovel.volumes || state.currentNovel.volumes.length === 0

if (isLocalProject) {
  const { projectApi } = await import('@/api/project.api')
  await projectApi.deleteChapter(chapterId)
} else {
  await novelApi.deleteChapter(String(state.currentNovel.id), chapterId)
}
```

### 3. novel.store.ts - renameChapter (第 315-350 行)

**当前逻辑**：调用 `novelApi.updateChapterWithVolume`

**需要修改为**：
```typescript
// 先更新本地状态
set((s) => {
  // ... 更新标题
})

// 检查是否是本地项目
const isLocalProject = !state.currentNovel.volumes || state.currentNovel.volumes.length === 0

if (isLocalProject) {
  const { projectApi } = await import('@/api/project.api')
  await projectApi.renameChapter(chapterId, title)
} else {
  await novelApi.updateChapterWithVolume(...)
}
```

## 判断本地项目的标准

```typescript
const isLocalProject = !currentNovel.volumes || currentNovel.volumes.length === 0
```

本地项目的特征：
- `volumes` 为 `undefined` 或空数组 `[]`
- 所有章节数据在打开项目时已加载到内存

## 修改步骤

1. 打开 `/Users/harrison/myDocument/novelai/frontend-electron/src/App.tsx`
2. 找到第 54-106 行的自动保存逻辑
3. 添加本地项目检测和调用 `projectApi.saveChapter`

4. 打开 `/Users/harrison/myDocument/novelai/frontend-electron/src/stores/novel.store.ts`
5. 找到 `deleteChapter` 函数（第 273 行）
6. 添加本地项目检测和调用 `projectApi.deleteChapter`

7. 找到 `renameChapter` 函数（第 315 行）
8. 添加本地项目检测和调用 `projectApi.renameChapter`

## 测试要点

- ✅ 打开本地项目后，编辑章节内容能自动保存到本地文件
- ✅ 删除章节能删除对应的 `.md` 文件
- ✅ 重命名章节能更新文件中的标题行
- ✅ 服务器项目的功能不受影响
