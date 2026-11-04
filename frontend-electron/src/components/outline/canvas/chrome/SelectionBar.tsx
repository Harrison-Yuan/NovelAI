/**
 * 视图层 · 选中之后那一排小动作
 *
 * 单条：删、往前挪一拍、往后挪一拍（挪位置只给队列那一列 —— 横道那张平表的顺序由拖拽换位）。
 * 多条：只报数 + 删 + 取消选择。**多选时不给挪位置**：一拍一拍地挪一批是替作者瞎猜。
 *
 * ⚠️ 删**不再要两下**（那一版是因为"撤销回不来"）：现在撤销真的成立（重建成新号 + 标签补回），
 * 所以一次点击就是最终结果，误删按 ⌘Z 退回来。
 */
import { Trash2 } from 'lucide-react'

import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

interface SelectionBarProps {
  /** 选中的那一列是哪个角色：`lane` 那一条不给挪位置。 */
  column: 'sequence' | 'lane'
  /** 选中了几条（>1 时这一排只说"选了几条"+ 删除 + 取消选择）。 */
  count: number
  /** 多选里**全是队列那一列**才给批量删（横道没有批量删这条通路）。 */
  canDeleteMany: boolean
  /** 删不还得由调用方判：撤不回来的那一类要先确认（那一道闸在根组件，不在这里）。 */
  onDelete: () => void
  onMove: (step: number) => void
  onClear: () => void
  readOnly: boolean
  messages?: CanvasMessages
}

export function SelectionBar(props: SelectionBarProps) {
  const { column, count, canDeleteMany, onDelete, onMove, onClear, readOnly, messages } = props
  if (readOnly) return null
  if (count > 1) {
    return (
      <div className="oc-selection">
        <span className="oc-selection-count">{t('selection.many', { n: count }, messages)}</span>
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
  // 删两列的后果不一样（摘标签 vs 断链），所以两句话；措辞的产地在 `messages`
  const deleteTitle = t(
    column === 'sequence' ? 'selection.deleteSequenceTitle' : 'selection.deleteLaneTitle',
    undefined,
    messages
  )
  return (
    <div className="oc-selection">
      <button type="button" className="oc-btn oc-btn-danger" onClick={onDelete} title={deleteTitle}>
        <Trash2 className="oc-ic-sm" />
        {t('selection.delete', undefined, messages)}
      </button>
      {column === 'sequence' && (
        <>
          <button
            type="button"
            className="oc-btn oc-btn-icon"
            onClick={() => onMove(-1)}
            title={t('selection.moveBack', undefined, messages)}
          >
            ←
          </button>
          <button
            type="button"
            className="oc-btn oc-btn-icon"
            onClick={() => onMove(1)}
            title={t('selection.moveForward', undefined, messages)}
          >
            →
          </button>
        </>
      )}
    </div>
  )
}
