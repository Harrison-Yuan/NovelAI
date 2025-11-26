/**
 * 矛盾体系类型定义
 */

// 矛盾类型
export type ConflictType = 'main' | 'sub' | 'micro'

// 矛盾分类
export type ConflictCategory = 
  | 'person_vs_person'    // 人与人
  | 'person_vs_self'      // 人与自我
  | 'person_vs_society'   // 人与社会
  | 'person_vs_nature'    // 人与自然
  | 'person_vs_fate'      // 人与命运

// 矛盾状态
export type ConflictStatus = 
  | 'brewing'      // 酝酿中
  | 'active'       // 活跃
  | 'escalating'   // 升级中
  | 'resolving'    // 解决中
  | 'resolved'     // 已解决

// 矛盾参与方
export interface ConflictParticipants {
  character_ids: string[]
  faction_ids?: string[]
}

// 矛盾关键时刻
export interface ConflictMoment {
  id: string
  conflict_id: string
  chapter_id: string
  chapter_title?: string
  event_description: string
  intensity_before: number
  intensity_after: number
  is_turning_point: boolean
  content_blocks?: Array<{
    start_pos: number
    end_pos: number
    type: string
    summary: string
  }>
  created_at: string
}

// 矛盾关系类型
export type ConflictRelationshipType = 
  | 'triggers'        // 触发
  | 'contains'        // 包含
  | 'conflicts_with'  // 冲突
  | 'supports'        // 支持

// 矛盾关系
export interface ConflictRelationship {
  id: string
  conflict_a_id: string
  conflict_b_id: string
  relationship_type: ConflictRelationshipType
  strength: number
  description?: string
  created_at: string
}

// 矛盾实体
export interface Conflict {
  id: string
  work_id: string
  user_id: number
  
  // 基本信息
  name: string
  type: ConflictType
  category: ConflictCategory
  
  // 矛盾内容
  description?: string
  root_cause?: string
  stakes?: string
  goal_a?: string
  goal_b?: string
  
  // 参与方
  participants: ConflictParticipants
  
  // 状态
  intensity: number  // 1-10
  status: ConflictStatus
  
  // 时间线
  introduced_at?: string  // chapter_id
  resolved_at?: string    // chapter_id
  resolution?: string
  
  // 关联
  parent_conflict_id?: string
  
  // 元数据
  created_at: string
  updated_at: string
  
  // 扩展字段（前端使用）
  key_moments?: ConflictMoment[]
  related_conflicts?: ConflictRelationship[]
  character_names?: string[]  // 参与角色名称
}

// 创建矛盾请求
export interface CreateConflictRequest {
  name: string
  type: ConflictType
  category: ConflictCategory
  description?: string
  root_cause?: string
  stakes?: string
  goal_a?: string
  goal_b?: string
  participants: ConflictParticipants
  intensity?: number
  status?: ConflictStatus
  introduced_at?: string
  parent_conflict_id?: string
}

// 更新矛盾请求
export interface UpdateConflictRequest {
  name?: string
  type?: ConflictType
  category?: ConflictCategory
  description?: string
  root_cause?: string
  stakes?: string
  goal_a?: string
  goal_b?: string
  participants?: ConflictParticipants
  intensity?: number
  status?: ConflictStatus
  resolved_at?: string
  resolution?: string
}

// 矛盾列表响应
export interface ConflictListResponse {
  items: Conflict[]
  total: number
}

// 矛盾摘要
export interface ConflictSummary {
  conflict_id: string
  one_sentence: string
  participants: string[]
  core_issue: string
  current_status: ConflictStatus
  current_intensity: number
  chapters_involved: number
  key_moments: number
  predicted_resolution?: string
}
