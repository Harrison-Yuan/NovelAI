import { X } from 'lucide-react'
import { useNovelStore } from '@/stores/novel.store'
import { cn } from '@/lib/utils'

/**
 * 编辑器顶部的章节 tab 条。
 *
 * 数据真源全部在 novel.store：`openedChapterIds` 决定有哪些 tab（数组顺序即展示顺序，
 * 同一章节永不重复），`currentChapter` 决定哪个 tab 处于激活态——这里不保存任何本地状态。
 * 打开动作统一走 `openChapter`：已打开只切换、未打开才入列并拉取正文。
 */
export function EditorTabs() {
  const chapters = useNovelStore((s) => s.currentNovel?.chapters)
  const openedChapterIds = useNovelStore((s) => s.openedChapterIds)
  const activeChapterId = useNovelStore((s) => s.currentChapter?.id)
  const openChapter = useNovelStore((s) => s.openChapter)
  const closeChapterTab = useNovelStore((s) => s.closeChapterTab)

  // 解析不到的 id（章节已删/换作品）直接跳过，不渲染空白 tab
  const tabs = openedChapterIds
    .map((id) => chapters?.find((ch) => ch.id === id))
    .filter((ch): ch is NonNullable<typeof ch> => Boolean(ch))

  if (tabs.length === 0) return null

  return (
    <div className="relative h-9 shrink-0 bg-paper-field">
      {/* 🔥 1px 分隔线：单独用绝对定位画，才可能被选中的 tab 盖掉
          （写在容器 border-b 上则永远压不住——tab 无法越出 overflow 容器）。
          选中 tab 用与编辑区同色的不透明背景铺到这里，视觉上连成一片。 */}
      {/* 这是一条**线**，不是一块叠层：走 line-2 那一档（surface-* 是 hover 底那种铺面） */}
      <div className="absolute inset-x-0 bottom-0 h-px bg-line-2" />

      <div
        className="h-full flex items-end overflow-x-auto"
        role="tablist"
        aria-label="已打开的章节"
      >
        {tabs.map((chapter) => {
          const active = chapter.id === activeChapterId
          return (
            <div
              key={chapter.id}
              role="tab"
              aria-selected={active}
              title={`第${chapter.order}章 ${chapter.title}`}
              onClick={() => openChapter(chapter.id)}
              // 中键关闭：编辑器类应用的惯例，不必移动鼠标去够 × 按钮
              onAuxClick={(e) => {
                if (e.button === 1) {
                  e.preventDefault()
                  void closeChapterTab(chapter.id)
                }
              }}
              className={cn(
                'group flex items-center gap-1.5 h-8 pl-2.5 pr-1.5 max-w-[220px] shrink-0',
                'cursor-pointer select-none text-[13px] transition-colors duration-150',
                // 🔥 选中态：底色取编辑区那一档纸（`paper-page`，与 NovelEditor 根节点同一格）
                // 且贴住容器底边，把上面那条分隔线盖掉 → tab 与正文之间没有边界
                active
                  ? 'relative z-10 bg-paper-page text-ink-primary'
                  : 'text-ink-secondary hover:bg-paper-raised/50'
              )}
            >
              <span className="tabular-nums text-ink-secondary shrink-0">{chapter.order}</span>
              <span className="truncate">{chapter.title}</span>
              <button
                type="button"
                aria-label="关闭"
                title="关闭（章节不会被删除）"
                onClick={(e) => {
                  e.stopPropagation()
                  // 🔥 关闭会先 flush 该章未保存内容，故为异步
                  void closeChapterTab(chapter.id)
                }}
                className={cn(
                  'shrink-0 p-0.5 rounded transition-opacity hover:bg-surface-3',
                  active ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
                )}
              >
                <X className="w-3 h-3" />
              </button>
            </div>
          )
        })}
      </div>
    </div>
  )
}
