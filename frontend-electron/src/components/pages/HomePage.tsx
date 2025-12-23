import { useEffect, useState, useRef } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { Novel } from '@/stores/novel.store'
import { novelApi } from '@/api/novel.api'
import { apiClient } from '@/api/client'
import { BookOpen, Trash2, Plus, ImagePlus, Upload, Loader2, FolderOpen } from 'lucide-react'
import { CreateWorkDialog } from '@/components/dialogs/CreateWorkDialog'
import { UploadCoverDialog } from '@/components/dialogs/UploadCoverDialog'
import { ImportNovelDialog } from '@/components/dialogs/ImportNovelDialog'

interface ImportTask {
  task_id: string
  work_name: string
  progress: number
  message: string
  status: 'pending' | 'running' | 'completed' | 'failed'
}

export function HomePage() {
  const { setCurrentNovel } = useNovelStore()
  const [works, setWorks] = useState<Novel[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [createDialogOpen, setCreateDialogOpen] = useState(false)
  const [uploadCoverDialogOpen, setUploadCoverDialogOpen] = useState(false)
  const [importDialogOpen, setImportDialogOpen] = useState(false)
  const [selectedWorkForCover, setSelectedWorkForCover] = useState<Novel | null>(null)
  const [importTasks, setImportTasks] = useState<Map<string, ImportTask>>(new Map())
  const eventSourcesRef = useRef<Map<string, EventSource>>(new Map())

  // 加载作品列表
  useEffect(() => {
    const loadWorks = async () => {
      try {
        setLoading(true)
        setError(null) // 清除之前的错误
        const works = await novelApi.getWorks()
        setWorks(works)
      } catch (err: any) {
        // 提取错误信息（优先使用后端返回的错误信息）
        const errorMessage = err?.backendMessage || err?.response?.data?.detail || err?.response?.data?.message || err?.message || '加载失败'
        setError(errorMessage)
        console.error('加载作品列表失败:', {
          error: err,
          message: errorMessage,
          status: err?.response?.status,
          data: err?.response?.data
        })
        // 注意：不在这里跳转，错误提示由 axios 拦截器统一处理（toast）
        // 这里只设置错误状态，用于在 UI 中显示错误信息
      } finally {
        setLoading(false)
      }
    }

    loadWorks()
  }, [])

  // 处理作品点击
  const handleWorkClick = async (work: Novel) => {
    // 直接在当前窗口打开，通过标签页切换
    setCurrentNovel(work)
    // 加载作品的卷和章节数据
    const { loadVolumesAndChapters } = useNovelStore.getState()
    await loadVolumesAndChapters(work.id)
  }

  // 处理删除作品
  const handleDeleteWork = async (workId: string, workTitle: string, e: React.MouseEvent) => {
    e.stopPropagation() // 阻止触发作品点击

    if (!confirm(`确定要删除作品《${workTitle}》吗？此操作不可恢复。`)) {
      return
    }

    try {
      setDeletingId(workId)
      await novelApi.deleteWork(workId)


      const works = await novelApi.getWorks()
      setWorks(works)
    } catch (error) {
      console.error('删除作品失败:', error)
      alert('删除作品失败，请重试')
    } finally {
      setDeletingId(null)
    }
  }

  // 打开封面上传对话框
  const handleEditCover = (work: Novel, e: React.MouseEvent) => {
    e.stopPropagation()
    setSelectedWorkForCover(work)
    setUploadCoverDialogOpen(true)
  }

  // 封面上传成功回调
  const handleCoverUploadSuccess = (coverUrl: string) => {
    // 更新本地作品列表中的封面URL
    setWorks(prevWorks =>
      prevWorks.map(work =>
        work.id === selectedWorkForCover?.id
          ? { ...work, coverImage: coverUrl }
          : work
      )
    )
  }

  // 导入成功回调（接收 task_id 和 work_name）
  const handleImportSuccess = async (taskId: string, workName?: string) => {
    setImportDialogOpen(false)

    // 开始监听任务进度
    startTaskProgress(taskId, workName)
  }

  // 打开项目
  const handleOpenProject = async () => {
    try {
      // 调用Electron的文件夹选择对话框
      const result = await window.electronAPI.openDirectory()

      if (result.canceled || !result.filePaths || result.filePaths.length === 0) {
        return
      }

      const projectPath = result.filePaths[0]

      // 调用后端API打开项目
      const response = await apiClient.post('/api/project/open', {
        project_path: projectPath
      })

      if (response.data.success) {
        // 打开成功，直接跳转到编辑页面
        const project = response.data.project

        // 构造 Novel 对象
        const novel: Novel = {
          id: project.work_id,
          work_name: project.work_name,
          novel_genre: '',
          status: project.metadata?.status || 'draft',
          total_words: project.metadata?.word_count || 0,
          cover_image: undefined,
          chapters: [],
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString()
        }

        // 设置当前作品
        setCurrentNovel(novel)

        // 加载作品的卷和章节数据
        const { loadVolumesAndChapters } = useNovelStore.getState()
        await loadVolumesAndChapters(project.work_id)
      }
    } catch (error: any) {
      console.error('打开项目失败:', error)
      alert(error.response?.data?.detail || '打开项目失败')
    }
  }

  // 开始监听任务进度（SSE）
  const startTaskProgress = (taskId: string, workName?: string) => {
    const token = localStorage.getItem('token')
    if (!token) return

    // EventSource 不支持自定义头，需要通过 URL 参数传递 token
    const eventSource = new EventSource(
      `${apiClient.defaults.baseURL}/api/import/import-progress-stream/${taskId}?token=${token}`
    )

    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)

        setImportTasks(prev => {
          const newMap = new Map(prev)
          const existing = newMap.get(taskId) || {
            task_id: taskId,
            work_name: workName || '导入中...',
            progress: 0,
            message: '',
            status: 'pending'
          }
          newMap.set(taskId, {
            ...existing,
            progress: data.progress || existing.progress,
            message: data.message || existing.message,
            status: data.status || existing.status
          })
          return newMap
        })

        // 任务完成，关闭连接并刷新列表
        if (data.status === 'completed') {
          eventSource.close()
          eventSourcesRef.current.delete(taskId)

          // 延迟移除任务显示
          setTimeout(() => {
            setImportTasks(prev => {
              const newMap = new Map(prev)
              newMap.delete(taskId)
              return newMap
            })
            // 刷新作品列表
            novelApi.getWorks().then(setWorks)
          }, 2000)
        }

        // 任务失败
        if (data.status === 'failed') {
          eventSource.close()
          eventSourcesRef.current.delete(taskId)
          console.error('导入失败:', data.message)

          // 显示错误信息，3秒后移除任务卡片
          setTimeout(() => {
            setImportTasks(prev => {
              const newMap = new Map(prev)
              newMap.delete(taskId)
              return newMap
            })
          }, 3000)
        }
      } catch (err) {
        console.error('解析进度数据失败:', err)
      }
    }

    eventSource.onerror = () => {
      eventSource.close()
      eventSourcesRef.current.delete(taskId)
    }

    eventSourcesRef.current.set(taskId, eventSource)
  }

  // 组件卸载时关闭所有 EventSource
  useEffect(() => {
    return () => {
      eventSourcesRef.current.forEach(es => es.close())
      eventSourcesRef.current.clear()
    }
  }, [])

  // 空状态（仍然显示新增卡片）
  if (!loading && works.length === 0) {
    return (
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        {/* 标题 */}
        <div className="px-6 py-4 border-b border-gray-200 flex-shrink-0">
          <h1 className="text-2xl font-semibold text-gray-900">我的作品</h1>
        </div>

        {/* 新增作品卡片 */}
        <div className="flex-1 overflow-y-auto">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6 p-6">
            {/* 新增作品卡片 */}
            <div
              onClick={() => setCreateDialogOpen(true)}
              className="group cursor-pointer"
            >
              <div className="bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-blue-400 hover:bg-blue-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3">
                <div className="w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center group-hover:bg-blue-200 transition-colors">
                  <Plus className="w-8 h-8 text-blue-500" />
                </div>
                <div className="text-center">
                  <p className="font-semibold text-gray-700 group-hover:text-blue-600 transition-colors">新增作品</p>
                  <p className="text-xs text-gray-500 mt-1">创建你的第一部作品</p>
                </div>
              </div>
            </div>

            {/* 导入作品卡片 */}
            <div
              onClick={() => setImportDialogOpen(true)}
              className="group cursor-pointer"
            >
              <div className="bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-green-400 hover:bg-green-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3">
                <div className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center group-hover:bg-green-200 transition-colors">
                  <Upload className="w-8 h-8 text-green-500" />
                </div>
                <div className="text-center">
                  <p className="font-semibold text-gray-700 group-hover:text-green-600 transition-colors">导入作品</p>
                  <p className="text-xs text-gray-500 mt-1">上传 txt 文件导入</p>
                </div>
              </div>

              {/* 打开项目卡片 */}
              <div
                onClick={handleOpenProject}
                className="group cursor-pointer"
              >
                <div className="bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-purple-400 hover:bg-purple-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3">
                  <div className="w-16 h-16 bg-purple-100 rounded-full flex items-center justify-center group-hover:bg-purple-200 transition-colors">
                    <FolderOpen className="w-8 h-8 text-purple-500" />
                  </div>
                  <div className="text-center">
                    <p className="font-semibold text-gray-700 group-hover:text-purple-600 transition-colors">打开项目</p>
                    <p className="text-xs text-gray-500 mt-1">打开本地项目目录</p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <CreateWorkDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} />
      </div>
    )
  }

  // 加载状态
  if (loading) {
    return (
      <div className="flex-1 flex items-center justify-center bg-white">
        <div className="text-center space-y-4">
          <div className="animate-spin">
            <BookOpen className="w-12 h-12 text-blue-500" />
          </div>
          <p className="text-gray-500">加载中...</p>
        </div>
      </div>
    )
  }

  // 错误状态
  if (error) {
    return (
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        {/* 标题 */}
        <div className="px-6 py-4 border-b border-gray-200 flex-shrink-0">
          <h1 className="text-2xl font-semibold text-gray-900">我的作品</h1>
        </div>

        {/* 错误信息 */}
        <div className="flex-1 flex items-center justify-center">
          <div className="text-center space-y-4 max-w-md px-6">
            <div className="text-6xl">⚠️</div>
            <h2 className="text-xl font-semibold text-gray-900">加载失败</h2>
            <p className="text-red-500 break-words">{error}</p>
            <button
              onClick={() => {
                setError(null)
                // 重新加载
                const loadWorks = async () => {
                  try {
                    setLoading(true)
                    const works = await novelApi.getWorks()
                    setWorks(works)
                  } catch (err: any) {
                    const errorMessage = err?.backendMessage || err?.response?.data?.detail || err?.response?.data?.message || err?.message || '加载失败'
                    setError(errorMessage)
                    console.error('重新加载作品列表失败:', err)
                  } finally {
                    setLoading(false)
                  }
                }
                loadWorks()
              }}
              className="mt-4 px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-colors"
            >
              重试
            </button>
          </div>
        </div>
      </div>
    )
  }

  // 列表状态
  return (
    <div className="flex-1 flex flex-col bg-white overflow-hidden">
      {/* 标题 */}
      <div className="px-6 py-4 border-b border-gray-200 flex-shrink-0">
        <h1 className="text-2xl font-semibold text-gray-900">我的作品</h1>
      </div>

      {/* 作品列表 */}
      <div className="flex-1 overflow-y-auto">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6 p-6">
          {/* 新增作品卡片 - 始终在第一个位置 */}
          <div
            onClick={() => setCreateDialogOpen(true)}
            className="group cursor-pointer"
          >
            <div className="bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-blue-400 hover:bg-blue-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3">
              <div className="w-16 h-16 bg-blue-100 rounded-full flex items-center justify-center group-hover:bg-blue-200 transition-colors">
                <Plus className="w-8 h-8 text-blue-500" />
              </div>
              <div className="text-center">
                <p className="font-semibold text-gray-700 group-hover:text-blue-600 transition-colors">新增作品</p>
                <p className="text-xs text-gray-500 mt-1">点击创建新作品</p>
              </div>
            </div>
          </div>

          {/* 导入作品卡片 - 第二个位置 */}
          <div
            onClick={() => setImportDialogOpen(true)}
            className="group cursor-pointer"
          >
            <div className="bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-green-400 hover:bg-green-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3">
              <div className="w-16 h-16 bg-green-100 rounded-full flex items-center justify-center group-hover:bg-green-200 transition-colors">
                <Upload className="w-8 h-8 text-green-500" />
              </div>
              <div className="text-center">
                <p className="font-semibold text-gray-700 group-hover:text-green-600 transition-colors">导入作品</p>
                <p className="text-xs text-gray-500 mt-1">上传 txt 文件导入</p>
              </div>
            </div>
          </div>

          {/* 打开项目卡片 - 第三个位置 */}
          <div
            onClick={handleOpenProject}
            className="group cursor-pointer"
          >
            <div className="bg-white border-2 border-dashed border-gray-300 rounded-lg hover:border-purple-400 hover:bg-purple-50/50 transition-all duration-200 h-48 flex flex-col items-center justify-center space-y-3">
              <div className="w-16 h-16 bg-purple-100 rounded-full flex items-center justify-center group-hover:bg-purple-200 transition-colors">
                <FolderOpen className="w-8 h-8 text-purple-500" />
              </div>
              <div className="text-center">
                <p className="font-semibold text-gray-700 group-hover:text-purple-600 transition-colors">打开项目</p>
                <p className="text-xs text-gray-500 mt-1">打开本地项目目录</p>
              </div>
            </div>
          </div>

          {/* 导入中的任务 */}
          {Array.from(importTasks.values()).map((task) => {
            const isError = task.status === 'failed'
            const bgColor = isError ? 'from-red-100 to-red-50' : 'from-green-100 to-green-50'
            const bgGradient = isError ? 'from-red-200 to-red-100' : 'from-green-200 to-green-100'
            const textColor = isError ? 'text-red-800' : 'text-green-800'
            const iconColor = isError ? 'text-red-600' : 'text-green-600'
            const progressColor = isError ? 'bg-red-500' : 'bg-green-500'

            return (
              <div key={task.task_id} className="group">
                <div className={`relative bg-gradient-to-br ${bgColor} rounded-lg overflow-hidden shadow-sm h-48 flex flex-col`}>
                  <div className={`flex-1 flex items-center justify-center bg-gradient-to-br ${bgGradient} relative`}>
                    <div className="flex flex-col items-center space-y-3">
                      {isError ? (
                        <div className="w-12 h-12 bg-red-200 rounded-full flex items-center justify-center">
                          <span className="text-2xl">❌</span>
                        </div>
                      ) : (
                        <Loader2 className={`w-12 h-12 ${iconColor} animate-spin`} />
                      )}
                      <div className="text-center px-4">
                        <p className={`text-sm font-medium ${textColor}`}>{task.work_name || '导入中...'}</p>
                        <p className={`text-xs ${iconColor} mt-1`}>{task.message}</p>
                      </div>
                    </div>
                  </div>

                  {/* 进度条 */}
                  <div className="bg-white px-3 py-2">
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-xs text-gray-600">{isError ? '导入失败' : '处理进度'}</span>
                      <span className={`text-xs font-medium ${iconColor}`}>{isError ? '❌' : `${task.progress}%`}</span>
                    </div>
                    {!isError && (
                      <div className="w-full bg-gray-200 rounded-full h-2">
                        <div
                          className={`${progressColor} h-2 rounded-full transition-all duration-300`}
                          style={{ width: `${task.progress}%` }}
                        />
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )
          })}

          {/* 现有作品列表 */}
          {works.map((work) => (
            <div
              key={work.id}
              onClick={() => handleWorkClick(work)}
              onContextMenu={(e) => {
                e.preventDefault()
                handleEditCover(work, e)
              }}
              className="group cursor-pointer"
            >
              {/* 作品卡片 */}
              <div className="relative bg-gradient-to-br from-blue-100 to-blue-50 rounded-lg overflow-hidden shadow-sm hover:shadow-md transition-shadow duration-200 h-48 flex flex-col">
                {/* 封面区域 */}
                <div className="flex-1 flex items-center justify-center bg-gradient-to-br from-blue-200 to-blue-100 relative overflow-hidden">
                  {work.cover_image ? (
                    <img
                      src={work.cover_image}
                      alt={work.work_name}
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <div className="flex flex-col items-center justify-center space-y-2">
                      <BookOpen className="w-12 h-12 text-blue-400" />
                      <span className="text-xs text-blue-500 font-medium">无封面</span>
                    </div>
                  )}

                  {/* 状态标签 */}
                  {work.status === 'draft' && (
                    <div className="absolute top-2 left-2 bg-gray-700 text-white text-xs px-2 py-1 rounded">
                      草稿
                    </div>
                  )}
                  {work.status === 'published' && (
                    <div className="absolute top-2 left-2 bg-green-600 text-white text-xs px-2 py-1 rounded">
                      已发布
                    </div>
                  )}
                  {work.status === 'completed' && (
                    <div className="absolute top-2 left-2 bg-blue-600 text-white text-xs px-2 py-1 rounded">
                      已完成
                    </div>
                  )}

                  {/* 操作按钮组 */}
                  <div className="absolute top-2 right-2 flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                    {/* 编辑封面按钮 */}
                    <button
                      onClick={(e) => handleEditCover(work, e)}
                      className="p-1.5 bg-blue-500/80 hover:bg-blue-600 rounded-md"
                      title="编辑封面"
                    >
                      <ImagePlus className="w-4 h-4 text-white" />
                    </button>

                    {/* 删除按钮 */}
                    <button
                      onClick={(e) => handleDeleteWork(work.id, work.work_name, e)}
                      disabled={deletingId === work.id}
                      className="p-1.5 bg-red-500/80 hover:bg-red-600 rounded-md disabled:opacity-50"
                      title="删除作品"
                    >
                      {deletingId === work.id ? (
                        <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      ) : (
                        <Trash2 className="w-4 h-4 text-white" />
                      )}
                    </button>
                  </div>
                </div>

                {/* 信息区域 */}
                <div className="p-3 bg-white border-t border-gray-100">
                  <h3 className="font-semibold text-gray-900 truncate text-sm">
                    {work.work_name}
                  </h3>
                  <p className="text-xs text-gray-500 mt-1">
                    {work.total_words || 0} 字
                  </p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 新增作品弹窗 */}
      <CreateWorkDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} />

      {/* 导入作品弹窗 */}
      <ImportNovelDialog
        open={importDialogOpen}
        onOpenChange={setImportDialogOpen}
        onImportSuccess={handleImportSuccess}
      />

      {/* 封面上传弹窗 */}
      {selectedWorkForCover && (
        <UploadCoverDialog
          open={uploadCoverDialogOpen}
          onOpenChange={setUploadCoverDialogOpen}
          workId={selectedWorkForCover.id}
          workTitle={selectedWorkForCover.work_name}
          currentCoverUrl={selectedWorkForCover.cover_image}
          onUploadSuccess={handleCoverUploadSuccess}
        />
      )}
    </div>
  )
}
