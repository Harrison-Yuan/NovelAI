import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'

interface VirtualListProps<T> {
  /** 数据列表 */
  items: T[]
  /** 每项固定高度（px） */
  itemHeight: number
  /** 缓冲区项数（上下各多渲染 N 项，防滚动白屏） */
  overscan?: number
  /** 渲染单项（由调用方决定内容与高度填充） */
  renderItem: (item: T, index: number) => React.ReactNode
  /** 初始/切换时滚动定位到的项索引（如当前章节） */
  scrollToIndex?: number
  className?: string
  emptyText?: string
}

/**
 * 通用虚拟滚动列表：只渲染可视区 + 缓冲区，DOM 数量恒定。
 * - 适合固定高度列表项（章节列表等），10,000+ 项流畅
 * - 根治"拖动分割条时全量列表每帧 reflow"的性能问题
 * - ResizeObserver 自适应容器高度，layoutEffect 定位当前项
 */
export function VirtualList<T>({
  items,
  itemHeight,
  overscan = 6,
  renderItem,
  scrollToIndex,
  className,
  emptyText = '暂无数据',
}: VirtualListProps<T>) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [scrollTop, setScrollTop] = useState(0)
  const [containerHeight, setContainerHeight] = useState(0)

  // 可见范围（首屏 + 缓冲区）
  const startIndex = Math.max(0, Math.floor(scrollTop / itemHeight) - overscan)
  const endIndex = Math.min(
    items.length - 1,
    Math.ceil((scrollTop + containerHeight) / itemHeight) + overscan
  )
  const visible = items.slice(startIndex, endIndex + 1)

  const handleScroll = useCallback((e: React.UIEvent<HTMLDivElement>) => {
    setScrollTop(e.currentTarget.scrollTop)
  }, [])

  // 容器高度自适应
  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        setContainerHeight(entry.contentRect.height)
      }
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  // 定位到指定项（章节切换 / 首次加载）
  useLayoutEffect(() => {
    const el = containerRef.current
    if (!el || scrollToIndex == null || scrollToIndex < 0) return
    const target = Math.max(0, scrollToIndex * itemHeight - containerHeight / 2 + itemHeight / 2)
    if (Math.abs(el.scrollTop - target) > 4) {
      el.scrollTop = target
      // 🔥 程序化滚动不触发 scroll 事件，必须同步 state，
      // 否则可见范围不重算 → 目标项（如新章节）所在区域不渲染、无法选中
      setScrollTop(target)
    }
  }, [scrollToIndex, itemHeight, containerHeight])

  return (
    <div
      ref={containerRef}
      onScroll={handleScroll}
      className={cn('overflow-y-auto h-full', className)}
    >
      {items.length === 0 ? (
        <div className="text-center py-8 text-sm text-muted-foreground">{emptyText}</div>
      ) : (
        <div style={{ height: items.length * itemHeight, position: 'relative' }}>
          <div style={{ transform: `translateY(${startIndex * itemHeight}px)` }}>
            {visible.map((item, i) => (
              <div key={startIndex + i} style={{ height: itemHeight }}>
                {renderItem(item, startIndex + i)}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
