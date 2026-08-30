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
    <div
      className="h-9 shrink-0 flex items-center gap-1 px-2 bg-[#eaeaea] border-b border-gray-300 overflow-x-auto"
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
              'group flex items-center gap-1.5 h-7 pl-2.5 pr-1.5 rounded-md max-w-[220px] shrink-0',
              'cursor-pointer select-none text-[13px] transition-colors duration-150',
              active
                ? 'bg-white text-gray-900 shadow-sm'
                : 'text-gray-600 hover:bg-white/60'
            )}
          >
            <span className="tabular-nums text-gray-400 shrink-0">{chapter.order}</span>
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
                'shrink-0 p-0.5 rounded transition-opacity hover:bg-gray-300',
                active ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
              )}
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        )
      })}
    </div>
  )
}
