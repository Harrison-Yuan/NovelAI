/**
 * PanelShell — 面板统一骨架（DESIGN_STANDARD.md 布局标准 10.1）
 *
 * 所有工具工作台里的详情页强制使用本组件，保证布局统一：
 * ┌ PanelHeader（标题 + 右侧操作 + 收起）┐
 * ├ PanelTabs（可选分段/筛选）────┤
 * ├ PanelContent（滚动内容）─────┤
 * ├ PanelFooter（可选底部操作）───┤
 * └──────────────────────────────┘
 *
 * **收起按钮画在这里，不接收 `onClose` 形参**：开关状态在 `toolPanel.store` 里，
 * 而"画壳的这一处"正好有它。这枚 X 收起的是**工作台**（回到编辑器）——
 * 工作台展开时详情页占着整个编辑区，"关掉这一页"就是把编辑区还给正文。
 * 以前只有大纲面板自己带了 X，别的面板只能把鼠标从面板内容一路挪回最右那条工具条、
 * 再找准同一个图标点一次 —— 收起是最高频的动作之一，它就该在手边。
 *
 * ⚠️ `onClose` 这类形参不设：可选形参会让"这个面板忘了传"变成一个静默的错
 * （表现为"就是没有 X"），而不是一处报错。
 */
import type { ReactNode } from 'react'
import { X } from 'lucide-react'

import { ScrollArea } from '@/components/ui/scroll-area'
import { Button } from '@/components/ui/button'
import { useToolPanelStore } from '@/stores/toolPanel.store'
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
  const close = useToolPanelStore((s) => s.closeWorkspace)
  return (
    <div className={cn('h-full w-full flex flex-col bg-paper-card', className)}>
      {/* Header */}
      <div className="h-12 px-4 flex items-center justify-between shrink-0 border-b border-line-1">
        <h3 className="text-[13px] font-semibold text-ink-primary flex items-center gap-1.5 truncate">
          {icon && <span className="text-ink-tertiary">{icon}</span>}
          {title}
        </h3>
        <div className="flex items-center gap-1 shrink-0">
          {actions}
          <Button
            size="sm"
            variant="ghost"
            onClick={close}
            className="h-7 w-7 p-0 text-ink-tertiary hover:text-ink-primary"
            title="收起工作台（Esc）"
          >
            <X className="w-4 h-4" />
            <span className="sr-only">收起工作台</span>
          </Button>
        </div>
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
