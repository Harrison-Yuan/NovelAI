import { useEffect, useState } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { Novel } from '@/stores/novel.store'
import { novelApi } from '@/api/novel.api'
import { BookOpen, Trash2, Plus, ImagePlus } from 'lucide-react'
import { CreateWorkDialog } from '@/components/dialogs/CreateWorkDialog'
import { UploadCoverDialog } from '@/components/dialogs/UploadCoverDialog'

export function HomePage() {
  const { setCurrentNovel } = useNovelStore()
  const [works, setWorks] = useState<Novel[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [createDialogOpen, setCreateDialogOpen] = useState(false)
  const [uploadCoverDialogOpen, setUploadCoverDialogOpen] = useState(false)
  const [selectedWorkForCover, setSelectedWorkForCover] = useState<Novel | null>(null)

  // 加载作品列表
  useEffect(() => {
    const loadWorks = async () => {
      try {
        setLoading(true)
        const response = await fetch('http://localhost:8888/api/works', {
          headers: {
            'Authorization': `Bearer ${localStorage.getItem('authToken')}`,
          },
        })

        if (!response.ok) {
          throw new Error('加载作品失败')
        }

        const data = await response.json()
        setWorks(data.data || [])
      } catch (err) {
        setError(err instanceof Error ? err.message : '加载失败')
        console.error('加载作品列表失败:', err)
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
      
      // 刷新作品列表
      const response = await fetch('http://localhost:8888/api/works', {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('authToken')}`,
        },
      })
      const data = await response.json()
      setWorks(data.data || [])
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
      <div className="flex-1 flex items-center justify-center bg-white">
        <div className="text-center space-y-4">
          <div className="text-6xl">⚠️</div>
          <p className="text-red-500">{error}</p>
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
                  {work.coverImage ? (
                    <img
                      src={work.coverImage}
                      alt={work.title}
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
                      onClick={(e) => handleDeleteWork(work.id, work.title, e)}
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
                    {work.title}
                  </h3>
                  <p className="text-xs text-gray-500 mt-1">
                    {work.totalWords || 0} 字
                  </p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 新增作品弹窗 */}
      <CreateWorkDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} />
      
      {/* 封面上传弹窗 */}
      {selectedWorkForCover && (
        <UploadCoverDialog
          open={uploadCoverDialogOpen}
          onOpenChange={setUploadCoverDialogOpen}
          workId={selectedWorkForCover.id}
          workTitle={selectedWorkForCover.title}
          currentCoverUrl={selectedWorkForCover.coverImage}
          onUploadSuccess={handleCoverUploadSuccess}
        />
      )}
    </div>
  )
}
