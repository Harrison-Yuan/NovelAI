/**
 * 视图层 · 选中之后那一排小动作
 *
 * 单条：删。多条：报数 + 排整齐（对齐 / 等距）+ 删 + 取消选择。
 * ⚠️ v3 没有"挪位置"了：叙事顺序由因果边决定，换序是边操作（不在这一排）。
 *
 * 「排整齐」只影响**画布上的坐标**（展示层投影），不改内容 —— 它就是"把这几张摆成一条线"，
 * 一批位置 = 一条撤销（与拖一张卡同一件事）。
 */
import {
  AlignCenterHorizontal, AlignCenterVertical, AlignEndHorizontal, AlignEndVertical,
  AlignHorizontalSpaceAround, AlignStartHorizontal, AlignStartVertical, AlignVerticalSpaceAround, Trash2,
} from 'lucide-react'

import type { AlignMode, DistributeAxis } from '../engine/arrangeNodes.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasColumn } from '../types.ts'

interface SelectionBarProps {
  column: CanvasColumn
  count: number
  /** 多选里**全是事件**才给批量删。 */
  canDeleteMany: boolean
  onDelete: () => void
  onClear: () => void
  /** 多选时「排整齐」那六枚（不传 = 那一组不画，只读与单条都属于这一档）。 */
  onAlign?: (mode: AlignMode) => void
  /** 等距那两枚（少于三张时没有"中间"可谈，调用方不传）。 */
  onDistribute?: (axis: DistributeAxis) => void
  readOnly: boolean
  messages?: CanvasMessages
}

const ALIGN_BUTTONS: Array<{ mode: AlignMode; key: Parameters<typeof t>[0]; Icon: typeof AlignStartVertical }> = [
  { mode: 'left', key: 'arrange.alignLeft', Icon: AlignStartVertical },
  { mode: 'centerX', key: 'arrange.alignCenterX', Icon: AlignCenterVertical },
  { mode: 'right', key: 'arrange.alignRight', Icon: AlignEndVertical },
  { mode: 'top', key: 'arrange.alignTop', Icon: AlignStartHorizontal },
  { mode: 'middleY', key: 'arrange.alignMiddleY', Icon: AlignCenterHorizontal },
  { mode: 'bottom', key: 'arrange.alignBottom', Icon: AlignEndHorizontal },
]

export function SelectionBar(props: SelectionBarProps) {
  const { column, count, canDeleteMany, onDelete, onClear, onAlign, onDistribute, readOnly, messages } = props
  if (readOnly) return null
  if (count > 1) {
    return (
      <div className="oc-selection">
        <span className="oc-selection-count">{t('selection.many', { n: count }, messages)}</span>
        {onAlign && (
          <div className="oc-selection-group" role="group" aria-label={t('selection.arrange', undefined, messages)}>
            {ALIGN_BUTTONS.map(({ mode, key, Icon }) => (
              <button
                key={mode}
                type="button"
                className="oc-btn oc-btn-icon"
                title={t(key, undefined, messages)}
                aria-label={t(key, undefined, messages)}
                onClick={() => onAlign(mode)}
              >
                <Icon className="oc-ic-sm" />
              </button>
            ))}
            {onDistribute && (
              <>
                <button
                  type="button"
                  className="oc-btn oc-btn-icon"
                  title={t('arrange.distributeX', undefined, messages)}
                  aria-label={t('arrange.distributeX', undefined, messages)}
                  onClick={() => onDistribute('x')}
                >
                  <AlignHorizontalSpaceAround className="oc-ic-sm" />
                </button>
                <button
                  type="button"
                  className="oc-btn oc-btn-icon"
                  title={t('arrange.distributeY', undefined, messages)}
                  aria-label={t('arrange.distributeY', undefined, messages)}
                  onClick={() => onDistribute('y')}
                >
                  <AlignVerticalSpaceAround className="oc-ic-sm" />
                </button>
              </>
            )}
          </div>
        )}
        {canDeleteMany && (
          <button
            type="button"
            className="oc-btn oc-btn-danger"
            onClick={onDelete}
            title={t('selection.deleteManyTitle', { n: count }, messages)}
          >
            <Trash2 className="oc-ic-sm" />
            {t('selection.deleteMany', { n: count }, messages)}
          </button>
        )}
        <button type="button" className="oc-btn" onClick={onClear} title={t('selection.clear', undefined, messages)}>
          {t('selection.clear', undefined, messages)}
        </button>
      </div>
    )
  }
  const deleteTitle = t(
    column === 'event' ? 'selection.deleteSequenceTitle' : 'selection.deleteLaneTitle',
    undefined,
    messages
  )
  return (
    <div className="oc-selection">
      <button type="button" className="oc-btn oc-btn-danger" onClick={onDelete} title={deleteTitle}>
        <Trash2 className="oc-ic-sm" />
        {t('selection.delete', undefined, messages)}
      </button>
    </div>
  )
}
