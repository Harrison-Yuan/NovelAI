import { apiClient } from './client'

/**
 * 角色 API（世界圣经存储）
 *
 * 后端只认"当前打开的作品"，所以这里不再有 work_id：
 * 它过去只是被回显进响应里，既不过滤也不过问，属于两头都没用的参数。
 */

/** 角色出现的章节：来自条目的 origin_chapters（采纳 L1 候选时写入的出处） */
export interface MentionedChapter {
  id: string
  title: string
  order: number
}

export interface CharacterChaptersResponse {
  items: MentionedChapter[]
  total: number
}

export interface CreateCharacterRequest {
  name: string
  description?: string
  category_id?: string
}

export interface CreateCharacterResponse {
  id: string
  name: string
}

export interface CreateCategoryRequest {
  name: string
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
  order: number
  created_at?: string
  updated_at?: string
}

export const getCategories = async (): Promise<CategoryListItem[]> => {
  const response = await apiClient.get('/api/characters/categories/list')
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
 * 获取角色详情
 */
export interface CharacterDetail {
  id: string
  name: string
  category_id?: string
  description?: string
  personality?: string
  background?: string
  appearance?: string
  other?: string
  relationship?: string
  status?: string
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
  category_id?: string
  description?: string
  personality?: string
  background?: string
  appearance?: string
  other?: string
  character_relationship?: string
  character_status?: string
  created_at?: string
  updated_at?: string
}

export interface CharacterListResponse {
  items: CharacterListItem[]
  total: number
}

export const getCharacters = async (): Promise<CharacterListResponse> => {
  const response = await apiClient.get('/api/characters/list')
  return response.data?.data || { items: [], total: 0 }
}
