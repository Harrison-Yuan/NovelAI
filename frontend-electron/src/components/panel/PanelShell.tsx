/**
 * PanelShell — 面板统一骨架（DESIGN_STANDARD.md 布局标准 10.1）
 *
 * 所有右侧工具栏面板强制使用本组件，保证布局统一：
 * ┌ PanelHeader（标题 + 右侧操作）┐
 * ├ PanelTabs（可选分段/筛选）────┤
 * ├ PanelContent（滚动内容）─────┤
 * ├ PanelFooter（可选底部操作）───┤
 * └──────────────────────────────┘
 */
import type { ReactNode } from 'react'
import { ScrollArea } from '@/components/ui/scroll-area'
import { cn } from '@/lib/utils'

interface PanelShellProps {
  title: ReactNode
  icon?: ReactNode
  /** Header 右侧操作区（紧凑按钮，h-7） */
  actions?: ReactNode
  /** 可选：Tabs 分段/筛选区 */
  tabs?: ReactNode
  /** 可选：底部操作/输入区 */
  footer?: ReactNode
  /** 内容区容器类（覆盖默认 px-4 py-3 space-y-2，用于双栏等特殊布局） */
  contentClassName?: string
  children: ReactNode
  className?: string
}

export function PanelShell({
  title,
  icon,
  actions,
  tabs,
  footer,
  contentClassName,
  children,
  className,
}: PanelShellProps) {
  return (
    <div className={cn('h-full w-full flex flex-col bg-[#fafafa] dark:bg-[#0d0d0f]', className)}>
      {/* Header */}
      <div className="h-12 px-4 flex items-center justify-between shrink-0 border-b border-line-1">
        <h3 className="text-[13px] font-semibold text-ink-primary flex items-center gap-1.5 truncate">
          {icon && <span className="text-ink-tertiary">{icon}</span>}
          {title}
        </h3>
        {actions && <div className="flex items-center gap-1 shrink-0">{actions}</div>}
      </div>

      {/* Tabs（可选） */}
      {tabs && (
        <div className="h-9 px-4 flex items-center gap-0.5 shrink-0 border-b border-line-1 overflow-x-auto">
          {tabs}
        </div>
      )}

      {/* 内容（滚动） */}
      <ScrollArea className="flex-1 min-h-0">
        <div className={cn('px-4 py-3 space-y-2', contentClassName)}>{children}</div>
      </ScrollArea>

      {/* Footer（可选） */}
      {footer && (
        <div className="h-12 px-4 flex items-center gap-2 shrink-0 border-t border-line-1">
          {footer}
        </div>
      )}
    </div>
  )
}
