/**
 * 视图层 · 滚轮：平移与缩放是**两种动作**，不是一个
 *
 * ⚠️ 缩放必须按住 ⌘（或 Ctrl）：手一抖把整张画布缩没了，比多按一个键贵得多。
 * 普通滚轮 = 平移。
 *
 * 缩放的锚点是**光标**（`viewportMath.zoomAt`），不是容器中心 ——
 * 否则"我想看清这一段"每次都会把那一段推出视野。
 */
import { useCallback } from 'react'

import type { CanvasStore } from '../store/canvasStore.ts'
import type { CanvasViewport } from '../types.ts'
import { panBy, zoomAt } from '../engine/viewportMath.ts'

interface WheelTarget {
  current: HTMLDivElement | null
}

export function useWheelZoom(store: CanvasStore, boxRef: WheelTarget, viewport: CanvasViewport) {
  return useCallback(
    (event: React.WheelEvent) => {
      const rect = boxRef.current?.getBoundingClientRect()
      if (!rect) return
      const cursor = { x: event.clientX - rect.left, y: event.clientY - rect.top }
      if (event.ctrlKey || event.metaKey) {
        store.setViewport(zoomAt(viewport, event.deltaY < 0 ? 1.1 : 1 / 1.1, cursor))
        return
      }
      store.setViewport(panBy(viewport, -event.deltaX, -event.deltaY))
    },
    [store, boxRef, viewport]
  )
}
