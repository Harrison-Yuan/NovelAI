import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useState, useRef, useEffect } from 'react'
import {
  FileText,
  ChevronRight,
  BookOpen,
  Menu,
  Search,
  Clock,
  Pencil,
  Trash2,
  Sparkles,
  Database,
} from 'lucide-react'

// 格式化相对时间
function formatRelativeTime(dateString: string): string {
  const date = new Date(dateString)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffMins = Math.floor(diffMs / 60000)
  const diffHours = Math.floor(diffMs / 3600000)
  const diffDays = Math.floor(diffMs / 86400000)

  if (diffMins < 1) return '刚刚'
  if (diffMins < 60) return `${diffMins}分钟前`
  if (diffHours < 24) return `${diffHours}小时前`
  if (diffDays < 7) return `${diffDays}天前`
  if (diffDays < 30) return `${Math.floor(diffDays / 7)}周前`
  if (diffDays < 365) return `${Math.floor(diffDays / 30)}个月前`
  return `${Math.floor(diffDays / 365)}年前`
}

// 右键菜单组件
interface ContextMenuProps {
  x: number
  y: number
  items: Array<{
    label: string
    icon?: React.ReactNode
    onClick: () => void
    danger?: boolean
  }>
  onClose: () => void
}

function ContextMenu({ x, y, items, onClose }: ContextMenuProps) {
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        onClose()
      }
    }
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose()
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleEscape)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleEscape)
    }
  }, [onClose])

  return (
    <div
      ref={menuRef}
      className="fixed z-50 min-w-[160px] bg-popover border rounded-md shadow-md py-1"
      style={{ left: x, top: y }}
    >
      {items.map((item, index) => (
        <button
          key={index}
          onClick={() => {
            item.onClick()
            onClose()
          }}
          className={cn(
            "w-full px-3 py-2 text-sm text-left hover:bg-accent flex items-center gap-2",
            item.danger && "text-red-600 hover:bg-red-50"
          )}
        >
          {item.icon}
          {item.label}
        </button>
      ))}
    </div>
  )
}

export function Sidebar() {
  const {
    currentNovel,
    currentChapter,
    refreshChapter,
    sidebarOpen,
    toggleSidebar,
    addChapter,
    deleteChapter,
    renameChapter,
  } = useNovelStore()

  const chapters = currentNovel?.chapters || []
  const [query, setQuery] = useState('')
  const [editingChapterId, setEditingChapterId] = useState<string | null>(null)
  const [editingTitle, setEditingTitle] = useState('')
  const [contextMenu, setContextMenu] = useState<{
    x: number
    y: number
    id: string
    title: string
  } | null>(null)
  const [isBuilding, setIsBuilding] = useState(false)

  const filteredChapters = chapters
    .filter((ch) => (query ? ch.title.toLowerCase().includes(query.toLowerCase()) : true))
    .sort((a, b) => a.order - b.order)

  if (!sidebarOpen) {
    return (
      <div className="w-12 border-r bg-background flex flex-col items-center py-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleSidebar}
          title="展开侧边栏"
        >
          <Menu className="h-5 w-5" />
        </Button>
      </div>
    )
  }

  return (
    <div className="w-64 border-r bg-background flex flex-col">
      {/* 头部 */}
      <div className="flex items-center justify-between p-4 border-b flex-shrink-0">
        <div className="flex items-center gap-2">
          <BookOpen className="h-5 w-5" />
          <span className="font-semibold truncate">
            {currentNovel?.work_name || '未选择作品'}
          </span>
        </div>
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleSidebar}
          title="收起侧边栏"
        >
          <ChevronRight className="h-4 w-4" />
        </Button>
      </div>

      {/* 固定区域：搜索框和按钮 */}
      <div className="p-3 border-b flex-shrink-0">
        <div className="relative mb-3">
          <Search className="h-4 w-4 absolute left-2 top-2.5 text-muted-foreground" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索章节..."
            className="w-full h-9 pl-8 pr-2 rounded-md border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>

        <div className="flex gap-2">
          <Button
            onClick={async () => {
              if (!currentNovel) return
              addChapter('新章节')
            }}
            className="flex-1"
            disabled={!currentNovel}
          >
            新建章
          </Button>
          <Button
            variant="outline"
            size="icon"
            onClick={async () => {
              if (!currentNovel) return
              try {
                const { apiClient } = await import('@/api/client')
                const { lastOpenedProjectPath } = useNovelStore.getState()

                // 先查进度，判断是否构建中
                const progressRes = await apiClient.get('/api/global-index/progress', {
                  params: { project_path: lastOpenedProjectPath }
                })
                const progress = progressRes.data

                // 正在构建中 → 取消
                if (progress.status === 'building') {
                  setIsBuilding(true)
                  const ok = window.confirm(
                    `正在构建索引（${progress.progress?.phase || ''}），确定要取消吗？\n已完成的章节会保留。`
                  )
                  if (!ok) return
                  await apiClient.post('/api/global-index/cancel', {}, {
                    params: { project_path: lastOpenedProjectPath }
                  })
                  setIsBuilding(false)
                  console.log('🛑 已取消索引构建')
                  return
                }

                // 未在构建 → 查询索引统计并确认
                const statsRes = await apiClient.get('/api/global-index/stats', {
                  params: { project_path: lastOpenedProjectPath }
                })
                const stats = statsRes.data
                const { total_chapters, l1_count, layers, is_complete } = stats

                if (is_complete) {
                  alert('全局索引已完成，无需构建')
                  return
                }

                let msg = '检测到未索引数据：\n\n'
                let hasPending = false
                if (total_chapters && l1_count < total_chapters) {
                  hasPending = true
                  msg += `📄 L1 章节索引：${total_chapters - l1_count} 个待提取（共 ${total_chapters} 章）\n`
                }
                if (layers) {
                  Object.entries(layers).forEach(([layer, info]: [string, any]) => {
                    if (info.pending > 0) {
                      hasPending = true
                      msg += `📖 ${layer} 聚合：${info.pending} 个待提取（共 ${info.total} 个）\n`
                    }
                  })
                }
                if (!hasPending) {
                  alert('所有索引已完成')
                  return
                }
                msg += '\n是否立即构建全局索引？'

                if (!window.confirm(msg)) return
                setIsBuilding(true)
                await apiClient.post('/api/global-index/build', {
                  arc_size: 10,
                  max_concurrency: 50
                }, {
                  params: { project_path: lastOpenedProjectPath }
                })
                console.log('✅ 全局索引构建已启动')
              } catch (e) {
                console.error('❌ 操作失败:', e)
              }
            }}
            disabled={!currentNovel}
            title={isBuilding ? '正在构建索引...' : '全局索引'}
          >
            <Database className={`h-4 w-4 ${isBuilding ? 'animate-pulse text-blue-500' : ''}`} />
          </Button>
          {isBuilding && (
            <Button
              variant="destructive"
              size="icon"
              onClick={async () => {
                const { apiClient } = await import('@/api/client')
                const { lastOpenedProjectPath } = useNovelStore.getState()
                const ok = window.confirm('确定要取消索引构建？已完成的章节会保留。')
                if (!ok) return
                await apiClient.post('/api/global-index/cancel', {}, {
                  params: { project_path: lastOpenedProjectPath }
                })
                setIsBuilding(false)
              }}
              title="取消索引构建"
            >
              <span className="text-xs font-bold">✕</span>
            </Button>
          )}
        </div>
      </div>

      {/* 可滚动区域：章节列表 */}
      <div className="flex-1 overflow-y-auto p-3">
        {filteredChapters.length === 0 ? (
          <div className="text-center py-8 text-sm text-muted-foreground">暂无章节</div>
        ) : (
          <div className="space-y-1">
            {filteredChapters.map((chapter) => (
              <div
                key={chapter.id}
                className={cn(
                  'group w-full flex items-start gap-2 p-2 rounded-md transition-colors',
                  'hover:bg-accent',
                  currentChapter?.id === chapter.id && 'bg-accent text-accent-foreground font-medium'
                )}
                onContextMenu={(e) => {
                  e.preventDefault()
                  setContextMenu({
                    x: e.clientX,
                    y: e.clientY,
                    id: chapter.id,
                    title: chapter.title
                  })
                }}
              >
                <button
                  onClick={() => refreshChapter(chapter.id)}
                  className="flex items-start gap-2 flex-1 min-w-0 text-left"
                >
                  <FileText className="h-4 w-4 mt-0.5 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-1">
                      {editingChapterId === chapter.id ? (
                        <input
                          type="text"
                          value={editingTitle}
                          onChange={(e) => setEditingTitle(e.target.value)}
                          onBlur={() => {
                            if (editingTitle.trim()) {
                              renameChapter(chapter.id, editingTitle.trim())
                            }
                            setEditingChapterId(null)
                          }}
                          onKeyDown={(e) => {
                            // IME 组合态按 Enter 是上屏候选词，不触发重命名
                            if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                              if (editingTitle.trim()) {
                                renameChapter(chapter.id, editingTitle.trim())
                              }
                              setEditingChapterId(null)
                            } else if (e.key === 'Escape') {
                              setEditingChapterId(null)
                            }
                          }}
                          onClick={(e) => e.stopPropagation()}
                          autoFocus
                          className="flex-1 px-1 text-sm border rounded"
                        />
                      ) : (
                        <>
                          <span className="truncate text-sm">{chapter.title}</span>
                          <span className="text-[10px] text-muted-foreground ml-1 flex-shrink-0">(第{chapter.order}章)</span>
                        </>
                      )}
                      {chapter.pending && (
                        <Clock className="h-3 w-3 text-yellow-500 animate-spin flex-shrink-0" />
                      )}
                    </div>
                    <div className="flex items-center gap-2 text-xs text-muted-foreground">
                      {/* L1 提取状态 */}
                      <div className="flex items-center gap-1">
                        <span className="text-[10px]">L1</span>
                        <div
                          className="flex-shrink-0 w-2 h-2 rounded-full"
                          style={{
                            backgroundColor:
                              chapter.indexStatus === 'indexed' ? '#22c55e' :
                                chapter.indexStatus === 'failed' ? '#ef4444' :
                                  '#9ca3af'
                          }}
                          title={`L1提取: ${chapter.indexStatus === 'indexed' ? '已提取' :
                            chapter.indexStatus === 'failed' ? '失败' :
                              '未提取'
                            }`}
                        />
                      </div>

                      {/* L1 向量索引状态 */}
                      <div className="flex items-center gap-1">
                        <span className="text-[10px]">向量</span>
                        <div
                          className="flex-shrink-0 w-2 h-2 rounded-full"
                          style={{
                            backgroundColor:
                              chapter.vectorStatus === 'indexed' ? '#22c55e' :
                                chapter.vectorStatus === 'failed' ? '#ef4444' :
                                  '#9ca3af'
                          }}
                          title={`向量索引: ${chapter.vectorStatus === 'indexed' ? '已索引' :
                            chapter.vectorStatus === 'failed' ? '失败' :
                              '未索引'
                            }`}
                        />
                      </div>

                      {/* 最后修改时间 */}
                      {chapter.updatedAt && (
                        <span title={new Date(chapter.updatedAt).toLocaleString()}>
                          {formatRelativeTime(chapter.updatedAt)}
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 右键菜单 */}
      {contextMenu && (
        <ContextMenu
          x={contextMenu.x}
          y={contextMenu.y}
          items={[
            {
              label: '提取知识图谱',
              icon: <Sparkles className="h-4 w-4" />,
              onClick: async () => {
                try {
                  const { triggerChapterExtraction } = await import('@/api/extraction.api')
                  const result = await triggerChapterExtraction(
                    currentNovel!.id,
                    contextMenu.id
                  )
                  console.log('✅ 提取任务已触发:', result.data.task_id)
                } catch (error) {
                  console.error('❌ 触发提取失败:', error)
                }
              }
            },
            {
              label: '重命名',
              icon: <Pencil className="h-4 w-4" />,
              onClick: () => {
                setEditingChapterId(contextMenu.id)
                setEditingTitle(contextMenu.title)
              }
            },
            {
              label: '删除章节',
              icon: <Trash2 className="h-4 w-4" />,
              danger: true,
              onClick: async () => {
                if (confirm(`确定要删除章节《${contextMenu.title}》吗？`)) {
                  await deleteChapter(contextMenu.id)
                }
              }
            }
          ]}
          onClose={() => setContextMenu(null)}
        />
      )}
    </div>
  )
}
