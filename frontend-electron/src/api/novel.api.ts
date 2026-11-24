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

  // 把模板的画布数据套进当前作品（有事件时后端硬拒绝；只剩分组/线时需显式确认替换）
  async applyOutlineTemplate(
    templateId: string,
    projectPath: string,
    replaceStructure = false
  ): Promise<{ success: boolean; message?: string; data?: { event_count: number } }> {
    const response = await apiClient.post(
      `/api/outline/templates/${templateId}/apply`,
      null,
      { params: { project_path: projectPath, replace_structure: replaceStructure } }
    )
    return response.data
  },
}

