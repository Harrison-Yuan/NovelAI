/**
 * 矛盾体系 API
 */

import { apiClient } from './client'
import type {
  Conflict,
  ConflictListResponse,
  CreateConflictRequest,
  UpdateConflictRequest,
  ConflictMoment,
  ConflictRelationship
} from '@/types/conflict.types'

/**
 * 获取作品的矛盾列表
 */
export const getConflicts = async (workId: string): Promise<ConflictListResponse> => {
  const response = await apiClient.get(`/api/works/${workId}/conflicts`)
  return response.data?.data || { items: [], total: 0 }
}

/**
 * 获取矛盾详情
 */
export const getConflict = async (workId: string, conflictId: string): Promise<Conflict> => {
  const response = await apiClient.get(`/api/works/${workId}/conflicts/${conflictId}`)
  return response.data?.data
}

/**
 * 创建矛盾
 */
export const createConflict = async (
  workId: string,
  data: CreateConflictRequest
): Promise<Conflict> => {
  const response = await apiClient.post(`/api/works/${workId}/conflicts`, data)
  return response.data?.data
}

/**
 * 更新矛盾
 */
export const updateConflict = async (
  workId: string,
  conflictId: string,
  data: UpdateConflictRequest
): Promise<Conflict> => {
  const response = await apiClient.put(`/api/works/${workId}/conflicts/${conflictId}`, data)
  return response.data?.data
}

/**
 * 删除矛盾
 */
export const deleteConflict = async (workId: string, conflictId: string): Promise<void> => {
  await apiClient.delete(`/api/works/${workId}/conflicts/${conflictId}`)
}

/**
 * 获取矛盾的关键时刻
 */
export const getConflictMoments = async (
  workId: string,
  conflictId: string
): Promise<ConflictMoment[]> => {
  const response = await apiClient.get(`/api/works/${workId}/conflicts/${conflictId}/moments`)
  return response.data?.data || []
}

/**
 * 创建矛盾关键时刻
 */
export const createConflictMoment = async (
  workId: string,
  conflictId: string,
  data: {
    chapter_id: string
    event_description: string
    intensity_before: number
    intensity_after: number
    is_turning_point?: boolean
  }
): Promise<ConflictMoment> => {
  const response = await apiClient.post(
    `/api/works/${workId}/conflicts/${conflictId}/moments`,
    data
  )
  return response.data?.data
}

/**
 * 获取矛盾关系
 */
export const getConflictRelationships = async (
  workId: string,
  conflictId: string
): Promise<ConflictRelationship[]> => {
  const response = await apiClient.get(`/api/works/${workId}/conflicts/${conflictId}/relationships`)
  return response.data?.data || []
}

/**
 * 创建矛盾关系
 */
export const createConflictRelationship = async (
  workId: string,
  data: {
    conflict_a_id: string
    conflict_b_id: string
    relationship_type: string
    strength?: number
    description?: string
  }
): Promise<ConflictRelationship> => {
  const response = await apiClient.post(`/api/works/${workId}/conflict-relationships`, data)
  return response.data?.data
}

/**
 * 删除矛盾关系
 */
export const deleteConflictRelationship = async (
  workId: string,
  relationshipId: string
): Promise<void> => {
  await apiClient.delete(`/api/works/${workId}/conflict-relationships/${relationshipId}`)
}
