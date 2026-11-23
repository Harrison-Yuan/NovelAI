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

  // 把模板的画布数据套进当前作品（仅空大纲可写，后端已硬校验）
  async applyOutlineTemplate(
    templateId: string,
    projectPath: string
  ): Promise<{ success: boolean; message?: string; data?: { event_count: number } }> {
    const response = await apiClient.post(
      `/api/outline/templates/${templateId}/apply`,
      null,
      { params: { project_path: projectPath } }
    )
    return response.data
  },
}

