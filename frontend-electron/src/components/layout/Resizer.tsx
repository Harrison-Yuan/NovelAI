import { useEffect, useRef, type RefObject } from 'react'
import { cn } from '@/lib/utils'

interface ResizerProps {
  /** 宽度真源：拖动期间只写这个 CSS 变量，不触发 React 渲染 */
  cssVar: string
  /** 变量挂载的元素（布局容器或浮层自身） */
  targetRef: RefObject<HTMLElement | null>
  /** 当前宽度：同时是拖动起点、钳位基准与 aria-valuenow */
  value: number
  min: number
  max: number
  /** 双击复位的默认宽度 */
  defaultValue: number
  /** 提交（松手 / 键盘 / 双击）：由调用方写 state 与持久化 */
  onCommit: (px: number) => void
  /** +1 = 右移变宽（左栏右边的把手）；-1 = 右移变窄（右侧面板左边的把手） */
  direction?: 1 | -1
  /** 无障碍名称，如「章节列表宽度」 */
  label: string
  className?: string
}

const KEY_STEP = 10
const KEY_STEP_LARGE = 50

/**
 * 横向分割条：**某一条轨道的把手**，不是位移传感器。
 *
 * 尺寸的表示法：
 * - 宽度写在 `cssVar` 上，面板用 `width: var(--x)` 读。拖动期间只 setProperty，
 *   零 React 渲染；提交时 onCommit 写回的是同一个变量的值 —— 宽度始终只有一种表示。
 * - 钳位只在本组件内做一次（`clamp`）。调用方只声明 min/max/default，
 *   因此拖动途中与松手时不可能算出两个不同的宽度。
 *
 * 因为组件此刻知道 now/min/max，键盘与 aria 才有落点（WCAG 2.1.1 Level A）：
 * 方向键 ±10px、Shift ±50px、Home/End 到边界、双击恢复默认。
 *
 * 事件绑定用 window 级监听而非 setPointerCapture：Electron/Chromium 下
 * 后者会让 React 合成 pointermove 丢失（表现为"松开才动"）。
 */
export function Resizer({
  cssVar,
  targetRef,
  value,
  min,
  max,
  defaultValue,
  onCommit,
  direction = 1,
  label,
  className,
}: ResizerProps) {
  const moveHandlerRef = useRef<((e: PointerEvent) => void) | null>(null)
  const endHandlerRef = useRef<(() => void) | null>(null)
  const blurHandlerRef = useRef<(() => void) | null>(null)
  // 拖动中已落到 DOM 但尚未提交的宽度；null 表示当前不在拖动
  const pendingRef = useRef<number | null>(null)
  // 卸载兜底要用最新的 onCommit（它在每次 render 都是新函数）
  const commitRef = useRef(onCommit)
  commitRef.current = onCommit

  // 钳位唯一实现点
  const clamp = (px: number) => Math.min(max, Math.max(min, px))

  // 写 CSS 变量 = 改宽度。拖动与提交走同一个函数，不存在第二条路径。
  const apply = (px: number) => {
    targetRef.current?.style.setProperty(cssVar, `${px}px`)
  }

  const cleanup = () => {
    if (moveHandlerRef.current) window.removeEventListener('pointermove', moveHandlerRef.current)
    if (endHandlerRef.current) window.removeEventListener('pointerup', endHandlerRef.current)
    if (endHandlerRef.current) window.removeEventListener('pointercancel', endHandlerRef.current)
    if (blurHandlerRef.current) window.removeEventListener('blur', blurHandlerRef.current)
    moveHandlerRef.current = null
    endHandlerRef.current = null
    blurHandlerRef.current = null
    document.body.style.cursor = ''
    document.body.classList.remove('is-resizing')
  }

  // 🔥 收尾必须恰好一次：pointerup / pointercancel / blur 三路都可能到达
  //（指针移出 Electron 窗口松手时只有 blur），重复提交会多写一次 state 与 localStorage。
  const handlePointerDown = (e: React.PointerEvent) => {
    if (e.button !== 0) return
    e.preventDefault()
    e.stopPropagation()

    const startX = e.clientX
    const startValue = value

    const handleMove = (ev: PointerEvent) => {
      const next = clamp(startValue + direction * (ev.clientX - startX))
      if (next !== pendingRef.current) {
        pendingRef.current = next
        apply(next) // 只改变量，不 setState —— 拖动零渲染
      }
    }
    const handleEnd = () => {
      if (!moveHandlerRef.current) return // 已收尾，忽略后续到达的 pointerup/blur
      const pending = pendingRef.current
      pendingRef.current = null
      cleanup()
      if (pending !== null && pending !== startValue) onCommit(pending)
    }

    moveHandlerRef.current = handleMove
    endHandlerRef.current = handleEnd
    blurHandlerRef.current = handleEnd
    window.addEventListener('pointermove', handleMove)
    window.addEventListener('pointerup', handleEnd)
    window.addEventListener('pointercancel', handleEnd)
    window.addEventListener('blur', handleEnd)

    document.body.style.cursor = 'col-resize'
    // 拖动期间禁用全树 transition + 文本误选（样式定义见 index.css）
    document.body.classList.add('is-resizing')
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    const step = e.shiftKey ? KEY_STEP_LARGE : KEY_STEP
    let next: number | null = null
    if (e.key === 'ArrowLeft') next = clamp(value - direction * step)
    else if (e.key === 'ArrowRight') next = clamp(value + direction * step)
    else if (e.key === 'Home') next = min
    else if (e.key === 'End') next = max
    else return

    e.preventDefault()
    apply(next)
    onCommit(next)
  }

  // 卸载时若仍处拖动态：先提交已拖动到的宽度再收尾。
  // 否则 CSS 变量会在下一次 render 由 state 重新推导回去，面板"弹回"拖动前的宽度。
  useEffect(
    () => () => {
      const pending = pendingRef.current
      cleanup()
      if (pending !== null) commitRef.current(pending)
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  )

  return (
    <div
      role="separator"
      aria-orientation="vertical"
      aria-label={`${label}宽度`}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={value}
      aria-valuetext={`${value} 像素`}
      tabIndex={0}
      title={`拖动调整${label}，方向键微调，双击恢复默认`}
      onPointerDown={handlePointerDown}
      onDoubleClick={() => {
        apply(defaultValue)
        onCommit(defaultValue)
      }}
      onKeyDown={handleKeyDown}
      className={cn(
        // 🔥 布局上占 6px、自身完全透明，可见的 2px 细线画在内部（见下面子元素）。
        // 刻意**不**向相邻面板外扩：曾用 w-[2px] + 命中区左右各 -4px，
        // 会把透明层压进相邻面板边缘并被它截走滚轮事件。
        'group relative w-1.5 flex-shrink-0 cursor-col-resize select-none touch-none',
        'outline-none',
        className
      )}
    >
      {/* 可见分割线：2px 居中，只在 hover / 拖动 / 键盘聚焦时着色 */}
      <div
        className={cn(
          'pointer-events-none absolute inset-y-0 left-1/2 -translate-x-1/2 w-[2px]',
          'bg-transparent transition-colors',
          'group-hover:bg-blue-400/40 group-active:bg-blue-500/50',
          'group-focus-visible:bg-blue-500/60'
        )}
      />
    </div>
  )
}
