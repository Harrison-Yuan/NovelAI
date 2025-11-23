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
 * 创建角色
 */
export const createCharacter = async (data: CreateCharacterRequest): Promise<CreateCharacterResponse> => {
  const response = await apiClient.post('/api/characters/create', data)
  return response.data?.data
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
