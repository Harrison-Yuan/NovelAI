/**
 * 视图层 · 工具条
 *
 * 每一条读数都从 Store/布局现拿，这里不数任何东西。
 * ⚠️ 尤其**不许在这里写"已保存"** —— 那句的家是 `store.notice`。
 * 所有措辞走 `messages`；所有样式走 `styles/outline-canvas.css`。
 */
import {
  Filter,
  Grid2x2,
  Maximize2,
  Plus,
  Redo2,
  Scan,
  Search,
  Tags,
  Undo2,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import type { ReactNode } from 'react'

import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasSchema } from '../types.ts'

export type ZoomDirection = 'in' | 'out' | 'reset'

interface ToolbarProps {
  canUndo: boolean
  canRedo: boolean
  undoBlocker: string | null
  saving: boolean
  scale: number
  counts: { events: number; groups: number; threads: number }
  schema: CanvasSchema
  readOnly: boolean
  messages?: CanvasMessages
  /** 调用方加在右侧的额外读数（本项目 = 「N 条待批」）。 */
  extra?: ReactNode
  onAddEvent: () => void
  onAddGroup: () => void
  onAddThread: () => void
  onUndo: () => void
  onRedo: () => void
  onZoom: (direction: ZoomDirection) => void
  onAutoLayout: () => void
  onFitView: () => void
  /** 标签栏（分组与线那一栏）开着没有。 */
  lanesOpen: boolean
  onToggleLanes: () => void
  /** 「只看待归组的」开着没有（把已归组的淡掉）。 */
  unassignedOnly: boolean
  onToggleUnassigned: () => void
  /** 网格底纹开着没有（纯视觉，不吸附）。 */
  gridOn: boolean
  onToggleGrid: () => void
  onOpenSearch: () => void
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
      <button
        type="button"
        className={props.gridOn ? 'oc-btn oc-btn-icon oc-btn-on' : 'oc-btn oc-btn-icon'}
        title={t('toolbar.gridTitle', undefined, messages)}
        aria-pressed={props.gridOn}
        onClick={props.onToggleGrid}
      >
        <Grid2x2 className="oc-ic" />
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

      {/* 新建事件是主行动；新建分组 / 新建线是次要的（命名作者自己定）。 */}
      <button
        type="button"
        className="oc-btn oc-btn-primary"
        disabled={readOnly}
        title={t('toolbar.newSequenceTitle', { noun: schema.event.noun }, messages)}
        onClick={props.onAddEvent}
      >
        <Plus className="oc-ic-sm" />
        {t('toolbar.newSequence', { noun: schema.event.noun }, messages)}
      </button>
      <button
        type="button"
        className="oc-btn"
        disabled={readOnly}
        title={t('toolbar.newLaneTitle', { noun: schema.group.noun }, messages)}
        onClick={props.onAddGroup}
      >
        {t('toolbar.newLane', { noun: schema.group.noun }, messages)}
      </button>
      <button
        type="button"
        className="oc-btn"
        disabled={readOnly}
        title={t('toolbar.newLaneTitle', { noun: schema.thread.noun }, messages)}
        onClick={props.onAddThread}
      >
        {t('toolbar.newLane', { noun: schema.thread.noun }, messages)}
      </button>
      {/* 分组与线**没有**"全部收起"这一枚：v2 那是泳道层的动作，v3 里它们是贴在卡上的标签
          —— 收起来既省不出纵向空间，也没有任何东西可画（只剩一个把状态写进没人读的格子里的按钮）。 */}
      <button
        type="button"
        className={props.lanesOpen ? 'oc-btn oc-btn-icon oc-btn-on' : 'oc-btn oc-btn-icon'}
        title={t('toolbar.lanes', undefined, messages)}
        aria-pressed={props.lanesOpen}
        onClick={props.onToggleLanes}
      >
        <Tags className="oc-ic" />
      </button>
      {/* 查漏那枚：常驻显示（不在"还有 0 场"时消失）—— 作者要的是"我确认过没有漏挂"，
          按钮忽隐忽现会让那一次确认没有落点。 */}
      <button
        type="button"
        className={props.unassignedOnly ? 'oc-btn oc-btn-icon oc-btn-on' : 'oc-btn oc-btn-icon'}
        title={t('lanes.unassignedTitle', undefined, messages)}
        aria-pressed={props.unassignedOnly}
        onClick={props.onToggleUnassigned}
      >
        <Filter className="oc-ic" />
      </button>
      <button
        type="button"
        className="oc-btn oc-btn-icon"
        title={t('toolbar.search', undefined, messages)}
        onClick={props.onOpenSearch}
      >
        <Search className="oc-ic" />
      </button>

      <span className="oc-toolbar-right">
        <span
          title={t(
            'toolbar.counts',
            {
              sequence: counts.events,
              lane: counts.groups,
            },
            messages
          )}
        >
          {counts.events} {schema.event.unit} · {counts.groups} {schema.group.unit} ·{' '}
          {counts.threads} {schema.thread.unit}
        </span>
        {props.extra}
        {/* 落盘状态要有颜色可辨：一句"已同步"埋在灰字里，作者每次改完都得去读那三个字。
           绿 = 都写进去了，琥珀 = 正在写（`aria-live` 那份给读屏，颜色这份给眼睛）。 */}
        <span className={saving ? 'oc-sync oc-sync-busy' : 'oc-sync'} aria-live="polite">
          <i className="oc-sync-dot" />
          {saving
            ? t('toolbar.saving', undefined, messages)
            : t('toolbar.synced', undefined, messages)}
        </span>
      </span>
    </div>
  )
}
