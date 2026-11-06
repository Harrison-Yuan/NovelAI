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
 * · 画节点：只有事件是节点卡；分组 / 线是标签（色签），不占排布；
 * · 画边：主线实线、支线虚线（`EdgeLayer`）；
 * · 归属（分组 / 线）不靠"拖进哪一道"改 —— 那是标签操作，走右键菜单。
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Trash2 } from 'lucide-react'

import type { CanvasNodeData, CanvasPoint, CanvasPointMove } from './types.ts'
import { CanvasStore } from './store/canvasStore.ts'
import { GAP_X, layoutOutline, NODE_W, ORIGIN_X, ORIGIN_Y, ROW_H } from './engine/canvasLayout.ts'
import { alignMoves, distributeMoves } from './engine/arrangeNodes.ts'
import type { AlignMode, DistributeAxis } from './engine/arrangeNodes.ts'
import { gridStyle } from './engine/canvasGrid.ts'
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
import { MiniMap } from './chrome/MiniMap.tsx'
import { HintBar } from './chrome/HintBar.tsx'
import { SelectionBar } from './chrome/SelectionBar.tsx'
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

  useEffect(() => store.setMessages(messages), [store, messages])
  useEffect(() => {
    store.setReadOnly(readOnly)
  }, [store, readOnly])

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
      }),
    [state.events, state.edges, state.view.collapsed, state.view.positions]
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
  const createGroup = useCallback(() => {
    const id = actions.addGroup()
    navigate.goTo(id, data.schema.group.headline)
  }, [actions, navigate, data.schema.group.headline])
  const createThread = useCallback(() => {
    const id = actions.addThread()
    navigate.goTo(id, data.schema.thread.headline)
  }, [actions, navigate, data.schema.thread.headline])

  const requestDelete = useCallback(
    (id: string | null) => {
      if (!id) return
      if (editingId === id) setEditingId(null)
      actions.removeOne(id)
    },
    [actions, editingId]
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

  const selectionAllEvents =
    state.selection.length > 1 && state.selection.every((id) => store.columnOf(id) === 'event')
  const allGroupsCollapsed =
    state.groups.length > 0 && state.groups.every((row) => !!state.view.collapsed[row.id])
  const windowRect = worldWindow(state.view.viewport, measured)
  const isEmpty = !state.events.length && !state.groups.length && !state.threads.length
  /** 网格底纹：开着且有东西可画时给的 CSS（步长/偏移都从视口现算，见 `engine/canvasGrid`）。 */
  const grid = state.view.grid ? gridStyle(state.view.viewport) : null

  return (
    <div
      className={cls('oc-root', classNames?.root ?? className)}
      style={style}
      data-oc-readonly={readOnly ? 'true' : undefined}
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
        gridOn={!!state.view.grid}
        onToggleGrid={() => store.setGrid(!state.view.grid)}
        onOpenSearch={openSearch}
        allGroupsCollapsed={allGroupsCollapsed}
        onToggleCollapseAll={actions.toggleAllCollapsed}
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
                  lanes={[]}
                  selected={store.isSelected(node.id)}
                  provisional={store.isProvisional(node.id)}
                  readOnly={readOnly}
                  hit={hitByNode.get(node.id)}
                  messages={messages}
                  renderBadge={renderNodeBadge}
                  renderActions={renderNodeActions}
                  renderStatus={renderNodeStatus}
                  onDelete={readOnly ? undefined : () => requestDelete(node.id)}
                  onCommitPayload={(payload) => store.commitPayload(node.id, payload)}
                  onToggleCollapse={() => actions.toggleCollapse(node.id)}
                  onStartConnect={
                    readOnly ? undefined : (side, event) => connect.start(node.id, side, event)
                  }
                />
              </div>
            )
          })}
        </div>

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
            readOnly={readOnly}
            messages={messages}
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
