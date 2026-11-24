/**
 * 视图层 · 大纲画布（**只**画 Store，只派发命令）—— 组件的根
 *
 * 铁律的落点：这里没有一处直接改数据 —— 每个动作都造一条命令交给 `CanvasStore`。
 * 引擎层几只纯函数（`viewportMath` / `dragMath` / `canvasLayout` / `viewportCull` /
 * `canvasShortcuts` / `canvasSearch` / `canvasFocus`）在这里被调用，但它们不含状态。
 *
 * ⚠️ **全场只有这一处 `transform:`**：容器套矩阵，节点坐标一动不动。
 *
 * v3 的形状：一张**因果图**（事件节点 + 因果边）+ 分组 + 线。
 * · 画节点：只有事件是节点卡；分组 / 线是贴在卡上的标签（色签），不占排布；
 * · 画边：主线实线、支线虚线（`EdgeLayer`）；
 * · 画标签：分组 = 成员算出来的一圈包络（`LaneBandLayer`，在卡之下），
 *   线 = 成员按叙事顺序串起来的一条弧（`LaneArcLayer`，在卡之上）；
 * · 改归属：不靠"拖进哪个框"（框是投影，不是容器）。两条入口共用同一条命令 ——
 *   选完卡在这儿那一排点「归到分组 / 归到线」，或展开 `LanePanel` 里那一条逐张勾选。
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Trash2 } from 'lucide-react'

import type { CanvasColumnSpec, CanvasNodeData, CanvasPoint, CanvasPointMove } from './types.ts'
import { CanvasStore } from './store/canvasStore.ts'
import {
  GAP_X,
  leadKeyOf,
  layoutOutline,
  NODE_W,
  ORIGIN_X,
  ORIGIN_Y,
  ROW_H,
} from './engine/canvasLayout.ts'
import { alignMoves, distributeMoves } from './engine/arrangeNodes.ts'
import type { AlignMode, DistributeAxis } from './engine/arrangeNodes.ts'
import { gridStyle } from './engine/canvasGrid.ts'
import { arcPath, laneAnchors, laneBounds, laneTone } from './engine/laneMath.ts'
import type { LaneArcView, LaneBandView } from './chrome/LaneLayer.tsx'
import { visibleNodeIds } from './engine/viewportCull.ts'
import {
  containerTransform,
  fitViewport,
  screenToWorld,
  worldWindow,
  zoomAt,
} from './engine/viewportMath.ts'
import { searchNodes, stepHit } from './engine/canvasSearch.ts'
import { t } from './messages.ts'
import { useStoreState } from './hooks/useStoreState.ts'
import { useMeasuredBox } from './hooks/useMeasuredBox.ts'
import { useCanvasActions } from './hooks/useCanvasActions.ts'
import { useCanvasNavigate } from './hooks/useCanvasNavigate.ts'
import { useCanvasKeys } from './hooks/useCanvasKeys.ts'
import { useDragSession } from './hooks/useDragSession.ts'
import { connectProblemText, useConnectSession } from './hooks/useConnectSession.ts'
import { useWheelZoom } from './hooks/useWheelZoom.ts'
import { useViewStateSink } from './hooks/useViewStateSink.ts'
import { Toolbar } from './chrome/Toolbar.tsx'
import { NoticeBanner } from './chrome/NoticeBanner.tsx'
import { EdgeLayer } from './chrome/EdgeLayer.tsx'
import { GuideLayer } from './chrome/GuideLayer.tsx'
import { LaneArcLayer, LaneBandLayer } from './chrome/LaneLayer.tsx'
import { LanePanel } from './chrome/LanePanel.tsx'
import { MiniMap } from './chrome/MiniMap.tsx'
import { HintBar } from './chrome/HintBar.tsx'
import { SelectionBar } from './chrome/SelectionBar.tsx'
import type { LaneAssignMenu } from './chrome/SelectionBar.tsx'
import { SearchBar } from './chrome/SearchBar.tsx'
import { NodeCard } from './nodes/NodeCard.tsx'
import { NodeDrawer } from './nodes/NodeDrawer.tsx'
import type { OutlineCanvasProps } from './props.ts'
import './styles/outline-canvas.css'

function cls(base: string, extra: string | undefined): string {
  return extra ? `${base} ${extra}` : base
}

/** 每粘一次，新卡相对原卡往下右让开这么多（连按两次 ⌘V 不会粘成一摞）。 */
const PASTE_OFFSET = 32

/** 那条线抬到卡顶之上这么多：线要说"这几场是一件事"，就不能从正文上划过去。 */
const ARC_LIFT = 26

/** 剪贴板里的一条：内容 + 归属标签 + 复制那一刻落在哪（坐标只在画布内有效）。 */
interface ClipboardEntry {
  cells: Record<string, string>
  groupIds: string[]
  threadIds: string[]
  x: number
  y: number
}

export function OutlineCanvas(props: OutlineCanvasProps) {
  const {
    data,
    onPatch,
    viewState,
    defaultViewState,
    onViewStateChange,
    onRequestClose,
    readOnly = false,
    className,
    style,
    classNames,
    messages,
    renderNodeActions,
    renderNodeBadge,
    renderNodeStatus,
    renderToolbarExtra,
    renderHeader,
  } = props

  const storeRef = useRef<CanvasStore | null>(null)
  if (!storeRef.current) {
    storeRef.current = new CanvasStore(data, viewState ?? defaultViewState, messages)
  }
  const store = storeRef.current

  const state = useStoreState(store)
  const [boxRef, measured] = useMeasuredBox()
  const editingRef = useRef(false)
  /**
   * 画布内的剪贴板（内容 + 标签，**不含边**）。住在组件里而不是系统剪贴板：
   * 系统剪贴板是异步的、还要序列化一份"这个世界里的形状"，而这里只要在这一次会话里能粘。
   */
  const clipboardRef = useRef<ClipboardEntry[]>([])
  /** 连续粘贴让开的步数：粘贴一次 +1，复制时归零（于是每次 ⌘V 都落在上一次的右下）。 */
  const pasteStepRef = useRef(0)
  /** 右侧编辑抽屉里放着哪一张（`null` = 抽屉收着）。存的是**点开那一刻**的号，渲染前过一遍别名表。 */
  const [editingId, setEditingId] = useState<string | null>(null)
  /** 选中的那一条因果边（点线选中）。节点选区与它互斥：点卡会把它清掉。 */
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null)
  /** 左侧「分组与线」那一栏开着没有（新建一条标签会自动开——建了看不见等于没建）。 */
  const [lanesOpen, setLanesOpen] = useState(false)
  /** 栏里展开着挑成员的那一条（存的是**点开那一刻**的号，渲染前过一遍别名表）。 */
  const [laneExpandedDraft, setLaneExpandedDraft] = useState<string | null>(null)
  /** 刚新建、要把光标放进名字格的那一条（同上，存临时号）。 */
  const [laneDraft, setLaneDraft] = useState<string | null>(null)
  /** 指针正停在哪一条标签上（包络 / 弧线 / 栏里那一行共用：停住 ⇒ 只把它的成员画亮）。 */
  const [laneHover, setLaneHover] = useState<string | null>(null)

  useEffect(() => store.setMessages(messages), [store, messages])
  useEffect(() => {
    store.setReadOnly(readOnly)
  }, [store, readOnly])

  // 抽屉 / 分组栏被**卸载**关闭时，里面的可编辑格不会派发 blur（React 卸载内容可编辑元素
  // 不保证触发）。不在这里复位，`editingRef` 会一直停在 true：鼠标拖拽已改成按落点判定、
  // 不受它影响，但键盘会把它当成"正在打字"，单键快捷键整块失灵。
  useEffect(() => {
    if (!editingId && !lanesOpen) editingRef.current = false
  }, [editingId, lanesOpen])

  const lastDataRef = useRef(data)
  useEffect(() => {
    if (lastDataRef.current === data) return
    lastDataRef.current = data
    if (store.dirty || store.saving) return
    store.reload(data)
  }, [data, store])

  const actions = useCanvasActions(
    store,
    data.schema,
    messages,
    onPatch,
    props.newGroupFields,
    props.newThreadFields
  )

  const layout = useMemo(
    () =>
      layoutOutline({
        events: state.events,
        edges: state.edges,
        collapsed: state.view.collapsed,
        manual: state.view.positions,
        // 卡面上画的那一句正文是哪一格 —— 估高要数的字数就是它。
        // ⚠️ 必须与 `NodeCard` 用同一处规矩（`leadKeyOf`）：两边各猜一次，
        // 猜歪的那一格字数就对不上，卡面要么留一大片白、要么把底行那句状态裁掉。
        leadKey: leadKeyOf(
          data.schema.event.cells.map((cell) => cell.key),
          data.schema.event.nameKey
        ),
      }),
    [state.events, state.edges, state.view.collapsed, state.view.positions, data]
  )
  const bounds = useMemo(() => {
    let right = 1200
    let bottom = 720
    for (const node of layout.nodes) {
      right = Math.max(right, node.x + node.width + ORIGIN_X)
      bottom = Math.max(bottom, node.y + node.height + ORIGIN_Y)
    }
    return { width: right, height: bottom }
  }, [layout])

  const fitView = useCallback(() => {
    store.setViewport(
      fitViewport([{ x: 0, y: 0, width: bounds.width, height: bounds.height }], measured, 24)
    )
  }, [store, bounds.width, bounds.height, measured])

  const visible = visibleNodeIds(layout.nodes, state.view.viewport, measured, state.selection)

  const navigate = useCanvasNavigate({ store, layout, size: measured, boxRef })

  /**
   * 新建一张事件卡该落在哪 —— **一条说得出口的规矩**，不是布局的副产物。
   *
   * 新建的卡还没有任何边，拓扑层级恒为 0；若不给坐标，它会被排到最左那一列的第 N 行，
   * 而 N 取决于现存节点数 —— 作者看到的就是"按一次＋，卡片出现在一个说不清的地方"。
   * 于是按这个优先级定：
   *   ① 选中了哪一张 ⇒ 就在它**右边一格的同一行**（"接着这一场往下写"）；
   *   ② 没选中 ⇒ 在最右那一张的右边（"接到末尾"）；
   *   ③ 画布是空的 ⇒ 原点。
   */
  const nextEventSpot = useCallback((): CanvasPoint => {
    const primaryId = store.primarySelection()
    const anchor = primaryId ? layout.nodes.find((node) => node.id === primaryId) : undefined
    let spot: CanvasPoint
    if (anchor) {
      spot = { x: anchor.x + NODE_W + GAP_X, y: anchor.y }
    } else {
      let rightmost: (typeof layout.nodes)[number] | undefined
      for (const node of layout.nodes) {
        if (!rightmost || node.x > rightmost.x) rightmost = node
      }
      if (!rightmost) return { x: ORIGIN_X, y: ORIGIN_Y }
      spot = { x: rightmost.x + NODE_W + GAP_X, y: rightmost.y }
    }
    // 同一处连按两下＋时，第二张往下让一行 —— 否则两张卡严丝合缝地叠在一起
    // （作者看到的是"我只新建出了一句"，而另一张被压在底下）。
    const taken = (point: CanvasPoint): boolean =>
      layout.nodes.some(
        (node) => Math.abs(node.x - point.x) < 1 && Math.abs(node.y - point.y) < ROW_H
      )
    while (taken(spot)) spot = { x: spot.x, y: spot.y + ROW_H }
    return spot
  }, [store, layout])

  const createEvent = useCallback(() => {
    const id = actions.appendEvent(nextEventSpot())
    // 新建之后**直接开抽屉**：卡上已经没有可编辑的格子了，不打开抽屉就等于"建了却无处下笔"。
    setEditingId(id)
    navigate.goTo(id, data.schema.event.headline)
  }, [actions, navigate, nextEventSpot, data.schema.event.headline])

  /** 右键在画布上某一点新建：**落在鼠标点的那个位置**（作者点哪儿就是哪儿）。 */
  const createEventAt = useCallback(
    (screen: CanvasPoint) => {
      const id = actions.appendEvent(screenToWorld(state.view.viewport, screen))
      setEditingId(id)
      navigate.goTo(id, data.schema.event.headline)
    },
    [actions, navigate, state.view.viewport, data.schema.event.headline]
  )
  /**
   * 新建一条标签（分组 / 线）。
   *
   * ⚠️ 这里**不**走 `navigate.goTo`：那条路要先把节点滚进可视区，而分组与线不是节点
   * （它们不占排布、根本不进布局），于是追四帧之后静默放弃 —— 作者按下按钮，屏幕上
   * 什么都不知道，而那一条其实**已经落盘**了。改走"把左栏打开 + 展开 + 光标进名字格"：
   * 建了就得看得见、当场能起名，否则每按一次多一条没人认领的空标签。
   */
  const openLaneDraft = useCallback((id: string) => {
    setLanesOpen(true)
    setLaneExpandedDraft(id)
    setLaneDraft(id)
  }, [])
  const createGroup = useCallback(() => openLaneDraft(actions.addGroup()), [actions, openLaneDraft])
  const createThread = useCallback(
    () => openLaneDraft(actions.addThread()),
    [actions, openLaneDraft]
  )

  /** 那一行对作者叫什么：调用方点名的那一格；空着给"未命名"占位，**不回落成 id**（id 只有代码用）。 */
  const nameOf = useCallback(
    (row: CanvasNodeData, spec: CanvasColumnSpec): string =>
      (row.cells[spec.nameKey ?? spec.headline] ?? '').trim() ||
      t('node.untitled', undefined, messages),
    [messages]
  )

  /** 每条标签现在挂着哪些卡片（左栏的勾与包络 / 弧线的成员都从这一份算）。 */
  const laneMembers = useMemo(() => {
    const out: Record<string, string[]> = {}
    for (const row of state.groups) out[row.id] = []
    for (const row of state.threads) out[row.id] = []
    for (const event of state.events) {
      for (const lane of event.groupIds ?? []) out[lane]?.push(event.id)
      for (const lane of event.threadIds ?? []) out[lane]?.push(event.id)
    }
    return out
  }, [state.groups, state.threads, state.events])

  /**
   * 分组那一圈包络 + 线那一条弧：都**从成员算**（框不是容器，它是成员位置的投影）。
   *
   * 没有成员的分组**不画框**（凭空一圈空框会让作者以为是哪一批卡被漏掉了）；
   * 但它们仍然活在左栏里 —— 那里才是"给它挑成员"的地方。
   */
  const laneShapes = useMemo(() => {
    const rects = new Map(layout.nodes.map((node) => [node.id, node]))
    const boxesOf = (ids: string[]) =>
      ids
        .map((id) => rects.get(id))
        .filter((box): box is (typeof layout.nodes)[number] => !!box)
        .map((box) => ({ x: box.x, y: box.y, width: box.width, height: box.height }))

    const bands: LaneBandView[] = []
    for (const row of state.groups) {
      const boxes = boxesOf(laneMembers[row.id] ?? [])
      const rect = laneBounds(boxes)
      if (!rect) continue
      bands.push({
        id: row.id,
        name: nameOf(row, data.schema.group),
        tone: laneTone(row.id),
        count: boxes.length,
        rect,
      })
    }

    // 线要说的是"轨迹"，所以成员得按**叙事顺序**串，而不是按数组顺序（那是建条目的先后）。
    const rank = new Map(layout.order.map((id, index) => [id, index]))
    const arcs: LaneArcView[] = []
    for (const row of state.threads) {
      const members = [...(laneMembers[row.id] ?? [])].sort(
        (a, b) => (rank.get(a) ?? 0) - (rank.get(b) ?? 0)
      )
      const points = laneAnchors(boxesOf(members), ARC_LIFT)
      arcs.push({
        id: row.id,
        name: nameOf(row, data.schema.thread),
        tone: laneTone(row.id),
        count: points.length,
        d: arcPath(points),
        at: points[0] ?? { x: ORIGIN_X, y: ORIGIN_Y },
      })
    }
    return { bands, arcs }
  }, [layout, state.groups, state.threads, laneMembers, nameOf, data.schema])

  /**
   * 作者此刻"在看"哪一条标签：**悬停**优先，其次是**选中**它。
   *
   * 选中即钉住 —— 通读一卷时不该要求鼠标一直悬在那一小块标签上；松开鼠标、点别的卡、
   * 或点画布空白（那条本来就会 `select(null)`）都自动解除。
   * 聚焦态做三件事：成员之外的卡淡一档、成员描一圈同色的边、**这时才画包络**。
   */
  const lanePinned = state.selection.find((id) => store.columnOf(id) !== 'event') ?? null
  const laneLook = laneHover ?? lanePinned
  const focusMembers = useMemo(() => {
    if (!laneLook) return null
    const list = laneMembers[laneLook] ?? []
    // 一条还没挂任何卡片的标签 ⇒ 不淡全场。淡的是"别人的"，一条都没有时全都成了别人，
    // 作者看到的就是整张画布暗下去 —— 那会被读成画布坏了，而真相只是"这条还是空的"。
    if (!list.length) return null
    return new Set(list)
  }, [laneLook, laneMembers])
  /** 临时号 → 真号：新建那条落定之后，展开的那一行与光标都要跟着换过去。 */
  const laneExpanded = laneExpandedDraft ? store.resolveId(laneExpandedDraft) : null
  const laneFocus = laneDraft ? store.resolveId(laneDraft) : null

  /**
   * 还**一条标签都没挂**的那些卡（待归组）。
   *
   * ⚠️ 判据是"一条都没挂"，不是"没挂当前这一条"：归属是 0/1/N 个标签，一场戏可以同时属于
   * 「卷三」和「高潮段」（卷边界上的交叉是常态），那些不是漏挂 —— 把它们算进待归组，
   * 作者会去给已经归好组的场戏再挂一遍。
   */
  const unassignedIds = useMemo(
    () =>
      state.events
        .filter((row) => !(row.groupIds?.length || row.threadIds?.length))
        .map((row) => row.id),
    [state.events]
  )
  const unassignedOnly = !!state.view.unassignedOnly
  const toggleUnassigned = useCallback(
    () => store.setUnassignedOnly(!unassignedOnly),
    [store, unassignedOnly]
  )

  /**
   * 此刻"该亮着"的那些卡（`null` = 没有筛选，全亮）。
   *
   * 两个来源共用一句判据 —— 作者此刻要看的是哪一堆：
   * · 在看某条标签 ⇒ 它的成员；
   * · 只看待归组 ⇒ 一条都没挂的那些。
   * 两档同时开着取**交集**（都是"只要这些"的约束，不是"或"：并起来会把两种意图都淹掉）。
   */
  const litIds = useMemo(() => {
    const sets: Array<Set<string>> = []
    if (focusMembers) sets.push(focusMembers)
    if (unassignedOnly) sets.push(new Set(unassignedIds))
    if (!sets.length) return null
    if (sets.length === 1) return sets[0] ?? null
    const [first, second] = sets as [Set<string>, Set<string>]
    return new Set([...first].filter((id) => second.has(id)))
  }, [focusMembers, unassignedOnly, unassignedIds])

  /**
   * 点某一条标签（包络上的名字 / 那条弧 / 左栏里那一行）：**钉住它并展开挑成员**。
   * 再点同一条 = 松开（作者要的是"我就看这一组"和"我不看了"两态，不是三态）。
   */
  const pickLane = useCallback(
    (id: string) => {
      setSelectedEdgeId(null)
      if (store.primarySelection() === id) {
        store.select(null)
        setLaneExpandedDraft(null)
        return
      }
      store.select(id)
      setLaneExpandedDraft(id)
      setLanesOpen(true)
    },
    [store]
  )

  /** 卡上那枚色签的 ×：把这一张从**那一条**标签上摘掉（其余归属一个不动）。 */
  const detachLane = useCallback(
    (eventId: string, laneId: string) => {
      const row = store.nodeById(eventId)
      if (!row) return
      if (store.columnOf(laneId) === 'group') {
        actions.setGroups(
          eventId,
          (row.groupIds ?? []).filter((lane) => lane !== laneId)
        )
      } else {
        actions.setThreads(
          eventId,
          (row.threadIds ?? []).filter((lane) => lane !== laneId)
        )
      }
    },
    [store, actions]
  )

  /** 左栏里勾上 / 取消一张卡片（一次勾选 = 一条撤销，与卡上那枚 × 同一件事）。 */
  const toggleCardInLane = useCallback(
    (column: 'group' | 'thread', laneId: string, cardId: string, on: boolean) => {
      const row = store.nodeById(cardId)
      if (!row) return
      const cur = (column === 'group' ? row.groupIds : row.threadIds) ?? []
      const next = on
        ? cur.includes(laneId)
          ? cur
          : [...cur, laneId]
        : cur.filter((lane) => lane !== laneId)
      if (column === 'group') actions.setGroups(cardId, next)
      else actions.setThreads(cardId, next)
    },
    [store, actions]
  )

  /**
   * 选区那一排的「归到…」：把选中的那些卡**在那一条标签上对齐**。
   *
   * 已经全在里面的 ⇒ 整体摘掉 —— 同一枚按钮点第二下是"我改主意了"，
   * 而不是再补一遍（补第二遍没内容可写，作者只会以为这枚按钮坏了）。
   */
  const assignSelection = useCallback(
    (column: 'group' | 'thread', laneId: string) => {
      const ids = store.getState().selection.filter((id) => store.columnOf(id) === 'event')
      if (!ids.length) return
      const attr = column === 'group' ? 'groupIds' : 'threadIds'
      const allIn = ids.every((id) => (store.nodeById(id)?.[attr] ?? []).includes(laneId))
      if (column === 'group') actions.setGroupsMany(ids, laneId, allIn ? 'remove' : 'add')
      else actions.setThreadsMany(ids, laneId, allIn ? 'remove' : 'add')
    },
    [store, actions]
  )

  /** 还没落到盘上的那几条标签（临时号）：看得见、能改名，但**不许勾成员**。 */
  const unsettledLanes = useMemo(
    () =>
      [...state.groups, ...state.threads]
        .filter((row) => store.isProvisional(row.id))
        .map((row) => row.id),
    [state.groups, state.threads, store]
  )

  /** 栏里改一条标签的某一格（名字、那一列还有的那些格 —— 键名全来自那份 schema）。 */
  const commitLaneCell = useCallback(
    (column: 'group' | 'thread', id: string, key: string, text: string) => {
      actions.commitCell(column, id, key, text)
    },
    [actions]
  )

  const requestDelete = useCallback(
    (id: string | null) => {
      if (!id) return
      if (editingId === id) setEditingId(null)
      // 删的是一条标签：左栏里那一行已经没了，展开与光标都得跟着收（否则它们追着不存在的号跑）。
      if (store.columnOf(id) !== 'event') {
        if (laneExpandedDraft === id) setLaneExpandedDraft(null)
        if (laneDraft === id) setLaneDraft(null)
        if (laneHover === id) setLaneHover(null)
      }
      actions.removeOne(id)
    },
    [actions, editingId, store, laneExpandedDraft, laneDraft, laneHover]
  )

  const requestDeleteSelection = useCallback(() => {
    // 选中了一条边：Delete 删的是它（节点选区与边选区互斥，见上面那个 state 的注释）
    if (selectedEdgeId) {
      actions.removeEdge(selectedEdgeId)
      setSelectedEdgeId(null)
      return
    }
    const ids = store.getState().selection
    if (ids.length > 1 && ids.every((id) => store.columnOf(id) === 'event')) {
      if (editingId && ids.includes(editingId)) setEditingId(null)
      actions.removeMany(ids)
      return
    }
    requestDelete(store.primarySelection())
  }, [store, actions, requestDelete, editingId, selectedEdgeId])

  const [contextMenu, setContextMenu] = useState<{ x: number; y: number } | null>(null)

  const [searchOpen, setSearchOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [hitAt, setHitAt] = useState(-1)
  const [wrapped, setWrapped] = useState<'forward' | 'backward' | null>(null)

  const hits = useMemo(
    () =>
      searchOpen
        ? searchNodes({
            events: state.events,
            groups: state.groups,
            threads: state.threads,
            schema: data.schema,
            query,
          })
        : [],
    [searchOpen, state.events, state.groups, state.threads, data.schema, query]
  )
  useEffect(() => {
    setHitAt(-1)
    setWrapped(null)
  }, [query, hits])

  const stepSearch = useCallback(
    (step: number) => {
      const next = stepHit(hits.length, hitAt, step)
      if (next < 0) return
      const raw = hitAt + step
      setWrapped(raw < 0 ? 'backward' : raw >= hits.length ? 'forward' : null)
      setHitAt(next)
      const hit = hits[next]
      if (hit) navigate.goTo(hit.id)
    },
    [hits, hitAt, navigate]
  )

  const openSearch = useCallback(() => setSearchOpen(true), [])
  const closeSearch = useCallback(() => {
    setSearchOpen(false)
    setQuery('')
    boxRef.current?.focus()
  }, [boxRef])

  const hitByNode = useMemo(() => {
    const map = new Map<string, { cellKey: string; current: boolean }>()
    hits.forEach((hit, index) =>
      map.set(hit.id, { cellKey: hit.cellKey, current: index === hitAt })
    )
    return map
  }, [hits, hitAt])

  /**
   * 一次 Esc 只有一个主人：抽屉开着就先收抽屉（那是作者更近的一层），
   * 抽屉收着才轮到"这一屏该收了"。两件事都没有时**不吞这个键**。
   */
  const canClose = !!onRequestClose || !!editingId || !!selectedEdgeId
  const requestClose = useCallback(() => {
    // 一层一层往外收：边选区 → 编辑抽屉 → 这一屏
    if (selectedEdgeId) {
      setSelectedEdgeId(null)
      return
    }
    if (editingId) {
      setEditingId(null)
      return
    }
    onRequestClose?.()
  }, [selectedEdgeId, editingId, onRequestClose])

  /**
   * 一批挪位。`from` 只在**本来就有手动坐标**时给：没有的那几张，撤销之后该交回布局自己去排
   * （与拖拽落点那条同一个口径，见 `useDragSession` 里 `member.had`）。
   */
  const commitArrange = useCallback(
    (moves: CanvasPointMove[]) => {
      const positions = store.getState().view.positions
      actions.commitPositions(moves.map((move) => ({ ...move, from: positions[move.id] })))
    },
    [actions, store]
  )

  /** `⌥` + 方向键：选中的那几张各挪一点（一次按键 = 一条撤销）。 */
  const nudgeSelection = useCallback(
    (dx: number, dy: number) => {
      const ids = store.getState().selection
      const moves = layout.nodes
        .filter((node) => ids.includes(node.id))
        .map((node) => ({ id: node.id, to: { x: node.x + dx, y: node.y + dy } }))
      commitArrange(moves)
    },
    [commitArrange, layout, store]
  )

  /**
   * 复制：只收**事件**（分组/线是标签，复制出来会变成一条挂在空中的标签），
   * 带上九格与归属标签，**不带边** —— 粘贴出来的是一场新的戏，不是一段因果的拷贝。
   */
  const copySelection = useCallback(() => {
    const ids = store.getState().selection.filter((id) => store.columnOf(id) === 'event')
    const entries: ClipboardEntry[] = []
    for (const id of ids) {
      const node = store.nodeById(id)
      const place = layout.nodes.find((item) => item.id === id)
      if (!node || !place) continue
      entries.push({
        cells: { ...node.cells },
        groupIds: [...(node.groupIds ?? [])],
        threadIds: [...(node.threadIds ?? [])],
        x: place.x,
        y: place.y,
      })
    }
    if (!entries.length) return
    clipboardRef.current = entries
    pasteStepRef.current = 0
  }, [store, layout])

  /** 粘贴：内容与标签照抄，边不抄；每粘一次让开一点，连按两次不会粘成一摞。 */
  const pasteClipboard = useCallback(() => {
    if (!clipboardRef.current.length) return
    pasteStepRef.current += 1
    const offset = PASTE_OFFSET * pasteStepRef.current
    const entries = clipboardRef.current.map((item) => ({
      cells: { ...item.cells },
      // 标签是**共享**的：只挂在还存在的分组/线上（分组与线本身不复制）
      groupIds: item.groupIds.filter((id) => store.columnOf(id) === 'group'),
      threadIds: item.threadIds.filter((id) => store.columnOf(id) === 'thread'),
      at: { x: item.x + offset, y: item.y + offset },
    }))
    actions.pasteEvents(entries)
  }, [actions, store])

  useViewStateSink({ store, view: state.view, controlled: viewState, onChange: onViewStateChange })
  const onKeyDown = useCanvasKeys({
    store,
    actions,
    write: onPatch,
    editingRef,
    navigate,
    onAddEvent: createEvent,
    onAddGroup: createGroup,
    onDelete: requestDeleteSelection,
    onCopy: copySelection,
    // 只读那一档不接粘贴：内容写不进去，还留着就是一枚按了报错的键
    onPaste: readOnly ? undefined : pasteClipboard,
    // 只读那一档也不接微调（坐标改不动，按了只是白按）
    onNudge: readOnly ? undefined : nudgeSelection,
    onOpenSearch: openSearch,
    onFitView: fitView,
    onRequestClose: canClose ? requestClose : undefined,
  })
  const onWheel = useWheelZoom(store, boxRef, state.view.viewport)
  const drag = useDragSession({
    store,
    viewport: state.view.viewport,
    layout,
    boxRef,
    editingRef,
    onCommit: actions.commitPositions,
    // 点一下卡（不是拖）= 打开这张的编辑抽屉。卡上没有可编辑的格子，编辑只在抽屉里做。
    onCardClick: (id) => setEditingId(id),
  })

  /**
   * 拖端口连线（P0）。两个落点各走一条路：
   * · 松在另一张卡上 ⇒ 造一条因果边（默认主线，按住 ⌥/Shift 是支线）；
   * · 松在空白处 ⇒ 就在那儿新建一场戏再接上（"接着这一场往下写"）。
   */
  const connect = useConnectSession({
    store,
    layout,
    boxRef,
    messages,
    onConnect: (from, to, main) => {
      setSelectedEdgeId(null)
      actions.addEdge(from, to, main)
    },
    onCreateFrom: (from, at, main) => {
      const id = actions.appendEvent(at)
      actions.addEdge(from, id, main)
      setEditingId(id)
      navigate.goTo(id, data.schema.event.headline)
    },
  })

  /**
   * 在一条因果边的中间插一场戏（线上那枚「＋」）：原来的因果改成经过它。
   *
   * 新卡**不给坐标** —— 它有进有出，拓扑层级算得出该落在哪一列，布局自己会把它排进去
   * （硬摆在那枚按钮的中点上会压住左右两张：两层之间只隔 48px，而卡有 500 宽）。
   * 建完直接开抽屉；它就出现在眼前，不需要再滚。
   */
  const insertOnEdge = useCallback(
    (from: string, to: string) => {
      const edge = state.edges.find((item) => item.from === from && item.to === to)
      if (!edge) return
      const id = actions.insertBetween(from, to, edge.main)
      setSelectedEdgeId(null)
      setEditingId(id)
    },
    [actions, state.edges]
  )

  /**
   * 多选「排整齐」：六种对齐 / 两种等距都只是**一批坐标**（一条撤销），
   * 判据（对齐到哪条边、等距的间隙算多少）全在引擎层 `arrangeNodes`。
   */
  const arrangeSelection = useCallback(
    (mode: AlignMode) => {
      commitArrange(alignMoves(layout.nodes, store.getState().selection, mode))
    },
    [commitArrange, layout, store]
  )
  const distributeSelection = useCallback(
    (axis: DistributeAxis) => {
      commitArrange(distributeMoves(layout.nodes, store.getState().selection, axis))
    },
    [commitArrange, layout, store]
  )

  /** 点中一条边：选区换成这条边（节点选区清掉，两排动作不会同时出现）。 */
  const selectEdge = useCallback(
    (id: string) => {
      store.select(null)
      setSelectedEdgeId(id)
    },
    [store]
  )

  const primary = store.primarySelection()
  const selectedNode = primary ? store.nodeById(primary) : undefined
  const selectedColumn = primary ? store.columnOf(primary) : null
  /** 抽屉里那一张。别名表过一遍：新建那一刻存的是临时号，回执回来已经换成真号。 */
  const editingNode = editingId ? store.nodeById(store.resolveId(editingId)) : undefined
  useEffect(() => {
    // 那一条被删掉（本窗口 / 别处读数刷新）之后，抽屉不许继续挂着一个不存在的号。
    if (editingId && !store.nodeById(store.resolveId(editingId))) setEditingId(null)
  }, [editingId, state.events, store])

  /**
   * 抽屉底部那两枚：逐条往下改（「上一场」「下一场」）。
   *
   * ⚠️ 走的是**叙事顺序**（`layout.order`），不是画布上谁在谁左边、也不是存储里的数组下标：
   * 作者嘴里那句"下一场"指的是接下来发生的那一场，而这两枚存在的意义就是让他别退出抽屉再找。
   * 到头了就真的不给那一只（按不动、不是消失）—— "这条线到底了"是一句要说出来的话。
   */
  const editingIndex = editingNode ? layout.order.indexOf(editingNode.id) : -1
  const stepEditing = useCallback(
    (direction: -1 | 1) => {
      if (!editingNode) return
      const index = layout.order.indexOf(editingNode.id)
      const next = index < 0 ? undefined : layout.order[index + direction]
      if (!next) return
      setEditingId(next)
      // 滚过去：抽屉换了内容，画布上那张卡却可能还在屏外 —— 那作者看不见自己在改哪一场
      navigate.goTo(next)
    },
    [editingNode, layout, navigate]
  )

  const selectionAllEvents =
    state.selection.length > 1 && state.selection.every((id) => store.columnOf(id) === 'event')

  /**
   * 选区那一排那两排「归到…」（分组一排、线一排）。
   *
   * 只有选区里**有事件**才给：本体里只有事件挂标签 —— 标签归进标签会长出第二个家
   * （一条分组挂在另一条分组身上，谁都不认得那种形状）。
   */
  const assignMenus = useMemo<LaneAssignMenu[]>(() => {
    const ids = state.selection.filter((id) => store.columnOf(id) === 'event')
    if (!ids.length) return []
    const allIn = (laneId: string, attr: 'groupIds' | 'threadIds') =>
      ids.every((id) => (store.nodeById(id)?.[attr] ?? []).includes(laneId))
    return [
      {
        key: 'group',
        label: t('selection.assignGroup', undefined, messages),
        createLabel: t('lanes.new', { noun: data.schema.group.noun }, messages),
        options: state.groups.map((row) => ({
          id: row.id,
          name: nameOf(row, data.schema.group),
          tone: laneTone(row.id),
          in: allIn(row.id, 'groupIds'),
        })),
        onToggle: (laneId) => assignSelection('group', laneId),
        onCreate: createGroup,
      },
      {
        key: 'thread',
        label: t('selection.assignThread', undefined, messages),
        createLabel: t('lanes.new', { noun: data.schema.thread.noun }, messages),
        options: state.threads.map((row) => ({
          id: row.id,
          name: nameOf(row, data.schema.thread),
          tone: laneTone(row.id),
          in: allIn(row.id, 'threadIds'),
        })),
        onToggle: (laneId) => assignSelection('thread', laneId),
        onCreate: createThread,
      },
    ]
  }, [
    state.selection,
    state.groups,
    state.threads,
    store,
    messages,
    data.schema,
    nameOf,
    assignSelection,
    createGroup,
    createThread,
  ])
  const windowRect = worldWindow(state.view.viewport, measured)
  const isEmpty = !state.events.length && !state.groups.length && !state.threads.length
  /** 网格底纹：开着且有东西可画时给的 CSS（步长/偏移都从视口现算，见 `engine/canvasGrid`）。 */
  const grid = state.view.grid ? gridStyle(state.view.viewport) : null

  return (
    <div
      className={cls('oc-root', classNames?.root ?? className)}
      style={style}
      data-oc-readonly={readOnly ? 'true' : undefined}
      // 正在拖一条线：整张图上的端口都现身（作者要看得见"能落到哪几张"，而不是只有一张亮）
      data-oc-connecting={connect.preview ? 'true' : undefined}
      // 标签栏开着：查找框要让开它（两块都钉在左上角，见样式里那一条）
      data-oc-lanes={lanesOpen ? 'open' : undefined}
    >
      <Toolbar
        schema={data.schema}
        messages={messages}
        canUndo={store.canUndo()}
        canRedo={store.canRedo()}
        undoBlocker={store.undoBlocker()}
        saving={store.saving}
        scale={state.view.viewport.scale}
        counts={{
          events: state.events.length,
          groups: state.groups.length,
          threads: state.threads.length,
        }}
        readOnly={readOnly}
        extra={renderToolbarExtra?.({
          events: state.events,
          groups: state.groups,
          threads: state.threads,
        })}
        onAddEvent={createEvent}
        onAddGroup={createGroup}
        onAddThread={createThread}
        onUndo={() => void store.undo(onPatch)}
        onRedo={() => void store.redo(onPatch)}
        onZoom={(direction) => {
          const base = state.view.viewport
          const cursor = { x: measured.width / 2, y: measured.height / 2 }
          const factor = direction === 'reset' ? 1 / base.scale : direction === 'in' ? 1.2 : 1 / 1.2
          store.setViewport(zoomAt(base, factor, cursor))
        }}
        onAutoLayout={() => actions.clearAllPositions(state.view.positions)}
        onFitView={fitView}
        lanesOpen={lanesOpen}
        onToggleLanes={() => setLanesOpen((on) => !on)}
        unassignedOnly={unassignedOnly}
        onToggleUnassigned={toggleUnassigned}
        gridOn={!!state.view.grid}
        onToggleGrid={() => store.setGrid(!state.view.grid)}
        onOpenSearch={openSearch}
      />

      <NoticeBanner notice={store.notice} header={renderHeader?.()} />

      <div
        ref={boxRef}
        tabIndex={0}
        aria-label={props.ariaLabel ?? t('canvas.aria', undefined, messages)}
        className={cls('oc-viewport', classNames?.viewport)}
        onKeyDown={onKeyDown}
        onWheel={onWheel}
        onPointerDown={(event) => {
          setContextMenu(null)
          // 点卡 / 点空白都先让掉"选中的边"：两套选区不会同时活着（线的命中路径自己拦了这一笔）
          setSelectedEdgeId(null)
          /* 点空白 = "我不在改这一场了" ⇒ 抽屉收起。
             ⚠️ 判据是"这一笔落点不在任何一层有内容的东西上"，不是"拖拽钩子没抓到卡"：
             框选、平移画布、点左栏挑成员都会走到这一句，而那些地方作者可能正一边看着
             抽屉一边操作 —— 只有真的点在**空地上**才收起。 */
          const onChrome = (event.target as Element | null)?.closest?.(
            '[data-node], .oc-drawer, .oc-lanes, .oc-search, .oc-selection, .oc-context-menu, .oc-minimap, .oc-edge-add'
          )
          if (!onChrome) setEditingId(null)
          drag.onPointerDown(event)
        }}
        onPointerMove={drag.onPointerMove}
        onPointerUp={drag.onPointerUp}
        onContextMenu={(event) => {
          event.preventDefault()
          if (readOnly) return
          const rect = boxRef.current?.getBoundingClientRect()
          setContextMenu({
            x: event.clientX - (rect?.left ?? 0),
            y: event.clientY - (rect?.top ?? 0),
          })
        }}
      >
        {/* 网格底纹：纯视觉（不吸附）。放在世界层**之前**，只在卡片之间的空处露出来 */}
        {grid && <div className="oc-grid" style={grid} aria-hidden="true" />}

        <div
          className={cls('oc-world', classNames?.world)}
          style={{
            transform: containerTransform(state.view.viewport),
            width: bounds.width,
            height: bounds.height,
          }}
        >
          {/* 分组那一圈包络：画在边**之下**（它是背景，不该压住任何一条因果或一段正文）。
              框身只在作者正在看这一条时出现（`laneLook`），常驻的是名字那一小块 */}
          <LaneBandLayer
            bands={laneShapes.bands}
            focusId={laneLook}
            selectedIds={state.selection}
            onHover={setLaneHover}
            onSelect={pickLane}
            messages={messages}
          />

          <EdgeLayer
            nodes={layout.nodes}
            edges={layout.edges}
            selected={state.selection}
            selectedEdgeId={selectedEdgeId}
            onSelectEdge={selectEdge}
            onInsertBetween={readOnly ? undefined : insertOnEdge}
            insertTitle={t('edge.insertTitle', { noun: data.schema.event.noun }, messages)}
            preview={
              connect.preview
                ? {
                    from: connect.preview.fromPoint,
                    to: connect.preview.to,
                    invalid: !!connect.preview.problem,
                  }
                : null
            }
            width={bounds.width}
            height={bounds.height}
            className={classNames?.edge}
          />

          {/* 拖动时的对齐参考线（最多一横一竖），画在边之上、卡之下 */}
          <GuideLayer guides={drag.guides} width={bounds.width} height={bounds.height} />

          {layout.nodes.map((placed) => {
            if (!visible.has(placed.id)) return null
            const node = store.nodeById(placed.id)
            if (!node) return null
            return (
              <div
                key={placed.id}
                className={cls('oc-slot', classNames?.node)}
                style={{
                  left: placed.x,
                  top: placed.y,
                  width: placed.width,
                  height: placed.height,
                }}
              >
                <NodeCard
                  node={node}
                  column={data.schema.event}
                  collapsed={store.isCollapsed(node.id)}
                  lanes={[...(node.groupIds ?? []), ...(node.threadIds ?? [])]
                    .map((laneId) => {
                      const lane = store.nodeById(laneId)
                      if (!lane) return null
                      const spec =
                        store.columnOf(laneId) === 'group' ? data.schema.group : data.schema.thread
                      return { id: laneId, name: nameOf(lane, spec), tone: laneTone(laneId) }
                    })
                    .filter((lane): lane is { id: string; name: string; tone: number } => !!lane)}
                  onDetachLane={readOnly ? undefined : (laneId) => detachLane(node.id, laneId)}
                  // 钉住一条标签是**看**的手势不是改的手势，所以只读那一档也给
                  onFocusLane={pickLane}
                  onOpenEditor={() => setEditingId(node.id)}
                  dimmed={!!litIds && !litIds.has(node.id)}
                  focusTone={
                    laneLook && focusMembers?.has(node.id) ? laneTone(laneLook) : undefined
                  }
                  connectState={
                    connect.preview?.targetId === node.id
                      ? connect.preview.problem
                        ? 'bad'
                        : 'ok'
                      : undefined
                  }
                  selected={store.isSelected(node.id)}
                  provisional={store.isProvisional(node.id)}
                  readOnly={readOnly}
                  hit={hitByNode.get(node.id)}
                  messages={messages}
                  renderBadge={renderNodeBadge}
                  renderActions={renderNodeActions}
                  renderStatus={renderNodeStatus}
                  onDelete={readOnly ? undefined : () => requestDelete(node.id)}
                  deleteEdges={
                    state.edges.filter((edge) => edge.from === node.id || edge.to === node.id)
                      .length
                  }
                  onCommitPayload={(payload) => store.commitPayload(node.id, payload)}
                  onToggleCollapse={() => actions.toggleCollapse(node.id)}
                  onStartConnect={
                    readOnly ? undefined : (side, event) => connect.start(node.id, side, event)
                  }
                />
              </div>
            )
          })}
          {/* 线那一条弧：画在卡**之上**（一条轨迹本来就要跨过几张卡的头顶），且不填色只描边 */}
          <LaneArcLayer
            arcs={laneShapes.arcs}
            focusId={laneLook}
            selectedIds={state.selection}
            onHover={setLaneHover}
            onSelect={pickLane}
            width={bounds.width}
            height={bounds.height}
            messages={messages}
          />
        </div>

        {lanesOpen && (
          <LanePanel
            sections={[
              { column: 'group', spec: data.schema.group, rows: state.groups },
              { column: 'thread', spec: data.schema.thread, rows: state.threads },
            ]}
            cards={state.events.map((row) => ({
              id: row.id,
              label: nameOf(row, data.schema.event),
            }))}
            members={laneMembers}
            expandedId={laneExpanded}
            focusId={laneFocus}
            hoverId={laneLook}
            pinnedId={lanePinned}
            unsettled={unsettledLanes}
            unassigned={unassignedIds.length}
            unassignedOnly={unassignedOnly}
            onToggleUnassigned={toggleUnassigned}
            readOnly={readOnly}
            messages={messages}
            onClose={() => setLanesOpen(false)}
            onExpand={setLaneExpandedDraft}
            onCreate={(column) => (column === 'group' ? createGroup() : createThread())}
            onDelete={(id) => requestDelete(id)}
            onCommitCell={commitLaneCell}
            onToggleCard={toggleCardInLane}
            onHover={setLaneHover}
            onPin={pickLane}
            onEditStart={(on) => {
              editingRef.current = on
            }}
          />
        )}

        {editingNode && (
          <NodeDrawer
            node={editingNode}
            column={data.schema.event}
            readOnly={readOnly}
            hit={hitByNode.get(editingNode.id)}
            messages={messages}
            badge={renderNodeBadge?.(editingNode)}
            actions={renderNodeActions?.(editingNode, {
              commit: (payload) => store.commitPayload(editingNode.id, payload),
              readOnly,
            })}
            status={renderNodeStatus?.(editingNode)}
            provisional={store.isProvisional(editingNode.id)}
            onStepPrev={editingIndex > 0 ? () => stepEditing(-1) : undefined}
            onStepNext={
              editingIndex >= 0 && editingIndex < layout.order.length - 1
                ? () => stepEditing(1)
                : undefined
            }
            onClose={() => setEditingId(null)}
            onEditStart={(on) => {
              editingRef.current = on
            }}
            onCellCommit={(key, text) => actions.commitCell('event', editingNode.id, key, text)}
          />
        )}

        {drag.marquee && (
          <div
            className="oc-marquee"
            style={{
              left: drag.marquee.x,
              top: drag.marquee.y,
              width: drag.marquee.width,
              height: drag.marquee.height,
            }}
          />
        )}

        {contextMenu && (
          <div
            className="oc-context-menu"
            style={{ left: contextMenu.x, top: contextMenu.y }}
            onPointerDown={(event) => event.stopPropagation()}
            onContextMenu={(event) => event.preventDefault()}
          >
            <button
              type="button"
              className="oc-context-item"
              onClick={() => {
                createEventAt({ x: contextMenu.x, y: contextMenu.y })
                setContextMenu(null)
              }}
            >
              {t('toolbar.newSequence', { noun: data.schema.event.noun }, messages)}
            </button>
            <button
              type="button"
              className="oc-context-item"
              onClick={() => {
                createGroup()
                setContextMenu(null)
              }}
            >
              {t('toolbar.newLane', { noun: data.schema.group.noun }, messages)}
            </button>
            <button
              type="button"
              className="oc-context-item"
              onClick={() => {
                createThread()
                setContextMenu(null)
              }}
            >
              {t('toolbar.newLane', { noun: data.schema.thread.noun }, messages)}
            </button>
          </div>
        )}

        {isEmpty && (
          <div className="oc-empty" onPointerDown={(event) => event.stopPropagation()}>
            <p>{t('empty.title', undefined, messages)}</p>
            {readOnly ? (
              <p>{t('empty.readOnly', undefined, messages)}</p>
            ) : (
              <>
                <p>{t('empty.hint', undefined, messages)}</p>
                <div className="oc-empty-actions">
                  <button
                    type="button"
                    className="oc-btn oc-btn-primary"
                    onClick={createEvent}
                    title={t(
                      'toolbar.newSequenceTitle',
                      { noun: data.schema.event.noun },
                      messages
                    )}
                  >
                    {t('toolbar.newSequence', { noun: data.schema.event.noun }, messages)}
                  </button>
                  <button
                    type="button"
                    className="oc-btn"
                    onClick={createGroup}
                    title={t('toolbar.newLaneTitle', { noun: data.schema.group.noun }, messages)}
                  >
                    {t('toolbar.newLane', { noun: data.schema.group.noun }, messages)}
                  </button>
                </div>
              </>
            )}
          </div>
        )}

        {searchOpen && (
          <SearchBar
            query={query}
            total={hits.length}
            at={hitAt}
            wrapped={wrapped}
            messages={messages}
            onQuery={setQuery}
            onStep={stepSearch}
            onClose={closeSearch}
          />
        )}

        {/* 小地图：全图的缩略 + 我现在看的是哪一块（点一下/拖动就跳过去，缩放不动） */}
        {layout.nodes.length > 0 && (
          <MiniMap
            nodes={layout.nodes}
            viewport={state.view.viewport}
            size={measured}
            onPan={(next) => store.setViewport(next)}
            messages={messages}
          />
        )}

        <HintBar
          drawn={visible.size}
          total={layout.nodes.length}
          window={windowRect}
          messages={messages}
          className={classNames?.hint}
        />

        {selectedNode && selectedColumn && (
          <SelectionBar
            column={selectedColumn}
            count={state.selection.length}
            canDeleteMany={selectionAllEvents}
            deleteEdges={
              selectedColumn === 'event'
                ? state.edges.filter(
                    (edge) =>
                      state.selection.includes(edge.from) || state.selection.includes(edge.to)
                  ).length
                : undefined
            }
            readOnly={readOnly}
            messages={messages}
            // 归标签：只有选区里有事件才给（分组与线不挂分组、也不挂线）
            assign={selectedColumn === 'event' ? assignMenus : []}
            // 只有事件是画布上的节点；分组/线是标签，没有"摆成一条线"这回事
            onAlign={selectionAllEvents ? arrangeSelection : undefined}
            onDistribute={
              selectionAllEvents && state.selection.length >= 3 ? distributeSelection : undefined
            }
            onDelete={() => {
              if (state.selection.length > 1) requestDeleteSelection()
              else requestDelete(selectedNode.id)
            }}
            onClear={() => store.select(null)}
          />
        )}

        {/* 选中一条边：这一排只做一件事 —— 删掉它（撤销会重建一条新号的回来） */}
        {selectedEdgeId && !readOnly && (
          <div className="oc-selection">
            <button
              type="button"
              className="oc-btn oc-btn-danger"
              title={t('connect.deleteTitle', undefined, messages)}
              onClick={() => {
                actions.removeEdge(selectedEdgeId)
                setSelectedEdgeId(null)
              }}
            >
              <Trash2 className="oc-ic-sm" />
              {t('connect.delete', undefined, messages)}
            </button>
          </div>
        )}

        {/* 拖端口时那一句说明：合法时说怎么连，不合法时当场说**为什么** */}
        {connect.preview && (
          <div
            className={'oc-connect-hint' + (connect.preview.problem ? ' oc-connect-hint-bad' : '')}
          >
            {connect.preview.problem
              ? connectProblemText(connect.preview.problem, messages)
              : t('connect.dragHint', undefined, messages) +
                (connect.preview.main ? '' : ' · ' + t('connect.branchHint', undefined, messages))}
          </div>
        )}
        {connect.notice && <div className="oc-connect-notice">{connect.notice}</div>}
      </div>
    </div>
  )
}

export type { OutlineCanvasProps }
export type { CanvasNodeData }
