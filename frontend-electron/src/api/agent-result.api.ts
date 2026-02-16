/**
 * Agent 结果读取 API
 */

import { apiClient } from './client'

export const agentResultApi = {
    /**
     * 获取完整结果内容
     */
    getResult: async (resultId: string, sessionId: string) => {
        const response = await apiClient.get(`/api/agent/results/${resultId}`, {
            params: { session_id: sessionId }
        })
        return response.data
    },

    /**
     * 列出会话所有结果
     */
    listResults: async (sessionId: string) => {
        const response = await apiClient.get(`/api/agent/results/session/${sessionId}`)
        return response.data
    }
}
