import { apiClient } from './client'

export interface MentionedChapter {
  id: string
  title: string
  order: number
  volume_id?: string
  volume_title?: string
  mentioned_at?: string
}

export interface CharacterChaptersResponse {
  items: MentionedChapter[]
  total: number
}

export interface CreateCharacterRequest {
  name: string
  work_id: string
  description?: string
  category_id?: string
}

export interface CreateCharacterResponse {
  id: string
  name: string
}

export interface CreateCategoryRequest {
  name: string
  work_id?: string
  order?: number
}

export interface CreateCategoryResponse {
  id: string
  name: string
  order: number
}

/**
 * 创建角色分类
 */
export const createCategory = async (data: CreateCategoryRequest): Promise<CreateCategoryResponse> => {
  const response = await apiClient.post('/api/characters/categories/create', null, {
    params: data
  })
  return response.data?.data
}

/**
 * 获取角色分类列表
 */
export interface CategoryListItem {
  id: string
  name: string
  work_id?: string
  order: number
  created_at?: string
  updated_at?: string
}

export const getCategories = async (workId?: string): Promise<CategoryListItem[]> => {
  const response = await apiClient.get('/api/characters/categories/list', {
    params: workId ? { work_id: workId } : undefined
  })
  return response.data?.data || []
}

/**
 * 更新角色分类
 */
export const updateCategory = async (categoryId: string, name: string): Promise<void> => {
  await apiClient.put(`/api/characters/categories/${categoryId}`, null, {
    params: { name }
  })
}

/**
 * 删除角色分类
 */
export const deleteCategory = async (categoryId: string): Promise<void> => {
  await apiClient.delete(`/api/characters/categories/${categoryId}`)
}

/**
 * 创建角色
 */
export const createCharacter = async (data: CreateCharacterRequest): Promise<CreateCharacterResponse> => {
  const response = await apiClient.post('/api/characters/create', data)
  return response.data?.data
}

/**
 * 删除角色
 */
export const deleteCharacter = async (characterId: string): Promise<void> => {
  await apiClient.delete(`/api/characters/${characterId}`)
}

/**
 * 获取角色提及的章节列表
 */
export const getCharacterChapters = async (characterId: string): Promise<CharacterChaptersResponse> => {
  const response = await apiClient.get(`/api/characters/${characterId}/chapters`)
  return response.data?.data || { items: [], total: 0 }
}

/**
 * 更新角色单个字段（自动保存）
 */
export const updateCharacterField = async (
  characterId: string,
  field: string,
  value: string
): Promise<void> => {
  await apiClient.patch(`/api/characters/${characterId}/field`, null, {
    params: { field, value }
  })
}

/**
 * 手动触发重新扫描作品的角色提及
 */
export const rescanCharacterMentions = async (workId: string): Promise<any> => {
  const response = await apiClient.post(`/api/characters/works/${workId}/rescan-mentions`)
  return response.data?.data
}

/**
 * 获取角色详情
 */
export interface CharacterDetail {
  id: string
  name: string
  work_id: string
  category_id?: string
  description?: string
  personality?: string
  background?: string
  appearance?: string
  other?: string
  relationship?: string
  status?: string
  chapter_ids?: string[]
  character_profile?: any
  completion_status?: string
  completeness_score?: number
  created_at?: string
  updated_at?: string
}

export const getCharacter = async (characterId: string): Promise<CharacterDetail> => {
  const response = await apiClient.get(`/api/characters/${characterId}`)
  return response.data?.data
}

/**
 * 获取角色列表
 */
export interface CharacterListItem {
  id: string
  name: string
  work_id: string
  category_id?: string
  description?: string
  personality?: string
  background?: string
  appearance?: string
  other?: string
  character_relationship?: string
  character_status?: string
  chapter_ids?: string[]
  created_at?: string
  updated_at?: string
}

export interface CharacterListResponse {
  items: CharacterListItem[]
  total: number
}

export const getCharacters = async (workId: string): Promise<CharacterListResponse> => {
  const response = await apiClient.get('/api/characters/list', {
    params: { work_id: workId }
  })
  return response.data?.data || { items: [], total: 0 }
}
