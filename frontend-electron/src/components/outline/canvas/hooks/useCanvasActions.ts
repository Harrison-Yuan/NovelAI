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
import type { CanvasColumn, CanvasPoint, CanvasSchema, CanvasState } from '../types.ts'
import {
  clearPositions, createNode, deleteNode, moveNode, setCollapsed, setLanes, setPosition, updateCell,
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
  moveSelected: (state: CanvasState, step: number) => void
  commitCell: (column: CanvasColumn, id: string, key: string, text: string) => void
  toggleCollapse: (id: string) => void
  commitPosition: (id: string, from: CanvasPoint | undefined, to: CanvasPoint) => void
  clearAllPositions: (before: Record<string, CanvasPoint>) => void
  attachLane: (id: string, laneIds: string[]) => void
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
      if (store.getState().selection === id) store.select(null)
    },
    [store, schema, messages, write]
  )

  /** 改顺序 = 改**列表位置**。存储里没有 `order` 那一格可写，也不该有。 */
  const moveSelected = useCallback(
    (state: CanvasState, step: number) => {
      if (!state.selection) return
      if (store.columnOf(state.selection) !== 'sequence') return
      const at = state.sequence.findIndex((row) => row.id === state.selection)
      if (at < 0) return
      void store.dispatch(moveNode(ctx, 'sequence', state.selection, at + step), write)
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

  /** 松手那一下才成为**一条**命令：`from` 是起手那一格，撤销就回到起手那一格。 */
  const commitPosition = useCallback(
    (id: string, from: CanvasPoint | undefined, to: CanvasPoint) => {
      store.dispatch(setPosition(id, from, to))
    },
    [store]
  )

  const clearAllPositions = useCallback(
    (before: Record<string, CanvasPoint>) => {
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

  return {
    appendSequence,
    addLane,
    removeOne,
    moveSelected,
    commitCell,
    toggleCollapse,
    commitPosition,
    clearAllPositions,
    attachLane,
  }
}
