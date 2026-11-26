/**
 * 模型配置的读写口（L0-2 b2）——界面上那一个输入框接的就是这四个调用。
 *
 * 只搬形状，不写判据：验真、分档、掩码、成本估算全在后端算完
 * （`app/api/endpoints/model_config.py` + `app/services/model_verification.py`），
 * 前端拿到的 `verification.message` 已经是给人看的那一句，`providers` 已经是画卡片的数据。
 *
 * `api_key` 只出现在 PUT 的请求体里，而且是全仓**唯一**送出凭据的地方。
 * 四个口的响应都只有 `masked_key`：所以界面不需要、也无从缓存 key 原文。
 *
 * 刻意不提供"只保存不验证"的那一半：后端把保存与验真合成了一次调用（PUT），
 * 拆成两个按钮等于把"要不要验"这个决定推给作者——他没点过那颗按钮，
 * 就该由写完一段 prompt 点生成才发现 key 错，那是 BYOK 最容易砸口碑的一下。
 */

import apiClient from './client'
import type {
  ModelConfigAnswer,
  ProviderCard,
  ProviderModel,
  Verification,
} from '@/lib/modelKeySetup'

/** `PUT /api/model-config` 的答复：存下了、验了、现在这几张卡片长这样。 */
export interface SaveKeyAnswer {
  saved: boolean
  provider: string
  masked_key: string
  verified: boolean
  verification: Verification
  providers: ProviderCard[]
}

/** `POST /api/model-config/verify` 的答复（重验**盘上那把**，请求体里没有 key） */
export interface VerifyKeyAnswer {
  provider: string
  verified: boolean
  verification: Verification
}

/** `DELETE /api/model-config/{provider}` 的答复 */
export interface ClearKeyAnswer {
  cleared: boolean
  provider: string
  providers: ProviderCard[]
}

/** 自定义端点的提交体（`PUT /api/model-config/provider`）。 */
export interface CustomProviderPayload {
  provider: string
  label: string
  base_url: string
  /** 允许为空：先建端点、后填 key 是合理的一步（后端此时不验真） */
  api_key: string
  models: ProviderModel[]
}

/** `PUT /api/model-config/provider` 的答复：没填 key 时 `verification` 是 null，不是"验失败"。 */
export interface SaveProviderAnswer {
  saved: boolean
  provider: string
  masked_key: string
  verification: Verification | null
  providers: ProviderCard[]
}

/** `DELETE /api/model-config/provider/{provider}` 的答复 */
export interface RemoveProviderAnswer {
  removed: boolean
  provider: string
  providers: ProviderCard[]
}

export const modelConfigApi = {
  /** 初始状态：每个 provider 一张卡片（配没配、掩码、去哪拿 key、大概什么价） */
  async getConfig(): Promise<ModelConfigAnswer> {
    const response = await apiClient.get('/api/model-config')
    return response.data
  },

  /** 存下这把 key 并**当场验一次**（一次调用两件事，见文件头）。 */
  async saveKey(provider: string, apiKey: string): Promise<SaveKeyAnswer> {
    const response = await apiClient.put('/api/model-config', {
      provider,
      api_key: apiKey,
    })
    return response.data
  },

  /** 重验已经存着的那把（"刚才被限流/连不上，再试一次"那颗按钮）。不收 key。 */
  async verifyKey(provider: string): Promise<VerifyKeyAnswer> {
    const response = await apiClient.post('/api/model-config/verify', { provider })
    return response.data
  },

  /** 撤掉一把 key。没配过也当成功（后端幂等，界面上不必为"本来就没有"另画一句道歉）。 */
  async clearKey(provider: string): Promise<ClearKeyAnswer> {
    const response = await apiClient.delete(`/api/model-config/${encodeURIComponent(provider)}`)
    return response.data
  },

  /** 新建或整份替换一家自定义端点。有 key 时后端会顺手验一次（与内置 provider 同一规矩）。 */
  async saveProvider(payload: CustomProviderPayload): Promise<SaveProviderAnswer> {
    const response = await apiClient.put('/api/model-config/provider', payload)
    return response.data
  },

  /** 整条删掉一家自定义端点（定义 + key）。 */
  async removeProvider(provider: string): Promise<RemoveProviderAnswer> {
    const response = await apiClient.delete(
      `/api/model-config/provider/${encodeURIComponent(provider)}`
    )
    return response.data
  },

  /** 选定默认模型（agent 的每一步都走它）。空串 = 恢复内置默认。 */
  async setDefaultModel(alias: string): Promise<{ default: string; selected: string }> {
    const response = await apiClient.put('/api/model-config/default', { alias })
    return response.data
  },
}
