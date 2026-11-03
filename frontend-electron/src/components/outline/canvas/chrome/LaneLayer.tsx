/**
 * 视图层 · 横道（那一条条底色带）
 *
 * 一道 = 横表里的那一条；它的名字取自调用方点名那一格（`schema.lane.headline`），
 * 组件**不许**自己猜"哪一格是它的名字"。
 * 最后那一道没有 id —— 它画的是"这些行还没挂上去"这句话，空着也得画
 * （`看不见 ≠ 不存在` 那一族）。
 */
import type { Lane } from '../engine/dragMath.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

interface LaneLayerProps {
  lanes: Lane[]
  /** 已在视野里的那些道的**下标**（裁切给的是下标，因为没归属那道没有 id）。 */
  shown: Set<number>
  /** 下标 → 这一道叫什么。没归属那一道交 `null`。 */
  nameOf: (laneId: string) => string
  messages?: CanvasMessages
  className?: string
}

export function LaneLayer(props: LaneLayerProps) {
  const { lanes, shown, nameOf, messages, className } = props
  return (
    <>
      {lanes.map((lane, index) =>
        shown.has(index) ? (
          <div
            key={lane.laneId ?? `lane-${index}`}
            className={'oc-lane' + (className ? ' ' + className : '')}
            style={{ left: lane.x, top: lane.y, width: lane.width, height: lane.height }}
          >
            <span className="oc-lane-label">
              {lane.laneId ? nameOf(lane.laneId) : t('lane.unplaced', undefined, messages)}
            </span>
          </div>
        ) : null
      )}
    </>
  )
}
