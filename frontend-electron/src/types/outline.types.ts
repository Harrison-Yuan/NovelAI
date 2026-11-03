/**
 * 大纲模板相关类型定义
 */

// ═══════════════════════════════════════════════════════════
// 大纲**读侧投影**（后端 `app/services/world_bible/outline_view.py` 的 `to_api()`）
//
// ⚠️ 这份面与 `Outline`（模型那份 Volume→Arc→PlotPoint）**不是一回事**，也不该是：
// 模型那份在读不懂盘上形状时会被换成一空对象交给界面，于是"我们没读进来"演成
// "作者没写"（作者真书实测：盘上 6 卷 9136 字，面板画空态）。投影这一族字段
// （`exists / parsable / meta / slots / from / dropped_keys`）存在的唯一理由就是
// 让界面**能**说这三句真话。少接一格，那一格的内容就又在界面上凭空消失一次。
// ═══════════════════════════════════════════════════════════

export interface OutlineSlot {
  key: string
  text: string
}

export interface OutlineRowView {
  /** 标题（一章、一卷、一条伏笔的名字）。机器 id 不在这里 —— 后端不许把它拼进来。 */
  heading: string
  /** 正文那一格（来自 `function` / `what_happens` / `description` 之一，见 source_key）。 */
  text: string
  /** 正文是从盘上哪一格读的。报出来，不装作它是模型的字段。 */
  source_key: string
  /** 这一行**来自顶层哪个键** —— 界面的分组就是它。 */
  from: string
  extra: string[]
  /** 除标题与正文之外那些各说一件事的槽（他要 / 他以为 / 卷末赌注…），逐格留着。 */
  slots: OutlineSlot[]
}

export interface OutlinePartView {
  title: string
  /** "第1—12章"这种**照抄的文本**，不是引用：显示位置与编号今天没有可解引用的产地。 */
  span: string
  depth: number
  /** 这一组**最初来自顶层哪个键**（`volumes` / `acts` …）。与 `OutlineRowView.from` 同一件事。 */
  origin: string
  notes: OutlineSlot[]
  rows: OutlineRowView[]
}

export interface OutlineDropped {
  key: string
  shape: string
}

export interface OutlineView {
  exists: boolean
  parsable: boolean
  parse_error: string
  parts: OutlinePartView[]
  top_rows: OutlineRowView[]
  /** 这份文件的自述（书名 / 一句话 / 主题 / 目标手感…）。空壳不算内容，故单列一格。 */
  meta: OutlineSlot[]
  dropped_keys: OutlineDropped[]
  row_count: number
  part_count: number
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
