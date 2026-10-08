/**
 * FloatPanel — 通用非模态浮层抽屉（DESIGN_STANDARD.md 布局标准）
 *
 * 适用"间歇轻量"场景：从右侧工具栏唤起的浮层，覆盖在编辑区之上不推挤布局，
 * 可拖拽调整宽度（localStorage 记忆）。成员见 `lib/rightPanel.ts` 的浮层一档。
 *
 * 骨架：浮层容器（定位/阴影/边框）+ 左边缘拖拽条。
 * 头部/内容由 children 面板自持（如 ConflictPanel 的 PanelShell），或通过 header 传入。
 *
 * ⚠️ **Esc 不在这里收，由宿主统一收**（`App` 的 `useEscapeClose`）。理由：驻留面板与
 * 浮层共用同一个开关状态，两处各写一个 window 监听就变成"两处都在决定谁收这次 Esc"，
 * 而它们之间的优先级（比如上面还压着一个确认框时）必须只有一个判断处。
 * 本组件目前唯一的宿主是 `App`；将来若有第二个宿主，宿主需要自己接上这一条。
 * 也正因如此，这里**不接收 `onClose`**：收起有两个入口（Esc、再点工具栏图标），
 * 都由宿主那一侧处理；浮层内的可见 X 由内容面板自持头部时自画（如模板库）。
 */
import { useRef, useState, type ReactNode } from 'react'
import { Resizer } from '@/components/layout/Resizer'
import { cn } from '@/lib/utils'

interface FloatPanelProps {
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
  const containerRef = useRef<HTMLDivElement>(null)

  const commitWidth = (px: number) => {
    setWidth(px)
    localStorage.setItem(storageKey, String(px))
  }

  return (
    <div
      ref={containerRef}
      // 🔥 --fp-w 与 width 都写在同一个元素上：变量是唯一真源，
      // Resizer 拖动时只 setProperty，零 React 渲染；松手由 commitWidth 写回同一个值
      style={{ '--fp-w': `${width}px`, width: 'var(--fp-w)' } as React.CSSProperties}
      className={cn(
        'absolute top-0 bottom-0 right-16 z-30 flex flex-col bg-[#fafafa] dark:bg-[#0d0d0f]',
        'border-l border-line-1 shadow-appleLg animate-fade-in',
        className
      )}
    >
      {header && (
        <div className="h-12 px-4 flex items-center justify-between shrink-0 border-b border-line-1">
          {header}
        </div>
      )}
      <div className="flex-1 min-h-0">{children}</div>
      {/* 浮层左边缘的把手：右移=变窄 */}
      <Resizer
        cssVar="--fp-w"
        targetRef={containerRef}
        value={width}
        min={minWidth}
        max={maxWidth}
        defaultValue={defaultWidth}
        direction={-1}
        onCommit={commitWidth}
        label="浮层"
        className="absolute left-0 top-0 bottom-0 z-10"
      />
    </div>
  )
}
