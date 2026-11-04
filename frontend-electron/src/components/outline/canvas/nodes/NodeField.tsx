/**
 * 视图层 · 一格可编辑的文本
 *
 * 这一只文件里**一个判断都没有**：格名与中文名从 props 来（产地是调用方交的那份 schema），
 * 它唯一的活是把这一格的文本显示出来，并把"作者改完了"这件事原样递回去。
 *
 * 三处做法各有理由，它们不是抄来的惯例：
 *
 * · **只在挂载时写一次初值**（`seeded`）。焦点在这一格里时，Store 的重新读数**不许**覆盖
 *   作者正在敲的那一句 —— 每帧拿数据覆写 `innerText` 会把光标弹回开头，
 *   而那在作者看来就是"我打的字自己乱了"。挂载之后这个 DOM 就是这一格的显示真相。
 * · **一次失焦 = 一条命令**。提交只发生在 `onBlur`：每敲一个字就往撤销栈塞一条，
 *   ⌘Z 会先退回到三个标点之前 —— 那 useless 到没人会用。
 * · **提交时原文与现值一样也要抹一次**。浏览器会在回车之后自己补一个空行，
 *   不抹掉的话下一次重绘就多一行（那是"写进去的和读回来的不是同一件东西"那一族，
 *   这次丢的是一个换行）。
 *
 * ⚠️ 读回来自 `engine/editableText.ts`（用 `innerText` 不用 `textContent`），那只文件是这一处
 * 唯一能信的形状；在这里另写一遍就会有一处丢换行。
 */
import { useRef } from 'react'

import { readEditable } from '../engine/editableText.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

interface NodeFieldProps {
  cellKey: string
  /** 中文名（来自 schema，不是这里拼的）。空串 = 这一格不挂牌照（横道自己那一张就是牌照）。 */
  label: string
  text: string
  collapsed: boolean
  readOnly: boolean
  /**
   * 查找命中：`'other'` = 这一格写着那几个字，`'current'` = 作者此刻停在这一处。
   * 不传就什么都不加。**高亮不许由视图层再猜一次"哪一格是标题"**（猜 = 第二个家）。
   */
  hit?: 'other' | 'current'
  messages?: CanvasMessages
  onEditStart: (editing: boolean) => void
  onCommit: (key: string, text: string) => void
}

export function NodeField(props: NodeFieldProps) {
  const { cellKey, label, text, collapsed, readOnly, hit, messages, onEditStart, onCommit } = props
  const seeded = useRef(false)

  // ⚠️ 键名只进 `data-cell`（那只 hook 用它定位某一格），**绝不进 `title`**：
  // `title` 是作者会看见的 —— 把 API 键名挂到界面上就是本仓批过好几轮的那处漏。
  const cls = ['oc-cell-text']
  if (!text) cls.push('oc-cell-blank')
  if (hit) cls.push('oc-cell-hit')
  if (hit === 'current') cls.push('oc-cell-hit-current')

  return (
    <p className="oc-cell">
      {label && <span className="oc-cell-label">{label}：</span>}
      <span
        className={cls.join(' ')}
        data-cell={cellKey}
        contentEditable={!readOnly}
        suppressContentEditableWarning
        ref={(el) => {
          if (!el || seeded.current) return
          seeded.current = true
          el.innerText = text
        }}
        onFocus={() => onEditStart(true)}
        onBlur={(event) => {
          onEditStart(false)
          const next = readEditable(event.currentTarget)
          if (next !== text) onCommit(cellKey, next)
          else event.currentTarget.innerText = text
        }}
      />
      {!text && !collapsed && <span className="oc-sr-only">{t('node.blankCell', undefined, messages)}</span>}
    </p>
  )
}
