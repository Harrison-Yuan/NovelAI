/**
 * 视图层 · 分组与线画出来的那一层（**包络**在卡之下，**弧线**在卡之上）
 *
 * 为什么分两层挂：
 * · 分组是"这几场是同一阶段"的一圈底 —— 它必须在卡**下面**，否则正文被盖住；
 * · 线是"这几场串起来是同一件事"的一条轨迹 —— 它必须跨过几张卡的头顶，所以在卡**上面**，
 *   并且整条只做描边、不填色，压字压得越少越好。
 *
 * 两条都是**从成员算出来的图形**（几何全在 `engine/laneMath`），这一层只负责：
 * · 把形状画出来（颜色 = 一条标签一个稳定色档，由 `--oc-tone` 那一格带着）；
 * · 把"指针落到哪一条标签上了 / 作者点了哪一条"原样递回去。
 *
 * ⚠️ 框本身**不吃指针**（`pointer-events: none`）：它盖住的是大片空白与别的卡，
 * 要是能吃，框里的卡就点不着、框外的空白也拉不出框选。能点着的只有名字那一小块
 * 和弧线下面垫的那条透明粗命中路径 —— 与因果边那一层同一个做法。
 */
import { memo } from 'react'
import type { CSSProperties } from 'react'

import type { CanvasRect } from '../engine/laneMath.ts'
import type { CanvasPoint } from '../types.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

/** 一条分组：包络 + 名字。 */
export interface LaneBandView {
  id: string
  name: string
  /** 稳定色档（`laneTone` 算出来的，视图层不配色）。 */
  tone: number
  count: number
  rect: CanvasRect
}

/** 一条线：弧线 + 名字（名字钉在线的起点上）。 */
export interface LaneArcView {
  id: string
  name: string
  tone: number
  count: number
  /** SVG path（少于两个成员 ⇒ 空串 = 这一条没线可画）。 */
  d: string
  /** 名字落在哪儿（第一个成员上方的点）。 */
  at: CanvasPoint
}

interface LaneLayerProps {
  /** 指针正压在哪一条标签上（`null` = 没有）：调用方拿它去"只看这一条的成员"。 */
  focusId: string | null
  /** 被选中的那几条标签（选区那一排的动作就冲着它们）。 */
  selectedIds: string[]
  onHover: (id: string | null) => void
  onSelect: (id: string) => void
  messages?: CanvasMessages
}

function toneStyle(tone: number): CSSProperties {
  return { '--oc-tone': `var(--oc-tone-${tone})` } as CSSProperties
}

function stateOf(id: string, focusId: string | null, selectedIds: string[]): string {
  const cls: string[] = []
  if (focusId === id) cls.push('oc-lane-hot')
  if (selectedIds.includes(id)) cls.push('oc-lane-selected')
  // 框身**只在被聚焦或被选中时才画**（`.oc-lane-drawn`）：包络是成员的外接框，
  // 作者没问这一组的时候常驻画它，等于让一堆互相覆盖的框冒充"这框里的都算"。
  if (focusId === id || selectedIds.includes(id)) cls.push('oc-lane-drawn')
  return cls.length ? ' ' + cls.join(' ') : ''
}

/**
 * 分组那一层（画在边**之下**）。
 *
 * 常驻的只有名字那一小块标签 —— 它是"我能点这一组"的入口；框身等作者问了再画。
 */
export const LaneBandLayer = memo(function LaneBandLayer({
  bands,
  focusId,
  selectedIds,
  onHover,
  onSelect,
  messages,
}: LaneLayerProps & { bands: LaneBandView[] }) {
  return (
    <div className="oc-lane-layer">
      {bands.map((band) => (
        <div
          key={band.id}
          className={'oc-lane' + stateOf(band.id, focusId, selectedIds)}
          style={toneStyle(band.tone)}
          aria-hidden="true"
        >
          {/* 只有名字那一小块吃指针：框身吃的话，框里的卡与框外的框选全废 */}
          <span
            className="oc-lane-label"
            title={t('lane.memberCount', { n: band.count }, messages)}
            onPointerEnter={() => onHover(band.id)}
            onPointerLeave={() => onHover(null)}
            onPointerDown={(event) => {
              event.stopPropagation()
              onSelect(band.id)
            }}
          >
            <i className="oc-lane-dot" />
            {band.name}
            <em className="oc-lane-count">{band.count}</em>
          </span>
        </div>
      ))}
    </div>
  )
})

/** 线那一层（画在卡**之上**：一条轨迹本来就要跨过几张卡）。 */
export const LaneArcLayer = memo(function LaneArcLayer({
  arcs,
  focusId,
  selectedIds,
  onHover,
  onSelect,
  width,
  height,
  messages,
}: LaneLayerProps & { arcs: LaneArcView[]; width: number; height: number }) {
  return (
    <svg
      className="oc-lane-arcs"
      width={width}
      height={height}
      style={{ overflow: 'visible' } as React.CSSProperties}
      aria-hidden="true"
    >
      {arcs.map((arc) => {
        if (!arc.d) return null
        const cls = 'oc-lane-arc' + stateOf(arc.id, focusId, selectedIds)
        return (
          <g key={arc.id} style={toneStyle(arc.tone)}>
            <title>{`${arc.name} · ${t('lane.memberCount', { n: arc.count }, messages)}`}</title>
            <path className={cls} d={arc.d} fill="none" />
            {/* 命中路径：弧线只有 1.6px，点不着；这一条粗的透明线负责"能选中" */}
            <path
              className="oc-lane-arc-hit"
              d={arc.d}
              strokeWidth={16}
              fill="none"
              onPointerEnter={() => onHover(arc.id)}
              onPointerLeave={() => onHover(null)}
              onPointerDown={(event) => {
                event.stopPropagation()
                onSelect(arc.id)
              }}
            />
            <text className="oc-lane-arc-label" x={arc.at.x} y={arc.at.y - 6}>
              {arc.name}
            </text>
          </g>
        )
      })}
    </svg>
  )
})
