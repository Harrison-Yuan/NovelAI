/**
 * 视图层 · 一次"拖出连线"的会话（从卡片端口拖到另一张 / 拖到空白新建）
 *
 * 为什么单独一只 hook 而不是塞进 `useDragSession`：拖拽那一只是"挪位置"的一种量，
 * 而这里量的是**两个节点之间的关系**。混在一起会让"松手那一下到底改了坐标还是改了图"
 * 变成一串 if；分开之后各自只有一件事。
 *
 * 四条做法各有理由：
 * · **落点用布局矩形**（`connectMath.nodeAt`），不用 DOM —— 视口外的卡也必须连得上，
 *   而裁切只管画不画 DOM（"看不见 ≠ 不存在"这一族在 `dragMath` 里记过同样的理由）；
 * · **边拖边判**：悬停到不合法目标时预览线变红、提示语说出**为什么**（自连/重复/成环/主线冲突），
 *   而不是松手之后才弹一句"操作失败"；
 * · **松手在空白 = 新建一张接上**：画大纲时最常见的动作是"接着这一场往下写"，
 *   比"先建卡、再拖线"少一次操作；
 * · **松回自己 / 移出画布 = 放弃**：那是两次最常见的"我改主意了"，不该被当成错误弹提示。
 */
import { useCallback, useEffect, useRef, useState } from 'react'

import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasStore } from '../store/canvasStore.ts'
import type { CanvasPoint, CanvasViewport } from '../types.ts'
import type { Layout } from '../engine/canvasLayout.ts'
import { connectProblem, newFromProblem, nodeAt, portPoint } from '../engine/connectMath.ts'
import type { ConnectProblem, PortSide } from '../engine/connectMath.ts'
import { screenToWorld } from '../engine/viewportMath.ts'

export interface ConnectPreview {
  /** 起手那个端口（画布坐标系）。 */
  fromPoint: CanvasPoint
  /** 现在这条预览线的末端（吸到目标卡的入口上，或跟着指针）。 */
  to: CanvasPoint
  /** 这一条会是主线还是支线。 */
  main: boolean
  /** 悬停在目标卡上时的判断结果（`null` = 可以连 / 没悬停在任何卡上）。 */
  problem: ConnectProblem | null
  targetId: string | null
}

interface Session {
  from: string
  side: PortSide
  main: boolean
  /** 起手那一刻的视口：整个会话里用它换算（中途滚轮缩放不该让线跳） */
  viewport: CanvasViewport
}

interface ConnectArgs {
  store: CanvasStore
  layout: Layout
  boxRef: { current: HTMLDivElement | null }
  messages?: CanvasMessages
  /** 连到一张卡上：调用方去造边。 */
  onConnect: (from: string, to: string, main: boolean) => void
  /** 松手在空白：调用方在那个位置新建一张，再连上。 */
  onCreateFrom: (from: string, at: CanvasPoint, main: boolean) => void
}

/** 一句能念给作者听的理由（措辞的产地仍是 `messages`）。 */
export function connectProblemText(problem: ConnectProblem, messages?: CanvasMessages): string {
  const key = {
    self: 'connect.invalidSelf',
    duplicate: 'connect.invalidDuplicate',
    cycle: 'connect.invalidCycle',
    mainOut: 'connect.invalidMainOut',
    mainIn: 'connect.invalidMainIn',
  } as const
  return t(key[problem], undefined, messages)
}

const NOTICE_MS = 4000

export function useConnectSession(args: ConnectArgs) {
  const { store, layout, boxRef, messages, onConnect, onCreateFrom } = args
  const [session, setSession] = useState<Session | null>(null)
  const [preview, setPreview] = useState<ConnectPreview | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const noticeTimer = useRef<number | null>(null)

  useEffect(() => () => {
    if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current)
  }, [])

  const showNotice = useCallback((problem: ConnectProblem) => {
    setNotice(connectProblemText(problem, messages))
    if (noticeTimer.current !== null) window.clearTimeout(noticeTimer.current)
    noticeTimer.current = window.setTimeout(() => {
      setNotice(null)
      noticeTimer.current = null
    }, NOTICE_MS)
  }, [messages])

  /**
   * 回调每次渲染都是新的引用（调用方传的是内联箭头函数）。把它们放进 ref，
   * 会话那套 window 监听就**只依赖会话本身** —— 否则指针每动一帧都会重挂一次监听。
   */
  const latest = useRef({ onConnect, onCreateFrom, showNotice })
  useEffect(() => {
    latest.current = { onConnect, onCreateFrom, showNotice }
  })

  const start = useCallback(
    (from: string, side: PortSide, event: React.PointerEvent) => {
      if (event.button !== 0) return
      event.preventDefault()
      event.stopPropagation()
      const viewport = store.getState().view.viewport
      const main = !(event.altKey || event.shiftKey)
      setNotice(null)
      setSession({ from, side, main, viewport })
      const node = layout.nodes.find((item) => item.id === from)
      const point = node ? portPoint(node, side) : { x: 0, y: 0 }
      setPreview({ fromPoint: point, to: point, main, problem: null, targetId: null })
    },
    [store, layout]
  )

  // 一次会话一套 window 监听：指针可能滑出画布、也可能在别的卡上松开。
  useEffect(() => {
    if (!session) return
    const source = layout.nodes.find((node) => node.id === session.from)
    if (!source) {
      setSession(null)
      setPreview(null)
      return
    }
    const fromPoint = portPoint(source, session.side)
    const viewport = session.viewport

    /** 指针 → 画布坐标；出了画布那块就交回 `null`（移出 = 放弃，不是"在很远的地方新建"） */
    const worldAt = (clientX: number, clientY: number): CanvasPoint | null => {
      const rect = boxRef.current?.getBoundingClientRect()
      if (!rect) return null
      if (clientX < rect.left || clientX > rect.right || clientY < rect.top || clientY > rect.bottom) return null
      return screenToWorld(viewport, { x: clientX - rect.left, y: clientY - rect.top })
    }

    const move = (event: PointerEvent): void => {
      const at = worldAt(event.clientX, event.clientY)
      if (!at) {
        setPreview({ fromPoint, to: fromPoint, main: session.main, problem: null, targetId: null })
        return
      }
      const target = nodeAt(layout.nodes, at)
      const problem = target ? connectProblem(store.getState().edges, session.from, target.id, session.main) : null
      setPreview({
        fromPoint,
        to: target ? portPoint(target, 'in') : at,
        main: session.main,
        problem,
        targetId: target?.id ?? null,
      })
    }

    const finish = (event: PointerEvent, commit: boolean): void => {
      const at = commit ? worldAt(event.clientX, event.clientY) : null
      const target = at ? nodeAt(layout.nodes, at) : undefined
      setSession(null)
      setPreview(null)
      if (!at) return
      if (target && target.id === session.from) return // 松回自己 = 放弃
      if (!target) {
        // 空白新建：先问起点还有没有主线名额 —— 不先问就会先建出一张卡、再被后端拒掉那条边
        const blocked = newFromProblem(store.getState().edges, session.from, session.main)
        if (blocked) {
          latest.current.showNotice(blocked)
          return
        }
        latest.current.onCreateFrom(session.from, at, session.main)
        return
      }
      const problem = connectProblem(store.getState().edges, session.from, target.id, session.main)
      if (problem) {
        latest.current.showNotice(problem)
        return
      }
      latest.current.onConnect(session.from, target.id, session.main)
    }

    const up = (event: PointerEvent): void => finish(event, true)
    const key = (event: KeyboardEvent): void => {
      if (event.key !== 'Escape') return
      event.stopPropagation()
      setSession(null)
      setPreview(null)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    window.addEventListener('keydown', key, true)
    return () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      window.removeEventListener('keydown', key, true)
    }
  }, [session, layout, boxRef, store])

  const cancel = useCallback(() => {
    setSession(null)
    setPreview(null)
  }, [])

  return { preview, notice, start, cancel }
}
