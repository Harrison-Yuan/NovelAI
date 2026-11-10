/**
 * 视图层 · 展示层投影那条**唯一的出路**
 *
 * 组件**不碰任何存储**（不 `localStorage`、不 `fetch`、不写文件）：它只把
 * 视角 / 坐标 / 折叠这一份东西**报出去**，存哪儿、按什么键存、什么时候读，全是调用方的事。
 *
 * 三条时序上的做法各有理由：
 *
 * · **防抖 400ms**：拖一次节点在 60fps 下每帧都改一次视图态，不防抖就是每帧一次外部回调
 *   —— 调用方那侧多半是写存储，那会把主线程拖住。
 * · **卸载前补一次**（`flush`）：防抖那 400ms 等不到收窗那一下。少了这一次追报，
 *   用户最后摆好的位置与缩放会静默丢掉，而他会以为"这块画布记不住我摆的东西"。
 * · **受控那一份从外面进来时按值比**：只比引用会把"内容重新读数"那一次的等价对象
 *   当成一次视角改动，于是画布在他眼前跳位。
 */
import { useCallback, useEffect, useRef } from 'react'

import type { CanvasStore } from '../store/canvasStore.ts'
import type { CanvasViewState } from '../types.ts'

/** 与外部那一份投影"一样"的判据：三个部分各自比，不比引用。 */
function sameView(a: CanvasViewState, b: CanvasViewState): boolean {
  if (a.viewport.x !== b.viewport.x || a.viewport.y !== b.viewport.y || a.viewport.scale !== b.viewport.scale) return false
  if ((a.grid ?? false) !== (b.grid ?? false)) return false
  if ((a.unassignedOnly ?? false) !== (b.unassignedOnly ?? false)) return false
  if (keyCount(a.positions) !== keyCount(b.positions)) return false
  if (keyCount(a.collapsed) !== keyCount(b.collapsed)) return false
  for (const [id, p] of Object.entries(a.positions)) {
    const other = b.positions[id]
    if (!other || other.x !== p.x || other.y !== p.y) return false
  }
  for (const [id, on] of Object.entries(a.collapsed)) if (b.collapsed[id] !== on) return false
  return true
}

function keyCount(record: Record<string, unknown>): number {
  return Object.keys(record).length
}

const DEBOUNCE_MS = 400

interface ViewStateSinkArgs {
  store: CanvasStore
  /** 当前那份视图态（来自 Store 的快照，作为"这一帧变了"的凭据）。 */
  view: CanvasViewState
  /** 受控：外面给的那一份。给了就以它为准（外面可以主动把视角摆回去）。 */
  controlled?: CanvasViewState
  onChange?: (view: CanvasViewState) => void
}

export function useViewStateSink(args: ViewStateSinkArgs) {
  const { store, view, controlled, onChange } = args
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  /** `onChange` 每帧都可能是新函数，而卸载那一下必须用到**最后一次**那一份。 */
  const emitRef = useRef(onChange)
  emitRef.current = onChange
  const latestRef = useRef(view)
  latestRef.current = view

  const flush = useCallback(() => {
    if (timerRef.current) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }
    emitRef.current?.(latestRef.current)
  }, [])

  // 变了就重排一次防抖。**这一条的 cleanup 不许发事件** ——
  // 它每次 `view` 变化都会跑到，一发就把防抖变成"每帧都报"（当初就写错过这一处）。
  useEffect(() => {
    if (!emitRef.current) return
    if (timerRef.current) clearTimeout(timerRef.current)
    timerRef.current = setTimeout(() => {
      timerRef.current = null
      emitRef.current?.(latestRef.current)
    }, DEBOUNCE_MS)
  }, [view])

  // 卸载那一下追报一次：防抖那 400ms 等不到收窗。`view` 与 `store` 在一次会话里都换不掉，
  // 所以这一条 cleanup 只在卸载时跑到。
  useEffect(() => () => flush(), [flush])

  // 受控那一份从外面进来：按值比，等价就不动（否则一次重新读数会把画布弹回原位）
  useEffect(() => {
    if (!controlled) return
    if (sameView(controlled, store.viewState())) return
    store.setViewState(controlled)
  }, [controlled, store])
}
