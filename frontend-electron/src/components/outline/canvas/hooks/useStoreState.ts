/**
 * 视图层 · 与 Store 之间那一条订阅
 *
 * 铁律的形状：视图层**只读** `getState()`、**只经** `dispatch()` 改。
 * 于是这里没有一处 `setX(...)` 存着第二份内容 —— 那是"大纲在界面上的形状"长出第二个家的地方。
 *
 * ⚠️ 那第二只 `useState`（`tick`）不是冗余：`notice` / `saving` / `dirty` 挂在 Store 上而**不在**
 * `getState()` 那个对象里，`useSyncExternalStore` 拿的是快照引用 ⇒ 它们变了不会触发重绘。
 * 少了这一只，"正在写…"与那句拒绝就会永远停在第一次渲染的那一帧上。
 */
import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'

import type { CanvasStore } from '../store/canvasStore.ts'
import type { CanvasState } from '../types.ts'

export function useStoreState(store: CanvasStore): CanvasState {
  const subscribe = useCallback((onChange: () => void) => store.subscribe(onChange), [store])
  const snapshot = useSyncExternalStore(subscribe, () => store.getState())
  const [, tick] = useState(0)
  useEffect(() => store.subscribe(() => tick((n) => n + 1)), [store])
  return snapshot
}
