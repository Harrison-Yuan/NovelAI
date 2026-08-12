import { useRef } from 'react'
import { cn } from '@/lib/utils'

interface ResizerProps {
  /** 拖动中回调：delta 为鼠标水平位移（右移为正），每次 pointermove 同步调用。
   *  直接写目标面板 DOM style——浏览器帧末统一 reflow，无 rAF 排队延迟，毫秒级跟手 */
  onResize: (delta: number) => void
  /** 拖动结束回调：最终 delta，用于同步 React state 与持久化 */
  onResizeEnd: (delta: number) => void
  className?: string
  title?: string
}

/**
 * 横向分割条：鼠标在左右边缘拖动，调整相邻面板宽度。
 * - 🔥 原生 window pointermove/pointerup 监听：不依赖 React 合成事件委托
 *   （Electron/Chromium 下 setPointerCapture 会让合成 pointermove 丢失，导致"松开才动"）
 * - pointermove 同步写 DOM style：无 rAF 排队延迟，毫秒级跟手
 * - 松开立即 onResizeEnd 同步 state / localStorage
 * - 拖动期间锁定文本选择与光标
 */
export function Resizer({ onResize, onResizeEnd, className, title }: ResizerProps) {
  const startXRef = useRef(0)
  const lastDeltaRef = useRef(0)
  const moveHandlerRef = useRef<((e: PointerEvent) => void) | null>(null)
  const upHandlerRef = useRef<((e: PointerEvent) => void) | null>(null)

  const cleanup = () => {
    if (moveHandlerRef.current) window.removeEventListener('pointermove', moveHandlerRef.current)
    if (upHandlerRef.current) window.removeEventListener('pointerup', upHandlerRef.current)
    moveHandlerRef.current = null
    upHandlerRef.current = null
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
  }

  const handlePointerDown = (e: React.PointerEvent) => {
    e.preventDefault()
    e.stopPropagation()
    startXRef.current = e.clientX
    lastDeltaRef.current = 0

    const handleMove = (ev: PointerEvent) => {
      const delta = ev.clientX - startXRef.current
      if (delta !== lastDeltaRef.current) {
        lastDeltaRef.current = delta
        onResize(delta) // 同步写 DOM，毫秒级跟手
      }
    }
    const handleUp = () => {
      const d = lastDeltaRef.current
      if (d !== 0) {
        onResize(d) // 边缘停在最终位置
        onResizeEnd(d) // 立即同步 state → 触发渲染
      }
      cleanup()
    }

    moveHandlerRef.current = handleMove
    upHandlerRef.current = handleUp
    window.addEventListener('pointermove', handleMove)
    window.addEventListener('pointerup', handleUp)
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
  }

  return (
    <div
      onPointerDown={handlePointerDown}
      title={title}
      className={cn(
        'w-1.5 flex-shrink-0 cursor-col-resize select-none touch-none',
        'hover:bg-blue-400/40 active:bg-blue-500/50 transition-colors',
        className
      )}
    />
  )
}
