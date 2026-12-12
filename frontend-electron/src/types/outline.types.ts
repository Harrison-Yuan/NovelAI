/**
 * 大纲模板相关类型定义
 */

import type { ProposalSlot } from '@/lib/entryAdoption'

// ═══════════════════════════════════════════════════════════
// 大纲**读侧投影**（后端 `app/services/world_bible/outline_view.py` 的 `to_api()`）
//
// ⚠️ 这份面与写侧那个 `Outline` 模型**不是一回事**，也不该是：模型在读不懂盘上形状时会被
// 换成一空对象交给界面，于是"我们没读进来"演成"作者没写"（作者真书实测：盘上 6 卷 9136 字，
// 面板画空态）。投影这一族字段（`exists / parsable / missing_cells / unknown_keys`）
// 存在的唯一理由就是让界面**能**说这三句真话。少接一格，那一格的内容就又在界面上凭空消失一次。
//
// 2026-11-03 第 2 刀换本体：这一格的内容从三层树（卷→篇章→情节点）落成**两条平列** ——
// 一条事件队列 `events` 加一张卷的平表 `volumes`。于是界面上再也没有"这一行属于哪一卷"
// 那种层级要画：归属是事件身上的 `in_volumes` 标签，0 个、1 个或多个都行。
// 旧形状那些键（`parts / top_rows / meta / dropped_keys / row_count`）连同它们的家一起拆了。
// ═══════════════════════════════════════════════════════════

/** 一格：字段名、对作者说话的名字、文本，以及"它是不是空的"。 */
export interface OutlineCell {
  key: string
  /** 中文名**只住后端**（`outline_view.EVENT_CELLS` / `VOLUME_CELLS`），界面不许再拼一份。 */
  label: string
  text: string
  /** 空着的格子**照样在 `cells` 里**：作者要的正是"这一行有五个格子、还缺哪两格"。 */
  blank: boolean
}

/** 队列里的一行（事件），或分组/线表里的一行。 */
export interface OutlineRowView {
  /** 事件的身份（`ev_003` 这种短名）；分组/线也是 id。只在代码里用，不上屏。 */
  id: string
  /** 作者起的显示名；空着界面画「未命名」，**不拿 id 顶替**。 */
  label: string
  cells: OutlineCell[]
  /** `pending` = agent 建的建议、作者还没打标；`null` = 没记过（视作已采纳）。 */
  adoption: 'pending' | 'approved' | null
  /**
   * 待采纳的改法（v1.28）：后端 `outline_view._row_to_dict` 随每一行交出这一格。
   * ⚠️ `null`（没人提过改法）与 `undefined`（这条读路没交这一格）**不是一回事**，不许折叠。
   */
  proposed_edit?: ProposalSlot
  /** 只有事件带：属于哪几个分组（标签式，不设上限）。 */
  groups: string[]
  /** 只有事件带：落在哪几条线上（标签式，不设上限）。 */
  threads: string[]
  /** 只有事件带：写进哪几章（规范章身份 `chapter_00042`，标签式 0/1/N）。 */
  chapters: string[]
}

/** 一条因果边（后端 `Edge` 的投影）。 */
export interface OutlineEdge {
  id: string
  from_id: string
  to_id: string
  main: boolean
}

export interface OutlineMissing {
  /** `events 第 2 条 › happen` —— 作者能直接动手改的那种位置。 */
  where: string
  what: string
}

/** 盘上有、模型里没有的键 ⇒ 界面必须逐格念出来，不许静默。 */
export interface OutlineUnknown {
  key: string
  shape: string
}

export interface OutlineView {
  exists: boolean
  parsable: boolean
  parse_error: string
  missing_cells: OutlineMissing[]
  events: OutlineRowView[]
  edges: OutlineEdge[]
  groups: OutlineRowView[]
  threads: OutlineRowView[]
  unknown_keys: OutlineUnknown[]
  event_count: number
  group_count: number
  thread_count: number
  pending_count: number
  /** 这一屏里挂着待采纳改法的条数（后端 `to_api()` 随读数交，界面上的数只照它念）。 */
  proposal_count: number
  /** 格子名与那句"这格在填什么"的产地：后端随读数一起交，界面照着念，不许在这里再拼一份。 */
  cell_labels: {
    events: { key: string; label: string; hint: string }[]
    groups: { key: string; label: string; hint: string }[]
    threads: { key: string; label: string; hint: string }[]
  }
  /** 章身份 → 显示名（`第3章「清场夜」`）。显示名只有一个产地，界面不自己拼「第N章」。 */
  chapter_labels: Record<string, string>
}

/**
 * 大纲模板（列表摘要 + 详情共用）
 *
 * ⚠️ 模板的**唯一形状是画布**（`events / edges / groups / threads`）。旧那套
 * `mindMap` 树已经随展示层一并下线 —— 它既画不出画布的因果图，也没有任何一条
 * 从"看"到"用"的通路。`mindmap` 仍留在后端 JSON 里，但只作为**推导源**，不进界面。
 */
export interface OutlineTemplate {
  id: string
  name: string // 模板名称
  title?: string
  description: string // 模板描述
  category: string // 分类（opening / detailed / general）
  thumbnail?: string // 缩略图
  author?: string
  usageCount?: number
  createdAt?: string
  updatedAt?: string
  /** 后端已推导好画布数据 ⇒ 可套用。general 那批今天还没有，点进去只作参考。 */
  hasCanvas?: boolean
  /** 画布里的第一条数（列表上显示"含 N 场戏"）。 */
  eventCount?: number
}

/**
 * 大纲模板分类
 */
export interface OutlineCategory {
  id: string
  name: string
  icon?: string
  count?: number
}

// ═══════════════════════════════════════════════════════════
// 作者面**条目级**写通路（2026-11-03 画布那一刀）：`POST /api/outline/entry`
//
// 这两个形状放在这里而不是放画布目录里，是因为它们是 **API 的形状**：api 层、画布、
// 以后的别的面板都要用。放进组件目录就等于让"调用一条 HTTP 路由长什么样"住进某个
// 消费者的家里（本仓反复批过的那种错位：`world-bible.api.ts` 那三组零读者影子就是
// 各住各家最后没人说得清哪条还活着）。
//
// ⚠️ 与上面那份 `OutlineView` 不是一回事，也**不该**混成一份：
// `OutlineView` 是**读侧投影**（带中文名、带"缺哪一格"），这里的 `fields` 是**模型形状**
// （键名逐字来自后端 `outline_edit.editable_fields` 那份字段表）。
// 画布每次只交"这一条这几格"，从不拼整份文档 —— 拼整份就要在浏览器里倒推模型，
// 那是给"大纲的形状"另立一个家。
// ═══════════════════════════════════════════════════════════

/** 大纲里的四格条目列表名（`outline` 这一格有这四类：事件 / 边 / 分组 / 线）。 */
export type OutlineCollection = 'events' | 'edges' | 'groups' | 'threads'

/** 后端 `OutlineEntryRequest`。`action` 的三种与 `outline_edit.ENTRY_ACTIONS` 一一对应。 */
export interface OutlineEntryPatch {
  collection: OutlineCollection
  action: 'create' | 'update' | 'delete'
  /** create 不给（**编号的家在后端**：`outline_edit.next_entry_id`）；其余三种点名哪一条。 */
  entry_id?: string
  /** 只收模型里声明过的格；模型外的格后端当场拒（展示层坐标因此进不来）。 */
  fields?: Record<string, unknown>
  /** create=插进队列第几位；move=挪到第几位。列表位置就是叙事顺序，没有 `order` 可写。 */
  to_index?: number
}

/** 那条路的回执。⚠️ `entry_id` / `index` / `shifted` **以它为准**，前端不许自己算。 */
export interface OutlineEntryReceipt {
  collection: OutlineCollection
  action: string
  entry_id: string
  written: string[]
  /** 删卷时被摘掉标签的那几条事件 id（悬空标签不叫"归属为空"，叫账对不上）。 */
  unlinked: string[]
  index: number | null
  /** 挪完之后每一条的新位置（中间那几条各挪了一格，前端按 pop 之前那份顺序算会差一格）。 */
  shifted: Record<string, number>
  adoption: 'pending' | 'approved' | null
  source: string | null
  /**
   * 待采纳的改法（v1.28）。⚠️ 这条内容通路今天**不交**这一格：`outline_edit._reject_system_fields`
   * 明写它不许由内容那条路写，定夺走 `POST /api/bible/entry/proposal`。所以它是**可选**的：
   * `undefined` = 这份回执没交（不许折成 `null`，那会把画布上真实挂着的一条改法从屏幕上抹掉）。
   */
  proposed_edit?: ProposalSlot
}
