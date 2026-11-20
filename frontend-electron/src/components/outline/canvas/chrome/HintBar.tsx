/**
 * 视图层 · 底那两条说明
 *
 * 左边那句是**键位图例**（措辞在 `messages`，本项目可覆盖成自己的说法）。
 * 右边那句说的是"这一帧画了多少个 DOM"，**不是**存储里有多少条 ——
 * 看不见 ≠ 不存在，这两件事必须分开说，不然裁切一开，作者以为内容少了一半。
 */
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

interface HintBarProps {
  /** 这一帧真画出来的节点数（裁切之后）。 */
  drawn: number
  /** 全量节点数（裁切之前）。 */
  total: number
  /** 可视区那块世界矩形的宽高。 */
  window: { width: number; height: number }
  messages?: CanvasMessages
  className?: string
}

export function HintBar(props: HintBarProps) {
  const { drawn, total, window: rect, messages, className } = props
  return (
    <div className={'oc-hint' + (className ? ' ' + className : '')}>
      <span>{t('hint.shortcuts', undefined, messages)}</span>
      <span className="oc-hint-count">
        {t(
          'hint.culled',
          {
            shown: drawn,
            total,
            width: Math.round(rect.width),
            height: Math.round(rect.height),
          },
          messages
        )}
      </span>
    </div>
  )
}
