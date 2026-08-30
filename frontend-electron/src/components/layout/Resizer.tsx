import { useEffect, useRef } from 'react'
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
  const cancelHandlerRef = useRef<((e: PointerEvent) => void) | null>(null)
  const blurHandlerRef = useRef<(() => void) | null>(null)

  const cleanup = () => {
    if (moveHandlerRef.current) window.removeEventListener('pointermove', moveHandlerRef.current)
    if (upHandlerRef.current) window.removeEventListener('pointerup', upHandlerRef.current)
    if (cancelHandlerRef.current) window.removeEventListener('pointercancel', cancelHandlerRef.current)
    if (blurHandlerRef.current) window.removeEventListener('blur', blurHandlerRef.current)
    moveHandlerRef.current = null
    upHandlerRef.current = null
    cancelHandlerRef.current = null
    blurHandlerRef.current = null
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
    // 🔥 拖动收尾必须无条件触发 onResizeEnd：
    // 旧实现 `if (d !== 0)` 在 delta 归零时跳过收尾，且只监听 pointerup——
    // 鼠标移出 Electron 窗口松开时 window 收不到 pointerup，
    // 两种路径都会让 App.freezeMain 的冻结样式永久残留
    // （main 锁 pointer-events:none、.ProseMirror 锁固定宽度 → 编辑区无法滚动/交互）。
    const handleEnd = () => {
      const d = lastDeltaRef.current
      onResize(d) // 边缘停在最终位置
      onResizeEnd(d) // 无条件同步 state → 触发渲染与 unfreeze
      cleanup()
    }

    moveHandlerRef.current = handleMove
    upHandlerRef.current = handleEnd
    cancelHandlerRef.current = handleEnd
    // 🔥 窗口失焦兜底：指针移出窗口后松开不产生 pointerup，blur 是最后收尾机会
    blurHandlerRef.current = handleEnd
    window.addEventListener('pointermove', handleMove)
    window.addEventListener('pointerup', handleEnd)
    window.addEventListener('pointercancel', handleEnd)
    window.addEventListener('blur', handleEnd)
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
  }

  // 🔥 组件卸载时若仍处于拖动状态，同步收尾（防 window 监听泄漏 + 冻结样式残留）
  useEffect(() => {
    return () => {
      if (moveHandlerRef.current) {
        const d = lastDeltaRef.current
        onResize(d)
        onResizeEnd(d)
        cleanup()
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div
      onPointerDown={handlePointerDown}
      title={title}
      className={cn(
        // 🔥 可见分割线只占 2px：布局上不再吃掉面板宽度。
        'relative z-10 w-[2px] flex-shrink-0 cursor-col-resize select-none touch-none',
        'hover:bg-blue-400/40 active:bg-blue-500/50 transition-colors',
        className
      )}
    >
      {/* 🔥 命中区左右各外扩 4px（合计 10px）：2px 的条靠鼠标精确压上去太难，
          指针落在子元素上同样会冒泡到外层，hover:/active: 也照常生效。
          该层透明，不改变任何视觉。 */}
      <div className="absolute inset-y-0 -left-[4px] -right-[4px]" />
    </div>
  )
}
