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
import { Maximize2, Plus, Redo2, Scan, Search, Undo2, ZoomIn, ZoomOut } from 'lucide-react'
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
  /** 鼠标那一枚「新建」与键盘 `Tab` 用的是**同一只**回调（新建之后的滚动与进编辑才只有一份规矩）。 */
  onAddSequence: () => void
  onUndo: () => void
  onRedo: () => void
  onZoom: (direction: ZoomDirection) => void
  onAutoLayout: () => void
  /** 适应视图（⌘2）：把所有内容装进这一屏。 */
  onFitView: () => void
  onAddLane: () => void
  onOpenSearch: () => void
  /** 这一列所有的横道是不是都收起着（决定那枚按钮说"全部收起"还是"全部展开"）。 */
  allLanesCollapsed: boolean
  onToggleCollapseAll: () => void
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
      <button
        type="button"
        className="oc-btn"
        title={t('toolbar.fitViewTitle', undefined, messages)}
        onClick={props.onFitView}
      >
        <Scan className="oc-ic-sm" />
        {t('toolbar.fitView', undefined, messages)}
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

      {/* 「新建一条」是 Tab 的那同一件事的鼠标版本（同一只回调）；「按内容找」只读也照常能用 */}
      <button
        type="button"
        className="oc-btn oc-btn-primary"
        disabled={readOnly}
        title={t('toolbar.newSequenceTitle', { noun: schema.sequence.noun }, messages)}
        onClick={props.onAddSequence}
      >
        <Plus className="oc-ic-sm" />
        {t('toolbar.newSequence', { noun: schema.sequence.noun }, messages)}
      </button>
      <button
        type="button"
        className="oc-btn"
        disabled={readOnly}
        title={t('toolbar.newLaneTitle', { noun: schema.lane.noun }, messages)}
        onClick={props.onAddLane}
      >
        {t('toolbar.newLane', { noun: schema.lane.noun }, messages)}
      </button>
      {/* 一条横道都没有时不画它：一枚按下去什么都不发生的按钮比不画更糟 */}
      {counts.lane > 0 && (
        <button
          type="button"
          className="oc-btn"
          title={t('toolbar.collapseAllTitle', undefined, messages)}
          onClick={props.onToggleCollapseAll}
        >
          {props.allLanesCollapsed
            ? t('toolbar.expandAll', undefined, messages)
            : t('toolbar.collapseAll', undefined, messages)}
        </button>
      )}
      <button
        type="button"
        className="oc-btn oc-btn-icon"
        title={t('toolbar.search', undefined, messages)}
        onClick={props.onOpenSearch}
      >
        <Search className="oc-ic" />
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
