/**
 * 矛盾这一格的字段清单与措辞（v1.33 的唯一产地）
 *
 * 起点是矛盾面板开出「新建」与「编辑」之前先还的一笔旧账：`getTypeLabel` 与
 * `getStatusLabel` 在面板与详情**各有一份表**，而且两份已经不一样了
 * （`person_vs_person` 在列表行上叫「人与人的矛盾」，进了详情叫「人与人」）。
 * 同一条矛盾在两块屏幕上叫两个名字，作者会以为是两种类型。这一族把它收成一处。
 *
 * 三份清单都不许在这里"顺手多加一格"，它们各自与后端逐字对账：
 * · `CONFLICT_TYPE_OPTIONS` / `CONFLICT_STATUS_OPTIONS` ↔ `models.ConflictType` /
 *   `models.ConflictStatus`（跨仓判据：`backend/tests/test_frontend_bible_routes.py`）；
 * · `CONFLICT_EDITABLE_FIELDS` ↔ `ConflictUpdateRequest` 那**五格**（门外两格
 *   `participants` / `timeline` 没有写入口 ⇒ 界面上不许摆一个填了没用的输入框）；
 * · `CONFLICT_CREATE_FIELDS` ↔ `ConflictCreateRequest` 那**四格**（状态由后端定
 *   `planning`，表单摆一条「状态」就是让作者猜一格他填了而系统不吃东西）。
 * 判据本体：`backend/tests/test_conflict_edit.py::test_the_edit_door_takes_exactly_the_five_opened_cells`。
 */

import type {
  ConflictStatus,
  ConflictType,
  CreateConflictRequest,
  UpdateConflictRequest,
} from '@/types/conflict.types'

/** 强度的那一段（后端 `Conflict.intensity` 写着 `ge=1, le=10`，两处控件共用这一份界） */
export const INTENSITY_MIN = 1
export const INTENSITY_MAX = 10
export const INTENSITY_DEFAULT = 5

/** 一条可选值：`value` 是后端那个键，`label` 是对作者说的话 */
export interface Choice<T extends string> {
  value: T
  label: string
}

export const CONFLICT_TYPE_OPTIONS: Choice<ConflictType>[] = [
  { value: 'internal', label: '内在矛盾' },
  { value: 'external', label: '外在矛盾' },
  { value: 'person_vs_person', label: '人与人的矛盾' },
  { value: 'person_vs_society', label: '人与社会的矛盾' },
  { value: 'person_vs_nature', label: '人与自然的矛盾' },
  { value: 'person_vs_self', label: '人与自我的矛盾' },
]

export const CONFLICT_STATUS_OPTIONS: Choice<ConflictStatus>[] = [
  { value: 'planning', label: '计划中' },
  { value: 'ongoing', label: '进行中' },
  { value: 'escalating', label: '升级中' },
  // ⚠️ 这一条是本轮新加的，而且**不是顺手加的**：后端 `ConflictStatus` 一直有五个值，
  // 面板的表只有四个 —— `candidates.py` 那张 L1 映射表会把候选的 `resolving` 原样落成
  // `ConflictStatus.RESOLVING`。于是**采纳来的那条矛盾可以带着一个面板摆不出来的状态活着的**：
  // 筛选条选不到它、标签念成英文、编辑那条 `<select>` 显示的是第一项而存的却是它。
  // 这条漂法是跨仓判据当场抓出来的
  // （`backend/tests/test_frontend_bible_routes.py::test_the_conflict_type_and_status_tables_are_the_backend_enums`）。
  { value: 'resolving', label: '化解中' },
  { value: 'resolved', label: '已解决' },
]

/** 列表顶部那排状态筛选 = 「全部」+ 全部状态。面板不许自己再拼一份表。 */
export const CONFLICT_STATUS_FILTERS: { value: string; label: string }[] = [
  { value: '', label: '全部' },
  ...CONFLICT_STATUS_OPTIONS,
]

const FALLBACK_COLOR = 'bg-surface-3 text-ink-secondary'

const STATUS_COLOR: Record<string, string> = {
  planning: FALLBACK_COLOR,
  ongoing: 'bg-brand-300/20 text-brand-500',
  escalating: 'bg-warning/10 text-warning',
  // 化解中 = 正在往好走但还没好：底色留在警示那一档，字色已经是成功色（与"已解决"分明）
  resolving: 'bg-warning/10 text-success',
  resolved: 'bg-success/10 text-success',
}

/**
 * 认不出来的取值**原样念出来**，不藏也不猜。
 *
 * 盘上躺着 agent 或别的通路写的陌生取值时，界面上留一个空标签比留一个错的标签难查得多
 * —— 与 `lib/chapterRef.ts` 那条「换算不到就念身份原样，绝不造序数」是同一个取向。
 */
export function conflictTypeLabel(type: string): string {
  return CONFLICT_TYPE_OPTIONS.find((o) => o.value === type)?.label ?? type
}

export function conflictStatusLabel(status: string): string {
  return CONFLICT_STATUS_OPTIONS.find((o) => o.value === status)?.label ?? status
}

export function conflictStatusColor(status: string): string {
  return STATUS_COLOR[status] ?? FALLBACK_COLOR
}

/**
 * `<select>` 交回来的那串值换回枚举成员；认不出来就交回 `null`（**不许断言成 `T`**）。
 *
 * 直接 `e.target.value as ConflictType` 是把"浏览器给什么我们都当真"写进类型里：
 * 那样一条陌生取值能一路落到盘上，下一次读盘时这一条矛盾自己读不懂。
 * 认不出来就什么都不做，作者看得见那一格没变，比静默收下坏值好查。
 */
export function choiceOf<T extends string>(options: Choice<T>[], raw: string): T | null {
  return options.find((o) => o.value === raw)?.value ?? null
}

/** 后端 `ConflictUpdateRequest` 开着的五格（作者 2026-11-12 定形） */
export const CONFLICT_EDITABLE_FIELDS = [
  'name',
  'type',
  'description',
  'status',
  'intensity',
] as const satisfies readonly (keyof UpdateConflictRequest)[]

export type ConflictEditableField = (typeof CONFLICT_EDITABLE_FIELDS)[number]

/** 后端 `ConflictCreateRequest` 那四格（新建表单只摆这四格，一格不多） */
export const CONFLICT_CREATE_FIELDS = [
  'name',
  'type',
  'description',
  'intensity',
] as const satisfies readonly (keyof CreateConflictRequest)[]

/**
 * 编辑那几格**不许**带上门外那两格（`participants` / `timeline`）。
 *
 * 判据不是"反正后端会忽略陌生键"：那两格在后端确实没有写入口，但界面上摆出输入框
 * 就是让作者填一份**不会被保存**的东西 —— 那是我们对他的承诺失效，不是他填错了。
 */
export function isEditableConflictField(field: string): field is ConflictEditableField {
  return (CONFLICT_EDITABLE_FIELDS as readonly string[]).includes(field)
}

/** 新建表单的初值（只有那四格；`adoption` / `source` 都不是作者填的东西） */
export function emptyConflictDraft(): CreateConflictRequest {
  return {
    name: '',
    type: 'person_vs_person',
    description: '',
    intensity: INTENSITY_DEFAULT,
  }
}

/**
 * 那条「创建」按钮今天能按吗：只看名字剪完首尾还剩下什么。
 *
 * 后端 `_author_name` 会拒一串空格，界面上先拦一次省一个往返；
 * 但**这里不复制那句拒绝的措辞** —— 两个家说同一句话迟早分家，
 * 真撞上时后端回执那句会由响应拦截器原样 toast 出来。
 */
export function canSubmitConflictDraft(draft: CreateConflictRequest): boolean {
  return draft.name.trim().length > 0
}

/**
 * 门外那两格（`participants` / `timeline`）在详情里怎么交代。
 *
 * 不给它们摆输入框是刻意的（后端没有写入口 ⇒ 作者填了不会存，那是我们对不起他），
 * 但**一句都不说**也不行：这两格里今天确实有内容（L1 采纳与 agent 都会写），
 * 作者看得见却改不动，不问一句就会以为面板坏了。
 */
export const CONFLICT_READ_ONLY_HINT =
  '参与方与时间线由 L1 提取与 agent 维护，这一格今天只能看：要改它，说给 agent 或在候选区处理。'
