/**
 * 矛盾体系类型定义（世界圣经版）
 *
 * 匹配后端 app.services.world_bible.models.Conflict 模型
 */

import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption'

// 矛盾类型
export type ConflictType = 'internal' | 'external' | 'person_vs_person' | 'person_vs_society' | 'person_vs_nature' | 'person_vs_self'

// 矛盾状态 —— 与后端 `ConflictStatus` 逐字同一份（跨仓判据：
// `backend/tests/test_frontend_bible_routes.py::test_the_conflict_type_and_status_tables_are_the_backend_enums`）
// ⚠️ `resolving` 一度从这个联合类型里缺席，而采纳 L1 候选真会落进这个值：
// 缺席的代价不是编译错误，是面板摆不出那条状态、标签念成英文。
export type ConflictStatus = 'planning' | 'ongoing' | 'escalating' | 'resolving' | 'resolved'

// 矛盾参与者
export interface ConflictParticipant {
  entity: string
  role: string    // protagonist/antagonist/mediator/victim
  stance: string
}

// 矛盾时间线事件
export interface ConflictTimelineEvent {
  chapter: number
  event: string
  action: string  // introduced/escalated/resolved
}

// 矛盾实体
export interface Conflict {
  id: string
  name: string
  type: ConflictType

  description: string

  participants: ConflictParticipant[]

  status: ConflictStatus
  intensity: number  // 1-10

  timeline: ConflictTimelineEvent[]

  related_threads: string[]

  // 元数据
  source: string
  // 采纳态：`null`=没记过（agent 读得到）；`pending`=待批（agent 读不到）；`approved`=已采纳。
  // 判据只有一个产地：`lib/entryAdoption.ts`（后端那条是 `models.is_adopted`）
  adoption?: EntryAdoption
  // 待采纳的改法（v1.28）：判据与措辞只有一个产地 `lib/entryAdoption`
  // （`null`=没人提过改法；缺席=这条读路没交这一格）。
  // 矛盾那两条读路（列表与详情）都走 `models.entry_to_api` ⇒ 交的就是 `proposal_to_api`
  // 那份带 `cells` 的作者面读数，行上那枚徽标与详情里那块定夺都画得出来。
  // ⚠️ 这一句以前写反了（说后端交的是裸 `Conflict.dict()`、这一格永远不亮）——
  // 现在由 `backend/tests/test_conflict_edit.py::test_the_conflict_read_paths_hand_the_proposal_in_the_author_face_shape`
  // 钉在真读路上，不再是一句注释的担保。
  proposed_edit?: ProposalSlot
  created_at: string
  updated_at: string
}

// 创建矛盾请求 = 「新建矛盾」那张表单的四格（`lib/conflictFields.ts` 的
// `CONFLICT_CREATE_FIELDS` 与后端 `ConflictCreateRequest` 三方逐字对账）。
// ⚠️ `type` 用 `ConflictType` 而不是 `string`：后端那一格收的是枚举，
// 这里放开成 `string` 就等于允许一个"编译得过、落盘后自己读不懂"的取值。
export interface CreateConflictRequest {
  name: string
  type: ConflictType
  description: string
  intensity?: number
}

// 更新矛盾请求 = 面板开着的**五格**（作者 2026-11-12 定形）。
// `participants` / `timeline` 不在这一族：后端没有它们的写入口，界面上也不许摆输入框。
export interface UpdateConflictRequest {
  name?: string
  type?: ConflictType
  description?: string
  status?: ConflictStatus
  intensity?: number
}

// 矛盾列表响应
export interface ConflictListResponse {
  items: Conflict[]
  total: number
}
