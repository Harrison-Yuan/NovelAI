/**
 * 视图层 · 选中一条之后那一排小动作
 *
 * 只有三枚：删、往前挪一拍、往后挪一拍。**挪位置只给队列那一列**——
 * 横道那张平表的顺序是调用方的事，画布不替它排（`moveNode` 那里同一条理由）。
 *
 * 只读时整排不出现：一排放三枚按不动的按钮，比不放更糟（作者会试、会困惑）。
 */
import { Trash2 } from 'lucide-react'

import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

interface SelectionBarProps {
  /** 选中的那一列是哪个角色：`lane` 那一条不给挪位置。 */
  column: 'sequence' | 'lane'
  /** 删不还得由调用方判：撤不回来的那一类要先确认（那一道闸在根组件，不在这里）。 */
  onDelete: () => void
  /** 已按下一次、还差一下：那句话必须**看得见**，静默吞掉一次删除是最坏的一种礼貌。 */
  deleteArmed?: boolean
  onMove: (step: number) => void
  readOnly: boolean
  messages?: CanvasMessages
}

export function SelectionBar(props: SelectionBarProps) {
  const { column, onDelete, deleteArmed, onMove, readOnly, messages } = props
  if (readOnly) return null
  // 删两列的后果不一样（摘标签 vs 断链），所以两句话；措辞的产地在 `messages`
  const deleteTitle = t(
    deleteArmed
      ? 'node.deleteAgainTitle'
      : column === 'sequence'
        ? 'selection.deleteSequenceTitle'
        : 'selection.deleteLaneTitle',
    undefined,
    messages
  )
  return (
    <div className="oc-selection">
      <button
        type="button"
        className={deleteArmed ? 'oc-btn oc-btn-danger oc-btn-armed' : 'oc-btn oc-btn-danger'}
        onClick={onDelete}
        title={deleteTitle}
      >
        <Trash2 className="oc-ic-sm" />
        {deleteArmed ? t('node.deleteAgain', undefined, messages) : t('selection.delete', undefined, messages)}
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
