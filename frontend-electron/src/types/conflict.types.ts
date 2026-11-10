/**
 * 矛盾体系类型定义（世界圣经版）
 *
 * 匹配后端 app.services.world_bible.models.Conflict 模型
 */

import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption'

// 矛盾类型
export type ConflictType = 'internal' | 'external' | 'person_vs_person' | 'person_vs_society' | 'person_vs_nature' | 'person_vs_self'

// 矛盾状态
export type ConflictStatus = 'planning' | 'ongoing' | 'escalating' | 'resolved'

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
  // ⚠️ 这一格后端交的是 `Conflict.dict()`：键名对得上，但那份形状是 `ProposedEdit` 本体
  // （`patch`/`note`/`by`…），不是 `models.proposal_to_api` 那份带 `cells` 的作者面读数
  // ⇒ `pendingProposal` 认不出改法，行上那枚徽标与详情里那块定夺都什么都不画。
  // 后端把这两条读路换成 `proposal_to_api` 之后，这一格自己就亮了（前端不另判一遍形状）。
  proposed_edit?: ProposalSlot
  created_at: string
  updated_at: string
}

// 创建矛盾请求
export interface CreateConflictRequest {
  name: string
  type: string
  description: string
  intensity?: number
}

// 更新矛盾请求
export interface UpdateConflictRequest {
  name?: string
  type?: string
  description?: string
  status?: string
  intensity?: number
}

// 矛盾列表响应
export interface ConflictListResponse {
  items: Conflict[]
  total: number
}
