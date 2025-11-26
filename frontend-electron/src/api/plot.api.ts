/**
 * 情节体系 API
 */

import { apiClient } from './client'
import type {
  Plot,
  PlotListResponse,
  CreatePlotRequest,
  UpdatePlotRequest,
  PlotEvent,
  CreatePlotEventRequest,
  UpdatePlotEventRequest,
  PlotConflictAssociation
} from '@/types/plot.types'

/**
 * 获取作品的情节列表
 */
export const getPlots = async (workId: string): Promise<PlotListResponse> => {
  const response = await apiClient.get(`/api/works/${workId}/plots`)
  return response.data?.data || { items: [], total: 0 }
}

/**
 * 获取情节详情
 */
export const getPlot = async (workId: string, plotId: string): Promise<Plot> => {
  const response = await apiClient.get(`/api/works/${workId}/plots/${plotId}`)
  return response.data?.data
}

/**
 * 创建情节
 */
export const createPlot = async (
  workId: string,
  data: CreatePlotRequest
): Promise<Plot> => {
  const response = await apiClient.post(`/api/works/${workId}/plots`, data)
  return response.data?.data
}

/**
 * 更新情节
 */
export const updatePlot = async (
  workId: string,
  plotId: string,
  data: UpdatePlotRequest
): Promise<Plot> => {
  const response = await apiClient.put(`/api/works/${workId}/plots/${plotId}`, data)
  return response.data?.data
}

/**
 * 删除情节
 */
export const deletePlot = async (workId: string, plotId: string): Promise<void> => {
  await apiClient.delete(`/api/works/${workId}/plots/${plotId}`)
}

/**
 * 获取情节事件列表
 */
export const getPlotEvents = async (
  workId: string,
  plotId: string
): Promise<PlotEvent[]> => {
  const response = await apiClient.get(`/api/works/${workId}/plots/${plotId}/events`)
  return response.data?.data || []
}

/**
 * 创建情节事件
 */
export const createPlotEvent = async (
  workId: string,
  data: CreatePlotEventRequest
): Promise<PlotEvent> => {
  const response = await apiClient.post(`/api/works/${workId}/plot-events`, data)
  return response.data?.data
}

/**
 * 更新情节事件
 */
export const updatePlotEvent = async (
  workId: string,
  eventId: string,
  data: UpdatePlotEventRequest
): Promise<PlotEvent> => {
  const response = await apiClient.put(`/api/works/${workId}/plot-events/${eventId}`, data)
  return response.data?.data
}

/**
 * 删除情节事件
 */
export const deletePlotEvent = async (workId: string, eventId: string): Promise<void> => {
  await apiClient.delete(`/api/works/${workId}/plot-events/${eventId}`)
}

/**
 * 获取情节-矛盾关联
 */
export const getPlotConflictAssociations = async (
  workId: string,
  plotId: string
): Promise<PlotConflictAssociation[]> => {
  const response = await apiClient.get(`/api/works/${workId}/plots/${plotId}/conflicts`)
  return response.data?.data || []
}

/**
 * 创建情节-矛盾关联
 */
export const createPlotConflictAssociation = async (
  workId: string,
  data: {
    plot_id: string
    conflict_id: string
    association_type: 'drives' | 'resolves' | 'affected_by'
    strength?: number
    description?: string
    start_chapter_id?: string
    end_chapter_id?: string
  }
): Promise<PlotConflictAssociation> => {
  const response = await apiClient.post(`/api/works/${workId}/plot-conflict-associations`, data)
  return response.data?.data
}

/**
 * 删除情节-矛盾关联
 */
export const deletePlotConflictAssociation = async (
  workId: string,
  associationId: string
): Promise<void> => {
  await apiClient.delete(`/api/works/${workId}/plot-conflict-associations/${associationId}`)
}
