/**
 * 视图层 · 一次拖拽会话（拖画布 / 拖节点 / 框选三种量，这里分清）
 *
 * · **一次拖动 = 一条撤销**：移动过程中走 `store.moveLiveMany`（只写视图态、不进栈、不发补丁），
 *   松手那一下才派发那一条 `setPositions`。框选之后一起拖也走这一条：五张一起挪 = **一条**撤销；
 * · **起手位置必须与画面上的一致**：没手动摆过的节点取布局算出来的那一格；
 * · **落点算坐标、不算归属**：v3 里归属（分组 / 线）不再靠"拖进哪一道"来改 ——
 *   那是"标签"操作，走右键菜单 / 单独入口。拖节点只改坐标，一件事一个手势。
 *
 * ⚠️ **落点在可编辑元素上**时这一笔不给画布，而不是按"全局编辑态"一刀切：
 *   抽屉 / 侧栏被卸载关闭时 `blur` 不保证触发，那种旗子会永久停在 `true`，整块画布都拖不动。
 * ⚠️ 指针事件比一帧密得多：移动先记进 `pendingRef`，一帧只落一次（`requestAnimationFrame`），
 *   松手那一下再把最后一笔补上。
 */
import { useCallback, useEffect, useRef, useState } from 'react'

import type { CanvasStore } from '../store/canvasStore.ts'
import type { CanvasPoint, CanvasPointMove, CanvasViewport } from '../types.ts'
import type { Layout } from '../engine/canvasLayout.ts'
import { ORIGIN_X, ORIGIN_Y } from '../engine/canvasLayout.ts'
import { beginDrag, dragTo, nodesInRect } from '../engine/dragMath.ts'
import { snapToGuides } from '../engine/alignGuides.ts'
import type { GuideLine } from '../engine/alignGuides.ts'
import { screenToWorld } from '../engine/viewportMath.ts'

interface DragSessionArgs {
  store: CanvasStore
  viewport: CanvasViewport
  layout: Layout
  boxRef: { current: HTMLDivElement | null }
  editingRef: { current: boolean }
  /** 松手那一下：这一批位置（`from` 缺省 = 它本来没有手动坐标）。 */
  onCommit: (moves: CanvasPointMove[]) => void
  /** 点了一下卡（没拖过）—— 打开那一张的编辑抽屉。 */
  onCardClick?: (id: string) => void
}

/** 框选那一块矩形（屏幕坐标，相对视口左上角）。 */
export interface MarqueeRect {
  x: number
  y: number
  width: number
  height: number
}

/** 这一笔要一起挪的那些卡：起手那一格，以及"它本来有没有手动坐标"。 */
interface Member {
  id: string
  origin: CanvasPoint
  had: boolean
}

/** 没摆过位置的节点用布局算出来的那一格（拖拽起手必须与画面上的一致）。 */
function positionOfLayout(layout: Layout, id: string): CanvasPoint {
  const node = layout.nodes.find((n) => n.id === id)
  return node ? { x: node.x, y: node.y } : { x: ORIGIN_X, y: ORIGIN_Y }
}

const CLICK_SLOP = 4
const MIN_MARQUEE = 8
/** 对齐吸附的屏幕像素阈值（换算成世界坐标时除以 scale —— 缩放不该改变手感）。 */
const SNAP_PX = 6

function rectBetween(from: CanvasPoint, to: CanvasPoint): MarqueeRect {
  return {
    x: Math.min(from.x, to.x),
    y: Math.min(from.y, to.y),
    width: Math.abs(to.x - from.x),
    height: Math.abs(to.y - from.y),
  }
}

export function useDragSession(args: DragSessionArgs) {
  const { store, viewport, layout, boxRef, editingRef, onCommit, onCardClick } = args
  const sessionRef = useRef<ReturnType<typeof beginDrag> | null>(null)
  const movedRef = useRef<CanvasPoint | null>(null)
  const membersRef = useRef<Member[]>([])
  const marqueeRef = useRef<{ from: CanvasPoint; additive: boolean } | null>(null)
  const marqueeRectRef = useRef<MarqueeRect | null>(null)
  const pendingRef = useRef<CanvasPoint | null>(null)
  const frameRef = useRef<number | null>(null)
  const [marquee, setMarquee] = useState<MarqueeRect | null>(null)
  /** 拖动中要画的对齐参考线（最多一横一竖；松手清空）。 */
  const [guides, setGuides] = useState<GuideLine[]>([])

  const localPoint = useCallback(
    (clientX: number, clientY: number): CanvasPoint => {
      const rect = boxRef.current?.getBoundingClientRect()
      return { x: clientX - (rect?.left ?? 0), y: clientY - (rect?.top ?? 0) }
    },
    [boxRef]
  )

  /**
   * 画布上除了**正文那一格**，别的字都不是让人选的。样式层 `user-select: none` 是同一件事的声明，
   * 这一道是行为层的闸（样式会被调用方覆写，行为不会）。
   */
  useEffect(() => {
    const el = boxRef.current
    if (!el) return
    const onSelectStart = (event: Event): void => {
      const target = event.target as HTMLElement | null
      if (target?.closest('input, textarea, [contenteditable="true"]')) return
      event.preventDefault()
    }
    el.addEventListener('selectstart', onSelectStart)
    return () => el.removeEventListener('selectstart', onSelectStart)
  }, [boxRef])

  useEffect(
    () => () => {
      if (frameRef.current !== null) cancelAnimationFrame(frameRef.current)
      frameRef.current = null
      pendingRef.current = null
    },
    []
  )

  const onPointerDown = useCallback(
    (event: React.PointerEvent) => {
      // 闸门看的是**这一下落在哪**，不是全局的 `editingRef`：抽屉 / 侧栏被卸载关闭时
      // `blur` 不保证触发，`editingRef` 可能永久停在 `true`，那样整块画布都拖不动（界面却看不出异样）。
      // 只有落在可编辑元素上才让路；落回画布顺手把这面旗子复位，兜住那次漏掉的 `blur`。
      const target = event.target as HTMLElement
      if (target.closest('button, input, textarea') || target.isContentEditable) return
      if (editingRef.current) editingRef.current = false
      window.getSelection()?.removeAllRanges()
      if (frameRef.current !== null) {
        cancelAnimationFrame(frameRef.current)
        frameRef.current = null
      }
      pendingRef.current = null

      const card = target.closest('[data-node]') as HTMLElement | null
      const id = card?.dataset.node
      const from = localPoint(event.clientX, event.clientY)
      movedRef.current = null
      marqueeRef.current = null
      marqueeRectRef.current = null
      setMarquee(null)
      setGuides([])
      event.currentTarget.setPointerCapture?.(event.pointerId)

      if (!id) {
        if (event.shiftKey) {
          marqueeRef.current = { from, additive: true }
          sessionRef.current = null
          return
        }
        sessionRef.current = beginDrag({ kind: 'canvas' }, from, { x: viewport.x, y: viewport.y }, viewport)
        return
      }

      const state = store.getState()
      if (event.shiftKey) {
        store.toggleSelected(id)
        sessionRef.current = null
        return
      }
      // 拖的是"选区里的一张" ⇒ 整批一起走；否则选区收成这一张
      const picked = (state.selection.includes(id) ? state.selection : [id])
      if (!state.selection.includes(id)) store.select(id)
      membersRef.current = picked.map((mid) => {
        const hand = store.positionOf(mid)
        return { id: mid, origin: hand ?? positionOfLayout(layout, mid), had: hand !== undefined }
      })
      const mine = membersRef.current.find((member) => member.id === id)!
      sessionRef.current = beginDrag({ kind: 'node', id }, from, mine.origin, viewport)
    },
    [editingRef, localPoint, store, layout, viewport]
  )

  const applyMove = useCallback(
    (to: CanvasPoint) => {
      const marqueeSession = marqueeRef.current
      if (marqueeSession) {
        const rect = rectBetween(marqueeSession.from, to)
        marqueeRectRef.current = rect
        setMarquee(rect)
        setGuides([])
        return
      }
      const session = sessionRef.current
      if (!session) return
      const target = session.target
      const at = dragTo(session, to)
      if (target.kind === 'canvas') {
        movedRef.current = at
        store.setViewport({ ...viewport, x: at.x, y: at.y })
        return
      }
      let dx = at.x - session.origin.x
      let dy = at.y - session.origin.y
      // 对齐吸附：比较的是**起手那一张**的矩形，位移原样加到整批身上（多选一起挪不散架）。
      // 吸附之后的落点要写回 `movedRef` —— 否则松手提交的是"没吸附的那个位置"，
      // 画面上卡在线上了、盘上存的却差几像素。
      const anchor = layout.nodes.find((node) => node.id === target.id)
      let nextGuides: GuideLine[] = []
      if (anchor) {
        const snap = snapToGuides(
          layout.nodes,
          membersRef.current.map((member) => member.id),
          { x: at.x, y: at.y, width: anchor.width, height: anchor.height },
          SNAP_PX / session.scale
        )
        dx += snap.dx
        dy += snap.dy
        nextGuides = snap.guides
      }
      movedRef.current = { x: session.origin.x + dx, y: session.origin.y + dy }
      const positions: Record<string, CanvasPoint> = {}
      for (const member of membersRef.current) {
        positions[member.id] = { x: member.origin.x + dx, y: member.origin.y + dy }
      }
      store.moveLiveMany(positions)
      setGuides(nextGuides)
    },
    [store, viewport, layout]
  )

  const flushMove = useCallback(() => {
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current)
      frameRef.current = null
    }
    const at = pendingRef.current
    pendingRef.current = null
    if (at) applyMove(at)
  }, [applyMove])

  const onPointerMove = useCallback(
    (event: React.PointerEvent) => {
      if (!sessionRef.current && !marqueeRef.current) return
      pendingRef.current = localPoint(event.clientX, event.clientY)
      if (frameRef.current !== null) return
      frameRef.current = requestAnimationFrame(() => {
        frameRef.current = null
        const at = pendingRef.current
        pendingRef.current = null
        if (at) applyMove(at)
      })
    },
    [applyMove, localPoint]
  )

  const onPointerUp = useCallback(
    (event: React.PointerEvent) => {
      flushMove()
      setGuides([])
      const session = sessionRef.current
      const moved = movedRef.current
      const marqueeSession = marqueeRef.current
      const rect = marqueeRectRef.current
      sessionRef.current = null
      movedRef.current = null
      marqueeRef.current = null
      marqueeRectRef.current = null
      event.currentTarget.releasePointerCapture?.(event.pointerId)

      if (marqueeSession) {
        setMarquee(null)
        if (!rect || rect.width < MIN_MARQUEE || rect.height < MIN_MARQUEE) return
        const topLeft = screenToWorld(viewport, { x: rect.x, y: rect.y })
        const bottomRight = screenToWorld(viewport, { x: rect.x + rect.width, y: rect.y + rect.height })
        const ids = nodesInRect(layout.nodes, {
          x: topLeft.x,
          y: topLeft.y,
          width: bottomRight.x - topLeft.x,
          height: bottomRight.y - topLeft.y,
        })
        const current = store.getState().selection
        store.selectMany(marqueeSession.additive ? [...current, ...ids] : ids)
        return
      }

      if (!session || !moved) return
      const dragged =
        Math.abs(moved.x - session.origin.x) > CLICK_SLOP || Math.abs(moved.y - session.origin.y) > CLICK_SLOP
      if (session.target.kind === 'canvas') {
        if (!dragged) store.select(null)
        return
      }

      const members = membersRef.current
      // 手抖那几像素已经把实时位置写进来了：还原成起手那一格，别留一条"看不见的偏移"。
      const restoreJitter = (): void => {
        store.moveLiveMany(Object.fromEntries(
          members.filter((member) => member.had).map((member) => [member.id, member.origin])
        ))
        store.dropManualPositions(members.filter((member) => !member.had).map((member) => member.id))
      }
      if (!dragged) {
        restoreJitter()
        // 点一下（不是拖）：把这一张的编辑抽屉打开。同一处判断也用 `CLICK_SLOP`，
        // 于是"手抖几个像素"既不会造出一条挪位命令，也不会因此漏掉那次点击。
        onCardClick?.(session.target.id)
        return
      }

      const dx = moved.x - session.origin.x
      const dy = moved.y - session.origin.y
      onCommit(members.map((member) => ({
        id: member.id,
        from: member.had ? member.origin : undefined,
        to: { x: member.origin.x + dx, y: member.origin.y + dy },
      })))
    },
    [flushMove, layout.nodes, onCommit, onCardClick, store, viewport]
  )

  return { onPointerDown, onPointerMove, onPointerUp, marquee, guides }
}
