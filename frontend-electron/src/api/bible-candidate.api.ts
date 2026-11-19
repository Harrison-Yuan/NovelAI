/**
 * 圣经候选 API（L1 提取结果 → 用户审阅 → 采纳进世界圣经）
 *
 * 候选每次都由后端从 l1_index 现算，所以这里不缓存、不传 project_path：
 * 后端只认"当前打开的作品"，多传一个路径参数只会让两条线对上不上。
 */

import { apiClient } from './client'

export type BibleCandidateKind = 'characters' | 'concepts' | 'conflicts' | 'foreshadowing'

export interface BibleCandidate {
  kind: BibleCandidateKind
  /** 稳定身份（kind + 标题哈希），忽略/采纳都按它操作 */
  key: string
  name: string
  description: string
  /** 出处章节（不可变 chapter_no） */
  origin_chapters: number[]
  aliases: string[]
  category?: string | null
  importance?: number | null
  participants: string[]
  l1_type?: string | null
  l1_status?: string | null
  /** 圣经里已有同名条目：采纳只会补出处章节 */
  adopted: boolean
}

export interface AdoptResult {
  created: string[]
  merged: string[]
  missing: string[]
}

export const bibleCandidateApi = {
  /** 取候选；不传 kind 则一次拿全部四类 */
  async list(kind?: BibleCandidateKind): Promise<BibleCandidate[]> {
    const response = await apiClient.get('/api/bible/candidates', {
      params: kind ? { kind } : undefined,
    })
    return response.data?.data?.items || []
  },

  /** 采纳：写入圣经（同名条目只补出处章节，不覆盖手填） */
  async adopt(kind: BibleCandidateKind, keys: string[]): Promise<AdoptResult> {
    const response = await apiClient.post('/api/bible/candidates/adopt', { kind, keys })
    return response.data?.data
  },

  /** 忽略：以后不再出现（后端只记一份忽略名单） */
  async ignore(keys: string[]): Promise<void> {
    await apiClient.post('/api/bible/candidates/ignore', { keys })
  },

  /** 撤销忽略 */
  async restore(keys: string[]): Promise<void> {
    await apiClient.post('/api/bible/candidates/restore', { keys })
  },
}
