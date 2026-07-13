/**
 * 矛盾体系类型定义（世界圣经版）
 *
 * 匹配后端 app.services.world_bible.models.Conflict 模型
 */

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
  created_at: string
  updated_at: string

  // 前端兼容字段（由后端数据映射而来）
  category?: string
  character_names?: string[]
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
