/**
 * 视图层 · 一次拖拽会话（拖画布 / 拖节点 / 框选 / 卷换序是四种量，这里分清）
 *
 * 四件事各自有一条理由：
 *
 * · **一次拖动 = 一条撤销**：移动过程中走 `store.moveLiveMany`（只写视图态、不进栈、不发补丁），
 *   松手那一下才派发那一条 `setPositions`。每帧派发一条的话，⌘Z 要按一分钟才退得掉一次拖动。
 *   框选之后一起拖也走这一条：五张一起挪 = **一条**撤销，不是五条；
 * · **起手位置必须与画面上的一致**：没手动摆过的节点取布局算出来的那一格，
 *   从 `0,0` 起手会让节点在按下的那一帧跳一下；
 * · **落点算归属、不算父子**：拖进哪一道 = 给这一行多挂一个标签（数据里没有 `parent` 这个键）。
 *   落进「没归属」那一道 = 从所有横道里摘掉（归属要能减，否则作者只能删掉整卷）。
 *   命中判据用**布局矩形**而不是 DOM —— 视口外的节点根本没渲染，而归属必须照样能算；
 * · **卷卡上下拖 = 换它排第几道**：它没有"自由摆"这件事（布局里那道的 y 由平表顺序决定），
 *   所以松手时只认落点落在哪两道之间，然后把那次临时的坐标丢掉。
 *
 * ⚠️ 正在打字时这一笔**不给画布**：那一下是给输入框的（选词、光标），
 * 抢走它作者的中文输入法就废了。
 *
 * ⚠️ 指针事件比一帧密得多（高回报率鼠标一秒几百次）：每一笔都改状态就是每一笔都重绘，
 * 拖起来会一顿一顿的。所以移动先记进 `pendingRef`，一帧只落一次（`requestAnimationFrame`），
 * 松手那一下再把最后一笔补上 —— 少了那一次补，落点会差最后一小段，正好是松手的那一格。
 */
import { useCallback, useEffect, useRef, useState } from 'react'

import type { CanvasStore } from '../store/canvasStore.ts'
import type { CanvasPoint, CanvasPointMove, CanvasViewport } from '../types.ts'
import type { Layout } from '../engine/canvasLayout.ts'
import { ORIGIN_X, ORIGIN_Y } from '../engine/canvasLayout.ts'
import { beginDrag, dragTo, hitNode, laneDropIndex, laneHit, nodesInRect } from '../engine/dragMath.ts'
import { screenToWorld } from '../engine/viewportMath.ts'

interface DragSessionArgs {
  store: CanvasStore
  viewport: CanvasViewport
  layout: Layout
  boxRef: { current: HTMLDivElement | null }
  /** 焦点在不在某一格里（在 ⇒ 这一笔不给画布）。 */
  editingRef: { current: boolean }
  /** 松手那一下：这一批位置（`from` 缺省 = 它本来没有手动坐标）。 */
  onCommit: (moves: CanvasPointMove[]) => void
  /** 落进了一道横道：交回去的是**换好之后那一串**标签（空数组 = 从所有横道摘掉）。 */
  onLaneHit: (id: string, laneIds: string[]) => void
  /** 一批行一起落进同一道（框选之后拖一次）。 */
  onLaneHitMany: (ids: string[], laneId: string | null) => void
  /** 拖到另一张卡**身上** = 换到它那个位置（叙事顺序）。 */
  onReorder: (id: string, toIndex: number) => void
  /** 卷卡上下拖：换它在那张平表里排第几。 */
  onLaneMove: (id: string, toIndex: number) => void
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

/**
 * 一次"点"与一次"拖"之间那几步像素。
 * 没有它，手抖 1 个像素就既改了位置又算点了 —— 前者多出一条撤销（⌘Z 得先撤一次没发生过的挪动），
 * 后者该取消的选区没取消。单位按目标那一支自己算（拖画布是屏幕像素、拖节点是画布坐标），
 * 这是个**手感阈值**而不是几何量，所以不随 `scale` 折算。
 */
const CLICK_SLOP = 4

/** 框选那块矩形至少要有这么大（否则点一下空白就变成"框住 0 个、清空选区"）。 */
const MIN_MARQUEE = 8

function rectBetween(from: CanvasPoint, to: CanvasPoint): MarqueeRect {
  return {
    x: Math.min(from.x, to.x),
    y: Math.min(from.y, to.y),
    width: Math.abs(to.x - from.x),
    height: Math.abs(to.y - from.y),
  }
}

export function useDragSession(args: DragSessionArgs) {
  const { store, viewport, layout, boxRef, editingRef, onCommit, onLaneHit, onLaneHitMany, onReorder, onLaneMove } = args
  const sessionRef = useRef<ReturnType<typeof beginDrag> | null>(null)
  const movedRef = useRef<CanvasPoint | null>(null)
  const membersRef = useRef<Member[]>([])
  const marqueeRef = useRef<{ from: CanvasPoint; additive: boolean } | null>(null)
  const marqueeRectRef = useRef<MarqueeRect | null>(null)
  const overRef = useRef<string | null>(null)
  /** 这一帧还没落的那一笔（画布坐标）：指针事件一来先记这儿，一帧只处理最后一笔。 */
  const pendingRef = useRef<CanvasPoint | null>(null)
  const frameRef = useRef<number | null>(null)
  const [marquee, setMarquee] = useState<MarqueeRect | null>(null)
  const [laneDropAt, setLaneDropAt] = useState<number | null>(null)
  const [dragOverId, setDragOverId] = useState<string | null>(null)

  const localPoint = useCallback(
    (clientX: number, clientY: number): CanvasPoint => {
      const rect = boxRef.current?.getBoundingClientRect()
      return { x: clientX - (rect?.left ?? 0), y: clientY - (rect?.top ?? 0) }
    },
    [boxRef]
  )

  /** 这一行**首要**挂在哪一道（`null` = 还没归卷；布局与换序都按这一条算）。 */
  const primaryLaneOf = useCallback(
    (id: string): string | null => {
      const node = store.nodeById(id)
      return node?.laneIds.find((laneId) => store.columnOf(laneId) === 'lane') ?? null
    },
    [store]
  )

  /**
   * 画布上除了**正文那一格**，别的字都不是让人选的。
   *
   * 这一道是行为层的闸（样式层那条 `user-select: none` 是同一件事的声明，见 CSS）：
   * 少了它，按住一张卡往左拖、手从别的卡上滑过去，浏览器就顺手把那几张的正文一起涂蓝 ——
   * 作者看到的是"拖一张，选走了三张的字"。样式会被调用方覆写，这一道不会。
   * ⚠️ 正文与输入框**不拦**：那一格里选字是改稿与复制，删掉它等于删功能。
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

  /** 那一帧没落完的移动不许留到下一次手势里（否则下一次按下会先跳一下）。 */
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
      if (editingRef.current) return
      const target = event.target as HTMLElement
      // 控件与正文各有各的默认行为（按钮要能点、正文要能选字/编辑）：这一笔不归画布
      if (target.closest('button, input, textarea') || target.isContentEditable) return
      // 上一次留下的文字选区要收掉：拖动结束还挂着一片高亮，作者会以为刚才那一拖选中了它们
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
      overRef.current = null
      setMarquee(null)
      setLaneDropAt(null)
      setDragOverId(null)
      event.currentTarget.setPointerCapture?.(event.pointerId)

      if (!id) {
        if (event.shiftKey) {
          // Shift + 拖空白 = 框选（没按 Shift 的那一笔仍是平移画布）
          marqueeRef.current = { from, additive: true }
          sessionRef.current = null
          return
        }
        sessionRef.current = beginDrag({ kind: 'canvas' }, from, { x: viewport.x, y: viewport.y }, viewport)
        return
      }

      const state = store.getState()
      if (event.shiftKey) {
        // Shift 点一张 = 加/减这一张（这一笔不拖动：要成组拖就先框好，再拖其中一张）
        store.toggleSelected(id)
        sessionRef.current = null
        return
      }
      // 拖的是"选区里的一张" ⇒ 整批一起走；否则选区收成这一张（点别的就是改主意了）
      //
      // ⚠️ 只带**同一列**的那几张：框选会把横道卡与行一起圈进来，而两种东西的位移含义不同
      // （行是自由摆位置，横道卡是"换它排第几道"）。混在一起拖，松手时横道卡就留下一个
      // 与它那道脱钩的坐标 —— 那正是这一口要消掉的状态。
      const picked = (state.selection.includes(id) ? state.selection : [id])
        .filter((mid) => store.columnOf(mid) === store.columnOf(id))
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

  /** 落一笔移动（一帧一次，或者松手前补的最后一次）。 */
  const applyMove = useCallback(
    (to: CanvasPoint) => {
      const marqueeSession = marqueeRef.current
      if (marqueeSession) {
        const rect = rectBetween(marqueeSession.from, to)
        marqueeRectRef.current = rect
        setMarquee(rect)
        return
      }
      const session = sessionRef.current
      if (!session) return
      const at = dragTo(session, to)
      movedRef.current = at
      if (session.target.kind === 'canvas') {
        store.setViewport({ ...viewport, x: at.x, y: at.y })
        return
      }
      const id = session.target.id
      if (store.columnOf(id) === 'lane') {
        // 卷卡跟着手走只是"看得见"，松手时它要么换位、要么回原位（那道由平表顺序说了算）
        store.moveLive(id, at)
        setLaneDropAt(laneDropIndex(layout.lanes, at))
        return
      }
      const dx = at.x - session.origin.x
      const dy = at.y - session.origin.y
      const positions: Record<string, CanvasPoint> = {}
      for (const member of membersRef.current) {
        positions[member.id] = { x: member.origin.x + dx, y: member.origin.y + dy }
      }
      store.moveLiveMany(positions)
      // 拖到另一张卡**身上** = 换到它那个位置（只在这一笔只拖一张时；同一条带子里才谈顺序）
      let over: string | null = null
      if (membersRef.current.length === 1) {
        const mine = primaryLaneOf(id)
        const hit = layout.nodes.find((node) => (
          node.kind === 'sequence' &&
          node.id !== id &&
          primaryLaneOf(node.id) === mine &&
          hitNode(node, to)
        ))
        over = hit?.id ?? null
      }
      overRef.current = over
      setDragOverId(over)
    },
    [store, viewport, layout.lanes, layout.nodes, primaryLaneOf]
  )

  /** 把这一帧攒下的那一笔落下去（没有就什么都不做）。 */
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
      // 没有手势时（鼠标只是从画布上掠过）一笔都不记：那是最常见的一路移动，别为它排帧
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
      // 松手之前把最后一帧补上：不补，落点会差一小段 —— 而那一小段正好是"松手的那一格"
      flushMove()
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

      if (!session || !moved) {
        setLaneDropAt(null)
        overRef.current = null
        setDragOverId(null)
        return
      }
      // 手抖那几像素不算"拖过"：一次点击不该造出一条"挪位置"的撤销（作者会莫名其妙多按一次 ⌘Z）
      const dragged =
        Math.abs(moved.x - session.origin.x) > CLICK_SLOP || Math.abs(moved.y - session.origin.y) > CLICK_SLOP
      if (session.target.kind === 'canvas') {
        // 点空白 = 取消选区。这一条与"看不见 ≠ 不存在"是同一族：选着一条再去点别处，
        // 那排浮在右上角的动作还留着，作者会以为它指的是他刚点的那片空白。
        if (!dragged) store.select(null)
        setLaneDropAt(null)
        return
      }

      const id = session.target.id
      if (store.columnOf(id) === 'lane') {
        const to = laneDropIndex(layout.lanes, moved)
        const from = store.getState().lane.findIndex((row) => row.id === id)
        setLaneDropAt(null)
        if (dragged && to !== from) onLaneMove(id, to)
        // 这一次手势**不留坐标**：卷的位置由平表顺序决定（没换位就回原位）
        else store.dropManualPositions([id])
        return
      }

      /** 手抖那几像素已经把实时位置写进来了：还原成起手那一格，别留一条"看不见的偏移"。 */
      const restoreJitter = (): void => {
        overRef.current = null
        setDragOverId(null)
        const members = membersRef.current
        store.moveLiveMany(Object.fromEntries(
          members.filter((member) => member.had).map((member) => [member.id, member.origin])
        ))
        store.dropManualPositions(members.filter((member) => !member.had).map((member) => member.id))
      }
      if (!dragged) return restoreJitter()

      const members = membersRef.current
      // 拖到另一张卡身上 ⇒ **换到它那个位置**（一次手势，一条撤销）。
      // 这一笔不再落坐标：位置由新下标决定，留着绝对坐标会让"卡停在老地方、链说它在另一处"。
      const over = overRef.current
      overRef.current = null
      setDragOverId(null)
      if (over && members.length === 1) {
        const target = store.getState().sequence.findIndex((row) => row.id === over)
        if (target >= 0) {
          onReorder(id, target)
          return
        }
      }

      const dx = moved.x - session.origin.x
      const dy = moved.y - session.origin.y
      onCommit(members.map((member) => ({
        id: member.id,
        from: member.had ? member.origin : undefined,
        to: { x: member.origin.x + dx, y: member.origin.y + dy },
      })))
      // 落点算归属：拖进哪一道 = 给这一行多挂一个标签（已经在的那些原样带上）
      //
      // ⚠️ **只有队列那一列有归属**。少了 `columnOf === 'sequence'` 这一道，拖一张**横道卡自己**
      // 也会落进这里：它的 `laneIds` 是空数组 ⇒ `!includes(hit)` 恒真 ⇒ 发出
      // `{collection:'events', entry_id:'vol_001', fields:{in_volumes:[…]}}`，后端在 events 里
      // 找不到 `vol_001`，作者看到的是「events 里没有 id 为「vol_001」的那一条」而画布上刚被拖的是**卷**。
      // 归属是"行挂在横道上"，横道不挂横道 —— 这是数据形状的事实，不是可选的校验。
      //
      // 框选之后一起拖进一卷 = **整批**都挂上（一条撤销）；单张拖仍是单条。
      const node = store.columnOf(id) === 'sequence' ? store.nodeById(id) : undefined
      const hit = laneHit(layout.lanes, moved)
      if (hit && node) {
        if (members.length > 1) {
          onLaneHitMany(members.map((member) => member.id), hit.laneId)
          return
        }
        // 落在「没归属」那一道 = 从所有横道里摘掉（这是归属唯一一个"减"的入口）
        if (hit.laneId === null) {
          if (node.laneIds.length) onLaneHit(id, [])
        } else if (!node.laneIds.includes(hit.laneId)) {
          onLaneHit(id, [...node.laneIds, hit.laneId])
        }
      }
    },
    [flushMove, layout.lanes, layout.nodes, onCommit, onLaneHit, onLaneHitMany, onLaneMove, onReorder, store, viewport]
  )

  return { onPointerDown, onPointerMove, onPointerUp, marquee, laneDropAt, dragOverId }
}
