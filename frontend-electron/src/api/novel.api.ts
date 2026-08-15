import apiClient from './client'

// 作品相关 API（本地作品处理：账号绑定本地项目，不做云端作品 CRUD）
export const novelApi = {
  // 获取大纲模板列表
  async getOutlineTemplates(): Promise<any[]> {
    const response = await apiClient.get('/api/outline/templates')
    return response.data.data.items
  },

  // 获取单个大纲模板详情
  async getOutlineTemplateDetail(templateId: string): Promise<any> {
    const response = await apiClient.get(`/api/outline/templates/${templateId}`)
    return response.data.data
  },

  // 删除大纲
  async deleteOutline(outlineId: string): Promise<void> {
    await apiClient.delete(`/api/outlines/${outlineId}`)
  },

  // 导入模板
  async importYuewenTemplate(params: {
    template_id: string
    cookies?: string
    x_check_token?: string
    timestamp?: string
  }): Promise<any> {
    const response = await apiClient.post('/api/outline/import-yuewen-template', params)
    return response.data
  },

  // 🔥 从L1数据填充大纲
  async fillOutlineFromL1(): Promise<{
    success: boolean
    message: string
    stats: {
      entities: number
      relations: number
      timeline_volumes: number
      active_hooks: number
      resolved_hooks: number
    }
  }> {
    const response = await apiClient.post('/api/outline/fill-from-l1')
    return response.data
  },

  // 🔥 获取大纲
  async getOutline(): Promise<{
    exists: boolean
    outline: any
  }> {
    const response = await apiClient.get('/api/outline')
    return response.data
  },
}

// AI 相关 API
export const aiApi = {
  // 调用 LangGraph Agent
  async chat(message: string, context?: any): Promise<any> {
    const response = await apiClient.post('/api/ws-agent/chat', {
      message,
      context,
    })
    return response.data
  },

  // 生成小说内容
  async generateContent(prompt: string, options?: any): Promise<string> {
    const response = await apiClient.post('/api/deepseek/call', {
      prompt,
      ...options,
    })
    return response.data.content
  },

  // 获取建议
  async getSuggestions(text: string): Promise<string[]> {
    const response = await apiClient.post('/api/ai/suggestions', { text })
    return response.data.suggestions
  },
}

