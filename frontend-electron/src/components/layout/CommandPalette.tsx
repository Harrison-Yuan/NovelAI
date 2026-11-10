/**
 * 全局命令面板（⌘K / Ctrl+K）
 *
 * 入口：切换作品 / 章节跳转 / 功能命令（新建、打开、管理、模版）
 */

import { useEffect, useMemo, useRef, useState } from 'react'
import {
  BookOpen,
  ChevronRight,
  FilePlus2,
  FolderOpen,
  Search,
  Sparkles,
  FileText,
  Upload,
} from 'lucide-react'
import { useNovelStore } from '@/stores/novel.store'
import { listWorks, type WorkMeta } from '@/utils/workLoader'

interface CommandPaletteProps {
  open: boolean
  onClose: () => void
  onSwitchWork: (work: WorkMeta) => void
  onNewWork: () => void
  onImportWork: () => void
  onOpenWork: () => void
  onOpenTemplates: () => void
}

interface PaletteItem {
  id: string
  label: string
  hint?: string
  icon: React.ReactNode
  group: string
  keywords?: string
  run: () => void
}

export function CommandPalette({
  open,
  onClose,
  onSwitchWork,
  onNewWork,
  onImportWork,
  onOpenWork,
  onOpenTemplates,
}: CommandPaletteProps) {
  const [query, setQuery] = useState('')
  const [works, setWorks] = useState<WorkMeta[]>([])
  const [selected, setSelected] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const currentNovel = useNovelStore((s) => s.currentNovel)

  // 打开时加载作品列表并聚焦输入框
  useEffect(() => {
    if (open) {
      setQuery('')
      setSelected(0)
      listWorks()
        .then(setWorks)
        .catch(() => {})
      setTimeout(() => inputRef.current?.focus(), 30)
    }
  }, [open])

  const items = useMemo<PaletteItem[]>(() => {
    const list: PaletteItem[] = []

    // 作品
    works.forEach((w) => {
      if (w.workId === currentNovel?.id) return // 当前作品不重复展示
      list.push({
        id: `work-${w.workId}`,
        label: w.title,
        hint: '切换作品',
        icon: <BookOpen className="w-4 h-4 text-brand-500" />,
        group: '切换作品',
        keywords: w.title,
        run: () => onSwitchWork(w),
      })
    })

    // 章节
    currentNovel?.chapters.forEach((ch) => {
      list.push({
        id: `chapter-${ch.id}`,
        label: ch.title,
        hint: '跳转章节',
        icon: <FileText className="w-4 h-4 text-ink-secondary" />,
        group: '跳转章节',
        keywords: `${ch.title} 章节`,
        run: () => {
          // 🔥 统一走 openChapter：已打开只切换，未打开才入列并拉取正文。
          // 章节列表接口不返回 content，此前直接 setCurrentChapter(ch) 会打开一篇空文档。
          void useNovelStore.getState().openChapter(ch.id)
          onClose()
        },
      })
    })

    // 功能命令
    list.push(
      {
        id: 'cmd-new',
        label: '新建作品',
        hint: '空白作品',
        icon: <FilePlus2 className="w-4 h-4 text-success" />,
        group: '命令',
        keywords: '新建 创建 空白',
        run: onNewWork,
      },
      {
        id: 'cmd-import',
        label: '导入作品',
        hint: 'TXT 文件',
        icon: <Upload className="w-4 h-4 text-info" />,
        group: '命令',
        keywords: '导入 txt 已有小说',
        run: onImportWork,
      },
      {
        id: 'cmd-open',
        label: '入库 / 找回已有作品',
        hint: '收进作品库',
        icon: <FolderOpen className="w-4 h-4 text-warning" />,
        group: '命令',
        keywords: '入库 找回 打开 本地 目录 迁移 备份',
        run: onOpenWork,
      },
      {
        id: 'cmd-templates',
        label: '大纲模板库',
        hint: '',
        icon: <Sparkles className="w-4 h-4 text-brand-500" />,
        group: '命令',
        keywords: '模版 大纲 模板',
        run: onOpenTemplates,
      }
    )

    return list
  }, [works, currentNovel, query])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return items
    return items.filter((i) => `${i.label} ${i.keywords || ''}`.toLowerCase().includes(q))
  }, [items, query])

  // 执行命令：所有命令执行后统一关闭面板
  const execute = (item: PaletteItem) => {
    setQuery('')
    item.run()
    onClose()
  }

  // 键盘导航
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose()
      } else if (e.key === 'ArrowDown') {
        e.preventDefault()
        setSelected((s) => Math.min(s + 1, filtered.length - 1))
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        setSelected((s) => Math.max(s - 1, 0))
      } else if (e.key === 'Enter') {
        e.preventDefault()
        const item = filtered[selected]
        if (item) execute(item)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, filtered, selected, onClose])

  if (!open) return null

  // 按分组渲染
  const grouped: Array<{ group: string; items: PaletteItem[] }> = []
  filtered.forEach((item) => {
    const g = grouped.find((x) => x.group === item.group)
    if (g) g.items.push(item)
    else grouped.push({ group: item.group, items: [item] })
  })

  let flatIndex = 0

  return (
    <div
      className="fixed inset-0 z-[60] flex items-start justify-center pt-[15vh] bg-overlay/60 backdrop-blur-[2px]"
      onMouseDown={onClose}
    >
      <div
        className="w-[560px] max-w-[92vw] bg-paper-card rounded-2xl shadow-2xl border border-line-1 overflow-hidden"
        onMouseDown={(e) => e.stopPropagation()}
      >
        {/* 搜索输入 */}
        <div className="flex items-center gap-2.5 px-4 py-3 border-b border-line-1">
          <Search className="w-[18px] h-[18px] text-ink-secondary" />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setSelected(0)
            }}
            placeholder="输入关键词搜索作品 / 章节 / 命令..."
            className="flex-1 text-sm outline-none placeholder:text-ink-secondary"
          />
          <kbd className="px-1.5 py-0.5 rounded bg-paper-field text-[11px] text-ink-secondary">
            ESC
          </kbd>
        </div>

        {/* 结果列表 */}
        <div className="max-h-[48vh] overflow-y-auto py-1.5">
          {filtered.length === 0 ? (
            <div className="px-4 py-10 text-center text-sm text-ink-secondary">没有匹配的结果</div>
          ) : (
            grouped.map((g) => (
              <div key={g.group}>
                <div className="px-4 pt-2 pb-1 text-[11px] font-medium text-ink-secondary uppercase tracking-wide">
                  {g.group}
                </div>
                {g.items.map((item) => {
                  const index = flatIndex++
                  const active = index === selected
                  return (
                    <button
                      key={item.id}
                      onMouseEnter={() => setSelected(index)}
                      onClick={() => execute(item)}
                      className={`w-full flex items-center gap-3 px-4 py-2 text-left text-sm transition-colors ${
                        active ? 'bg-brand-300/10' : 'hover:bg-surface-2'
                      }`}
                    >
                      <span className="flex-shrink-0">{item.icon}</span>
                      <span
                        className={`flex-1 truncate ${active ? 'text-brand-600' : 'text-ink-primary'}`}
                      >
                        {item.label}
                      </span>
                      {item.hint && (
                        <span className="text-xs text-ink-secondary flex items-center gap-0.5">
                          {item.hint}
                          <ChevronRight className="w-3 h-3" />
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
