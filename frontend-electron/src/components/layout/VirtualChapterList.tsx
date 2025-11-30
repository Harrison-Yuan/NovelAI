/**
 * 虚拟滚动章节列表组件
 * 
 * 性能优化：
 * - 只渲染可见区域的章节
 * - 支持动态高度
 * - 支持滚动到指定章节
 * - 支持10,000+章节流畅渲染
 */

import React from 'react'
import { useVirtualizer } from '@tanstack/react-virtual'
import { useRef, useEffect } from 'react'
import { FileText, Clock } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Chapter } from '@/stores/novel.store'

interface VirtualChapterListProps {
  chapters: Chapter[]
  onChapterClick: (chapter: Chapter) => void
  currentChapterId?: string
  volumeId: string
}

export function VirtualChapterList({
  chapters,
  onChapterClick,
  currentChapterId,
  volumeId
}: VirtualChapterListProps) {
  const parentRef = useRef<HTMLDivElement>(null)

  // 虚拟滚动配置
  const virtualizer = useVirtualizer({
    count: chapters.length,
    getScrollElement: () => parentRef.current,
    estimateSize: (index) => {
      // 动态估算高度
      const chapter = chapters[index]
      return chapter?.pending ? 48 : 40 // 待同步的章节稍高
    },
    overscan: 10, // 预渲染10个额外项，提升滚动体验
  })

  // 自动滚动到当前章节
  useEffect(() => {
    if (currentChapterId) {
      const index = chapters.findIndex(ch => ch.id === currentChapterId)
      if (index !== -1) {
        // 延迟滚动，确保DOM已渲染
        setTimeout(() => {
          virtualizer.scrollToIndex(index, {
            align: 'center',
            behavior: 'smooth'
          })
        }, 100)
      }
    }
  }, [currentChapterId, chapters, virtualizer])

  const virtualItems = virtualizer.getVirtualItems()

  return (
    <div
      ref={parentRef}
      className="overflow-y-auto"
      style={{ 
        height: '100%',
        maxHeight: '400px', // 限制最大高度
      }}
    >
      <div
        style={{
          height: `${virtualizer.getTotalSize()}px`,
          width: '100%',
          position: 'relative',
        }}
      >
        {virtualItems.map((virtualItem) => {
          const chapter = chapters[virtualItem.index]
          if (!chapter) return null

          const isActive = currentChapterId === chapter.id

          return (
            <div
              key={virtualItem.key}
              data-index={virtualItem.index}
              ref={virtualizer.measureElement}
              style={{
                position: 'absolute',
                top: 0,
                left: 0,
                width: '100%',
                transform: `translateY(${virtualItem.start}px)`,
              }}
            >
              <button
                onClick={() => onChapterClick(chapter)}
                className={cn(
                  "w-full text-left px-4 py-2 hover:bg-accent rounded-md transition-colors",
                  "flex items-center gap-2 group",
                  isActive && "bg-accent font-medium"
                )}
                title={chapter.title}
              >
                <FileText className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
                <span className="flex-1 truncate text-sm">
                  {chapter.title}
                </span>
                {chapter.pending && (
                  <Clock className="h-3 w-3 flex-shrink-0 text-muted-foreground animate-spin" />
                )}
                {chapter.wordCount > 0 && (
                  <span className="text-xs text-muted-foreground flex-shrink-0">
                    {chapter.wordCount}字
                  </span>
                )}
              </button>
            </div>
          )
        })}
      </div>

      {/* 空状态 */}
      {chapters.length === 0 && (
        <div className="text-center py-8 text-sm text-muted-foreground">
          暂无章节
        </div>
      )}
    </div>
  )
}

/**
 * 性能优化的章节项组件
 */
export const ChapterItem = React.memo(({
  chapter,
  isActive,
  onClick
}: {
  chapter: Chapter
  isActive: boolean
  onClick: () => void
}) => {
  return (
    <button
      onClick={onClick}
      className={cn(
        "w-full text-left px-4 py-2 hover:bg-accent rounded-md transition-colors",
        "flex items-center gap-2 group",
        isActive && "bg-accent font-medium"
      )}
      title={chapter.title}
    >
      <FileText className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
      <span className="flex-1 truncate text-sm">
        {chapter.title}
      </span>
      {chapter.pending && (
        <Clock className="h-3 w-3 flex-shrink-0 text-muted-foreground animate-spin" />
      )}
      {chapter.wordCount > 0 && (
        <span className="text-xs text-muted-foreground flex-shrink-0">
          {chapter.wordCount}字
        </span>
      )}
    </button>
  )
})

ChapterItem.displayName = 'ChapterItem'
