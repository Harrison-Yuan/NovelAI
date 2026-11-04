/**
 * 视图层 · 大纲画布（**只**画 Store，只派发命令）—— 组件的根
 *
 * 这一只文件是那条铁律的落点：这里没有一处直接改数据 —— 每个动作都造一条命令交给
 * `CanvasStore`，Store 改完再通知回来重画。引擎层那几只纯函数（`viewportMath` / `dragMath` /
 * `canvasLayout` / `viewportCull` / `canvasShortcuts` / `canvasSearch` / `canvasFocus`）
 * 在这里被调用，但它们不含状态 ⇒ 换掉渲染方式不动数据。
 *
 * ⚠️ **全场只有这一处 `transform:`**：容器套矩阵，节点坐标一动不动。
 * 给每个节点各算一份绝对位置是那类画布最贵的一种写法（2000 个节点 = 每次平移改 2000 个 left）。
 *
 * 六处与"画布最容易骗人"有关的做法，写死在这里而不是散在事件处理里：
 *
 * · **拖拽分两种**（`dragMath.dragTo`）：拖画布改容器矩阵；拖节点改那一格的世界坐标，
 *   而后者必须除以 `scale` —— 否则放大两倍时节点跑两倍快；
 * · **一次拖动 = 一条撤销**：见 `useDragSession`；
 * · **坐标不进内容**：视图态只经 `onViewStateChange` 报出去（`useViewStateSink`），
 *   组件自己一个存储 API 都不碰；
 * · **落点算归属、不算父子**：拖进哪一道 = 多挂一个标签。这里没有 `parent`；
 * · **一件动作只有一只回调**：新建/删除各只有一处实现（`createSequence` / `createLane` /
 *   `requestDelete`），工具条那两枚、卡片上那两枚、空画布那个起点与键盘**都调它们**。
 *   多一只入口就多一份"滚不滚、进不进编辑、要不要确认"的规矩，而那几份规矩迟早会漂；
 * · **"建完就交给作者"**：新建那一条要选中、要滚到看得见、要直接进 `headline` 那一格
 *   （`navigate.goTo`），三件事缺一件就是"按了个按钮什么也没发生"。
 *
 * 对外只有 props 那一套（见 `props.ts`）：数据 + 一条写通路 + 视图态两轨 + 只读 + 插槽 + 措辞 + 分槽类名。
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import type { CanvasNodeData } from './types.ts'
import { CanvasStore } from './store/canvasStore.ts'
import { layoutOutline, ORIGIN_X, ORIGIN_Y } from './engine/canvasLayout.ts'
import { visibleLanes, visibleNodeIds } from './engine/viewportCull.ts'
import { containerTransform, fitViewport, worldWindow, zoomAt } from './engine/viewportMath.ts'
import { searchNodes, stepHit } from './engine/canvasSearch.ts'
import { t } from './messages.ts'
import { useStoreState } from './hooks/useStoreState.ts'
import { useMeasuredBox } from './hooks/useMeasuredBox.ts'
import { useCanvasActions } from './hooks/useCanvasActions.ts'
import { useCanvasNavigate } from './hooks/useCanvasNavigate.ts'
import { useCanvasKeys } from './hooks/useCanvasKeys.ts'
import { useDragSession } from './hooks/useDragSession.ts'
import { useWheelZoom } from './hooks/useWheelZoom.ts'
import { useViewStateSink } from './hooks/useViewStateSink.ts'
import { Toolbar } from './chrome/Toolbar.tsx'
import { NoticeBanner } from './chrome/NoticeBanner.tsx'
import { LaneLayer } from './chrome/LaneLayer.tsx'
import { EdgeLayer } from './chrome/EdgeLayer.tsx'
import { HintBar } from './chrome/HintBar.tsx'
import { SelectionBar } from './chrome/SelectionBar.tsx'
import { SearchBar } from './chrome/SearchBar.tsx'
import { NodeCard } from './nodes/NodeCard.tsx'
import type { OutlineCanvasProps } from './props.ts'
import './styles/outline-canvas.css'

/** 分槽类名：每槽只往上**加**一个类名，不替换组件自己的那一个（覆写样式不靠 !important）。 */
function cls(base: string, extra: string | undefined): string {
  return extra ? `${base} ${extra}` : base
}

/**
 * "空白"= 不在任何一张卡、也不在任何一层浮块上。
 * 浮块各有各的双击语义（卡里那一下是选词、查找框那一下是双击选中输入），
 * 所以"双击空白加一条"只认**真的空白**那一片。
 */
function isBlankSpot(el: HTMLElement): boolean {
  return !el.closest('[data-node], .oc-empty, .oc-selection, .oc-search')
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

  // 措辞与只读是 props，随时可能变 ⇒ 跟着变（那两句都要现拿，不许停在第一次渲染那一帧）
  useEffect(() => store.setMessages(messages), [store, messages])
  useEffect(() => {
    store.setReadOnly(readOnly)
  }, [store, readOnly])

  /**
   * 调用方重新读数（`data` 换了引用）⇒ 换进来。
   *
   * ⚠️ **有没落盘的改动时不换**：那时候本地那一份才是作者正在写的东西，
   * 换掉就是把他没保存的一句演成"我刚才写了什么"。不声不响地跳过是这一族最坏的错，
   * 所以这一条与 `dirty` 那面旗是同一件事：旗还举着，工具条上就还看得见"正在写…"。
   */
  const lastDataRef = useRef(data)
  useEffect(() => {
    if (lastDataRef.current === data) return
    lastDataRef.current = data
    if (store.dirty || store.saving) return
    store.reload(data)
  }, [data, store])

  const actions = useCanvasActions(store, data.schema, messages, onPatch, props.newLaneFields)

  // ── 布局：每次都是纯函数重算（**坐标不进内容**，手动摆的覆盖投影）──
  const layout = useMemo(
    () =>
      layoutOutline({
        sequence: state.sequence,
        lane: state.lane,
        collapsed: state.view.collapsed,
        manual: state.view.positions,
      }),
    [state.sequence, state.lane, state.view.collapsed, state.view.positions, data.schema]
  )
  const bounds = useMemo(() => {
    let right = 1200
    let bottom = 720
    for (const node of layout.nodes) {
      right = Math.max(right, node.x + node.width + ORIGIN_X)
      bottom = Math.max(bottom, node.y + node.height + ORIGIN_Y)
    }
    for (const lane of layout.lanes) {
      right = Math.max(right, lane.x + lane.width + ORIGIN_X)
      bottom = Math.max(bottom, lane.y + lane.height + ORIGIN_Y)
    }
    return { width: right, height: bottom }
  }, [layout])

  /** 适应视图（按钮与 `⌘2` 共用这一只）：内容整块装进这一屏。 */
  const fitView = useCallback(() => {
    store.setViewport(
      fitViewport([{ x: 0, y: 0, width: bounds.width, height: bounds.height }], measured, 24)
    )
  }, [store, bounds.width, bounds.height, measured])

  // ⚠️ 裁切只决定"这一帧画哪些 DOM"：顺序、链线、计数一律从全量算（看不见 ≠ 不存在）
  const visible = visibleNodeIds(layout.nodes, state.view.viewport, measured, state.selection)
  const lanesShown = visibleLanes(layout.lanes, state.view.viewport, measured)

  /** 横道叫什么：取调用方点名那一格（组件不许猜"哪一格是它的名字"）。 */
  const laneName = useCallback(
    (id: string) => store.nodeById(id)?.cells[data.schema.lane.headline] ?? id,
    [store, data.schema.lane.headline]
  )

  // ── "把某一条摆到作者眼前"那一件事（新建 / 查找跳转 / 方向键 三种起因共用）──
  const navigate = useCanvasNavigate({ store, layout, size: measured, boxRef })

  // ── 增删改查那四件动作的**唯一**一对入口（工具条、卡片、空画布、键盘都调这几只）──
  const createSequence = useCallback(
    (afterId: string | null) => {
      const id = actions.appendSequence(store.getState(), afterId)
      navigate.goTo(id, data.schema.sequence.headline)
    },
    [actions, store, navigate, data.schema.sequence.headline]
  )
  const createLane = useCallback(() => {
    const id = actions.addLane()
    navigate.goTo(id, data.schema.lane.headline)
  }, [actions, navigate, data.schema.lane.headline])

  /**
   * 删**一条**（卡片上那枚 ✕、或点名哪一条的入口）。
   *
   * ⚠️ 删一卷**不再要两下**：这一口把"撤销"做成真的了（重建成新号 + 把别处被摘掉的标签补回去），
   * 于是误删有反悔的余地 —— 两次确认原本是**替代那不存在的撤销**，撤销真了，它就该撤掉。
   */
  const requestDelete = useCallback(
    (id: string | null) => {
      if (!id) return
      actions.removeOne(id)
    },
    [actions]
  )

  /** 删**当前选区**：全是行且不止一条才走批量；否则只删主选区那一条（不替混合选区做半截事）。 */
  const requestDeleteSelection = useCallback(() => {
    const ids = store.getState().selection
    if (ids.length > 1 && ids.every((id) => store.columnOf(id) === 'sequence')) {
      actions.removeMany(ids)
      return
    }
    requestDelete(store.primarySelection())
  }, [store, actions, requestDelete])

  // ── 查（只读也照常可用：它一个字节都不改）──
  const [searchOpen, setSearchOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [hitAt, setHitAt] = useState(-1)
  const [wrapped, setWrapped] = useState<'forward' | 'backward' | null>(null)

  const hits = useMemo(
    () =>
      searchOpen
        ? searchNodes({ sequence: state.sequence, lane: state.lane, schema: data.schema, query })
        : [],
    [searchOpen, state.sequence, state.lane, data.schema, query]
  )
  /** 命中集变了（换了字、或删掉了一条）就回到"还没跳过"：停在第 7 处而只剩 3 处是撒谎。 */
  useEffect(() => {
    setHitAt(-1)
    setWrapped(null)
  }, [query, hits])

  const stepSearch = useCallback(
    (step: number) => {
      const next = stepHit(hits.length, hitAt, step)
      if (next < 0) return
      const raw = hitAt + step
      // 跨过尽头那一趟必须说出来（静默回绕会让人以为按错了键）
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
    // 收起 = 那些淡黄的高亮一起收（下一次打开是新一轮查找，不该留着上一轮的结果）
    setQuery('')
    // ⚠️ 焦点要**交回去**：查找框卸载之后焦点落在 `body` 上，而画布那一路键（`Tab` / `Delete` / 方向键）
    //  挂在 `.oc-viewport` 上 —— 不接回来，"用完一次查找，键盘就哑了"，而作者只会以为画布坏了。
    boxRef.current?.focus()
  }, [boxRef])

  /** 每张卡该不该亮那一格：命中全部淡标，作者停着那一处再重一档（`NodeField` 只认这个读数）。 */
  const hitByNode = useMemo(() => {
    const map = new Map<string, { cellKey: string; current: boolean }>()
    hits.forEach((hit, index) =>
      map.set(hit.id, { cellKey: hit.cellKey, current: index === hitAt })
    )
    return map
  }, [hits, hitAt])

  useViewStateSink({ store, view: state.view, controlled: viewState, onChange: onViewStateChange })
  const onKeyDown = useCanvasKeys({
    store,
    actions,
    write: onPatch,
    editingRef,
    navigate,
    onCreateSequence: createSequence,
    onCreateLane: createLane,
    onDelete: requestDeleteSelection,
    onOpenSearch: openSearch,
    onFitView: fitView,
    onRequestClose,
  })
  const onWheel = useWheelZoom(store, boxRef, state.view.viewport)
  const drag = useDragSession({
    store,
    viewport: state.view.viewport,
    layout,
    boxRef,
    editingRef,
    onCommit: actions.commitPositions,
    onLaneHit: actions.attachLane,
    onLaneHitMany: actions.attachLaneMany,
    onReorder: actions.reorderSequence,
    onLaneMove: actions.moveLane,
  })

  // 键盘与右上角那排动作只认**主选区**（最后一个被选中的那一条）
  const primary = store.primarySelection()
  const selectedNode = primary ? store.nodeById(primary) : undefined
  const selectedColumn = primary ? store.columnOf(primary) : null
  /** 多选里全是队列那一列才给批量删（横道没有批量删这条通路）。 */
  const selectionAllSequence =
    state.selection.length > 1 && state.selection.every((id) => store.columnOf(id) === 'sequence')
  const allLanesCollapsed =
    state.lane.length > 0 && state.lane.every((row) => !!state.view.collapsed[row.id])
  const windowRect = worldWindow(state.view.viewport, measured)
  const isEmpty = !state.sequence.length && !state.lane.length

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
        counts={{ sequence: state.sequence.length, lane: state.lane.length }}
        readOnly={readOnly}
        extra={renderToolbarExtra?.({ sequence: state.sequence, lane: state.lane })}
        onAddSequence={() => createSequence(primary)}
        onUndo={() => void store.undo(onPatch)}
        onRedo={() => void store.redo(onPatch)}
        onZoom={(direction) => {
          const base = state.view.viewport
          const cursor = { x: measured.width / 2, y: measured.height / 2 }
          const factor = direction === 'reset' ? 1 / base.scale : direction === 'in' ? 1.2 : 1 / 1.2
          // 与滚轮那一处共用同一只换算（另写一份"看起来一样的"就是第二个家：
          // 按钮与 ⌘滚轮会在某一天给出两个不同的锚点）
          store.setViewport(zoomAt(base, factor, cursor))
        }}
        onAutoLayout={() => actions.clearAllPositions(state.view.positions)}
        onFitView={fitView}
        onAddLane={createLane}
        onOpenSearch={openSearch}
        allLanesCollapsed={allLanesCollapsed}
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
        onPointerDown={drag.onPointerDown}
        onPointerMove={drag.onPointerMove}
        onPointerUp={drag.onPointerUp}
        onDoubleClick={(event) => {
          // 双击空白 = 末尾加一条：与 `Enter` 那一条通路（`createSequence(null)`），不是新造的第二次
          if (readOnly || editingRef.current) return
          if (!isBlankSpot(event.target as HTMLElement)) return
          createSequence(null)
        }}
      >
        {/* 全场只有这一处 transform：容器套矩阵，节点坐标一动不动（手写画布的核心那一招） */}
        <div
          className={cls('oc-world', classNames?.world)}
          style={{
            transform: containerTransform(state.view.viewport),
            width: bounds.width,
            height: bounds.height,
          }}
        >
          <LaneLayer
            lanes={layout.lanes}
            shown={lanesShown}
            nameOf={laneName}
            unit={data.schema.lane.unit}
            dropAt={drag.laneDropAt}
            messages={messages}
            className={classNames?.lane}
          />

          <EdgeLayer
            nodes={layout.nodes}
            chain={layout.chain}
            labels={layout.labels}
            selected={state.selection}
            width={bounds.width}
            height={bounds.height}
            className={classNames?.edge}
          />

          {layout.nodes.map((placed) => {
            if (!visible.has(placed.id)) return null
            const node = store.nodeById(placed.id)
            if (!node) return null
            const column = data.schema[placed.kind]
            return (
              <div
                key={placed.id}
                className={cls('oc-slot', classNames?.node)}
                style={{ left: placed.x, top: placed.y, width: placed.width }}
              >
                <NodeCard
                  node={node}
                  column={column}
                  collapsed={store.isCollapsed(node.id)}
                  lanes={
                    placed.kind === 'sequence'
                      ? node.laneIds.map((laneId) => ({ id: laneId, name: laneName(laneId) }))
                      : []
                  }
                  onDetachLane={
                    readOnly ? undefined : (laneId) => actions.detachLane(node.id, laneId)
                  }
                  selected={store.isSelected(node.id)}
                  provisional={store.isProvisional(node.id)}
                  readOnly={readOnly}
                  hit={hitByNode.get(node.id)}
                  messages={messages}
                  renderBadge={renderNodeBadge}
                  renderActions={renderNodeActions}
                  renderStatus={renderNodeStatus}
                  // 只读时两枚一枚都不给：一排放着按不动的按钮比不放更糟（`SelectionBar` 同一条理由）。
                  // 「＋」只给队列那一张：横道是平表，"插在某条之后"对它没有意义（顺序归调用方）。
                  onInsertAfter={
                    readOnly || placed.kind !== 'sequence'
                      ? undefined
                      : () => createSequence(node.id)
                  }
                  onDelete={readOnly ? undefined : () => requestDelete(node.id)}
                  dropTarget={drag.dragOverId === node.id}
                  onCommitPayload={(payload) => store.commitPayload(node.id, payload)}
                  onEditStart={(on) => {
                    editingRef.current = on
                  }}
                  onCellCommit={(key, text) => actions.commitCell(placed.kind, node.id, key, text)}
                  onToggleCollapse={() => actions.toggleCollapse(node.id)}
                  onPointerDownCard={(event) => {
                    // 卡里那一笔留给拖拽；只有输入框里那一笔要停下来（别把焦点抢走）
                    if ((event.target as HTMLElement).isContentEditable) event.stopPropagation()
                  }}
                />
              </div>
            )
          })}
        </div>

        {/* 框选那一块（屏幕坐标，不套矩阵）：松手之前作者要看得见自己框住了哪一片 */}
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

        {/* 空画布也给一只起点：否则第一趟只能靠记住键盘上的 Tab —— 而这时还没有选区 */}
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
                    onClick={() => createSequence(null)}
                    title={t(
                      'toolbar.newSequenceTitle',
                      { noun: data.schema.sequence.noun },
                      messages
                    )}
                  >
                    {t('toolbar.newSequence', { noun: data.schema.sequence.noun }, messages)}
                  </button>
                  <button
                    type="button"
                    className="oc-btn"
                    onClick={createLane}
                    title={t('toolbar.newLaneTitle', { noun: data.schema.lane.noun }, messages)}
                  >
                    {t('toolbar.newLane', { noun: data.schema.lane.noun }, messages)}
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
            canDeleteMany={selectionAllSequence}
            readOnly={readOnly}
            messages={messages}
            onDelete={() => {
              if (state.selection.length > 1) requestDeleteSelection()
              else requestDelete(selectedNode.id)
            }}
            onMove={(step) => actions.moveSelected(state, step)}
            onClear={() => store.select(null)}
          />
        )}
      </div>
    </div>
  )
}

export type { OutlineCanvasProps }
export type { CanvasNodeData }
