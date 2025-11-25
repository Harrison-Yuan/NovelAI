/**
 * 角色关系管理 API
 */

import { apiClient } from './client'

export interface CharacterRelationship {
  id: string
  work_id: string
  source_character_id: string
  target_character_id: string
  relationship_type: 'family' | 'friend' | 'enemy' | 'mentor' | 'lover' | 'other'
  relationship_label: string
  description?: string
  strength: number  // 1-10
  is_bidirectional: boolean
  is_auto_detected: boolean
  confidence_score?: number
  user_id: number
  created_at: string
  updated_at: string
  // 关联的角色信息
  source_character_name?: string
  target_character_name?: string
}

/**
 * 获取作品的所有角色关系
 */
export const getCharacterRelationships = async (workId: string) => {
  const response = await apiClient.get(`/api/works/${workId}/character-relationships`)
  return response.data?.data || { items: [], total: 0 }
}

/**
 * 创建角色关系
 */
export const createCharacterRelationship = async (data: {
  work_id: string
  source_character_id: string
  target_character_id: string
  relationship_type: string
  relationship_label: string
  description?: string
  strength?: number
  is_bidirectional?: boolean
}) => {
  const response = await apiClient.post('/api/character-relationships', data)
  return response.data?.data
}

/**
 * 更新角色关系
 */
export const updateCharacterRelationship = async (
  relationshipId: string,
  data: {
    relationship_type?: string
    relationship_label?: string
    description?: string
    strength?: number
    is_bidirectional?: boolean
  }
) => {
  const response = await apiClient.put(`/api/character-relationships/${relationshipId}`, data)
  return response.data?.data
}

/**
 * 删除角色关系
 */
export const deleteCharacterRelationship = async (relationshipId: string) => {
  const response = await apiClient.delete(`/api/character-relationships/${relationshipId}`)
  return response.data?.data
}
