/**
 * 视图层 · 一次拖拽会话（拖画布 / 拖节点是两种量，这里分清）
 *
 * 三条要紧的做法都在这一只文件里，它们各有理由：
 *
 * · **一次拖动 = 一条撤销**：移动过程中走 `store.moveLive`（只写视图态、不进栈、不发补丁），
 *   松手那一下才派发那一条 `setPosition`。每帧派发一条的话，⌘Z 要按一分钟才退得掉一次拖动；
 * · **起手位置必须与画面上的一致**：没手动摆过的节点取布局算出来的那一格，
 *   从 `0,0` 起手会让节点在按下的那一帧跳一下；
 * · **落点算归属、不算父子**：拖进哪一道 = 给这一行多挂一个标签（数据里没有 `parent` 这个键）。
 *   命中判据用**布局矩形**而不是 DOM —— 视口外的节点根本没渲染，而归属必须照样能算。
 *
 * ⚠️ 正在打字时这一笔**不给画布**：那一下是给输入框的（选词、光标），
 * 抢走它作者的中文输入法就废了。
 */
import { useCallback, useRef } from 'react'

import type { CanvasStore } from '../store/canvasStore.ts'
import type { CanvasPoint, CanvasViewport } from '../types.ts'
import type { Layout } from '../engine/canvasLayout.ts'
import { ORIGIN_X, ORIGIN_Y } from '../engine/canvasLayout.ts'
import { beginDrag, dragTo, laneHit } from '../engine/dragMath.ts'
import type { DragTarget } from '../engine/dragMath.ts'

interface DragSessionArgs {
  store: CanvasStore
  viewport: CanvasViewport
  layout: Layout
  boxRef: { current: HTMLDivElement | null }
  /** 焦点在不在某一格里（在 ⇒ 这一笔不给画布）。 */
  editingRef: { current: boolean }
  /** 松手那一下：落点的位置（`undefined` = 这一笔没真的挪过东西，什么命令都不该造）。 */
  onCommit: (id: string, from: CanvasPoint | undefined, to: CanvasPoint) => void
  /** 落进了一道横道：交回去的是**换好之后那一串**标签（不是那一道自己）。 */
  onLaneHit: (id: string, laneIds: string[]) => void
}

/** 没摆过位置的节点用布局算出来的那一格（拖拽起手必须与画面上的一致）。 */
function positionOfLayout(layout: Layout, id: string): CanvasPoint {
  const node = layout.nodes.find((n) => n.id === id)
  return node ? { x: node.x, y: node.y } : { x: ORIGIN_X, y: ORIGIN_Y }
}

/**
 * 一次"点"与一次"拖"之间那几步像素。
 * 没有它，手抖 1 个像素就既改了位置又算点了 —— 前者多出一条撤销（⌘Z 得先撤一次没发生过的挪动），
 * 后者该取消的选区没取消。单位按目标那一支自己算（拖画布是屏幕像素、拖节点是画布坐标），
 * 这是个**手感阈值**而不是几何量，所以不随 `scale` 折算。
 */
const CLICK_SLOP = 4

export function useDragSession(args: DragSessionArgs) {
  const { store, viewport, layout, boxRef, editingRef, onCommit, onLaneHit } = args
  const sessionRef = useRef<ReturnType<typeof beginDrag> | null>(null)
  const movedRef = useRef<CanvasPoint | null>(null)

  const localPoint = useCallback(
    (clientX: number, clientY: number): CanvasPoint => {
      const rect = boxRef.current?.getBoundingClientRect()
      return { x: clientX - (rect?.left ?? 0), y: clientY - (rect?.top ?? 0) }
    },
    [boxRef]
  )

  const onPointerDown = useCallback(
    (event: React.PointerEvent) => {
      if (editingRef.current) return
      const card = (event.target as HTMLElement).closest('[data-node]') as HTMLElement | null
      const id = card?.dataset.node
      const from = localPoint(event.clientX, event.clientY)
      const target: DragTarget = id ? { kind: 'node', id } : { kind: 'canvas' }
      if (target.kind === 'node') {
        store.select(target.id)
        const origin = store.positionOf(target.id) ?? positionOfLayout(layout, target.id)
        sessionRef.current = beginDrag(target, from, origin, viewport)
      } else {
        sessionRef.current = beginDrag(target, from, { x: viewport.x, y: viewport.y }, viewport)
      }
      movedRef.current = null
      event.currentTarget.setPointerCapture?.(event.pointerId)
    },
    [editingRef, localPoint, store, layout, viewport]
  )

  const onPointerMove = useCallback(
    (event: React.PointerEvent) => {
      const session = sessionRef.current
      if (!session) return
      const to = dragTo(session, localPoint(event.clientX, event.clientY))
      movedRef.current = to
      if (session.target.kind === 'canvas') store.setViewport({ ...viewport, x: to.x, y: to.y })
      else store.moveLive(session.target.id, to)
    },
    [localPoint, store, viewport]
  )

  const onPointerUp = useCallback(
    (event: React.PointerEvent) => {
      const session = sessionRef.current
      const moved = movedRef.current
      sessionRef.current = null
      movedRef.current = null
      event.currentTarget.releasePointerCapture?.(event.pointerId)
      if (!session || !moved) return
      // 手抖那几像素不算"拖过"：一次点击不该造出一条"挪位置"的撤销（作者会莫名其妙多按一次 ⌘Z）
      const dragged =
        Math.abs(moved.x - session.origin.x) > CLICK_SLOP || Math.abs(moved.y - session.origin.y) > CLICK_SLOP
      if (session.target.kind === 'canvas') {
        // 点空白 = 取消选区。这一条与"看不见 ≠ 不存在"是同一族：选着一条再去点别处，
        // 那排浮在右上角的动作还留着，作者会以为它指的是他刚点的那片空白。
        if (!dragged) store.select(null)
        return
      }
      if (!dragged) return
      // 视角不进撤销栈（理由见 `canvasCommands.ts` 末尾那一段）
      const id = session.target.id
      onCommit(id, session.origin, moved)
      // 落点算归属：拖进哪一道 = 给这一行多挂一个标签（已经在的那些原样带上）
      //
      // ⚠️ **只有队列那一列有归属**。少了 `columnOf === 'sequence'` 这一道，拖一张**横道卡自己**
      // 也会落进这里：它的 `laneIds` 是空数组 ⇒ `!includes(hit)` 恒真 ⇒ 发出
      // `{collection:'events', entry_id:'vol_001', fields:{in_volumes:[…]}}`，后端在 events 里
      // 找不到 `vol_001`，作者看到的是「events 里没有 id 为「vol_001」的那一条」而画布上刚被拖的是**卷**。
      // 归属是"行挂在横道上"，横道不挂横道 —— 这是数据形状的事实，不是可选的校验。
      const node = store.columnOf(id) === 'sequence' ? store.nodeById(id) : undefined
      const hit = laneHit(layout.lanes, moved)
      if (hit && node && !node.laneIds.includes(hit)) onLaneHit(id, [...node.laneIds, hit])
    },
    [layout.lanes, onCommit, onLaneHit, store]
  )

  return { onPointerDown, onPointerMove, onPointerUp }
}
