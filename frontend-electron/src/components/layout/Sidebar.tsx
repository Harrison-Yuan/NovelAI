import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { VirtualList } from '@/components/layout/VirtualList'
import { useState, useRef, useEffect } from 'react'
import { FileText, BookOpen, Search, Clock, Pencil, Trash2, Sparkles, Database } from 'lucide-react'
import { toast } from '@/stores/toast.store'
import { confirmDialog } from '@/components/ui/feedback'

// 提取作品徽标首字：过滤书名号/引号/括号等符号，取第一个中文字符或字母
function extractLogoChar(name: string): string {
  const m = name.match(/[\u4e00-\u9fa5A-Za-z0-9]/)
  return m ? m[0] : name.slice(0, 1) || 'N'
}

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
      className="fixed z-50 min-w-[160px] rounded-lg border border-line-1 bg-surface-1 py-1 shadow-apple"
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
            'w-full flex items-center gap-2 px-3 py-2 text-left text-[13px] transition-colors hover:bg-surface-2',
            item.danger ? 'text-error hover:bg-error/10' : 'text-ink-primary'
          )}
        >
          {item.icon}
          {item.label}
        </button>
      ))}
    </div>
  )
}

interface SidebarProps {
  /** 展开态宽度（px），由 App 层拖动分割条控制 */
  width?: number
  /** 根元素引用：拖动分割条时直接改 DOM 宽度（丝滑，不触发 React 重渲染） */
  rootRef?: React.Ref<HTMLDivElement>
}

export function Sidebar({ width = 256, rootRef }: SidebarProps) {
  const { currentNovel, currentChapter, refreshChapter, addChapter, deleteChapter, renameChapter } =
    useNovelStore()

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

  // 🔥 窄条模式：宽度 < 阈值时只显示章节号/首字（拖动分割条实时切换）
  // 用 ResizeObserver 监听根元素实际宽度——拖动中宽度由 App 直接写 DOM，
  // React state 感知不到，RO 才能实时响应；仅在跨阈值时才 setState（避免每帧渲染）
  const COMPACT_THRESHOLD = 140
  const [compact, setCompact] = useState(() => width < COMPACT_THRESHOLD)
  useEffect(() => {
    const el = (rootRef as React.RefObject<HTMLDivElement | null> | null)?.current
    if (!el) return
    let raf = 0
    const ro = new ResizeObserver(() => {
      // rAF 节流：宽度变化每帧最多判断一次；仅在跨阈值时才 setState（防边界抖动重渲染）
      if (raf) return
      raf = requestAnimationFrame(() => {
        raf = 0
        const c = el.clientWidth < COMPACT_THRESHOLD
        setCompact((prev) => (prev === c ? prev : c))
      })
    })
    ro.observe(el)
    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
    }
  }, [rootRef])

  // 搜索匹配：章节标题 或 章节编号（如搜 "3" 命中第 3 章）
  const filteredChapters = chapters
    .filter((ch) => {
      if (!query) return true
      const q = query.toLowerCase()
      return ch.title.toLowerCase().includes(q) || String(ch.order).includes(q)
    })
    .sort((a, b) => a.order - b.order)

  // 🔥 窄条模式（Apple 设计）：毛玻璃背景 + 渐变作品徽标 + 胶囊章节号，
  // 悬停柔和反馈 + 选中指示条，动效走 macOS 标准曲线（200ms ease-out）
  if (compact) {
    return (
      <div
        ref={rootRef}
        className="border-r border-border/60 bg-background/80 backdrop-blur-xl flex flex-col flex-shrink-0"
        style={{ width }}
      >
        {/* 顶部：作品徽标（iOS App 图标风格渐变） */}
        <div className="flex items-center justify-center py-3 border-b border-border/60 flex-shrink-0">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-500 via-indigo-500 to-purple-600 flex items-center justify-center shadow-sm shadow-indigo-500/25 ring-1 ring-white/25">
            <span className="text-sm font-semibold text-white leading-none tracking-tight">
              {extractLogoChar(currentNovel?.work_name || '')}
            </span>
          </div>
        </div>

        {/* 章节列表：胶囊式章节号（虚拟化） */}
        <div className="flex-1 overflow-hidden py-3 pl-1.5 pr-1">
          <VirtualList
            items={filteredChapters}
            itemHeight={40}
            emptyText="暂无章节"
            className="sidebar-thin-scroll"
            scrollToIndex={
              currentChapter
                ? filteredChapters.findIndex((c) => c.id === currentChapter.id)
                : undefined
            }
            renderItem={(chapter) => {
              const active = currentChapter?.id === chapter.id
              return (
                <div className="h-full flex items-center justify-center">
                  <button
                    onClick={() => refreshChapter(chapter.id)}
                    title={`${chapter.title}（第${chapter.order}章）`}
                    className={cn(
                      'relative w-9 h-9 flex items-center justify-center rounded-xl text-[13px] font-medium transition-all duration-200 ease-out',
                      active
                        ? 'bg-accent text-accent-foreground shadow-sm'
                        : 'text-muted-foreground/70 hover:bg-muted hover:text-foreground/80 active:scale-90'
                    )}
                    onContextMenu={(e) => {
                      e.preventDefault()
                      setContextMenu({
                        x: e.clientX,
                        y: e.clientY,
                        id: chapter.id,
                        title: chapter.title,
                      })
                    }}
                  >
                    {/* 选中指示条：章节号下方横条，从中心向两边展开（scaleX + origin-center） */}
                    <span
                      className={cn(
                        'absolute bottom-0 left-1/2 -translate-x-1/2 w-8 h-[3px] rounded-full bg-blue-500 origin-center transition-transform duration-300 ease-out',
                        active ? 'scale-x-100' : 'scale-x-0'
                      )}
                    />
                    {chapter.order}
                  </button>
                </div>
              )
            }}
          />
        </div>
      </div>
    )
  }

  return (
    <div
      ref={rootRef}
      className="border-r bg-background flex flex-col flex-shrink-0"
      style={{ width }}
    >
      {/* 头部 */}
      <div className="flex items-center justify-between p-4 border-b flex-shrink-0">
        <div className="flex items-center gap-2">
          <BookOpen className="h-5 w-5" />
          <span className="font-semibold truncate">{currentNovel?.work_name || '未选择作品'}</span>
        </div>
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
                  params: { project_path: lastOpenedProjectPath },
                })
                const progress = progressRes.data

                // 正在构建中 → 取消
                if (progress.status === 'building') {
                  setIsBuilding(true)
                  const ok = await confirmDialog({
                    title: '取消索引构建',
                    message: `正在构建索引（${progress.progress?.phase || ''}），确定要取消吗？已完成的章节会保留。`,
                    confirmText: '取消构建',
                  })
                  if (!ok) return
                  await apiClient.post(
                    '/api/global-index/cancel',
                    {},
                    {
                      params: { project_path: lastOpenedProjectPath },
                    }
                  )
                  setIsBuilding(false)
                  console.log('🛑 已取消索引构建')
                  return
                }

                // 未在构建 → 查询索引统计并确认
                const statsRes = await apiClient.get('/api/global-index/stats', {
                  params: { project_path: lastOpenedProjectPath },
                })
                const stats = statsRes.data
                const { total_chapters, l1_count, layers, is_complete } = stats

                if (is_complete) {
                  toast.info('全局索引已完成，无需构建')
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
                  toast.info('所有索引已完成')
                  return
                }
                const confirmed = await confirmDialog({
                  title: '构建全局索引',
                  message: msg,
                  confirmText: '开始构建',
                })
                if (!confirmed) return
                setIsBuilding(true)
                await apiClient.post(
                  '/api/global-index/build',
                  {
                    arc_size: 10,
                    max_concurrency: 50,
                  },
                  {
                    params: { project_path: lastOpenedProjectPath },
                  }
                )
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
                const ok = await confirmDialog({
                  title: '取消索引构建',
                  message: '确定要取消索引构建？已完成的章节会保留。',
                  confirmText: '取消构建',
                })
                if (!ok) return
                await apiClient.post(
                  '/api/global-index/cancel',
                  {},
                  {
                    params: { project_path: lastOpenedProjectPath },
                  }
                )
                setIsBuilding(false)
              }}
              title="取消索引构建"
            >
              <span className="text-xs font-bold">✕</span>
            </Button>
          )}
        </div>
      </div>

      {/* 可滚动区域：章节列表（虚拟化，只渲染可视区，根治拖动 reflow） */}
      <div className="flex-1 overflow-hidden pl-3 py-3 pr-1">
        <VirtualList
          items={filteredChapters}
          itemHeight={52}
          emptyText="暂无章节"
          className="sidebar-thin-scroll"
          scrollToIndex={
            currentChapter
              ? filteredChapters.findIndex((c) => c.id === currentChapter.id)
              : undefined
          }
          renderItem={(chapter) => (
            <div
              className={cn(
                'group w-full h-full flex items-start gap-2 p-2 rounded-md transition-colors',
                'hover:bg-accent',
                currentChapter?.id === chapter.id && 'bg-accent text-accent-foreground font-medium'
              )}
              onContextMenu={(e) => {
                e.preventDefault()
                setContextMenu({
                  x: e.clientX,
                  y: e.clientY,
                  id: chapter.id,
                  title: chapter.title,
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
                        <span className="text-[10px] text-muted-foreground ml-1 flex-shrink-0">
                          (第{chapter.order}章)
                        </span>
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
                            chapter.indexStatus === 'indexed'
                              ? '#22c55e'
                              : chapter.indexStatus === 'failed'
                                ? '#ef4444'
                                : '#9ca3af',
                        }}
                        title={`L1提取: ${
                          chapter.indexStatus === 'indexed'
                            ? '已提取'
                            : chapter.indexStatus === 'failed'
                              ? '失败'
                              : '未提取'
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
                            chapter.vectorStatus === 'indexed'
                              ? '#22c55e'
                              : chapter.vectorStatus === 'failed'
                                ? '#ef4444'
                                : '#9ca3af',
                        }}
                        title={`向量索引: ${
                          chapter.vectorStatus === 'indexed'
                            ? '已索引'
                            : chapter.vectorStatus === 'failed'
                              ? '失败'
                              : '未索引'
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
          )}
        />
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
                  const result = await triggerChapterExtraction(currentNovel!.id, contextMenu.id)
                  console.log('✅ 提取任务已触发:', result.data.task_id)
                } catch (error) {
                  console.error('❌ 触发提取失败:', error)
                }
              },
            },
            {
              label: '重命名',
              icon: <Pencil className="h-4 w-4" />,
              onClick: () => {
                setEditingChapterId(contextMenu.id)
                setEditingTitle(contextMenu.title)
              },
            },
            {
              label: '删除章节',
              icon: <Trash2 className="h-4 w-4" />,
              danger: true,
              onClick: async () => {
                const ok = await confirmDialog({
                  title: '删除章节',
                  message: `确定要删除章节《${contextMenu.title}》吗？删除后不可恢复。`,
                  danger: true,
                  confirmText: '删除',
                })
                if (!ok) return
                await deleteChapter(contextMenu.id)
              },
            },
          ]}
          onClose={() => setContextMenu(null)}
        />
      )}
    </div>
  )
}
