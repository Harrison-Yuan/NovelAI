/**
 * 大纲画布的类型（分层模型的**边界约定**，2026-11-03）
 *
 * 三层各守一件事，这三组类型就是它们的接缝：
 *
 * · **视图层**（`view/`）只把 Store 里的数据画出来，自己不含任何判断；
 * · **引擎层**（本文件之外那四只纯函数文件）只管画布的物理：矩阵、拖拽、布局、裁切；
 * · **数据层**（`canvasStore.ts`）是画布这一次会话的唯一真值 ——
 *   ⚠️ 注意它**不是大纲本体的唯一真值**：作者 2026-11-03 裁过「大纲的真值只住
 *   `world_bible/outline.json`，md 只是伴生产物」。Store 是**那份真值的本地副本 + 展示层投影**，
 *   内容改动经 `POST /api/outline/entry` 回盘，而 `CanvasViewState` 那一半**永不进盘**
 *   （它存 localStorage；存进 json 就是把投影当事实存，N46 同族，
 *   且下一次 `GET /api/outline` 会把它列进 `unknown_keys` 当众念出来）。
 *
 * ⚠️ 为什么这里的格子用 `Record<string, string>` 而不是写死五个字段名：
 * 格名与中文名的唯一产地是后端 `outline_view.EVENT_CELLS` / `VOLUME_CELLS`，随读数一起交
 * （`cell_labels`）。前端再声明一次 `hook/cause/happen/...` 就是第二个家 ——
 * 本体那天换成两条平列时，凡手抄处皆漏改，那笔账刚付过。
 */
import type { EntryAdoption } from '@/lib/entryAdoption'
import type {
  OutlineCell, OutlineCollection, OutlineEntryPatch, OutlineEntryReceipt, OutlineRowView, OutlineView,
} from '@/types/outline.types'

/** 条目种类 = 大纲那**两条平列**里的一列。**没有第三种**（三层树那天整条撤了）。 */
export type CanvasKind = 'event' | 'volume'

/** 一个画布节点 = 盘上的**那一条**。`kind` 决定它落在哪一列。 */
export interface CanvasNode {
  /** 条目身份（`ev_003` / `vol_001`）。**编号的家在后端**：新建时前端不许自己排。 */
  id: string
  kind: CanvasKind
  /** 键 = 后端 `cell_labels` 里的那几个 `key`；值 = 盘上那一份文本（空串就是"还没填"）。 */
  cells: Record<string, string>
  /** 只有事件带：它落在哪几卷的 id 上 —— 标签式，0 个 / 1 个 / 多个都行。 */
  inVolumes: string[]
  /** `pending` = agent 建的、作者还没批；`null` = 没记过（算已采纳）。 */
  adoption: EntryAdoption
  /** `agent` = 这条是建议；其余按后端原样带过来，画布只念不改。 */
  source: string | null
}

/**
 * 读侧投影的那几个形状**不在这里重复定义** —— 它们的家是
 * `@/types/outline.types`（`OutlineView` / `OutlineRowView` / `OutlineCell`），
 * 侧栏那块只读列表读的也是同一份。这里只是把名字带进来用。
 *
 * ⚠️ 为什么连一个"画布专用"的读数形状都不另立：同一份盘、两个消费者、两套形状，
 * 就是本仓那一族"面板看得见而注入段看不见"的入口（`world-bible.api.ts` 头部记过）。
 */
export type { OutlineView, OutlineRowView, OutlineCell, OutlineCollection, OutlineEntryPatch, OutlineEntryReceipt }

/** 发往 `POST /api/outline/entry` 的那一次补丁（形状与后端 `OutlineEntryRequest` 逐字对齐）。 */
export type EntryPatch = OutlineEntryPatch

/** 那条路的回执。`entry_id` / `index` / `shifted` 都以它为准，前端不许自己算。 */
export type EntryPatchReceipt = OutlineEntryReceipt

/** 视口 = 整个容器那一只矩阵（**不是**每个节点的绝对位置）。 */
export interface Viewport {
  x: number
  y: number
  scale: number
}

export interface Point {
  x: number
  y: number
}

/**
 * 展示层投影。**永不进 `outline.json`**（理由见本文件头部那条 ⚠️）。
 * 落点：localStorage，按作品分键。
 */
export interface CanvasViewState {
  viewport: Viewport
  positions: Record<string, Point>
  /** 折叠的节点（收起时只画 `happen` 那一格）。 */
  collapsed: Record<string, boolean>
}

/**
 * 一条可撤销的动作（命令模式）。
 *
 * ⚠️ 发给后端的那次补丁是**按相位算**的（`patchFor`），不是命令身上挂一条固定的 patch：
 * 撤销一次新建要在盘上删掉它，重做又要建回来 —— 一份固定的 patch 做不到这件事，
 * 而"改一条可变对象里的 action"那种写法会让 redo 拿着上一条的下落发消息（犯过的错会自己复活）。
 */
export interface CanvasCommand {
  /** 说得出这一条做了什么（撤销栈里没有"未知操作"这种字符串）。 */
  readonly label: string
  /** 内容改动才需要落盘、才算脏；纯视图动作（拖动、折叠、缩放）只在本地可撤销。 */
  readonly content: boolean
  /** 撤销这一次时**能不能**把它恢复原样。不能的那一种必须说得出为什么（见 `undoBlocker`）。 */
  readonly revertible?: boolean
  /** 新建那条的本地临时号 —— 回执回来后由 Store 记进别名表（**编号的家在后端**）。 */
  readonly tempId?: string
  /** 落盘之后要把回执里的东西落地到哪一条（新建那条的真 id 在这里认回来）。 */
  adopt?(receipt: EntryPatchReceipt, state: MutableState): void
  /** 回执到了没有 —— 没到的那一条不许撤销（撤一个不知道有没有写进盘的东西最危险）。 */
  settled?(): boolean
  patchFor(phase: 'apply' | 'revert'): EntryPatch[]
  apply(store: MutableState): void
  revert(store: MutableState): void
}

/** 状态里"内容"那一半（Store 与命令共用，命令不许越过它去碰视图那一半的语义）。 */
interface CanvasContentState {
  /** 事件队列 —— **数组位置就是叙事顺序**，这里没有一个 `order` 字段。 */
  events: CanvasNode[]
  /** 卷的平表 —— 顺序是作者排的（卷一、卷二…），泳道按它排。 */
  volumes: CanvasNode[]
  /** 格名与中文名，从后端读数带来的，界面只念不拼。 */
  cellLabels: { events: { key: string; label: string }[]; volumes: { key: string; label: string }[] }
}

export interface MutableState extends CanvasContentState {
  view: CanvasViewState
  selection: string | null
}
