/**
 * 设定管理 API
 * 本地项目架构 - 不需要workId
 */

import { apiClient } from './client'

// ==================== 设定分组 API ====================

/**
 * 获取设定分组列表
 */
export const getSettingCategories = async () => {
  const response = await apiClient.get('/api/setting-categories')
  return response.data?.data || []
}

/**
 * 创建设定分组
 */
export const createSettingCategory = async (data: {
  name: string
  order: number
}) => {
  const response = await apiClient.post('/api/setting-categories', data)
  return response.data?.data
}

/**
 * 更新设定分组
 */
export const updateSettingCategory = async (categoryId: string, name: string) => {
  const response = await apiClient.put(`/api/setting-categories/${categoryId}`, { name })
  return response.data?.data
}

/**
 * 删除设定分组
 */
export const deleteSettingCategory = async (categoryId: string) => {
  const response = await apiClient.delete(`/api/setting-categories/${categoryId}`)
  return response.data?.data
}

// ==================== 设定项 API ====================

/**
 * 获取设定列表
 */
export const getSettings = async () => {
  const response = await apiClient.get('/api/settings/list')
  return response.data?.data || { items: [], total: 0 }
}

/**
 * 获取设定详情
 */
export const getSetting = async (settingId: string) => {
  const response = await apiClient.get(`/api/settings/${settingId}`)
  return response.data?.data
}

/**
 * 创建设定
 */
export const createSetting = async (data: {
  name: string
  category_id: string
}) => {
  const response = await apiClient.post('/api/settings', data)
  return response.data?.data
}

/**
 * 更新设定字段
 */
export const updateSettingField = async (
  settingId: string,
  field: string,
  value: string
) => {
  const response = await apiClient.patch(`/api/settings/${settingId}`, {
    [field]: value
  })
  return response.data?.data
}

/**
 * 删除设定
 */
export const deleteSetting = async (settingId: string) => {
  const response = await apiClient.delete(`/api/settings/${settingId}`)
  return response.data?.data
}

// ==================== 世界观重建 API ====================

/**
 * 触发世界观重建
 */
export const rebuildWorldbuilding = async () => {
  const response = await apiClient.post('/api/worldbuilding/rebuild')
  return response.data
}

/**
 * 获取重建状态
 */
export const getWorldbuildingStatus = async () => {
  const response = await apiClient.get('/api/worldbuilding/status')
  return response.data
}
