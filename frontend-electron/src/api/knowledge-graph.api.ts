/**
 * 知识图谱 & 伏笔 API（世界圣经版）
 *
 * 伏笔路由：/api/foreshadowing?project_path=...
 * 基于文件系统存储，不依赖数据库
 */

import { apiClient } from './client'

export interface ForeshadowingEvent {
  id: string
  title: string
  description: string

  planted_at: number        // 埋下章节
  planted_context: string   // 埋下时的上下文

  status: 'active' | 'resolved' | 'abandoned'
  importance: number        // 1-10

  hints: Array<{
    chapter: number
    content: string
  }>

  resolution?: string
  resolved_at?: number

  related_characters: string[]
  related_conflicts: string[]

  source: string
  created_at: string
  updated_at: string
}

export interface EventTimeline {
  event_id: string
  description: string
  status: string
  created_chapter: number
  resolved_chapter?: number
  timeline: Array<{
    chapter_id: number
    type: string
    timestamp: string
  }>
}

export interface KnowledgeGraphStats {
  entity_count: number
  relation_count: number
  event_count: number
  unresolved_foreshadowing_count: number
}

/**
 * 获取伏笔列表
 */
export const getForeshadowingList = async (
  projectPath: string,
  status?: 'active' | 'resolved' | 'abandoned'
) => {
  const response = await apiClient.get('/api/foreshadowing', {
    params: {
      project_path: projectPath,
      status_filter: status
    }
  })
  return response.data?.data
}

/**
 * 获取未解决的伏笔
 */
export const getUnresolvedForeshadowing = async (projectPath: string) => {
  const response = await apiClient.get('/api/foreshadowing', {
    params: {
      project_path: projectPath,
      status_filter: 'active'
    }
  })
  return response.data?.data
}

/**
 * 获取伏笔详情
 */
export const getForeshadowingDetail = async (projectPath: string, foreshadowingId: string) => {
  const response = await apiClient.get(`/api/foreshadowing/${foreshadowingId}`, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 创建伏笔
 */
export const createForeshadowing = async (
  projectPath: string,
  data: {
    title: string
    description: string
    planted_at: number
    planted_context?: string
    importance?: number
  }
) => {
  const response = await apiClient.post('/api/foreshadowing', data, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 更新伏笔
 */
export const updateForeshadowing = async (
  projectPath: string,
  foreshadowingId: string,
  data: {
    title?: string
    description?: string
    status?: string
    importance?: number
    resolution?: string
    resolved_at?: number
  }
) => {
  const response = await apiClient.put(`/api/foreshadowing/${foreshadowingId}`, data, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 删除伏笔
 */
export const deleteForeshadowing = async (projectPath: string, foreshadowingId: string) => {
  const response = await apiClient.delete(`/api/foreshadowing/${foreshadowingId}`, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 伏笔添加提示
 */
export const addForeshadowingHint = async (
  projectPath: string,
  foreshadowingId: string,
  data: { chapter: number; content: string }
) => {
  const response = await apiClient.post(`/api/foreshadowing/${foreshadowingId}/hints`, data, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 获取伏笔提示列表
 */
export const getForeshadowingHints = async (projectPath: string, foreshadowingId: string) => {
  const response = await apiClient.get(`/api/foreshadowing/${foreshadowingId}/hints`, {
    params: { project_path: projectPath }
  })
  return response.data?.data
}

/**
 * 获取事件时间线（由伏笔详情拼装）
 */
export const getEventTimeline = async (projectPath: string, eventId: string) => {
  // 先获取伏笔详情，然后拼装时间线格式
  const detail = await getForeshadowingDetail(projectPath, eventId)
  if (!detail) return null

  const timeline: EventTimeline['timeline'] = []
  timeline.push({
    chapter_id: detail.planted_at,
    type: 'created',
    timestamp: detail.created_at
  })
  for (const hint of detail.hints || []) {
    timeline.push({
      chapter_id: hint.chapter,
      type: 'mentioned',
      timestamp: ''
    })
  }
  if (detail.resolved_at) {
    timeline.push({
      chapter_id: detail.resolved_at,
      type: 'resolved',
      timestamp: ''
    })
  }

  return {
    event_id: detail.id,
    description: detail.description,
    status: detail.status,
    created_chapter: detail.planted_at,
    resolved_chapter: detail.resolved_at,
    timeline
  } as EventTimeline
}

/**
 * 标记伏笔为已解决
 */
export const markEventResolved = async (
  projectPath: string,
  eventId: string,
  chapterId: string
) => {
  return updateForeshadowing(projectPath, eventId, {
    status: 'resolved',
    resolved_at: parseInt(chapterId, 10) || undefined
  })
}

/**
 * 获取知识图谱统计信息（暂未实现）
 */
export const getKnowledgeGraphStats = async (_projectPath: string) => {
  return null
}
