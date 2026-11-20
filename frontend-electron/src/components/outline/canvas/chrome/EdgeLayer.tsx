/**
 * 视图层 · 因果边（画在节点**底下**的一层 SVG）
 *
 * 为什么不用 `<canvas>` 画线：画上去就点不着；为什么不用 DOM 拼线：斜的弯的要靠 transform 硬凑，
 * SVG 天生是画路径的。这层在容器**里面**：它必须吃同一个矩阵，线与节点永远对得上。
 *
 * 两种边，各说数据形状里一件真实的事：
 * · **主线**（实线 + 箭头）：`main: true` 的因果边，读者读的顺序；
 * · **支线**（虚线）：`main: false` 的分叉 / 合入边，作者规划时的因果，不是读者顺序。
 *
 * 四处这一口新长出来的东西：
 * · **边可以点**：可见那条线太细（1.4px），点不中；每条边下面垫一条 14px 的透明命中路径，
 *   指针落在它身上才算选中（`pointer-events: stroke`，而整层默认 `none`）；
 * · **选中态**加粗成强调色（作者要删的那一条必须一眼认得出）；
 * · **连线预览**：拖端口时画一条虚线，不合法时用警告色 —— 松手之前就知道成不成；
 * · **线上那一枚「＋」**（Dify `custom-edge.tsx` 的 `handleNodeAdd`）：指针扫过一条边时，
 *   它的**中点**浮出一枚圆钮，点一下就在这两场戏之间插一场新的。
 *
 * ⚠️ 颜色一律走 CSS 变量，不在这里写死。
 */
import { memo, useState } from 'react'

import type { EdgePath, LayoutNode } from '../engine/canvasLayout.ts'
import { edgeCurve } from '../engine/edgeGeometry.ts'
import type { CanvasPoint } from '../types.ts'

export interface EdgePreview {
  from: CanvasPoint
  to: CanvasPoint
  /** 这条预览对应的目标不合法（自连/重复/成环/主线冲突）。 */
  invalid: boolean
}

interface EdgeLayerProps {
  nodes: LayoutNode[]
  edges: EdgePath[]
  /** 选中的那些卡：它们的进出一条线加粗。 */
  selected: string[]
  /** 选中的那一条边（点线选中；`null` = 没选边）。 */
  selectedEdgeId?: string | null
  /** 点中一条边（命中路径那一笔）。 */
  onSelectEdge?: (id: string) => void
  /**
   * 在一条边的中间插入一张新卡（不传 = 不提供这枚按钮；只读那一档就不传）。
   * 回调拿到的是边的两端 —— "原来的因果改成经过新插的那一张"。
   */
  onInsertBetween?: (from: string, to: string) => void
  /** 那枚「＋」的悬停说明（措辞由调用方给）。 */
  insertTitle?: string
  /** 拖端口时的预览线。 */
  preview?: EdgePreview | null
  width: number
  height: number
  className?: string
}

/** 预览线（跟着指针，可能还没落到任何卡上）。 */
function previewPath(from: CanvasPoint, to: CanvasPoint): string {
  const dx = Math.max(32, Math.abs(to.x - from.x) / 2)
  return `M ${from.x} ${from.y} C ${from.x + dx} ${from.y}, ${to.x - dx} ${to.y}, ${to.x} ${to.y}`
}

export const EdgeLayer = memo(function EdgeLayer({
  nodes,
  edges,
  selected,
  selectedEdgeId,
  onSelectEdge,
  onInsertBetween,
  insertTitle,
  preview,
  width,
  height,
  className,
}: EdgeLayerProps) {
  const byId = new Map(nodes.map((node) => [node.id, node]))
  /**
   * 指针扫在哪一条边上（悬停态只活在这一层：画布根不必为"鼠标滑过一根线"重画整棵树）。
   * 进出都挂在那个 `<g>` 上，而不是命中路径上 —— 指针从线挪到「＋」时，
   * 两个都在同一个组里，`pointerleave` 不会先把它收掉（否则按钮会在指下去的一瞬间消失）。
   */
  const [hotEdgeId, setHotEdgeId] = useState<string | null>(null)
  return (
    <svg
      className={'oc-edges' + (className ? ' ' + className : '')}
      width={width}
      height={height}
      style={{ overflow: 'visible' }}
      aria-hidden="true"
    >
      <defs>
        <marker id="oc-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
          <path className="oc-edge-arrow" d="M0 0 L8 4 L0 8 z" />
        </marker>
      </defs>

      {edges.map((edge) => {
        const from = byId.get(edge.from)
        const to = byId.get(edge.to)
        if (!from || !to) return null
        const hot = selected.includes(edge.from) || selected.includes(edge.to)
        const picked = edge.id === selectedEdgeId
        const cls = edge.main ? 'oc-edge' : 'oc-edge-label'
        const curve = edgeCurve(from, to)
        const d = curve.d
        return (
          <g
            key={edge.id}
            onPointerEnter={() => setHotEdgeId(edge.id)}
            onPointerLeave={() => setHotEdgeId((current) => (current === edge.id ? null : current))}
          >
            <path
              d={d}
              className={cls + (hot ? ' oc-edge-hot' : '') + (picked ? ' oc-edge-selected' : '')}
              strokeWidth={picked ? 2.6 : hot ? 2 : edge.main ? 1.4 : 1}
              strokeDasharray={edge.main ? undefined : '4 4'}
              fill="none"
              markerEnd="url(#oc-arrow)"
            />
            {/* 命中路径：透明、加粗，只为了让 1.4px 的线能被点中（点不着 = 删不掉） */}
            {onSelectEdge && (
              <path
                d={d}
                className="oc-edge-hit"
                strokeWidth={14}
                fill="none"
                onPointerDown={(event) => {
                  // 不拦这一笔，按下线的同时会起手一次画布平移
                  event.stopPropagation()
                  onSelectEdge(edge.id)
                }}
              />
            )}
            {/* 线上那一枚「＋」：指针扫过这条线时浮在中点上（Dify `handleNodeAdd` 那一手）。
                ⚠️ **选中那条边时也留着**：只靠悬停的话，作者得一只手把指针钉在一根 1.4px 的线上、
                另一只手去点中点那枚 —— 四十岁上下用鼠标的人最容易在这一步手抖点空。
                点一下线把它选中，那枚「＋」就该稳住等他。 */}
            {onInsertBetween && (hotEdgeId === edge.id || selectedEdgeId === edge.id) && (
              <g
                className="oc-edge-add"
                transform={`translate(${curve.mid.x} ${curve.mid.y})`}
                onPointerDown={(event) => {
                  event.stopPropagation()
                  onInsertBetween(edge.from, edge.to)
                }}
              >
                {insertTitle && <title>{insertTitle}</title>}
                <circle className="oc-edge-add-hit" r={13} />
                <path className="oc-edge-add-plus" d="M -5 0 H 5 M 0 -5 V 5" />
              </g>
            )}
          </g>
        )
      })}

      {preview && (
        <path
          d={previewPath(preview.from, preview.to)}
          className={preview.invalid ? 'oc-edge-preview oc-edge-preview-bad' : 'oc-edge-preview'}
          strokeWidth={1.8}
          strokeDasharray="5 4"
          fill="none"
        />
      )}
    </svg>
  )
})
