/**
 * 视图层 · "把某一条摆到作者眼前"这一件事（**只此一处**）
 *
 * 为什么单独一只 hook：新建一条、搜索跳到一条、方向键走到一条 —— 那是同一个动作的三种起因。
 * 分成三处各写一遍"滚动 + 选中"，迟早有一处只 `select()` 不滚，而现象是：
 * 作者按下「＋」，屏幕上**什么都没发生**（那条卡在视口外；裁切那里会把它渲出来，
 * 但"渲染了"从来不等于"看得见"）。
 *
 * 三个做法各有理由，不许顺手简化：
 *
 * · **换算只走 `panToReveal`**（它内部又只走 `worldToScreen`）：这里绝不出现第二个矩阵公式，
 *   否则它与滚轮缩放那一头会在某一天给出两个不同的锚点；
 * · **等下一次提交再收尾**：派发新建之后，本帧的布局里还没有那张卡；而聚焦某一格更晚 ——
 *   要等视口移过去、裁切放它进 DOM 之后才查得到。所以这一件事用**一次待办 + 每次提交再看一眼**
 *   来做（`useEffect` 跑在 DOM 改完之后），而不是自己拿 rAF 猜几帧；
 * · **`MAX_FRAMES` 是上限不是等待策略**：追不到说明那张卡已经不在了（被删、落盘失败被回滚），
 *   继续追就是一只永不落地的循环。
 */
import { useCallback, useEffect, useState } from 'react'

import type { CanvasStore } from '../store/canvasStore.ts'
import type { Layout } from '../engine/canvasLayout.ts'
import type { Size } from '../engine/viewportMath.ts'
import { panToReveal } from '../engine/viewportMath.ts'
import { focusNodes, stepFocus } from '../engine/canvasFocus.ts'
import type { FocusDirection } from '../engine/canvasFocus.ts'

/** 追几次提交就放手（见头部那条：追不到 = 那张卡不在了，不是慢）。 */
const MAX_FRAMES = 4

interface NavigateJob {
  id: string
  /** 到了之后要不要直接进这一格打字（新建那一条：作者的下一步就是写它）。 */
  cellKey?: string
  phase: 'reveal' | 'focus'
  frames: number
}

interface NavigateArgs {
  store: CanvasStore
  layout: Layout
  size: Size
  /** 那块可聚焦画布（格子在它下面，聚焦某一格要从它身上查）。 */
  boxRef: { current: HTMLDivElement | null }
}

export interface CanvasNavigate {
  /** 方向键走到相邻那一张：选中 + 滚到可见。 */
  focusStep: (direction: FocusDirection) => void
  /** 选中某一张 + 滚到可见（`editCellKey` = 到位后直接进那一格打字）。 */
  goTo: (id: string, editCellKey?: string) => void
}

/** 把某一张**移进可视区**。返回 `false` = 这一份布局里还没有它。 */
function revealNow(store: CanvasStore, layout: Layout, size: Size, id: string): boolean {
  const box = layout.nodes.find((node) => node.id === id)
  if (!box) return false
  const viewport = store.getState().view.viewport
  const next = panToReveal(viewport, { x: box.x, y: box.y, width: box.width, height: box.height }, size)
  // 已经看得见就一个像素都不动（最小平移）；不许因为"值一样但换了个对象"多报一次视图态
  if (next.x !== viewport.x || next.y !== viewport.y) store.setViewport(next)
  return true
}

/** 直接进某一格打字。`data-node` / `data-cell` 是卡与格的**定位钩子**（不是给作者看的字）。 */
function focusCellNow(boxRef: { current: HTMLDivElement | null }, id: string, cellKey: string): boolean {
  const sel = `[data-node="${CSS.escape(id)}"] [data-cell="${CSS.escape(cellKey)}"]`
  const el = boxRef.current?.querySelector<HTMLElement>(sel)
  if (!el) return false
  // preventScroll：那一下平移由 `panToReveal` 说了算，浏览器自己滚会把矩阵演歪
  el.focus({ preventScroll: true })
  return true
}

export function useCanvasNavigate(args: NavigateArgs): CanvasNavigate {
  const { store, layout, size, boxRef } = args
  // 名字不叫"待办那一族"：本项目里那个词指的是采纳态（待批），这里的活是"下一次提交再补一半"
  const [job, setJob] = useState<NavigateJob | null>(null)

  useEffect(() => {
    if (!job) return
    // 新建那一刻记的是**临时号**；回执回来之后 Store 已经把它换成真号。
    // 不在这里过一遍别名表的话，这一趟就永远追不到那张卡（最多追 4 帧然后放弃）——
    // 现象是"新建了一条，画布没滚过去、也没进那一格"。
    const id = store.resolveId(job.id)
    if (job.phase === 'reveal') {
      // 滚到位之后：要编辑就把这件事换成"下一阶段"（下一次提交再跑一遍，那时 DOM 已经有了）
      if (revealNow(store, layout, size, id)) {
        setJob(job.cellKey ? { ...job, id, phase: 'focus', frames: 0 } : null)
      } else {
        setJob(job.frames + 1 >= MAX_FRAMES ? null : { ...job, id, frames: job.frames + 1 })
      }
      return
    }
    if (focusCellNow(boxRef, id, job.cellKey ?? '')) setJob(null)
    else setJob(job.frames + 1 >= MAX_FRAMES ? null : { ...job, id, frames: job.frames + 1 })
  }, [job, store, layout, size, boxRef])

  const goTo = useCallback(
    (id: string, editCellKey?: string) => {
      // ⚠️ **收起着的分组**里那一条，先把它那个分组展开：不展开就等于"搜到了、跳不过去"。
      // 展开**不进撤销栈**（那是"看得见"的前提，不是他对内容做的一次动作）。
      const group = store.nodeById(id)?.groupIds?.find((gid) => store.columnOf(gid) === 'group')
      if (group && store.isCollapsed(group)) store.expandCollapsed(group)
      store.select(id)
      setJob({ id, cellKey: editCellKey, phase: 'reveal', frames: 0 })
    },
    [store]
  )

  const focusStep = useCallback(
    (direction: FocusDirection) => {
      const current = store.primarySelection()
      const next = stepFocus({ nodes: focusNodes(layout), chain: layout.order, current, direction })
      if (!next || next === current) return
      goTo(next)
    },
    [store, layout, goTo]
  )

  return { focusStep, goTo }
}
