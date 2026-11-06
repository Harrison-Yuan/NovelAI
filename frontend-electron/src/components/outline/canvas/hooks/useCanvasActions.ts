/**
 * 视图层 · 把"用户想做的那件事"翻成一条命令交给 Store
 *
 * 这一只文件里唯一的判断是**该造哪条命令**；命令本身怎么改状态、怎么发补丁，
 * 全在 `store/canvasCommands.ts`。视图层不许直接改状态（铁律）。
 *
 * ⚠️ 新建那条**一格文字都不预填**。唯一允许的例外是调用方明确给的占位名
 * （`newGroupFields` / `newThreadFields`，本项目拿它填名字）：那是**摆在明面上的缺省值**，
 * 不是组件编的内容。
 */
import { useCallback } from 'react'

import type { CanvasStore, WritePatch } from '../store/canvasStore.ts'
import type { CommandContext, PasteEvent } from '../store/canvasCommands.ts'
import type { CanvasMessages } from '../messages.ts'
import type { CanvasColumn, CanvasPoint, CanvasPointMove, CanvasSchema } from '../types.ts'
import {
  clearPositions, createEdge, createNode, deleteEdge, deleteMany, deleteNode, insertEventBetween,
  pasteEvents as pasteEventsCommand, setCollapsed, setCollapsedMany, setPositions, setTags,
  setTagsMany, updateCell,
} from '../store/canvasCommands.ts'

/** 临时号只在画布里活着：**编号的家在调用方**（`store.isProvisional` 认的就是这个前缀）。 */
const TEMP_PREFIX = 'tmp'
let tempSeq = 0

export function makeTempId(column: CanvasColumn | 'edge'): string {
  tempSeq += 1
  return `${TEMP_PREFIX}:${column}:${tempSeq}`
}

/** 一列该有哪些格、每格填空串：**键名只来自那份 schema**。 */
function blankFields(schema: CanvasSchema, column: CanvasColumn): Record<string, string> {
  const fields: Record<string, string> = {}
  for (const cell of schema[column].cells) fields[cell.key] = ''
  return fields
}

export interface CanvasActions {
  /**
   * 新建一场戏。返回临时号，调用方拿去"滚到可见 + 直接进那一格"。
   *
   * `at` = 作者希望这张卡落在哪（画布坐标系）。给了就写进展示层坐标 ——
   * 新建一张**还没有任何边**的卡时，布局算不出它该在哪（拓扑层级恒为 0），
   * 于是"落在离手最近的地方"这件事只能由调用方说，组件不替它猜。
   */
  appendEvent: (at?: CanvasPoint) => string
  /** 新建一个分组（阶段/卷），预填名来自 props（`newGroupFields`）。 */
  addGroup: () => string
  /** 新建一条线（人物弧/矛盾/伏笔），预填名来自 props（`newThreadFields`）。 */
  addThread: () => string
  /** 新建一条因果边（分叉 / 合入 / 主线）。 */
  addEdge: (from: string, to: string, main: boolean) => string
  /**
   * 在一条已有因果边的**中间**插一场戏（线上那枚「＋」）：删旧边、建空卡、再接两条边。
   * 一次动作 = 一条撤销。**不写坐标**：新卡有进有出，布局自己算得出它该落在哪一列。
   */
  insertBetween: (from: string, to: string, main: boolean) => string
  /**
   * 粘贴一批（剪贴板里是**内容 + 归属标签**，不含边）。一次粘贴 = 一条撤销。
   * 返回临时号，调用方拿它做"粘完就选中"这类收尾。
   */
  pasteEvents: (items: Array<Omit<PasteEvent, 'tempId'>>) => string[]
  /** 点名删哪一条（事件 / 分组 / 线）。 */
  removeOne: (id: string | null) => void
  /** 一次删掉一批事件。 */
  removeMany: (ids: string[]) => void
  /** 删一条边。 */
  removeEdge: (id: string) => void
  commitCell: (column: CanvasColumn, id: string, key: string, text: string) => void
  toggleCollapse: (id: string) => void
  /** 一次收起 / 展开所有分组。 */
  toggleAllCollapsed: () => void
  commitPositions: (moves: CanvasPointMove[]) => void
  clearAllPositions: (before: Record<string, CanvasPointMove['to']>) => void
  /** 改一场戏属于哪些分组（`groupId` 交 `null` = 从所有分组摘掉）。 */
  setGroups: (id: string, groupIds: string[]) => void
  /** 改一场戏落在哪些线（`threadId` 交 `null` = 从所有线摘掉）。 */
  setThreads: (id: string, threadIds: string[]) => void
  /** 一批事件一起归到某分组。 */
  setGroupsMany: (ids: string[], groupId: string | null) => void
  /** 一批事件一起落到某条线。 */
  setThreadsMany: (ids: string[], threadId: string | null) => void
}

export function useCanvasActions(
  store: CanvasStore,
  schema: CanvasSchema,
  messages: CanvasMessages | undefined,
  write: WritePatch | undefined,
  newGroupFields?: Record<string, string>,
  newThreadFields?: Record<string, string>
): CanvasActions {
  const ctx: CommandContext = { schema, messages }

  const appendEvent = useCallback(
    (at?: CanvasPoint) => {
      const id = makeTempId('event')
      store.select(id)
      void store.dispatch(createNode(ctx, 'event', id, blankFields(schema, 'event')), write)
      // 坐标是展示层投影：`moveLiveMany` 只写视图态，不进撤销栈（一次新建 = 一条撤销），
      // 也不发补丁。回执回来换真号时，Store 会把这份坐标一起改名（`renameViewKeys`）。
      if (at) store.moveLiveMany({ [id]: at })
      return id
    },
    [store, schema, messages, write]
  )

  const addGroup = useCallback(
    () => {
      const id = makeTempId('group')
      const fields = { ...blankFields(schema, 'group'), ...(newGroupFields ?? {}) }
      store.select(id)
      void store.dispatch(createNode(ctx, 'group', id, fields), write)
      return id
    },
    [store, schema, messages, write, newGroupFields]
  )

  const addThread = useCallback(
    () => {
      const id = makeTempId('thread')
      const fields = { ...blankFields(schema, 'thread'), ...(newThreadFields ?? {}) }
      store.select(id)
      void store.dispatch(createNode(ctx, 'thread', id, fields), write)
      return id
    },
    [store, schema, messages, write, newThreadFields]
  )

  const addEdge = useCallback(
    (from: string, to: string, main: boolean) => {
      const id = makeTempId('edge')
      void store.dispatch(createEdge(ctx, id, from, to, main), write)
      return id
    },
    [store, schema, messages, write]
  )

  const insertBetween = useCallback(
    (from: string, to: string, main: boolean) => {
      const id = makeTempId('event')
      const left = makeTempId('edge')
      const right = makeTempId('edge')
      store.select(id)
      void store.dispatch(
        insertEventBetween(ctx, id, blankFields(schema, 'event'), {
          from, to, main, tempLeftId: left, tempRightId: right,
        }),
        write
      )
      return id
    },
    [store, schema, messages, write]
  )

  const pasteEvents = useCallback(
    (entries: Array<Omit<PasteEvent, 'tempId'>>) => {
      if (!entries.length) return []
      const items: PasteEvent[] = entries.map((entry) => ({ ...entry, tempId: makeTempId('event') }))
      // 粘出来的那几张就是新的选区（接着按 Delete / 对齐都指它们）
      store.selectMany(items.map((item) => item.tempId))
      void store.dispatch(pasteEventsCommand(ctx, items), write)
      return items.map((item) => item.tempId)
    },
    [store, schema, messages, write]
  )

  const removeOne = useCallback(
    (id: string | null) => {
      if (!id) return
      const column = store.columnOf(id)
      if (!column) return
      void store.dispatch(deleteNode(ctx, column, id), write)
      store.deselect(id)
    },
    [store, schema, messages, write]
  )

  const removeMany = useCallback(
    (ids: string[]) => {
      const rows = ids.filter((id) => store.columnOf(id) === 'event')
      if (!rows.length) return
      void store.dispatch(deleteMany(ctx, rows), write)
      for (const id of rows) store.deselect(id)
    },
    [store, schema, messages, write]
  )

  const removeEdge = useCallback(
    (id: string) => {
      void store.dispatch(deleteEdge(ctx, id), write)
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

  const toggleAllCollapsed = useCallback(() => {
    const state = store.getState()
    if (!state.groups.length) return
    const before: Record<string, boolean> = {}
    for (const group of state.groups) before[group.id] = !!state.view.collapsed[group.id]
    const all = Object.values(before).every(Boolean)
    store.dispatch(setCollapsedMany(before, !all, messages))
  }, [store, messages])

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

  const setGroups = useCallback(
    (id: string, groupIds: string[]) => {
      if (store.columnOf(id) !== 'event') return
      void store.dispatch(setTags(ctx, 'groupIds', id, groupIds), write)
    },
    [store, schema, messages, write]
  )

  const setThreads = useCallback(
    (id: string, threadIds: string[]) => {
      if (store.columnOf(id) !== 'event') return
      void store.dispatch(setTags(ctx, 'threadIds', id, threadIds), write)
    },
    [store, schema, messages, write]
  )

  const setGroupsMany = useCallback(
    (ids: string[], groupId: string | null) => {
      const changes = ids
        .filter((id) => store.columnOf(id) === 'event')
        .map((id) => {
          const row = store.nodeById(id)
          if (!row) return null
          const cur = row.groupIds ?? []
          const next = groupId === null ? [] : (cur.includes(groupId) ? cur : [...cur, groupId])
          return { id, values: next }
        })
        .filter((change): change is { id: string; values: string[] } => !!change)
      if (!changes.length) return
      void store.dispatch(setTagsMany(ctx, 'groupIds', changes), write)
    },
    [store, schema, messages, write]
  )

  const setThreadsMany = useCallback(
    (ids: string[], threadId: string | null) => {
      const changes = ids
        .filter((id) => store.columnOf(id) === 'event')
        .map((id) => {
          const row = store.nodeById(id)
          if (!row) return null
          const cur = row.threadIds ?? []
          const next = threadId === null ? [] : (cur.includes(threadId) ? cur : [...cur, threadId])
          return { id, values: next }
        })
        .filter((change): change is { id: string; values: string[] } => !!change)
      if (!changes.length) return
      void store.dispatch(setTagsMany(ctx, 'threadIds', changes), write)
    },
    [store, schema, messages, write]
  )

  return {
    appendEvent,
    addGroup,
    addThread,
    addEdge,
    insertBetween,
    pasteEvents,
    removeOne,
    removeMany,
    removeEdge,
    commitCell,
    toggleCollapse,
    toggleAllCollapsed,
    commitPositions,
    clearAllPositions,
    setGroups,
    setThreads,
    setGroupsMany,
    setThreadsMany,
  }
}
