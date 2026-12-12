/**
 * 画布组件的**公共类型**（`index.ts` 原样转出去）
 *
 * 这一层是组件与调用方之间唯一的接缝，所以它**一个项目词汇都不许有**：
 * 没有 `happen`、没有 `in_volumes`、没有 `pending`、没有 `events/volumes`。
 * 那些名字一律由调用方经 `CanvasSchema` 交进来 —— 组件开源出去之后，
 * 换一个数据源（另一套大纲、另一份 YAML、别的领域）只换 schema 与那两条读写通路。
 *
 * 三条线守在这里：
 *
 * · **内容 vs 展示**：`CanvasData` 那一半由 `onPatch` 落到调用方存的地方（本项目 = `outline.json`）；
 *   `CanvasViewState` 那一半**永不进内容**（本项目 = localStorage）。它存**哪**是调用方的事，
 *   组件只经 `onViewStateChange` 把这份东西报出去，自己不碰 localStorage、不碰任何存储。
 * · **格名不写死**：格子有哪些、对作者叫什么名字，产地在 `schema`（本项目的产地是后端
 *   `outline_view.EVENT_CELLS` / `VOLUME_CELLS`）。组件里再声明一次就是第二个家 ——
 *   本体那天换成两条平列时，凡手抄处皆漏改，那笔账刚付过。
 * · **`payload` 是黑盒**：调用方想在一行上带任何自己的东西（本项目带 `adoption`/`source`），
 *   组件**一个字段都不读**，整片交给插槽。于是"这一条是谁建的、作者批没批"这种判断
 *   全部留在项目侧，画布不知道也不需要知道。
 */

/** 三类实体的**角色名**（组件内部的稳定叫法，与调用方那三类叫什么无关）。 */
export type CanvasColumn = 'event' | 'group' | 'thread'

/** 一次可发给调用方的动作。**三个名字是画布的能力清单**，调用方认不认由它自己判。 */
export type CanvasPatchAction = 'create' | 'update' | 'delete'

/** 一格里对作者说话的名字。 */
export interface CanvasCellSpec {
  key: string
  label: string
  /**
   * 这一格在填什么（一句人话）。由**调用方**随 schema 交进来 —— 组件不许自己知道
   * 「押」「出钩」这些词在本项目里是什么意思，那正是本目录零本体知识的那条线。
   * 不传就什么都不加（这一格只挂名字，不编一句解释）。
   */
  hint?: string
}

/** 一列的形状：它叫什么、收起时画哪一格、有哪些格。 */
export interface CanvasColumnSpec {
  /** 发补丁时 `collection` 里那个名字（本项目交 `'events'` / `'volumes'`）。 */
  collection: string
  /** 对作者称呼这一列的说法，能直接接在「新建 / 删掉」后面（本项目：'一条事件' / '一卷'）。 */
  noun: string
  /** 数它的时候那个量词（本项目：'条' / '卷'）。读数那句是 `{n} {unit}`。 */
  unit: string
  /** 收起时画哪一格。**由调用方点名**：组件不许知道"哪一格是必填的那一格"。 */
  headline: string
  /**
   * 哪一格是**卡片名**（画在头部，替代 id 显示）。不声明 = 头部就显示 id。
   * ⚠️ 它是**显示名**而不是身份：改它不动 `id`，空着就回落到 id。
   */
  nameKey?: string
  /** 这一列的格子与中文名；顺序就是画出来的顺序。 */
  cells: CanvasCellSpec[]
}

/** 画布那**三类实体**的形状：事件卡 + 分组 + 线。组件里没有父子，边是独立的 `edges`。 */
export interface CanvasSchema {
  event: CanvasColumnSpec
  group: CanvasColumnSpec
  thread: CanvasColumnSpec
}

/** 一条因果边：`from` 这场戏引出 / 导致了 `to` 那场戏；`main` = 主线（读者读的顺序）。 */
export interface CanvasEdge {
  id: string
  from: string
  to: string
  main: boolean
}

/** 画布上的一行 = 盘上的那一条（事件 / 分组 / 线三用）。 */
export interface CanvasNodeData {
  /** 条目身份。**编号的家在调用方**：新建时组件不许自己排。 */
  id: string
  /** 键 = `schema` 里声明过的那几个 `key`；值 = 那一份文本（空串就是"还没填"）。 */
  cells: Record<string, string>
  /** 只有 `event` 用：属于哪几个分组 —— 标签式，0 / 1 / N 都行。 */
  groupIds?: string[]
  /** 只有 `event` 用：落在哪几条线上 —— 标签式，0 / 1 / N 都行。 */
  threadIds?: string[]
  /**
   * 只有 `event` 用：写进了哪几章 —— 标签式，0 / 1 / N 都行。
   *
   * ⚠️ 它与 `groupIds` / `threadIds` 同一族（一串 id 的标签），因此**必须是这一层的一等字段**，
   * 不许只住在 `payload` 里：命令那一层要照着它决定"重建这条时要交哪几格"，
   * 而组件读 `payload` 是禁的（那一格是调用方的私有读数）。
   * 显示名是另一件事，它留在 `payload.chapter_texts`（只有上屏要它）。
   */
  chapters?: string[]
  /** 调用方的私有读数（本项目放 `adoption` / `source`）。组件**不读**，只整片交给插槽。 */
  payload?: Record<string, unknown>
}

/** 一次读数：一张因果图（事件 + 边）+ 分组 + 线。 */
export interface CanvasData {
  schema: CanvasSchema
  /** 事件节点（一场戏）。叙事顺序由 `edges` 里 `main` 边决定，不是数组顺序。 */
  events: CanvasNodeData[]
  /** 因果边（分叉 / 合入 / 主线）。 */
  edges: CanvasEdge[]
  /** 分组（阶段/卷；name + goal）。 */
  groups: CanvasNodeData[]
  /** 线（人物弧/矛盾/伏笔；name）。 */
  threads: CanvasNodeData[]
}

/**
 * 发给调用方的那一次写。
 *
 * ⚠️ 组件**不知道**它落到哪：没有 URL、没有 `PUT`、没有"整份文档"这个概念。
 * 本项目由 `outlineCanvasBridge.ts` 转成 `POST /api/outline/entry` 那一个请求体。
 */
export interface CanvasPatch {
  collection: string
  action: CanvasPatchAction
  /** `create` 不给（编号的家在调用方）；其余三种点名哪一条。 */
  entry_id?: string
  /** 只带 `schema` 声明过的那些格。 */
  fields?: Record<string, unknown>
  /** `create` = 插进队列第几位；`move` = 挪到第几位。 */
  to_index?: number
}

/**
 * 那一次写的回执：**以它为准**，组件不许自己算。
 *
 * `entry_id` —— 新建那条的真号（在此之前它挂一个 `tmp:` 开头的临时号）。
 * `shifted` —— `move` 之后被挪动的那些条目的新位置（中间那几条各挪了一格，
 * 按 pop 之前那份顺序算会差一格，所以必须照回执重排）。
 * `node` —— 调用方想回写这一行的任何格（本项目用它带 `adoption`）。
 */
export interface CanvasReceipt {
  entry_id?: string
  index?: number | null
  shifted?: Record<string, number>
  node?: Partial<Omit<CanvasNodeData, 'id'>>
}

/** 视口 = 整个容器那一只矩阵（**不是**每个节点的绝对位置）。 */
export interface CanvasViewport {
  x: number
  y: number
  scale: number
}

export interface CanvasPoint {
  x: number
  y: number
}

/**
 * 一条"挪到这儿"的意图（框选之后一起挪 = 一批 = 一条撤销）。
 *
 * `from` 缺省 = 这条本来没有手动坐标（撤销时**删掉那一格**，让它回到布局算出来的位置），
 * 而不是"挪回 0,0" —— 后者会让撤销之后它仍挂着一份手动坐标，一键整理再也拉不回它。
 */
export interface CanvasPointMove {
  id: string
  from?: CanvasPoint
  to: CanvasPoint
}

/**
 * 展示层投影。**永不进内容**。
 * 组件在 `onViewStateChange` 里报出去，报给谁、存哪儿、什么时候读，全是调用方的事。
 */
export interface CanvasViewState {
  viewport: CanvasViewport
  positions: Record<string, CanvasPoint>
  /** 折叠的节点（收起时只画 `schema` 点名的那一格）。 */
  collapsed: Record<string, boolean>
  /**
   * 网格底纹开着没有（默认关）。**纯视觉**：只画格子，不吸附、不改任何落点 ——
   * 吸附只有对齐那一套（见 `engine/alignGuides.ts`），两套量化规则会互相抢。
   */
  grid?: boolean
  /**
   * 「只看待归组的」：把**已经挂了任何一条标签**的那些卡淡一档（纯视觉，与 `grid` 同待遇 ——
   * 不进撤销栈、不发补丁、不算脏）。
   *
   * ⚠️ 判据是"**一条都没挂**"，不是"没挂某一条"：一场戏可以同时属于两个分组（本体里归属是
   * 0/1/N 个标签），那些"归了两组"的卡在这一档里**不该**被当成待归组。
   */
  unassignedOnly?: boolean
}

/** 那一条可撤销的动作（命令模式）。 */
export interface CanvasCommand {
  /** 说得出这一条做了什么（撤销栈里没有"未知操作"这种字符串）。 */
  readonly label: string
  /** 内容改动才需要落盘、才算脏；纯视图动作（拖动、折叠、缩放）只在本地可撤销。 */
  readonly content: boolean
  /** 新建那条的本地临时号 —— 回执回来后由 Store 记进别名表（**编号的家在调用方**）。 */
  readonly tempId?: string
  /** 落盘之后要把回执里的东西落地到哪一条（新建那条的真 id 在这里认回来）。 */
  adopt?(receipt: CanvasReceipt, state: CanvasState): void
  /** 回执到了没有 —— 没到的那一条不许撤销（撤一个不知道有没有写进盘的东西最危险）。 */
  settled?(): boolean
  /**
   * 一次写入**成功之后**还要接着发的补丁。
   *
   * 只有一种来由：撤销"删掉一卷"时，新卷号要等 `create` 的回执回来才知道，
   * 而"把别处事件身上的标签改回新号"这件事只能在那之后发 —— 一条命令发多步，
   * 中间那一步的编号是上一步的产物。
   */
  followUp?(receipt: CanvasReceipt, phase: 'apply' | 'revert'): CanvasPatch[]
  /**
   * 后续补丁里的 `create` 回来之后，把它换成本地那一条。
   *
   * 只有当 followUp 会**新建**东西时才需要（目前只有"撤销删事件"：边的两端要等
   * 事件的新号回来才建得出来）。少了这一步，本地留着的还是那个已经被删的旧号，
   * 下一次编辑就会带着一个不存在的编号发出去。
   */
  adoptFollowUp?(receipt: CanvasReceipt, state: CanvasState): void
  patchFor(phase: 'apply' | 'revert'): CanvasPatch[]
  apply(state: CanvasState): void
  revert(state: CanvasState): void
}

/** 内容那一半（Store 与命令共用）。 */
export interface CanvasContentState {
  events: CanvasNodeData[]
  edges: CanvasEdge[]
  groups: CanvasNodeData[]
  threads: CanvasNodeData[]
}

/** Store 的全部状态：内容 + 展示层投影 + 选区。 */
export interface CanvasState extends CanvasContentState {
  view: CanvasViewState
  /**
   * 选区 = **一组 id**（框选 / Shift 点选），数组末尾那一条是**主选区**：
   * 键盘（Tab / Enter / Delete / 方向键）与右上角那排动作认它。
   *
   * ⚠️ 不许改回"一个 id + 一份 multi"那两格：两份选区各有各的过期时间，
   * 而"我到底选中了哪几条"必须只有一个答案。
   */
  selection: string[]
}

/**
 * 那一次写：由调用方注入。
 *
 * ⚠️ 组件**不 import 任何 api 文件**：注入这一条，测试里就能塞一只假的，
 * 而换一个后端（HTTP / 本地文件 / 内存）不动组件一根手指。
 */
export type WritePatch = (patch: CanvasPatch) => Promise<CanvasReceipt>

/** 落盘下落（`saved` = 那句拒绝之外的"写上了"；`refused` = 必须让作者看见的那一句）。 */
export interface CanvasNotice {
  kind: 'saved' | 'refused'
  text: string
}
