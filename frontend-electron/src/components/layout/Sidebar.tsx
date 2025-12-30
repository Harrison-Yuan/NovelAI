import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useState, useRef, useEffect } from 'react'
import {
  FileText,
  ChevronRight,
  ChevronDown,
  BookOpen,
  Menu,
  Folder,
  Search,
  Clock,
  Pencil,
  Trash2,
  Sparkles,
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

// 滚动加载触发器组件
interface LoadMoreTriggerProps {
  isLoading: boolean
  onLoadMore: () => Promise<void>
}

function LoadMoreTrigger({ isLoading, onLoadMore }: LoadMoreTriggerProps) {
  const triggerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const element = triggerRef.current
    if (!element || isLoading) return

    const observer = new IntersectionObserver(
      async (entries) => {
        const entry = entries[0]
        if (entry.isIntersecting && !isLoading) {
          console.log('🔄 触发滚动加载...')
          await onLoadMore()
        }
      },
      { threshold: 0.1 }
    )

    observer.observe(element)

    return () => {
      observer.disconnect()
    }
  }, [isLoading]) // 移除onLoadMore依赖,避免无限循环

  return (
    <div
      ref={triggerRef}
      className="w-full px-2 py-2 text-xs text-center text-muted-foreground"
    >
      {isLoading ? (
        <span className="flex items-center justify-center gap-1">
          <Clock className="h-3 w-3 animate-spin" />
          加载中...
        </span>
      ) : (
        <span className="text-muted-foreground/60">
          滚动加载更多...
        </span>
      )}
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
    addVolume,
    addChapterToVolume,
    renameVolume,
    deleteVolume,
    deleteChapter,
    renameChapter,
    loadVolumeChapters,
  } = useNovelStore()

  const volumes = currentNovel?.volumes?.slice().sort((a, b) => a.order - b.order) || []
  const chapters = currentNovel?.chapters || []
  // 卷折叠状态（持久化到 localStorage）
  const [openVolumeIds, setOpenVolumeIds] = useState<Record<string, boolean>>(() => {
    if (!currentNovel?.id) return {}
    try {
      const saved = localStorage.getItem(`volume_state_${currentNovel.id}`)
      return saved ? JSON.parse(saved) : {}
    } catch {
      return {}
    }
  })
  const [loadedVolumeIds, setLoadedVolumeIds] = useState<Record<string, boolean>>({}) // 记录已加载章节的卷
  const [volumeHasMore, setVolumeHasMore] = useState<Record<string, boolean>>({}) // 记录卷是否还有更多章节
  const [loadingMoreVolumeIds, setLoadingMoreVolumeIds] = useState<Record<string, boolean>>({}) // 记录正在加载更多的卷
  const [activeVolumeId, setActiveVolumeId] = useState<string | null>(null)
  const [isInitialized, setIsInitialized] = useState(false) // 标记是否已初始化
  const [query, setQuery] = useState('')
  const [editingVolumeId, setEditingVolumeId] = useState<string | null>(null)
  const [editingChapterId, setEditingChapterId] = useState<string | null>(null)
  const [editingTitle, setEditingTitle] = useState('')
  const [contextMenu, setContextMenu] = useState<{
    x: number
    y: number
    type: 'volume' | 'chapter'
    id: string
    title: string
  } | null>(null)

  // 切换作品时重置初始化状态
  useEffect(() => {
    setIsInitialized(false)
    setLoadedVolumeIds({})
    setVolumeHasMore({})
  }, [currentNovel?.id])

  // 初始化时自动加载已展开卷的章节
  useEffect(() => {
    if (!currentNovel?.id || isInitialized) return

    const loadOpenVolumes = async () => {
      const openVolumes = Object.entries(openVolumeIds)
        .filter(([_, isOpen]) => isOpen)
        .map(([volumeId]) => volumeId)

      if (openVolumes.length === 0) {
        setIsInitialized(true)
        return
      }

      // 并行加载所有已展开的卷
      await Promise.all(
        openVolumes.map(async (volumeId) => {
          if (!loadedVolumeIds[volumeId]) {
            console.log(`📖 初始化加载卷 ${volumeId} 的章节...`)
            try {
              const result = await loadVolumeChapters(volumeId, 1)
              setLoadedVolumeIds((s) => ({ ...s, [volumeId]: true }))
              setVolumeHasMore((s) => ({ ...s, [volumeId]: result.hasMore }))
            } catch (error) {
              console.error(`加载卷 ${volumeId} 失败:`, error)
            }
          }
        })
      )

      setIsInitialized(true)
    }

    loadOpenVolumes()
  }, [currentNovel?.id, openVolumeIds, loadedVolumeIds, isInitialized, loadVolumeChapters])

  // 获取卷下的所有章节（不受搜索过滤影响，用于验证卷是否为空）
  const getChaptersByVolume = (volumeId: string) =>
    chapters.filter((ch) => ch.volumeId === volumeId)

  // 获取卷下的过滤后章节（受搜索过滤影响，用于显示）
  const filteredChaptersByVolume = (volumeId: string) =>
    chapters
      .filter((ch) => ch.volumeId === volumeId)
      .filter((ch) => (query ? ch.title.toLowerCase().includes(query.toLowerCase()) : true))
      .sort((a, b) => a.order - b.order)

  const unGroupedChapters = chapters
    .filter((ch) => !ch.volumeId)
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
        <div className="flex items-center gap-2 mb-3">
          <div className="relative flex-1">
            <Search className="h-4 w-4 absolute left-2 top-2.5 text-muted-foreground" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="全书"
              className="w-full h-9 pl-8 pr-2 rounded-md border bg-background text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
        </div>

        <div className="flex items-center gap-2 mb-3">
          <Button
            onClick={async () => {
              if (!currentNovel) {
                console.warn('未选择作品')
                return
              }
              const targetVolumeId = activeVolumeId ?? (volumes[0]?.id ?? null)
              if (!targetVolumeId) {
                const created = await addVolume(`第${volumes.length + 1}卷`)
                if (created) {
                  addChapterToVolume(created.id, '新章节')
                  setActiveVolumeId(created.id)
                  setOpenVolumeIds((s) => ({ ...s, [created.id]: true }))
                }
              } else {
                addChapterToVolume(targetVolumeId, '新章节')
              }
            }}
            className="flex-1"
            disabled={!currentNovel}
          >
            新建章
          </Button>
          <Button
            onClick={async () => {
              if (!currentNovel) {
                console.warn('未选择作品')
                return
              }
              const created = await addVolume(`第${volumes.length + 1}卷`)
              if (created) {
                setActiveVolumeId(created.id)
                setOpenVolumeIds((s) => ({ ...s, [created.id]: true }))
              }
            }}
            className="flex-1"
            variant="secondary"
            disabled={!currentNovel}
          >
            新建卷
          </Button>
        </div>
      </div>

      {/* 可滚动区域：卷和章节列表 */}
      <div className="flex-1 overflow-y-auto p-3">

        {volumes.length === 0 && unGroupedChapters.length === 0 ? (
          <div className="text-center py-8 text-sm text-muted-foreground">暂无内容</div>
        ) : (
          <div className="space-y-1">
            {volumes.map((v) => {
              const open = openVolumeIds[v.id] ?? false  // 默认收起
              const list = filteredChaptersByVolume(v.id)
              return (
                <div key={v.id}>
                  <div
                    className="group w-full flex items-center gap-2 p-2 rounded-md hover:bg-accent"
                    onContextMenu={(e) => {
                      e.preventDefault()
                      setContextMenu({
                        x: e.clientX,
                        y: e.clientY,
                        type: 'volume',
                        id: v.id,
                        title: v.title
                      })
                    }}
                  >
                    <button
                      onClick={async () => {
                        const willOpen = !open
                        const newState = { ...openVolumeIds, [v.id]: willOpen }
                        setOpenVolumeIds(newState)
                        setActiveVolumeId(v.id)

                        // 持久化折叠状态
                        if (currentNovel?.id) {
                          localStorage.setItem(`volume_state_${currentNovel.id}`, JSON.stringify(newState))
                        }

                        // 懒加载:展开卷时才加载第一页章节
                        if (willOpen && !loadedVolumeIds[v.id]) {
                          console.log(`📖 懒加载卷 ${v.id} 的章节...`)
                          try {
                            const result = await loadVolumeChapters(v.id, 1)
                            setLoadedVolumeIds((s) => ({ ...s, [v.id]: true }))
                            setVolumeHasMore((s) => ({ ...s, [v.id]: result.hasMore }))
                            console.log(`✅ 卷 ${v.id} 加载完成: hasMore=${result.hasMore}, total=${result.totalChapters}`)
                          } catch (error) {
                            console.error(`❌ 加载卷 ${v.id} 失败:`, error)
                          }
                        }
                      }}
                      className="flex items-center gap-2 flex-1 min-w-0"
                      title={v.title}
                    >
                      {open ? (
                        <ChevronDown className="h-4 w-4 flex-shrink-0" />
                      ) : (
                        <ChevronRight className="h-4 w-4 flex-shrink-0" />
                      )}
                      <Folder className="h-4 w-4 flex-shrink-0" />
                      {editingVolumeId === v.id ? (
                        <input
                          type="text"
                          value={editingTitle}
                          onChange={(e) => setEditingTitle(e.target.value)}
                          onBlur={() => {
                            if (editingTitle.trim()) {
                              renameVolume(v.id, editingTitle.trim())
                            }
                            setEditingVolumeId(null)
                          }}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') {
                              if (editingTitle.trim()) {
                                renameVolume(v.id, editingTitle.trim())
                              }
                              setEditingVolumeId(null)
                            } else if (e.key === 'Escape') {
                              setEditingVolumeId(null)
                            }
                          }}
                          onClick={(e) => e.stopPropagation()}
                          autoFocus
                          className="flex-1 px-1 text-sm border rounded"
                        />
                      ) : (
                        <span className="truncate text-sm">{v.title}</span>
                      )}
                      {v.pending && (
                        <div title="同步中...">
                          <Clock className="h-3 w-3 text-yellow-500 animate-spin" />
                        </div>
                      )}
                      <span className="ml-auto text-xs text-muted-foreground">{list.length}</span>
                    </button>
                  </div>

                  {open && (
                    <div className="pl-6 space-y-1">
                      {list.length === 0 ? (
                        <div className="text-xs text-muted-foreground px-2 py-1">该卷暂无章节</div>
                      ) : (
                        <>
                          {list.map((chapter) => (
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
                                  type: 'chapter',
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
                                          if (e.key === 'Enter') {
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
                                      <><span className="truncate text-sm">{chapter.title}</span><span className="text-[10px] text-muted-foreground ml-1 flex-shrink-0">(第{chapter.order}章)</span></>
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

                                    {/* 最后修改时间（相对时间）*/}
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

                          {/* 滚动加载触发器 */}
                          {volumeHasMore[v.id] && (
                            <LoadMoreTrigger
                              isLoading={loadingMoreVolumeIds[v.id]}
                              onLoadMore={async () => {
                                setLoadingMoreVolumeIds((s) => ({ ...s, [v.id]: true }))
                                const currentPage = useNovelStore.getState().volumeChapterPages[v.id] || 1
                                const result = await loadVolumeChapters(v.id, currentPage + 1)
                                setVolumeHasMore((s) => ({ ...s, [v.id]: result.hasMore }))
                                setLoadingMoreVolumeIds((s) => ({ ...s, [v.id]: false }))
                              }}
                            />
                          )}
                        </>
                      )}
                    </div>
                  )}
                </div>
              )
            })}

            {/* 未分卷章节 */}
            {unGroupedChapters.length > 0 && (
              <div>
                <div className="w-full flex items-center gap-2 p-2 rounded-md">
                  <Folder className="h-4 w-4" />
                  <span className="text-sm">未分卷</span>
                  <span className="ml-auto text-xs text-muted-foreground">{unGroupedChapters.length} 章节</span>
                </div>
                <div className="pl-6 space-y-1">
                  {unGroupedChapters.map((chapter) => (
                    <div
                      key={chapter.id}
                      className={cn(
                        'group w-full flex items-start gap-2 p-2 rounded-md transition-colors',
                        'hover:bg-accent',
                        currentChapter?.id === chapter.id && 'bg-accent text-accent-foreground font-medium'
                      )}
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
                                  if (e.key === 'Enter') {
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
                              <><span className="truncate text-sm">{chapter.title}</span><span className="text-[10px] text-muted-foreground ml-1 flex-shrink-0">(第{chapter.order}章)</span></>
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
                          </div>
                        </div>
                      </button>

                      {/* 编辑和删除按钮 */}
                      <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 mt-0.5">
                        <button
                          onClick={(e) => {
                            e.stopPropagation()
                            setEditingChapterId(chapter.id)
                            setEditingTitle(chapter.title)
                          }}
                          className="p-1 hover:bg-gray-200 rounded"
                          title="编辑章节名"
                        >
                          <Pencil className="h-3 w-3" />
                        </button>
                        <button
                          onClick={async (e) => {
                            e.stopPropagation()
                            if (confirm(`确定要删除章节《${chapter.title}》吗？`)) {
                              await deleteChapter(chapter.id)
                            }
                          }}
                          className="p-1 hover:bg-red-200 rounded"
                          title="删除章节"
                        >
                          <Trash2 className="h-3 w-3 text-red-600" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* 右键菜单 */}
      {contextMenu && (
        <ContextMenu
          x={contextMenu.x}
          y={contextMenu.y}
          items={
            contextMenu.type === 'volume'
              ? [
                {
                  label: '重命名',
                  icon: <Pencil className="h-4 w-4" />,
                  onClick: () => {
                    setEditingVolumeId(contextMenu.id)
                    setEditingTitle(contextMenu.title)
                  }
                },
                {
                  label: '删除卷',
                  icon: <Trash2 className="h-4 w-4" />,
                  danger: true,
                  onClick: async () => {
                    // 使用不受搜索过滤影响的函数检查卷是否为空
                    const allChapters = getChaptersByVolume(contextMenu.id)
                    if (allChapters.length > 0) {
                      alert(`无法删除卷《${contextMenu.title}》：该卷下还有 ${allChapters.length} 个章节，请先删除所有章节后再删除卷。`)
                      return
                    }
                    if (confirm(`确定要删除卷《${contextMenu.title}》吗？`)) {
                      await deleteVolume(contextMenu.id)
                    }
                  }
                }
              ]
              : [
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
                      // TODO: 显示成功提示
                    } catch (error) {
                      console.error('❌ 触发提取失败:', error)
                      // TODO: 显示错误提示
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
              ]
          }
          onClose={() => setContextMenu(null)}
        />
      )}
    </div>
  )
}

