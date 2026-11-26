/**
 * 条目定夺 API —— 作者给**已落盘的条目**定夺：打采纳标记 / 处置一条待采纳的改法
 *
 * 后端路由：`POST /api/bible/entry/adoption` 与 `POST /api/bible/entry/proposal`
 * （同一个文件 `app/api/endpoints/bible_adoption.py`，两扇门锁的是两件事），
 * 跨五格共用这两扇；一次一条（后端 docstring 明写"批量是前端那一刀的事"，
 * 而那条要先有"这一格的待批清单"这个读数，本口不做）。
 *
 * ⚠️ 两个动作在界面上不许混成一个词：`set` 翻的是"这一条算不算作者已定"（采纳态），
 * `resolveProposal` 翻的是"这一格换成谁写的那一版"（条目内容）。所以这一口的字分别住在
 * `adoptionActionLabel`（采纳 / 退回待批）与 `PROPOSAL_ACCEPT_LABEL`（采纳这一改法 /
 * 丢弃这一改法）两处，见 `lib/entryAdoption`。
 *
 * ⚠️ 它还与 `bible-candidate.api.ts` 是第三个动作，别混：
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

/** 处置一条改法的回执（后端 `resolve_entry_proposal` 的 `data`）。
 *  `applied` 是**真的被套进去的那些格**，`dropped` 是那几条里被套用规则挡下的（采纳态、
 *  身份、系统登记的、模型不认的键）—— 不为空时界面上要说出来，不然作者以为整条改法都生效了。 */
export interface ProposalReceipt {
  module: string
  entry_id: string
  accepted: boolean
  applied: string[]
  dropped: string[]
  proposed_edit: null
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

  /**
   * 处置某一条上**待采纳的改法**（v1.28）：`accept=true` 套用，`false` 丢弃。
   *
   * 后端：`POST /api/bible/entry/proposal`（同一个文件里那第二扇门）。
   * 与上面那条 `set` 是两个动作、两套回执 —— 这里翻的是条目内容那一格，不是采纳态；
   * 所以调用方**不能**复用 `onFlipped` 那条回写路径，要按回执把那一格清掉（`null`）。
   * 409（"现在没有待采纳的改法"）也照实抛给拦截器去 toast：作者看到的该是后端那句实话，
   * 而不是一个绿色的"已采纳"。
   */
  resolveProposal: async (
    grid: BibleGrid, entryId: string, accept: boolean,
  ): Promise<ProposalReceipt> => {
    const response = await apiClient.post('/api/bible/entry/proposal', {
      module: grid,
      entry_id: entryId,
      accept,
    })
    const data = response.data?.data
    if (!data || data.entry_id !== entryId || data.accepted !== accept) {
      throw new Error('后端回执与这次点的那一条不一致，界面上先不改')
    }
    return data as ProposalReceipt
  },
}
