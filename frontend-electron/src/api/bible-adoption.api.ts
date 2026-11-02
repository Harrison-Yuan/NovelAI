/**
 * 条目采纳 API —— 作者给**已落盘的条目**打标（采纳 / 退回待批）
 *
 * 后端路由：`POST /api/bible/entry/adoption`（`app/api/endpoints/bible_adoption.py`），
 * 跨五格共用这一扇；一次一条（后端 docstring 明写"批量打标是前端那一刀的事"，
 * 而那条要先有"这一格的待批清单"这个读数，本口不做）。
 *
 * ⚠️ 它与 `bible-candidate.api.ts` 是两个动作，别混：
 * · 候选的 `adopt` = 把一条 L1 派生**变成**一条条目（盘上原本没有它）；
 * · 这里的 `adoption` = 作者对一条**已经在盘上**的条目定夺他认不认。
 * 候选那个字段叫 `adopted`、说的是"圣经里已有同名条目"；这里一律走 `lib/entryAdoption`
 * 那套名字（待批 / 采纳 / 退回）。
 */

import { apiClient } from './client'
import type { BibleGrid } from '@/lib/entryAdoption'

/** 后端 `AdoptionRequest.adoption` 只认这两个字面量（`Literal["approved","pending"]`）。 */
export type AdoptionWrite = 'approved' | 'pending'

/** 后端 `ApiResponse.data`：`{module, entry_id, adoption}`。
 *  打标之后面板该把哪一格改成什么，**以这份回执为准**，不在前端自己假定"我送什么回来什么"。 */
export interface AdoptionReceipt {
  module: string
  entry_id: string
  adoption: AdoptionWrite
}

export const bibleAdoptionApi = {
  /**
   * 给某一条打标。
   *
   * 失败一律往上抛：`client.ts` 的响应拦截器已经按状态码 toast 过一句
   * （陈旧副本 409、查无此条 404 各有原文），这里再包一层就会把后端那句
   * "先刷新"揉成前端自造的"操作失败"。调用方**只在 await 成功之后**改本地状态。
   */
  set: async (grid: BibleGrid, entryId: string, adoption: AdoptionWrite): Promise<AdoptionReceipt> => {
    const response = await apiClient.post('/api/bible/entry/adoption', {
      module: grid,
      entry_id: entryId,
      adoption,
    })
    const data = response.data?.data
    if (!data || data.entry_id !== entryId || data.adoption !== adoption) {
      throw new Error('后端回执与这次点的那一条不一致，界面上先不改')
    }
    return data as AdoptionReceipt
  },
}
