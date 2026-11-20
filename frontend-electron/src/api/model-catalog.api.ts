/**
 * 模型清单 API（L0-2 b1）——问的是**本机后端**，问的是它自己那份用户配置。
 *
 * BYOK 之后"哪个模型能用"这件事完全发生在这一台机器上：后端读 `USER_DATA_DIR/model_config.json`
 * （用户在界面里填的那一把 key），把"配了 key 的 provider 底下那些别名"答出来。
 * 这里只搬它的答复，不判断、不列表、也不缓存——那份文件才是事实源。
 *
 * 刻意不提供"从内置表里凑一份"的兜底：凑出来的选项看着能选，第一次调用就知道有没有 key 是假的。
 */

import apiClient from './client'
import type { InventoryAnswer } from '@/lib/modelCatalog'

export const modelCatalogApi = {
  /** 本机现在能用的模型（连同"为什么不能用"那一句的原因码） */
  async getInventory(): Promise<InventoryAnswer> {
    const response = await apiClient.get('/api/models')
    return response.data
  },
}
