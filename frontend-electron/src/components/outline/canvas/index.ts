/**
 * 大纲画布组件的**唯一出口**
 *
 * 外面只许从这里拿。目录里那些 `engine/` `store/` `nodes/` `chrome/` `hooks/` 是内部结构，
 * 直接 import 它们等于绕开契约 —— 以后拆包时它们可以随时重组，而这一只文件的形状就是承诺。
 *
 * 组件与本项目之间**没有任何方向的依赖**：这一只目录里一条 `@/` 都不 import
 * （反向封条见 `backend/tests/test_outline_canvas.py`）。要接一个新数据源，
 * 只需要给它一份 `CanvasData` + 一条 `WritePatch`。
 */
export { OutlineCanvas } from './OutlineCanvas.tsx'
export type { OutlineCanvasProps, CanvasSlot, CanvasNodeSlotContext, WritePatch } from './props.ts'

export type {
  CanvasColumn,
  CanvasCommand,
  CanvasData,
  CanvasNodeData,
  CanvasNotice,
  CanvasPatch,
  CanvasPatchAction,
  CanvasPoint,
  CanvasReceipt,
  CanvasSchema,
  CanvasCellSpec,
  CanvasColumnSpec,
  CanvasState,
  CanvasViewState,
  CanvasViewport,
} from './types.ts'

export { CanvasStore } from './store/canvasStore.ts'
export type { CommandContext } from './store/canvasCommands.ts'

// ── 引擎层：调用方要做"滚到某一条"、"把浮层钉在某个节点上"时，必须拿得到同一套换算 ──
export {
  MIN_SCALE,
  IDENTITY,
  clampScale,
  containerTransform,
  fitViewport,
  panBy,
  panToReveal,
  screenToWorld,
  worldToScreen,
  worldWindow,
  zoomAt,
} from './engine/viewportMath.ts'
export type { Rect, Size } from './engine/viewportMath.ts'
export { layoutOutline, autoLayout, NODE_W, ORIGIN_X, ORIGIN_Y } from './engine/canvasLayout.ts'
export type { ChainLink, LabelLink, Layout, LayoutNode } from './engine/canvasLayout.ts'
export { laneHit, laneDropIndex, nodesInRect, hitNode, beginDrag, dragTo } from './engine/dragMath.ts'
export type { DragSession, DragTarget, Lane, LaneHit } from './engine/dragMath.ts'
export { visibleNodeIds, visibleLanes } from './engine/viewportCull.ts'
export { intentOf } from './engine/canvasShortcuts.ts'
export type { CanvasIntent } from './engine/canvasShortcuts.ts'
// 查与走：调用方想自己做一层查找/漫游（比如把画布嵌进别的面板）时，口径必须与组件里那一套同源
export { searchNodes, stepHit } from './engine/canvasSearch.ts'
export type { SearchHit, SearchInput } from './engine/canvasSearch.ts'
export { focusNodes, stepFocus } from './engine/canvasFocus.ts'
export type { FocusDirection, FocusInput, FocusNode } from './engine/canvasFocus.ts'

// ── 视图态那份东西的形状守卫（**存哪儿仍然是调用方的事**，这里只保证读回来的东西合法）──
export { emptyViewState, normalizeViewState } from './store/viewState.ts'

// ── 措辞：`{}` 覆盖其中几条就行，不想要中文默认值的人可以整份换掉 ──
export { t, zhCN } from './messages.ts'
export type { CanvasMessageKey, CanvasMessages, CanvasParams } from './messages.ts'

/**
 * ⚠️ 这一只出口**不 import 那份 CSS** —— 组件的样式在 `OutlineCanvas.tsx` 里带（仓里
 * `TimelineSlider.tsx` 同例）。留在这里的话，任何 node 侧的测试只要 `import './index.ts'`
 * 就会去加载 `.tsx`（`--experimental-strip-types` 不处理 JSX）与 `.css`，整族判据当场跑不起来。
 * 单独打包发布时，样式与入口各交一份给打包器，那时候再定分不发法。
 */
