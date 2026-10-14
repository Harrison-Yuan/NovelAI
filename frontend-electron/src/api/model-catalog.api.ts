/**
 * 模型清单 API（L0-2 3b）——问的是**本机后端**，不是云端。
 *
 * "哪个模型能用"的事实源在平台的推理网关，但前端不直接去敲它：云端地址只有后端知道
 * （`AINOVEL_GATEWAY_URL`），而凭据由 `client.ts` 统一带上。后端那一格
 * （`services/model_inventory.py`）负责代问、缓存、按"上次成功的时间"分级，
 * 这里只搬它的答案。
 *
 * 刻意不提供"从本机表里凑一份"的兜底：凑出来的选项看着能选，第一次调用就 500。
 */

import apiClient from './client'
import type { InventoryAnswer } from '@/lib/modelCatalog'

export const modelCatalogApi = {
  /** 平台当前能服务的模型，连同"这份答案还能信多久" */
  async getInventory(): Promise<InventoryAnswer> {
    const response = await apiClient.get('/api/models')
    return response.data
  },
}
