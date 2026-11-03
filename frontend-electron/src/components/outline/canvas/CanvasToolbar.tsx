/**
 * 视图层 · 工具条
 *
 * 每一条读数都从 Store/布局现拿，这里不数任何东西：
 * "几条待批"用投影交的那一格（`pending_count`），"念不全"用后端申报的差额。
 * ⚠️ 尤其**不许在这里写"已保存"** —— 那句的家是 `store.notice`（落盘回执到了才换字），
 * 把状态写在一枚按钮的文案上，就是本仓那一族"界面演空"的又一个入口。
 */
import { Maximize2, Redo2, Trash2, Undo2, ZoomIn, ZoomOut } from 'lucide-react'

import { Button } from '@/components/ui/button'

interface ToolbarProps {
  canUndo: boolean
  canRedo: boolean
  /** 撤销做不成的那句话说在这里（title 上），⌘Z 静默失灵是最难查的一种失灵。 */
  undoBlocker: string | null
  saving: boolean
  scale: number
  counts: { events: number; volumes: number; pending: number }
  onUndo: () => void
  onRedo: () => void
  onZoom: (direction: 'in' | 'out' | 'reset') => void
  onAutoLayout: () => void
  onAddVolume: () => void
}

export function CanvasToolbar(props: ToolbarProps) {
  const { canUndo, canRedo, undoBlocker, saving, scale, counts } = props
  return (
    <div className="flex items-center gap-1 border-b border-line-1 bg-white px-2 py-1 dark:border-slate-700 dark:bg-[#1c1c1e]">
      <Button size="sm" variant="ghost" className="h-7 w-7 p-0" title="缩小" onClick={() => props.onZoom('out')}>
        <ZoomOut className="w-3.5 h-3.5" />
      </Button>
      <span className="w-12 text-center text-[11px] tabular-nums text-ink-tertiary" title="当前缩放">
        {Math.round(scale * 100)}%
      </span>
      <Button size="sm" variant="ghost" className="h-7 w-7 p-0" title="放大" onClick={() => props.onZoom('in')}>
        <ZoomIn className="w-3.5 h-3.5" />
      </Button>
      <Button
        size="sm"
        variant="ghost"
        className="h-7 px-2 text-[11px] gap-1"
        title="一键整理排版（⌘1）：把坐标交回布局算，不动内容"
        onClick={props.onAutoLayout}
      >
        <Maximize2 className="w-3 h-3" />
        整理排版
      </Button>

      <span className="mx-1 h-4 w-px bg-line-1 dark:bg-slate-700" />

      <Button
        size="sm"
        variant="ghost"
        className="h-7 w-7 p-0"
        disabled={!canUndo}
        title={undoBlocker ?? '撤销（⌘Z）'}
        onClick={props.onUndo}
      >
        <Undo2 className="w-3.5 h-3.5" />
      </Button>
      <Button
        size="sm"
        variant="ghost"
        className="h-7 w-7 p-0"
        disabled={!canRedo}
        title={undoBlocker ?? '重做（⌘⇧Z）'}
        onClick={props.onRedo}
      >
        <Redo2 className="w-3.5 h-3.5" />
      </Button>

      <span className="mx-1 h-4 w-px bg-line-1 dark:bg-slate-700" />

      <Button
        size="sm"
        variant="ghost"
        className="h-7 px-2 text-[11px] gap-1"
        title="新建一卷（⌘Enter）：卷是平表的一行，不在叙事链上"
        onClick={props.onAddVolume}
      >
        新的一卷
      </Button>

      <span className="ml-auto flex items-center gap-2 text-[11px] text-ink-tertiary">
        <span title="事件队列的条数 / 卷的平表的行数">
          {counts.events} 条 · {counts.volumes} 卷
        </span>
        {counts.pending > 0 && (
          <span className="text-warning" title="这些是 agent 建的建议，agent 自己读不到；点节点上那枚「采纳」才进上下文">
            {counts.pending} 条待批
          </span>
        )}
        <span aria-live="polite">{saving ? '正在写盘…' : '已同步'}</span>
      </span>
    </div>
  )
}

/** 选中一条之后那排小动作（删除放这儿：Delete 键的可见版本）。 */
export function SelectionActions(props: { onDelete: () => void; disabled: boolean; title: string }) {
  return (
    <Button
      size="sm"
      variant="ghost"
      className="h-7 px-2 text-[11px] gap-1 text-ink-tertiary hover:text-warning"
      disabled={props.disabled}
      title={props.title}
      onClick={props.onDelete}
    >
      <Trash2 className="w-3 h-3" />
      删掉这一条
    </Button>
  )
}
