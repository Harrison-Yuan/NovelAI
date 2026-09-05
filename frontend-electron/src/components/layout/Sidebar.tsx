import { useNovelStore } from '@/stores/novel.store'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { VirtualList } from '@/components/layout/VirtualList'
import { ManuscriptChangesPanel } from '@/components/layout/ManuscriptChangesPanel'
import { useState, useRef, useEffect } from 'react'
import { Search, Clock, Pencil, Trash2, Database } from 'lucide-react'
import { toast } from '@/stores/toast.store'
import { confirmDialog } from '@/components/ui/feedback'
import { projectApi, type IndexCoverage } from '@/api/project.api'
import { useIndexProgressStore } from '@/stores/indexProgress.store'

// 提取作品徽标首字：过滤书名号/引号/括号等符号，取第一个中文字符或字母
function extractLogoChar(name: string): string {
  const m = name.match(/[\u4e00-\u9fa5A-Za-z0-9]/)
  return m ? m[0] : name.slice(0, 1) || 'N'
}

// 字数展示：过万字按万字计更直观（网文日更以万字为常用尺度），否则给精确值
function formatWordCount(n: number): string {
  if (n >= 10000) return `${(n / 10000).toFixed(1)} 万字`
  return `${n.toLocaleString('zh-CN')} 字`
}

// 索引状态说明：不逐章展示（作者不会因"第 37 章未索引"采取任何行动，
// 唯一动作是作品级的"点构建"）。收敛为构建按钮上的"待索引 N"徽标 + 缺口清单。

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

export function Sidebar() {
  const {
    currentNovel,
    currentChapter,
    openChapter,
    addChapter,
    deleteChapter,
    renameChapter,
    lastOpenedProjectPath,
    dirtyChapterIds,
  } = useNovelStore()
  // 🔥 宽度不再由父组件传值：根元素读布局容器上的 --sidebar-w（Resizer 拖动时直接改它）
  const rootRef = useRef<HTMLDivElement>(null)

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
  // 索引覆盖度（作品级事实）：只用于构建按钮的"待索引 N"徽标与缺口清单
  const [coverage, setCoverage] = useState<IndexCoverage | null>(null)
  const indexPhase = useIndexProgressStore((s) => s.progress.status)

  const refreshCoverage = async () => {
    if (!lastOpenedProjectPath) {
      setCoverage(null)
      return
    }
    try {
      setCoverage(await projectApi.getIndexCoverage(lastOpenedProjectPath))
    } catch {
      setCoverage(null) // 覆盖度是辅助信息：拉不到不影响写作，也不打扰作者
    }
  }

  // 换作品 / 增删章节后刷新
  useEffect(() => {
    void refreshCoverage()
  }, [lastOpenedProjectPath, chapters.length])

  // 索引构建收工（SSE 写进 indexProgress store）后再刷一次，徽标不留旧数
  useEffect(() => {
    if (indexPhase === 'completed' || indexPhase === 'failed') void refreshCoverage()
  }, [indexPhase])

  // 待索引章数（作品级）：驱动构建按钮的角标
  const pendingCount = coverage?.pending.length ?? 0

  // 🔥 窄条模式：宽度 < 阈值时只显示章节号/首字（拖动分割条实时切换）
  // 用 ResizeObserver 监听根元素实际宽度——宽度走 CSS 变量、不经 React state，
  // 只有 RO 能实时响应；仅在跨阈值时才 setState（避免每帧渲染）
  const COMPACT_THRESHOLD = 140
  // 初值直接读持久化宽度，避免启动时先渲染宽版再翻成窄版闪一下（无记录时 NaN < 阈值 = false）
  const [compact, setCompact] = useState(
    () => Number(localStorage.getItem('novel.sidebarWidth')) < COMPACT_THRESHOLD
  )
  useEffect(() => {
    const el = rootRef.current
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
  }, [])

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
        className="border-r border-border/60 bg-background/80 backdrop-blur-xl flex flex-col flex-shrink-0 max-w-[40vw]"
        style={{ width: 'var(--sidebar-w)' }}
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
                    onClick={() => openChapter(chapter.id)}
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
      className="border-r bg-background flex flex-col flex-shrink-0 max-w-[40vw]"
      style={{ width: 'var(--sidebar-w)' }}
    >
      {/* 固定区域：搜索框和按钮（作品名已在系统标题栏展示，不再重复） */}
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
            className="relative"
            onClick={async () => {
              if (!currentNovel) return
              try {
                const { apiClient } = await import('@/api/client')
                if (!lastOpenedProjectPath) return
                const params = { project_path: lastOpenedProjectPath }

                // 先查进度，判断是否构建中
                const progressRes = await apiClient.get('/api/global-index/progress', { params })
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
                  await apiClient.post('/api/global-index/cancel', {}, { params })
                  setIsBuilding(false)
                  console.log('🛑 已取消索引构建')
                  return
                }

                // 未在构建 → 报真实缺口：哪几章没进索引、哪几章改写后过时了
                let cov = coverage
                if (!cov) cov = await projectApi.getIndexCoverage(lastOpenedProjectPath)
                if (!cov.total) {
                  toast.info('当前作品还没有章节')
                  return
                }
                if (cov.pending.length) {
                  const missing = cov.pending.filter((p) => p.reason === 'missing').length
                  const stale = cov.pending.length - missing
                  const parts: string[] = []
                  if (missing) parts.push(`${missing} 章未提取`)
                  if (stale) parts.push(`${stale} 章正文已改写`)
                  const shown = cov.pending
                    .slice(0, 8)
                    .map((p) => `第${p.order}章 ${p.title}`)
                    .join('\n')
                  const more =
                    cov.pending.length > 8 ? `\n…等共 ${cov.pending.length} 章` : ''
                  const confirmed = await confirmDialog({
                    title: '构建全局索引',
                    message: `共 ${cov.total} 章，${parts.join('，')}：\n\n${shown}${more}`,
                    confirmText: '开始构建',
                  })
                  if (!confirmed) return
                } else {
                  // 章节摘要齐了，再看上层聚合（L2+）是否还有待提取
                  const statsRes = await apiClient.get('/api/global-index/stats', { params })
                  if (statsRes.data?.is_complete) {
                    toast.info('所有索引已完成')
                    return
                  }
                  const confirmed = await confirmDialog({
                    title: '构建全局索引',
                    message: '章节摘要已齐全，仍有上层聚合索引（L2 及以后）待提取。',
                    confirmText: '开始构建',
                  })
                  if (!confirmed) return
                }
                setIsBuilding(true)
                await apiClient.post(
                  '/api/global-index/build',
                  { arc_size: 10, max_concurrency: 50 },
                  { params }
                )
                console.log('✅ 全局索引构建已启动')
              } catch (e) {
                console.error('❌ 操作失败:', e)
              }
            }}
            disabled={!currentNovel}
            title={
              isBuilding
                ? '正在构建索引...'
                : pendingCount
                  ? `全局索引：${pendingCount} 章待索引`
                  : '全局索引已完成'
            }
          >
            <Database className={`h-4 w-4 ${isBuilding ? 'animate-pulse text-blue-500' : ''}`} />
            {/* 琥珀角标：只在有缺口时出现，数字即待索引章数 */}
            {pendingCount > 0 && !isBuilding && (
              <span className="absolute -top-1.5 -right-1.5 min-w-[16px] h-4 px-1 rounded-full bg-amber-500 text-[10px] leading-4 text-white text-center tabular-nums">
                {pendingCount > 99 ? '99+' : pendingCount}
              </span>
            )}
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

      {/* 全书那本"还有什么悬着"的账：AI 改动未确认时唯一能一眼看见的地方 */}
      <ManuscriptChangesPanel />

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
                onClick={() => openChapter(chapter.id)}
                title={`${chapter.title}（第 ${chapter.order} 章）`}
                className="flex items-start gap-2 flex-1 min-w-0 text-left"
              >
                {/* 章节序号：顶替原文件图标位，扫一眼就知道写到第几章 */}
                <span
                  className={cn(
                    // w-8 给四位数留位（长篇连载破千章），行高差用 mt-0.5 与标题对齐
                    'w-8 flex-shrink-0 mt-0.5 text-right text-xs font-semibold tabular-nums',
                    currentChapter?.id === chapter.id
                      ? 'text-foreground'
                      : 'text-muted-foreground/60'
                  )}
                >
                  {chapter.order}
                </span>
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
                        <span className="truncate text-sm">{chapter.title}</span>
                    )}
                    {/* 未落盘的编辑：真源是 store 的脏账目。此前读的是 chapter.pending，
                        而那个字段从头到尾没人写过，标记永远不亮 */}
                    {dirtyChapterIds[chapter.id] && (
                      <Clock className="h-3 w-3 text-yellow-500 animate-spin flex-shrink-0" />
                    )}
                  </div>
                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    {/* 字数：日更进度的直接尺度，0 字即还没动笔 */}
                    <span className="flex-shrink-0 tabular-nums">
                      {formatWordCount(chapter.wordCount || 0)}
                    </span>

                    {/* 最后修改时间 */}
                    {chapter.updatedAt && (
                      <span
                        className="flex-shrink-0"
                        title={new Date(chapter.updatedAt).toLocaleString()}
                      >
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
