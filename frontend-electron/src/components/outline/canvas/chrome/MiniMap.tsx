/**
 * 视图层 · 小地图（全图的缩略 + 当前可视区那个框）
 *
 * 为什么要有它：图越长，"我现在在整张图的哪儿"这件事在画布里没有任何读数 ——
 * 作者只能靠反复「适应视图」来找方向。小地图把这两件事同时画出来：全图 + 我在看哪一块。
 *
 * 三个做法：
 * · 换算全走 `engine/minimap.ts`（与世界↔屏幕那一套同理，只此一份）；
 * · **点一下就把那一点摆到屏幕正中，拖也一样**（`viewportCenteredOn`），缩放不动 ——
 *   在小地图上顺手改缩放，回来会发现整块画布"自己变了样"；
 * · 指针事件一律**不冒泡**：冒到画布上会起手一次平移/框选，于是拖小地图把整块画布也拖走。
 */
import { useRef } from 'react'

import type { LayoutNode } from '../engine/canvasLayout.ts'
import type { Size } from '../engine/viewportMath.ts'
import { worldWindow } from '../engine/viewportMath.ts'
import { miniMapView, miniPoint, viewportCenteredOn, worldAtMini } from '../engine/minimap.ts'
import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasViewport } from '../types.ts'

/** 小地图的固定版面（不随画布大小变：它是路标，不是第二块画布）。 */
const BOX: Size = { width: 176, height: 108 }

interface MiniMapProps {
  nodes: LayoutNode[]
  viewport: CanvasViewport
  /** 画布可视区尺寸（把"看的是哪儿"换算成世界矩形时要它）。 */
  size: Size
  onPan: (viewport: CanvasViewport) => void
  messages?: CanvasMessages
}

export function MiniMap({ nodes, viewport, size, onPan, messages }: MiniMapProps) {
  const draggingRef = useRef(false)
  const view = miniMapView(nodes, BOX)
  if (!nodes.length || view.scale <= 0) return null

  const viewWindow = worldWindow(viewport, size)
  const corner = miniPoint(view, viewWindow)
  /** 指针 → 世界那一点 → 视口挪过去（把这一点摆到屏幕正中）。 */
  const jump = (event: React.PointerEvent<SVGSVGElement>): void => {
    const rect = event.currentTarget.getBoundingClientRect()
    const at = worldAtMini(view, { x: event.clientX - rect.left, y: event.clientY - rect.top })
    onPan(viewportCenteredOn(viewport, at, size))
  }

  return (
    <svg
      className="oc-minimap"
      width={BOX.width}
      height={BOX.height}
      role="img"
      aria-label={t('minimap.aria', undefined, messages)}
      onPointerDown={(event) => {
        event.stopPropagation()
        event.currentTarget.setPointerCapture(event.pointerId)
        draggingRef.current = true
        jump(event)
      }}
      onPointerMove={(event) => {
        event.stopPropagation()
        if (draggingRef.current) jump(event)
      }}
      onPointerUp={(event) => {
        event.stopPropagation()
        draggingRef.current = false
        if (event.currentTarget.hasPointerCapture(event.pointerId)) {
          event.currentTarget.releasePointerCapture(event.pointerId)
        }
      }}
      onPointerCancel={() => {
        draggingRef.current = false
      }}
      onWheel={(event) => event.stopPropagation()}
      onContextMenu={(event) => {
        event.preventDefault()
        event.stopPropagation()
      }}
    >
      {nodes.map((node) => {
        const at = miniPoint(view, node)
        return (
          <rect
            key={node.id}
            className={node.main ? 'oc-mini-node oc-mini-main' : 'oc-mini-node'}
            x={at.x}
            y={at.y}
            width={node.width * view.scale}
            height={node.height * view.scale}
            rx={1.5}
          />
        )
      })}
      {/* 当前可视区：至少 4px，否则缩小之后那一圈细得看不见（"看不见 ≠ 没有"） */}
      <rect
        className="oc-mini-window"
        x={corner.x}
        y={corner.y}
        width={Math.max(4, viewWindow.width * view.scale)}
        height={Math.max(4, viewWindow.height * view.scale)}
        rx={2}
      />
    </svg>
  )
}
