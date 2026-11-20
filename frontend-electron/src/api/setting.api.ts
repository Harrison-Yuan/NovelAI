/**
 * 设定管理 API
 * 本地项目架构 - 不需要workId
 */

import { apiClient } from './client'
import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption'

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
 *
 * 设定是五格里唯一不由 `模型.dict()` 交出的那一格：列表与详情各在后端手写了一遍投影
 * （`app/api/endpoints/settings.py`），所以这两份形状在这里也得各写一遍 ——
 * `adoption` 当年就是因为手写投影漏了一格，面板画不出待批标记（v1.28 的 `proposed_edit` 同一个坑）。
 */
export interface SettingListItem {
  id: string
  name: string
  category_id?: string
  // 采纳态：判据见 lib/entryAdoption（后端 `settings._adoption_of` 是这一个文件里唯一的写法）
  adoption?: EntryAdoption
  // 待采纳的改法（v1.28）：后端那份序列化只有一个家（`settings._concept_to_dict` 调 `models.proposal_to_api`）。
  // ⚠️ 但今天这两条读路（`/api/settings/list`、`/api/settings/{id}`）各自又手写了一遍键，都没把这一格转出去
  // ⇒ 面板读到的是 `undefined`（"这条读路没交这一格"），不是 `null`（"没人提过改法"）：
  // 那一枚徽标与详情里那块定夺都判 `pendingProposal`，读不到就什么都不画，这里不替后端圆场。
  proposed_edit?: ProposalSlot
}

export interface SettingListResponse {
  items: SettingListItem[]
  total: number
}

export const getSettings = async (): Promise<SettingListResponse> => {
  const response = await apiClient.get('/api/settings/list')
  return response.data?.data || { items: [], total: 0 }
}

/**
 * 获取设定详情
 */
export interface SettingDetail extends SettingListItem {
  content?: string
  source_chapters?: number[]
  importance?: number
}

export const getSetting = async (settingId: string): Promise<SettingDetail> => {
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
