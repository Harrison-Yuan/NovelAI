/**
 * 视图层 · 横道（那一条条底色带）
 *
 * 一道 = 横表里的那一条；它的名字取自调用方点名那一格（`schema.lane.headline`），
 * 组件**不许**自己猜"哪一格是它的名字"。
 * 最后那一道没有 id —— 它画的是"这些行还没挂上去"这句话，空着也得画
 * （`看不见 ≠ 不存在` 那一族）。
 *
 * 两件这一口新长的事：
 * · **收起的那一道**：带子矮、里面那些行不画，而条数写在这里（`{n} {unit}（已收起）`）——
 *   折起来之后一声不响地少掉十几条，比不折更糟；
 * · **拖卷卡时的落点**：那一条带子高亮（`dropAt`），作者松手前就知道它会排到第几道。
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
  /** 那一道的量词（收起时那句"还有几条"要用它；产地在调用方那份 schema）。 */
  unit: string
  /** 拖卷卡时松手会落在第几道（`null` = 没在拖卷卡）。 */
  dropAt?: number | null
  messages?: CanvasMessages
  className?: string
}

export function LaneLayer(props: LaneLayerProps) {
  const { lanes, shown, nameOf, unit, dropAt, messages, className } = props
  return (
    <>
      {lanes.map((lane, index) => {
        if (!shown.has(index)) return null
        const cls = ['oc-lane']
        if (lane.collapsed) cls.push('oc-lane-collapsed')
        if (dropAt === index) cls.push('oc-lane-drop')
        if (className) cls.push(className)
        return (
          <div
            key={lane.laneId ?? `lane-${index}`}
            className={cls.join(' ')}
            style={{ left: lane.x, top: lane.y, width: lane.width, height: lane.height }}
          >
            <span className="oc-lane-label">
              {lane.laneId ? nameOf(lane.laneId) : t('lane.unplaced', undefined, messages)}
              {lane.collapsed && lane.laneId && (
                <> · {t('lane.collapsedCount', { n: lane.count ?? 0, unit }, messages)}</>
              )}
            </span>
          </div>
        )
      })}
    </>
  )
}
