/**
 * 全局命令面板（⌘K / Ctrl+K）
 *
 * 入口：切换作品 / 章节跳转 / 功能命令（新建、打开、管理、模版、统一标点）
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  BookOpen,
  ChevronRight,
  FilePlus2,
  FolderOpen,
  Quote,
  Search,
  Sparkles,
  FileText,
  Upload,
} from 'lucide-react'
import { projectApi } from '@/api/project.api'
import {
  PUNCTUATE_COMMAND_LABEL,
  punctuationNotice,
  punctuationReloadNote,
  punctuationShouldReload,
  type PunctuationReloadState,
} from '@/lib/punctuationNotice'
import { useNovelStore } from '@/stores/novel.store'
import { toast } from '@/stores/toast.store'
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

/**
 * 屏幕上这一章的**章号**（后端那个不可复用的 `chapter_no`），不是显示序号 `order`。
 *
 * 为什么要绕这一趟：标点回执给的是章号（`changed_chapters`），而 store 里的章节只有
 * `id` 与 `order`。拿 `order` 去比章号，在挪过章/删过章的书上就会重读错的那一章。
 * `id` 也不许拿去解析出编号（store 里 `Chapter.id` 的规矩：只当不透明键用），
 * 所以唯一的对法是按 id 去清单里取后端交出的 `chapter_no` 那一格。
 * 拿不到就返回 null（这一格读不到 ≠ 第 0 章）：判据那边据此决定**不重读**，
 * 屏幕与磁盘的分叉另有保存时的基线校验兜着。
 */
async function resolveChapterNo(chapterId: string): Promise<number | null> {
  try {
    const response = await projectApi.getChapters()
    const listed: Array<{ id?: unknown; chapter_no?: unknown }> = response.chapters || []
    const found = listed.find((ch) => ch.id === chapterId)
    return typeof found?.chapter_no === 'number' ? found.chapter_no : null
  } catch (error) {
    console.error('取当前章的章号失败:', error)
    return null
  }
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
  // 这一枚命令正在跑（面板已经关了，跑完还得知道该不该重读，所以用 ref 不用 state）
  const punctuatingRef = useRef(false)

  /**
   * 「统一标点（整本书）」那一跑。
   *
   * 三件事按顺序做，每件都只有唯一的出口：
   * 1. 跑后端那一次确定性遍历（路径只有 `projectApi.normalizePunctuation()` 这一处）；
   * 2. 那句话由 `punctuationNotice(receipt)` 生成 —— 这一面不自己拼句子，判不准的位置
   *    与跳过的章号都得从回执里过一遍手，少念一处就是"没做完"被说成"做完了"；
   * 3. 正文真被改写过的那一章要**从磁盘重读**（`refreshChapter`，它顺带把保存基线推进到
   *    磁盘那一版）。这里绝不在内存里把正文换成新内容：那正是"屏幕与磁盘两份稿子"，
   *    而下一次保存会把落后那一份整章写回去。
   *
   * 脏稿不覆盖：作者手上有没保存的字时，`refreshChapter` 会把他那些字冲掉 —— 那是丢稿，
   * 比屏幕上留着旧引号严重得多。这里只把这句话给他（`punctuationReloadNote` 的 `held` 那一支），
   * 他 ⌘S 之后再按一次命令就追得上。
   */
  const runPunctuate = useCallback(async () => {
    // 连点两下只跑一次：第二次遍历读的是第一次之前的正文，结果会互相盖；
    // 而两句几乎一样的 toast 只会让作者以为那一枚没生效，再按第三下。
    if (punctuatingRef.current) return
    punctuatingRef.current = true

    const openChapterId = useNovelStore.getState().currentChapter?.id ?? null
    try {
      const receipt = await projectApi.normalizePunctuation()
      const notice = punctuationNotice(receipt)

      let reload: PunctuationReloadState | null = null
      const chapterNo = openChapterId ? await resolveChapterNo(openChapterId) : null
      if (openChapterId && punctuationShouldReload(receipt, chapterNo)) {
        const store = useNovelStore.getState()
        if (store.dirtyChapterIds[openChapterId]) reload = 'held'
        else if (await store.refreshChapter(openChapterId)) reload = 'reloaded'
        else reload = 'failed'
      }
      const sentence = reload === null ? notice : `${notice}；${punctuationReloadNote(reload)}`
      // 没追平（脏稿）与追失败都不许用"成功"那一档：屏幕上还是旧字形，
      // 一档颜色就是一句判断 —— 说成成功，作者就不会再去 ⌘S 或重开这一章
      if (reload === 'held' || reload === 'failed') toast.warning(sentence, 8000)
      else toast.success(sentence, 8000)
    } catch (error) {
      // 这里不再叠一句 toast：响应拦截器已经把后端那句原文说出去了（同 AdoptionMark）
      console.error('统一标点失败:', error)
    } finally {
      punctuatingRef.current = false
    }
  }, [])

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
      },
      {
        // 后端那道闸门拒写时点名的就是这枚命令（`punctuation.PUNCTUATION_ONLY_REFUSAL`），
        // 而有一条跨仓判据在**本文件**里逐字找那一段（backend/tests/test_punctuation_boundary.py）
        // —— 上面 `runPunctuate` 那段说明里原样留着它，别当废话删掉。
        // 名字本身仍只有一个产地：下面 `label` 用的是 `PUNCTUATE_COMMAND_LABEL`，这里不再拼一遍。
        id: 'cmd-punctuate',
        label: PUNCTUATE_COMMAND_LABEL,
        hint: '引号形状',
        icon: <Quote className="w-4 h-4 text-ink-secondary" />,
        group: '命令',
        keywords: '标点 引号 半角 弯引号 统一 整本书',
        run: () => {
          void runPunctuate()
        },
      }
    )

    return list
  }, [works, currentNovel, query, runPunctuate])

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
