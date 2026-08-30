/**
 * 作品切换下拉（标题栏主入口）
 *
 * 展示当前作品名，展开后列出账号作品 + 管理入口。
 * 切换作品 → openWorkWindow：主进程聚焦已有窗口或新开窗口，当前窗口保留。
 */

import { useEffect, useRef, useState } from 'react'
import { ChevronDown, FilePlus2, FolderOpen, Check, Search, Upload } from 'lucide-react'
import { listWorks, type WorkMeta } from '@/utils/workLoader'

interface WorkSwitcherProps {
  currentTitle: string
  currentWorkId: string | null
  onSwitchWork: (work: WorkMeta) => void
  onNewWork: () => void
  onImportWork: () => void
  onOpenWork: () => void
  onOpenPalette: () => void
}

export function WorkSwitcher({
  currentTitle,
  currentWorkId,
  onSwitchWork,
  onNewWork,
  onImportWork,
  onOpenWork,
  onOpenPalette,
}: WorkSwitcherProps) {
  const [open, setOpen] = useState(false)
  const [works, setWorks] = useState<WorkMeta[]>([])
  const [loading, setLoading] = useState(false)
  const [query, setQuery] = useState('')
  const containerRef = useRef<HTMLDivElement>(null)

  const toggle = async () => {
    const next = !open
    setOpen(next)
    if (next) {
      setQuery('')
      setLoading(true)
      const list = await listWorks()
      setWorks(list)
      setLoading(false)
    }
  }

  // 点击外部关闭
  useEffect(() => {
    if (!open) return
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [open])

  const filtered = query.trim()
    ? works.filter((w) => w.title.toLowerCase().includes(query.trim().toLowerCase()))
    : works

  return (
    <div ref={containerRef} className="relative flex-shrink-0">
      {/* 当前作品名按钮 */}
      <button
        onClick={toggle}
        className="flex items-center gap-1.5 h-7 px-3 rounded-md text-sm font-medium text-gray-800 hover:bg-gray-200/80 transition-colors max-w-[220px]"
        style={{ WebkitAppRegion: 'no-drag' } as any}
        title={currentTitle || '选择作品'}
      >
        <span className="truncate">{currentTitle || '选择作品'}</span>
        <ChevronDown
          className={`w-3.5 h-3.5 text-gray-400 flex-shrink-0 transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {/* 下拉面板 */}
      {open && (
        <div
          className="absolute left-0 top-9 w-80 bg-white rounded-xl shadow-xl border border-gray-200 z-50 overflow-hidden"
          style={{ WebkitAppRegion: 'no-drag' } as any}
        >
          {/* 搜索框 */}
          <div className="p-2 border-b border-gray-100">
            <div className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-gray-100">
              <Search className="w-3.5 h-3.5 text-gray-400" />
              <input
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="搜索作品..."
                className="flex-1 bg-transparent text-sm outline-none placeholder:text-gray-400"
                onKeyDown={(e) => {
                  if (e.key === 'Escape') setOpen(false)
                }}
              />
            </div>
          </div>

          {/* 作品列表 */}
          <div className="max-h-64 overflow-y-auto py-1">
            {loading ? (
              <div className="px-4 py-6 text-center text-sm text-gray-400">加载中...</div>
            ) : filtered.length === 0 ? (
              <div className="px-4 py-6 text-center text-sm text-gray-400">
                {query ? '没有匹配的作品' : '还没有作品，先新建一部吧'}
              </div>
            ) : (
              filtered.map((work) => {
                const isCurrent = work.workId === currentWorkId
                return (
                  <button
                    key={work.workId || work.path}
                    onClick={() => {
                      setOpen(false)
                      onSwitchWork(work)
                    }}
                    className="w-full flex items-center gap-2.5 px-3 py-2 text-left hover:bg-gray-50 transition-colors group"
                  >
                    <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-blue-400 to-purple-500 flex items-center justify-center text-white text-xs font-bold flex-shrink-0">
                      {(work.title || '?').charAt(0).toUpperCase()}
                    </div>
                    <span className="flex-1 text-sm text-gray-800 truncate">{work.title}</span>
                    {isCurrent && <Check className="w-4 h-4 text-blue-500 flex-shrink-0" />}
                  </button>
                )
              })
            )}
          </div>

          {/* 底部操作区 */}
          <div className="border-t border-gray-100 py-1">
            <button
              onClick={() => {
                setOpen(false)
                onNewWork()
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
            >
              <FilePlus2 className="w-4 h-4 text-gray-400" />
              新建作品
            </button>
            <button
              onClick={() => {
                setOpen(false)
                onImportWork()
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
            >
              <Upload className="w-4 h-4 text-gray-400" />
              导入作品
            </button>
            <button
              onClick={() => {
                setOpen(false)
                onOpenWork()
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
            >
              <FolderOpen className="w-4 h-4 text-gray-400" />
              打开本地作品
            </button>
            <div className="border-t border-gray-100 my-1" />
            <button
              onClick={() => {
                setOpen(false)
                onOpenPalette()
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-sm text-gray-500 hover:bg-gray-50 transition-colors"
            >
              <Search className="w-4 h-4 text-gray-400" />
              命令面板
              <kbd className="ml-auto px-1.5 py-0.5 rounded bg-gray-100 text-[11px] text-gray-500">
                ⌘K
              </kbd>
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
