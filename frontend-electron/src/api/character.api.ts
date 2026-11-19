import { apiClient } from './client'
import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption'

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
  relationships?: CharacterRelationshipItem[]
  // 采纳态；判据见 lib/entryAdoption（后端 `characters_new._char_to_detail` 手写交出这一格）
  adoption?: EntryAdoption
  // 待采纳的改法（v1.28）；同一个家 `_char_to_detail` 交这一格。键名逐字跟后端 `models.proposal_to_api`
  proposed_edit?: ProposalSlot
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
  // 采纳态；列表这一格也要——面板的待批徽标画在行上，判据见 lib/entryAdoption
  adoption?: EntryAdoption
  // 待采纳的改法；同一个家 `_char_to_list_item` 交这一格（行上那枚徽标靠它）
  proposed_edit?: ProposalSlot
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

// ==================== 手填角色关系 ====================
// 关系存在角色条目上（char.relationships，有向：本条目 → target），
// 不再是另一套 SQL 表。后端只给"读全书关系"和"整份覆盖某个角色的关系"，
// 所以下面的增/改/删都是先读回整份、改完再写回去。

/** 一条手填关系：对方名字 + 关系词 + 说明。关系词直接写中文，图上照这个字面标注 */
export interface CharacterRelationshipItem {
  target: string
  type: string
  description: string
}

/** 摊平到全书的一条关系：source 是建档角色，target 只是个名字（可以还没建档） */
export interface CharacterRelationship extends CharacterRelationshipItem {
  source_id: string
  source_name: string
}

/** 全书手填的角色关系（图谱上 origin=user 的那批边就是这里的数据） */
export const getCharacterRelationships = async (): Promise<CharacterRelationship[]> => {
  const response = await apiClient.get('/api/characters/relationships/list')
  return response.data?.data?.items || []
}

/** 整份覆盖一个角色的手填关系 */
export const saveCharacterRelationships = async (
  characterId: string,
  items: CharacterRelationshipItem[]
): Promise<void> => {
  await apiClient.put(`/api/characters/${characterId}/relationships`, { items })
}

const itemsOf = async (characterId: string): Promise<CharacterRelationshipItem[]> => {
  const detail = await getCharacter(characterId)
  return detail.relationships || []
}

/** 一个角色身上 (target, type) 唯一：后端就按这个去重，改/删靠它定位那条 */
const sameRelationship = (
  item: CharacterRelationshipItem,
  rel: CharacterRelationship
): boolean => item.target === rel.target && item.type === rel.type

export const addCharacterRelationship = async (
  characterId: string,
  item: CharacterRelationshipItem
): Promise<void> => {
  const items = await itemsOf(characterId)
  await saveCharacterRelationships(characterId, [...items, item])
}

export const updateCharacterRelationship = async (
  relationship: CharacterRelationship,
  next: CharacterRelationshipItem
): Promise<void> => {
  const characterId = relationship.source_id
  const items = await itemsOf(characterId)
  if (!items.some(item => sameRelationship(item, relationship))) {
    throw new Error(`角色「${relationship.source_name}」的这条关系已经不在了，请刷新后重试`)
  }
  await saveCharacterRelationships(
    characterId,
    items.map(item => (sameRelationship(item, relationship) ? next : item))
  )
}

export const deleteCharacterRelationship = async (
  relationship: CharacterRelationship
): Promise<void> => {
  const items = await itemsOf(relationship.source_id)
  await saveCharacterRelationships(
    relationship.source_id,
    items.filter(item => !sameRelationship(item, relationship))
  )
}
