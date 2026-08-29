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
}

