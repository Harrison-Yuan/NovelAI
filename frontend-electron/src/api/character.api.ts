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
 * 一次写入之后这一条的采纳态。
 *
 * `flipped` = 后端刚把这一条从 `pending` 翻成 `approved`（「手改即表态」，
 * 判据 `models.adopt_on_author_edit`）。面板必须跟着重读那一条：否则盘上已经是
 * 已采纳、行上还挂着「待批」——界面与盘各说一套。
 */
export interface AdoptionWriteResult {
  adoption?: EntryAdoption
  flipped: boolean
  /**
   * 后端那句"这次写入留下了什么要作者自己动手的事"（现在只有一种：改名之后
   * 别人关系表里还指着旧名字的那几条）。非空就原样念，不在这里另拼一句 ——
   * 同一件事实的两份措辞迟早各说一套。
   */
  notice?: string
}

/**
 * 更新角色单个字段（自动保存）
 */
export const updateCharacterField = async (
  characterId: string,
  field: string,
  value: string
): Promise<AdoptionWriteResult> => {
  const response = await apiClient.patch(`/api/characters/${characterId}/field`, null, {
    params: { field, value }
  })
  return response.data?.data || { flipped: false }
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
  /** 角色身份：主角 / 主要 / 配角 / 龙套；空 = 未标注。主角全书至多一个（后端降级保证） */
  role?: string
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
  role?: string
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
  /**
   * 非空 = 那份角色文件我们读不出来（原因写在这里）。
   *
   * 这和"这本书还没有角色"是两件事：读不出来时 items 同样是空的，
   * 少了这一格，界面只能说"还没有创建角色"——那是一句假话。
   */
  unreadable: string
}

export const getCharacters = async (): Promise<CharacterListResponse> => {
  const response = await apiClient.get('/api/characters/list')
  return response.data?.data || { items: [], total: 0, unreadable: '' }
}

// ==================== 手填角色关系 ====================
// 关系存在角色条目上（char.relationships，有向：本条目 → target），
// 不再是另一套 SQL 表。后端只给"读某个角色"和"整份覆盖某个角色的关系"，
// 所以角色详情里的关系表是一次读取 + 一次整份覆盖。

/** 一条手填关系：对方名字 + 关系词 + 说明。关系词直接写中文 */
export interface CharacterRelationshipItem {
  target: string
  type: string
  description: string
}

/** 整份覆盖一个角色的手填关系 */
export const saveCharacterRelationships = async (
  characterId: string,
  items: CharacterRelationshipItem[]
): Promise<AdoptionWriteResult> => {
  const response = await apiClient.put(`/api/characters/${characterId}/relationships`, { items })
  return response.data?.data || { flipped: false }
}

