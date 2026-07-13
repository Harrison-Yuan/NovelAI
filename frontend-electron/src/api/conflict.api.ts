/**
 * 矛盾体系 API（世界圣经版）
 *
 * 后端路由：/api/conflicts?project_path=...
 * 基于文件系统存储，不依赖数据库
 */

import { apiClient } from './client'
import type {
  Conflict,
  ConflictListResponse,
  CreateConflictRequest,
  UpdateConflictRequest,
} from '@/types/conflict.types'

/**
 * 获取作品的矛盾列表
 */
export const getConflicts = async (projectPath: string): Promise<ConflictListResponse> => {
  const response = await apiClient.get('/api/conflicts', {
    params: { project_path: projectPath }
  })
  const data = response.data?.data
  return {
    items: data?.conflicts || [],
    total: data?.total || 0,
  }
}

/**
 * 获取矛盾详情
 */
export const getConflict = async (projectPath: string, conflictId: string): Promise<Conflict> => {
  const response = await apiClient.get(`/api/conflicts/${conflictId}`, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 创建矛盾
 */
export const createConflict = async (
  projectPath: string,
  data: CreateConflictRequest
): Promise<Conflict> => {
  const response = await apiClient.post('/api/conflicts', data, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 更新矛盾
 */
export const updateConflict = async (
  projectPath: string,
  conflictId: string,
  data: UpdateConflictRequest
): Promise<Conflict> => {
  const response = await apiClient.put(`/api/conflicts/${conflictId}`, data, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 删除矛盾
 */
export const deleteConflict = async (projectPath: string, conflictId: string): Promise<void> => {
  await apiClient.delete(`/api/conflicts/${conflictId}`, {
    params: { project_path: projectPath }
  })
}

/**
 * 获取矛盾的关键时刻（暂未实现）
 */
export const getConflictMoments = async (_projectPath: string, _conflictId: string): Promise<any[]> => {
  return []
}

/**
 * 创建矛盾关键时刻（暂未实现）
 */
export const createConflictMoment = async (
  _projectPath: string, _conflictId: string, _data: any
): Promise<any> => {
  return null
}

/**
 * 获取矛盾关系（暂未实现）
 */
export const getConflictRelationships = async (_projectPath: string, _conflictId: string): Promise<any[]> => {
  return []
}

/**
 * 创建矛盾关系（暂未实现）
 */
export const createConflictRelationship = async (
  _projectPath: string, _data: any
): Promise<any> => {
  return null
}

/**
 * 删除矛盾关系（暂未实现）
 */
export const deleteConflictRelationship = async (_projectPath: string, _relationshipId: string): Promise<void> => {
}
