/**
 * 视图层 · 把"用户想做的那件事"翻成一条命令交给 Store
 *
 * 这一只文件里唯一的判断是**该造哪条命令**；命令本身怎么改状态、怎么发补丁，
 * 全在 `store/canvasCommands.ts`。视图层不许直接改状态（铁律）。
 *
 * ⚠️ 新建那条**一格文字都不预填**。把上一条的几格抄进新条看着贴心，
 * 但那是在用户的数据里造一句他没说过的话 —— 而抄错了没人会发现。
 * 唯一允许的例外是调用方明确给的占位名（`addLane(preset)`，本项目拿它填横道的名字）：
 * 那是**摆在明面上的缺省值**，不是组件编的内容。
 */
import { useCallback } from 'react'

import type { CanvasStore, WritePatch } from '../store/canvasStore.ts'
import type { CommandContext } from '../store/canvasCommands.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasColumn, CanvasPointMove, CanvasSchema, CanvasState } from '../types.ts'
import {
  clearPositions, createNode, deleteMany, deleteNode, moveNode, setCollapsed, setCollapsedMany, setLanes,
  setLanesMany, setPositions, updateCell,
} from '../store/canvasCommands.ts'

/** 临时号只在画布里活着：**编号的家在调用方**（`store.isProvisional` 认的就是这个前缀）。 */
const TEMP_PREFIX = 'tmp'
let tempSeq = 0

export function makeTempId(column: CanvasColumn): string {
  tempSeq += 1
  return `${TEMP_PREFIX}:${column}:${tempSeq}`
}

/** 一列该有哪些格、每格填空串：**键名只来自那份 schema**（组件不许自己拼一份格名清单）。 */
function blankFields(schema: CanvasSchema, column: CanvasColumn): Record<string, string> {
  const fields: Record<string, string> = {}
  for (const cell of schema[column].cells) fields[cell.key] = ''
  return fields
}

export interface CanvasActions {
  /**
   * 有选区 = 在它**之后**插一条；没有 = 追到队尾。返回新建那条的号（临时号），
   * 调用方拿它去"滚到可见 + 直接进那一格"（`useCanvasNavigate`）。
   */
  appendSequence: (state: CanvasState, afterId: string | null) => string
  /** 新建一条横道（同样返回那条的号）：预填的几格来自 props（`newLaneFields`），组件自己**不编内容**。 */
  addLane: () => string
  /** 点名删哪一条：卡片上那枚 ✕、选区那排删、键盘 Delete 三条起因都汇到这一只（**不许各自去读"现在选中了谁"**）。 */
  removeOne: (id: string | null) => void
  /** 一次删掉一批（框选之后一次 Delete）：一条撤销。 */
  removeMany: (ids: string[]) => void
  moveSelected: (state: CanvasState, step: number) => void
  /** 拖到另一张卡身上 = 换到它那个位置（叙事顺序）；这一笔会让被拖那张的手动坐标失效。 */
  reorderSequence: (id: string, toIndex: number) => void
  commitCell: (column: CanvasColumn, id: string, key: string, text: string) => void
  toggleCollapse: (id: string) => void
  /** 一次收起 / 展开这一列所有的横道（一批 = 一条撤销）。 */
  toggleAllCollapsed: () => void
  /** 一批位置一起落（框选之后拖动 = 一条撤销）。 */
  commitPositions: (moves: CanvasPointMove[]) => void
  clearAllPositions: (before: Record<string, CanvasPointMove['to']>) => void
  attachLane: (id: string, laneIds: string[]) => void
  /** 一批行一起挂到同一道（`laneId` 交 `null` = 从所有横道摘掉）。 */
  attachLaneMany: (ids: string[], laneId: string | null) => void
  /** 从某一条横道里摘掉（卷标签上那枚 ×）。 */
  detachLane: (id: string, laneId: string) => void
  /** 卷卡上下拖 = 换它在那张平表里的位置。 */
  moveLane: (id: string, toIndex: number) => void
}

export function useCanvasActions(
  store: CanvasStore,
  schema: CanvasSchema,
  messages: CanvasMessages | undefined,
  write: WritePatch | undefined,
  newLaneFields?: Record<string, string>
): CanvasActions {
  const ctx: CommandContext = { schema, messages }

  const appendSequence = useCallback(
    (state: CanvasState, afterId: string | null) => {
      const found = afterId ? state.sequence.findIndex((row) => row.id === afterId) : -1
      const at = found < 0 ? state.sequence.length : found + 1
      const id = makeTempId('sequence')
      store.select(id)
      void store.dispatch(createNode(ctx, 'sequence', id, blankFields(schema, 'sequence'), [], at), write)
      return id
    },
    [store, schema, messages, write]
  )

  const addLane = useCallback(
    () => {
      const id = makeTempId('lane')
      // 调用方给的占位格（本项目 = 横道那一个名字）；没给就留空，**组件不许自己编内容**
      const fields = { ...blankFields(schema, 'lane'), ...(newLaneFields ?? {}) }
      store.select(id)
      void store.dispatch(createNode(ctx, 'lane', id, fields, []), write)
      return id
    },
    [store, schema, messages, write, newLaneFields]
  )

  const removeOne = useCallback(
    (id: string | null) => {
      if (!id) return
      const column = store.columnOf(id)
      if (!column) return
      void store.dispatch(deleteNode(ctx, column, id), write)
      // 删完只把它自己从选区里摘掉：多选时别的那几条还选着（框选一次要摆好几张是常态）
      store.deselect(id)
    },
    [store, schema, messages, write]
  )

  /** 一次删掉一批（框选之后一次 Delete）：几十条一次点掉，撤销也只按一次。 */
  const removeMany = useCallback(
    (ids: string[]) => {
      const rows = ids.filter((id) => store.columnOf(id) === 'sequence')
      if (!rows.length) return
      void store.dispatch(deleteMany(ctx, rows), write)
      for (const id of rows) store.deselect(id)
    },
    [store, schema, messages, write]
  )

  /** 改顺序 = 改**列表位置**。存储里没有 `order` 那一格可写，也不该有。 */
  const moveSelected = useCallback(
    (state: CanvasState, step: number) => {
      const id = state.selection.length ? state.selection[state.selection.length - 1] : null
      if (!id) return
      if (store.columnOf(id) !== 'sequence') return
      const at = state.sequence.findIndex((row) => row.id === id)
      if (at < 0) return
      void store.dispatch(moveNode(ctx, 'sequence', id, at + step), write)
    },
    [store, schema, messages, write]
  )

  /**
   * 拖到另一张卡身上 = 换到它那个位置。
   *
   * `dropPositions: [id]` 是必须的：这张卡可能被手动摆过，而换序之后它的"位置"由新下标决定
   * —— 留着那份绝对坐标，它会停在老地方、链却说它在另一处（两种说法各一份）。
   */
  const reorderSequence = useCallback(
    (id: string, toIndex: number) => {
      if (store.columnOf(id) !== 'sequence') return
      const at = store.getState().sequence.findIndex((row) => row.id === id)
      if (at < 0 || at === toIndex) return
      void store.dispatch(moveNode(ctx, 'sequence', id, toIndex, [id]), write)
    },
    [store, schema, messages, write]
  )

  const commitCell = useCallback(
    (column: CanvasColumn, id: string, key: string, text: string) => {
      void store.dispatch(updateCell(ctx, column, id, key, text), write)
    },
    [store, schema, messages, write]
  )

  const toggleCollapse = useCallback(
    (id: string) => {
      const before = store.isCollapsed(id)
      store.dispatch(setCollapsed(id, before, !before, messages))
    },
    [store, messages]
  )

  /** 一次收起 / 展开这一列**所有**横道：读一次现状、派一条命令（= 一条撤销）。 */
  const toggleAllCollapsed = useCallback(() => {
    const state = store.getState()
    if (!state.lane.length) return
    const before: Record<string, boolean> = {}
    for (const lane of state.lane) before[lane.id] = !!state.view.collapsed[lane.id]
    const all = Object.values(before).every(Boolean)
    store.dispatch(setCollapsedMany(before, !all, messages))
  }, [store, messages])

  /** 松手那一下才成为**一条**命令：`from` 是起手那一格，撤销就回到起手那一格。 */
  const commitPositions = useCallback(
    (moves: CanvasPointMove[]) => {
      if (!moves.length) return
      store.dispatch(setPositions(moves))
    },
    [store]
  )

  const clearAllPositions = useCallback(
    (before: Record<string, CanvasPointMove['to']>) => {
      store.dispatch(clearPositions({ ...before }))
    },
    [store]
  )

  /** 落点算归属：拖进哪道 = 多挂一个标签（**不是**换父节点）。只有队列那一列有归属。 */
  const attachLane = useCallback(
    (id: string, laneIds: string[]) => {
      // 横道卡不挂横道：放进来一条就是"给 events 里一个不存在的东西改归属"，
      // 后端会回「先刷新画布」——那句把人指到了错的方向（`setLanes` 那一道闸是第二道）。
      if (store.columnOf(id) !== 'sequence') return
      void store.dispatch(setLanes(ctx, id, laneIds), write)
    },
    [store, schema, messages, write]
  )

  /**
   * 一批行一起挂到同一道（框选之后拖进去一次）。
   *
   * 与单条那条是**两个入口、同一件事**：单条走 `setLanes`（那一道闸只认队列列），
   * 批量走 `setLanesMany`（同样只认队列列，横道卡进来直接过滤掉）。
   */
  const attachLaneMany = useCallback(
    (ids: string[], laneId: string | null) => {
      const changes = ids
        .filter((id) => store.columnOf(id) === 'sequence')
        .map((id) => {
          const row = store.nodeById(id)
          if (!row) return null
          const next = laneId === null ? [] : (row.laneIds.includes(laneId) ? row.laneIds : [...row.laneIds, laneId])
          return { id, laneIds: next }
        })
        .filter((change): change is { id: string; laneIds: string[] } => !!change)
      if (!changes.length) return
      void store.dispatch(setLanesMany(ctx, changes), write)
    },
    [store, schema, messages, write]
  )

  /** 从某一条横道里摘掉这一行（那枚 ×）：与"拖进「没归属」道"是同一个动作的两个入口。 */
  const detachLane = useCallback(
    (id: string, laneId: string) => {
      if (store.columnOf(id) !== 'sequence') return
      const row = store.nodeById(id)
      if (!row || !row.laneIds.includes(laneId)) return
      void store.dispatch(setLanes(ctx, id, row.laneIds.filter((x) => x !== laneId)), write)
    },
    [store, schema, messages, write]
  )

  /**
   * 卷卡上下拖 = 换它在那张平表里的位置（后端那四条动作里本来就有 `move`）。
   *
   * ⚠️ 换位会让**这一段里所有道的 y** 一起动，而排过位置的事件用的是绝对坐标 ⇒
   * 那些坐标必须一起丢（`dropPositions`）。**按数据算**，不看布局：
   * 这一段里被挪动的那些横道，加上所有挂在这些横道上的行。
   */
  const moveLane = useCallback(
    (id: string, toIndex: number) => {
      const state = store.getState()
      const from = state.lane.findIndex((row) => row.id === id)
      if (from < 0) return
      const to = Math.max(0, Math.min(toIndex, state.lane.length - 1))
      if (to === from) return
      const lo = Math.min(from, to)
      const hi = Math.max(from, to)
      const laneIds = state.lane.slice(lo, hi + 1).map((row) => row.id)
      const affected = state.sequence
        .filter((row) => row.laneIds.some((lid) => laneIds.includes(lid)))
        .map((row) => row.id)
      void store.dispatch(moveNode(ctx, 'lane', id, to, [...laneIds, ...affected]), write)
    },
    [store, schema, messages, write]
  )

  return {
    appendSequence,
    addLane,
    removeOne,
    removeMany,
    moveSelected,
    reorderSequence,
    commitCell,
    toggleCollapse,
    toggleAllCollapsed,
    commitPositions,
    clearAllPositions,
    attachLane,
    attachLaneMany,
    detachLane,
    moveLane,
  }
}
