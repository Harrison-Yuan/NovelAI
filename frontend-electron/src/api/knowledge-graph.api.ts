/**
 * 知识图谱 API
 */

import { apiClient } from './client'

export interface ForeshadowingEvent {
  id: string
  description: string
  participants: string[]
  location: string
  importance: number
  is_foreshadowing: boolean
  status: 'unresolved' | 'mentioned' | 'resolved' | 'normal'
  created_chapter_id: string
  resolved_chapter_id?: string
  mentioned_chapters: Array<{
    chapter_id: string
    type: 'created' | 'mentioned' | 'resolved'
  }>
}

export interface EventTimeline {
  event_id: string
  description: string
  status: string
  created_chapter: string
  resolved_chapter?: string
  timeline: Array<{
    chapter_id: string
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
  workId: string,
  status?: 'unresolved' | 'mentioned' | 'resolved'
) => {
  const response = await apiClient.get(
    `/knowledge-graph/works/${workId}/foreshadowing`,
    {
      params: { status }
    }
  )
  return response.data?.data
}

/**
 * 获取未解决的伏笔
 */
export const getUnresolvedForeshadowing = async (workId: string) => {
  const response = await apiClient.get(
    `/knowledge-graph/works/${workId}/foreshadowing/unresolved`
  )
  return response.data?.data
}

/**
 * 获取事件时间线
 */
export const getEventTimeline = async (workId: string, eventId: string) => {
  const response = await apiClient.get(
    `/knowledge-graph/works/${workId}/events/${eventId}/timeline`
  )
  return response.data?.data
}

/**
 * 标记伏笔为已解决
 */
export const markEventResolved = async (
  workId: string,
  eventId: string,
  chapterId: string
) => {
  const response = await apiClient.put(
    `/knowledge-graph/works/${workId}/events/${eventId}/resolve`,
    null,
    {
      params: { chapter_id: chapterId }
    }
  )
  return response.data?.data
}

/**
 * 获取知识图谱统计信息
 */
export const getKnowledgeGraphStats = async (workId: string) => {
  const response = await apiClient.get(
    `/knowledge-graph/works/${workId}/knowledge-graph/stats`
  )
  return response.data?.data
}
