/**
 * FloatPanel — 通用非模态浮层抽屉（DESIGN_STANDARD.md 布局标准）
 *
 * 适用"间歇轻量"场景（社交/消费类工具）：从右侧工具栏唤起的浮层，
 * 覆盖在编辑区之上不推挤布局，可拖拽调整宽度（localStorage 记忆），Esc 关闭。
 * 示例：圈子（社区）、未来的灵感（快速捕捉）、词库（即时查询）。
 *
 * 骨架：浮层容器（定位/阴影/边框）+ 左边缘拖拽条 + Escape 关闭。
 * 头部/内容由 children 面板自持（如 CommunityPanel），或通过 header 传入。
 */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Resizer } from '@/components/layout/Resizer'
import { cn } from '@/lib/utils'

interface FloatPanelProps {
  /** 关闭回调（Esc / 关闭按钮 / 宿主切换） */
  onClose: () => void
  /** 宽度记忆的 localStorage key（每个面板独立） */
  storageKey: string
  defaultWidth?: number
  minWidth?: number
  maxWidth?: number
  /** 可选头部（children 面板自身已含 header 时可省略） */
  header?: ReactNode
  className?: string
  children: ReactNode
}

export function FloatPanel({
  onClose,
  storageKey,
  defaultWidth = 480,
  minWidth = 360,
  maxWidth = 640,
  header,
  className,
  children,
}: FloatPanelProps) {
  const [width, setWidth] = useState(() => {
    const v = Number(localStorage.getItem(storageKey))
    return Number.isFinite(v) && v >= minWidth && v <= maxWidth ? v : defaultWidth
  })
  const widthRef = useRef(width)
  const containerRef = useRef<HTMLDivElement>(null)

  // Escape 关闭（非模态：点击外部不拦截，仅提供快捷键）
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  // 拖拽：鼠标右移(delta>0) → 浮层左边缘右移 → 宽度变窄
  const handleResize = (delta: number) => {
    const next = Math.min(maxWidth, Math.max(minWidth, widthRef.current - delta))
    if (containerRef.current) containerRef.current.style.width = `${next}px`
  }
  const handleResizeEnd = (delta: number) => {
    const next = Math.min(maxWidth, Math.max(minWidth, widthRef.current - delta))
    widthRef.current = next
    setWidth(next)
    localStorage.setItem(storageKey, String(next))
  }

  return (
    <div
      ref={containerRef}
      style={{ width }}
      className={cn(
        'absolute top-0 bottom-0 right-16 z-30 flex flex-col bg-[#fafafa] dark:bg-[#0d0d0f]',
        'border-l border-line-1 shadow-appleLg animate-fade-in',
        className
      )}
    >
      {header && <div className="h-12 px-4 flex items-center justify-between shrink-0 border-b border-line-1">{header}</div>}
      <div className="flex-1 min-h-0">{children}</div>
      <Resizer
        onResize={handleResize}
        onResizeEnd={handleResizeEnd}
        title="拖动调整面板宽度"
        className="absolute left-0 top-0 bottom-0 !w-1 z-10"
      />
    </div>
  )
}
