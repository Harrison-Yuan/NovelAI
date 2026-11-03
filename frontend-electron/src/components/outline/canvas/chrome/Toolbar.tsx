/**
 * 视图层 · 工具条
 *
 * 每一条读数都从 Store/布局现拿，这里不数任何东西。
 * ⚠️ 尤其**不许在这里写"已保存"** —— 那句的家是 `store.notice`（落盘回执到了才换字），
 * 把状态写在一枚按钮的文案上，就是"界面演空"的又一个入口。
 *
 * 所有措辞走 `messages`；所有样式走 `styles/outline-canvas.css` 里那套 `.oc-*` 类
 * （组件不依赖任何外部样式框架，也不依赖调用方的 token）。
 */
import { Maximize2, Redo2, Undo2, ZoomIn, ZoomOut } from 'lucide-react'
import type { ReactNode } from 'react'

import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasSchema } from '../types.ts'

export type ZoomDirection = 'in' | 'out' | 'reset'

interface ToolbarProps {
  canUndo: boolean
  canRedo: boolean
  /** 撤销做不成的那句话说在这里（title 上），⌘Z 静默失灵是最难查的一种失灵。 */
  undoBlocker: string | null
  saving: boolean
  scale: number
  counts: { sequence: number; lane: number }
  /** 那两列叫什么、量词是什么 —— 措辞的材料，产地在调用方那份 schema。 */
  schema: CanvasSchema
  readOnly: boolean
  messages?: CanvasMessages
  /** 调用方加在右侧的额外读数（本项目 = 「N 条待批」）。 */
  extra?: ReactNode
  onUndo: () => void
  onRedo: () => void
  onZoom: (direction: ZoomDirection) => void
  onAutoLayout: () => void
  onAddLane: () => void
}

export function Toolbar(props: ToolbarProps) {
  const { canUndo, canRedo, undoBlocker, saving, scale, counts, schema, readOnly, messages } = props
  return (
    <div className="oc-toolbar">
      <button
        type="button"
        className="oc-btn oc-btn-icon"
        title={t('toolbar.zoomOut', undefined, messages)}
        onClick={() => props.onZoom('out')}
      >
        <ZoomOut className="oc-ic" />
      </button>
      <span className="oc-scale" title={t('toolbar.scale', undefined, messages)}>
        {Math.round(scale * 100)}%
      </span>
      <button
        type="button"
        className="oc-btn oc-btn-icon"
        title={t('toolbar.zoomIn', undefined, messages)}
        onClick={() => props.onZoom('in')}
      >
        <ZoomIn className="oc-ic" />
      </button>
      <button
        type="button"
        className="oc-btn"
        title={t('toolbar.autoLayoutTitle', undefined, messages)}
        onClick={props.onAutoLayout}
      >
        <Maximize2 className="oc-ic-sm" />
        {t('toolbar.autoLayout', undefined, messages)}
      </button>

      <span className="oc-divider" />

      <button
        type="button"
        className="oc-btn oc-btn-icon"
        disabled={!canUndo}
        title={undoBlocker ?? t('toolbar.undo', undefined, messages)}
        onClick={props.onUndo}
      >
        <Undo2 className="oc-ic" />
      </button>
      <button
        type="button"
        className="oc-btn oc-btn-icon"
        disabled={!canRedo}
        title={undoBlocker ?? t('toolbar.redo', undefined, messages)}
        onClick={props.onRedo}
      >
        <Redo2 className="oc-ic" />
      </button>

      <span className="oc-divider" />

      <button
        type="button"
        className="oc-btn"
        disabled={readOnly}
        title={t('toolbar.newLaneTitle', { noun: schema.lane.noun }, messages)}
        onClick={props.onAddLane}
      >
        {t('toolbar.newLane', { noun: schema.lane.noun }, messages)}
      </button>

      {/* 读数那句的材料全在 schema 与 messages 里：组件不许把「条」「卷」写死在这儿 */}
      <span className="oc-toolbar-right">
        <span
          title={t('toolbar.counts', { sequence: counts.sequence, lane: counts.lane }, messages)}
        >
          {counts.sequence} {schema.sequence.unit} · {counts.lane} {schema.lane.unit}
        </span>
        {props.extra}
        <span aria-live="polite">
          {saving
            ? t('toolbar.saving', undefined, messages)
            : t('toolbar.synced', undefined, messages)}
        </span>
      </span>
    </div>
  )
}
