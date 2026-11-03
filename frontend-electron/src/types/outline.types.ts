/**
 * 大纲模板相关类型定义
 */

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

/** 队列里的一行，或卷表里的一行。 */
export interface OutlineRowView {
  /** 事件的身份（`ev_003` 这种短名）；卷也是 id。 */
  id: string
  /** 事件用 id 当显示名，卷用 `name`。 */
  label: string
  cells: OutlineCell[]
  /** `pending` = agent 建的建议、作者还没打标；`null` = 没记过（视作已采纳）。 */
  adoption: 'pending' | 'approved' | null
  /** 只有事件带这个：它落在哪几卷（标签式，不设上限）。 */
  in_volumes: string[]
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
  volumes: OutlineRowView[]
  unknown_keys: OutlineUnknown[]
  event_count: number
  volume_count: number
  pending_count: number
  /** 格子名的产地：后端随读数一起交，界面照着念。 */
  cell_labels: {
    events: { key: string; label: string }[]
    volumes: { key: string; label: string }[]
  }
}

/**
 * 思维导图节点
 */
export interface MindMapNode {
  id: string
  topic: string // 节点主题/标题
  children?: MindMapNode[] // 子节点
  expanded?: boolean // 是否展开
  direction?: 'left' | 'right' // 方向（仅根节点的子节点）
  note?: string // 备注
  tags?: string[] // 标签
}

/**
 * 大纲模板
 */
export interface OutlineTemplate {
  id: string
  name: string // 模板名称
  description: string // 模板描述
  category: string // 分类（如：玄幻、都市、言情等）
  thumbnail?: string // 缩略图
  mindMap: MindMapNode // 思维导图根节点
  author?: string // 作者
  usageCount?: number // 使用次数
  createdAt?: string
  updatedAt?: string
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
