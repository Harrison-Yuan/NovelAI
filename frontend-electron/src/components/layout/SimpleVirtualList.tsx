/**
 * 简化版虚拟滚动列表
 * 
 * 无需外部依赖，纯React实现
 * 适用于固定高度的列表项
 * 
 * 性能特点：
 * - 只渲染可见区域 + 缓冲区的项
 * - 支持10,000+项流畅滚动
 * - 内存占用恒定
 */

import { useState, useEffect, useRef, useCallback } from 'react'
import { FileText, Clock } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Chapter } from '@/stores/novel.store'

interface SimpleVirtualListProps {
  chapters: Chapter[]
  onChapterClick: (chapter: Chapter) => void
  currentChapterId?: string
  itemHeight?: number // 每项高度（px）
  overscan?: number // 缓冲区项数
}

export function SimpleVirtualList({
  chapters,
  onChapterClick,
  currentChapterId,
  itemHeight = 40,
  overscan = 5
}: SimpleVirtualListProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [scrollTop, setScrollTop] = useState(0)
  const [containerHeight, setContainerHeight] = useState(0)

  // 计算可见范围
  const startIndex = Math.max(0, Math.floor(scrollTop / itemHeight) - overscan)
  const endIndex = Math.min(
    chapters.length - 1,
    Math.ceil((scrollTop + containerHeight) / itemHeight) + overscan
  )

  // 可见项
  const visibleItems = chapters.slice(startIndex, endIndex + 1)

  // 总高度
  const totalHeight = chapters.length * itemHeight

  // 偏移量
  const offsetY = startIndex * itemHeight

  // 滚动事件处理
  const handleScroll = useCallback((e: React.UIEvent<HTMLDivElement>) => {
    setScrollTop(e.currentTarget.scrollTop)
  }, [])

  // 监听容器高度变化
  useEffect(() => {
    if (!containerRef.current) return

    const resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        setContainerHeight(entry.contentRect.height)
      }
    })

    resizeObserver.observe(containerRef.current)
    return () => resizeObserver.disconnect()
  }, [])

  // 滚动到当前章节
  useEffect(() => {
    if (!currentChapterId || !containerRef.current) return

    const index = chapters.findIndex(ch => ch.id === currentChapterId)
    if (index === -1) return

    const targetScrollTop = index * itemHeight - containerHeight / 2 + itemHeight / 2
    containerRef.current.scrollTo({
      top: Math.max(0, targetScrollTop),
      behavior: 'smooth'
    })
  }, [currentChapterId, chapters, itemHeight, containerHeight])

  return (
    <div
      ref={containerRef}
      className="overflow-y-auto"
      style={{ height: '100%', maxHeight: '400px' }}
      onScroll={handleScroll}
    >
      <div style={{ height: totalHeight, position: 'relative' }}>
        <div style={{ transform: `translateY(${offsetY}px)` }}>
          {visibleItems.map((chapter, idx) => {
            const actualIndex = startIndex + idx
            const isActive = currentChapterId === chapter.id

            return (
              <div
                key={chapter.id}
                style={{ height: itemHeight }}
                data-index={actualIndex}
              >
                <button
                  onClick={() => onChapterClick(chapter)}
                  className={cn(
                    "w-full h-full text-left px-4 py-2 hover:bg-accent rounded-md transition-colors",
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
      </div>

      {/* 空状态 */}
      {chapters.length === 0 && (
        <div className="text-center py-8 text-sm text-muted-foreground">
          暂无章节
        </div>
      )}

      {/* 调试信息（可选，取消注释以启用） */}
      {/* <div className="fixed bottom-4 right-4 bg-black/80 text-white text-xs p-2 rounded">
        <div>总数: {chapters.length}</div>
        <div>可见: {startIndex}-{endIndex} ({visibleItems.length}项)</div>
        <div>滚动: {Math.round(scrollTop)}px</div>
      </div> */}
    </div>
  )
}

/**
 * 使用示例：
 * 
 * <SimpleVirtualList
 *   chapters={chapters}
 *   onChapterClick={handleClick}
 *   currentChapterId={currentId}
 *   itemHeight={40}
 *   overscan={5}
 * />
 */
