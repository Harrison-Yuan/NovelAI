import apiClient from './client'
import { authApi } from './auth.api'
import { Novel, Chapter } from '../stores/novel.store'

// 作品相关 API
export const novelApi = {
  // 获取所有作品
  async getWorks(): Promise<Novel[]> {
    const response = await apiClient.get('/api/works/list')
    return response.data.data.items
  },

  // 获取单个作品
  async getWork(id: string): Promise<Novel> {
    const response = await apiClient.get(`/api/works/${id}`)
    return response.data.data
  },

  // 创建作品
  async createWork(data: Partial<Novel>): Promise<Novel> {
    const response = await apiClient.post('/api/works/create', data)
    return response.data.data
  },

  // 更新作品
  async updateWork(id: string, data: Partial<Novel>): Promise<Novel> {
    const response = await apiClient.put(`/api/works/${id}`, data)
    return response.data.data
  },

  // 删除作品
  async deleteWork(id: string): Promise<void> {
    await apiClient.delete(`/api/works/${id}`)
  },

  // 获取作品章节列表
  async getChapters(workId: string): Promise<Chapter[]> {
    const response = await apiClient.get(`/api/works/${workId}/chapters`)
    return response.data.data
  },

  // 获取单个章节
  async getChapter(workId: string, chapterId: string): Promise<Chapter> {
    const response = await apiClient.get(`/api/works/${workId}/chapters/${chapterId}`)
    return response.data.data
  },

  // 创建章节
  async createChapter(workId: string, data: Partial<Chapter>): Promise<Chapter> {
    const response = await apiClient.post(`/api/works/${workId}/chapters`, data)
    return response.data.data
  },

  // 更新章节
  async updateChapter(
    workId: string,
    chapterId: string,
    data: Partial<Chapter>
  ): Promise<Chapter> {
    const response = await apiClient.put(
      `/api/works/${workId}/chapters/${chapterId}`,
      data
    )
    return response.data.data
  },

  // 删除章节
  async deleteChapter(workId: string, chapterId: string): Promise<void> {
    await apiClient.delete(`/api/works/${workId}/chapters/${chapterId}`)
  },

  // 保存章节内容（字数由后端自动计算）
  async saveChapterContent(
    workId: string,
    chapterId: string,
    content: string
  ): Promise<Chapter> {
    const response = await apiClient.patch(
      `/api/works/${workId}/chapters/${chapterId}/content`,
      { content }
    )
    return response.data.data
  },

  // 创建卷
  async createVolume(workId: string, title: string): Promise<any> {
    const response = await apiClient.post(`/api/works/${workId}/volumes`, { title })
    return response.data.data
  },

  // 获取卷列表（支持分页）
  async getVolumes(
    workId: string,
    options?: {
      page?: number
      page_size?: number
      include_chapters?: boolean
      chapters_per_volume?: number
    }
  ): Promise<{
    volumes: any[]
    pagination: {
      page: number
      page_size: number
      total_volumes: number
      total_pages: number
      has_next: boolean
      has_prev: boolean
    }
  }> {
    const params = new URLSearchParams()
    if (options?.page) params.append('page', options.page.toString())
    if (options?.page_size) params.append('page_size', options.page_size.toString())
    if (options?.include_chapters !== undefined) {
      params.append('include_chapters', options.include_chapters.toString())
    }
    if (options?.chapters_per_volume) {
      params.append('chapters_per_volume', options.chapters_per_volume.toString())
    }

    const url = `/api/works/${workId}/volumes${params.toString() ? `?${params.toString()}` : ''}`
    const response = await apiClient.get(url)
    return response.data.data
  },

  // 获取单个卷的章节列表（支持分页）
  async getVolumeChapters(
    workId: string,
    volumeId: string,
    options?: {
      page?: number
      page_size?: number
    }
  ): Promise<{
    chapters: any[]
    pagination: {
      page: number
      page_size: number
      total_chapters: number
      total_pages: number
      has_next: boolean
      has_prev: boolean
    }
    volume_info: {
      id: string
      title: string
      order: number
    }
  }> {
    const params = new URLSearchParams()
    if (options?.page) params.append('page', options.page.toString())
    if (options?.page_size) params.append('page_size', options.page_size.toString())

    const url = `/api/works/${workId}/volumes/${volumeId}/chapters${params.toString() ? `?${params.toString()}` : ''}`
    const response = await apiClient.get(url)
    return response.data.data
  },

  // 更新卷
  async updateVolume(workId: string, volumeId: string, data: any): Promise<any> {
    const response = await apiClient.put(`/api/works/${workId}/volumes/${volumeId}`, data)
    return response.data.data
  },

  // 删除卷
  async deleteVolume(workId: string, volumeId: string): Promise<void> {
    await apiClient.delete(`/api/works/${workId}/volumes/${volumeId}`)
  },

  // 创建章节
  async createChapterWithVolume(workId: string, title: string, volumeId?: string): Promise<any> {
    const response = await apiClient.post(`/api/works/${workId}/chapters`, {
      title,
      volume_id: volumeId,
      content: ''
    })
    return response.data.data
  },

  // 更新章节
  async updateChapterWithVolume(
    workId: string,
    chapterId: string,
    data: any
  ): Promise<any> {
    const response = await apiClient.put(
      `/api/works/${workId}/chapters/${chapterId}`,
      data
    )
    return response.data.data
  },

  // 获取大纲模板列表
  async getOutlineTemplates(): Promise<any[]> {
    const response = await apiClient.get('/api/outlines/templates')
    return response.data.data.items
  },

  // 获取单个大纲模板详情
  async getOutlineTemplateDetail(templateId: string): Promise<any> {
    const response = await apiClient.get(`/api/outlines/templates/${templateId}`)
    return response.data.data
  },

  // 删除大纲
  async deleteOutline(outlineId: string): Promise<void> {
    await apiClient.delete(`/api/outlines/${outlineId}`)
  },

  // 导入阅文模板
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

// 用户相关 API
export const userApi = {
  // 登录（已迁移到 authApi，保留此方法以保持兼容性）
  async login(username: string, password: string): Promise<{ token: string; user: any }> {
    // 使用统一的 authApi，指向 auth-service 服务
    const result = await authApi.login({
      email: username, // 注意：authApi 使用 email 而不是 username
      password,
    })
    return {
      token: result.access_token,
      user: result.user,
    }
  },

  // 注册（已迁移到 authApi，保留此方法以保持兼容性）
  async register(data: {
    username: string
    email: string
    password: string
  }): Promise<{ token: string; user: any }> {
    // 使用统一的 authApi，指向 auth-service 服务
    // 注意：需要先发送验证码，这里假设验证码已通过其他方式获取
    await authApi.register({
      email: data.email,
      password: data.password,
      code: '', // 需要从外部传入验证码
      name: data.username,
    })
    // 注册成功后自动登录
    return await this.login(data.email, data.password)
  },

  // 获取当前用户信息（已迁移到 authApi）
  async getCurrentUser(): Promise<any> {
    return await authApi.getCurrentUser()
  },

  // 登出
  logout(): void {
    localStorage.removeItem('authToken')
  },
}

// 存储相关 API
export const storageApi = {
  // 获取预签名上传 URL
  async getUploadUrl(data: {
    filename: string
    folder?: string
    content_type?: string
    is_public?: boolean
    expires?: number
  }): Promise<{
    upload_url: string
    access_url: string
    object_name: string
    bucket: string
  }> {
    const formData = new FormData()
    formData.append('filename', data.filename)
    formData.append('folder', data.folder || 'general')
    formData.append('content_type', data.content_type || 'application/octet-stream')
    formData.append('is_public', String(data.is_public !== false))
    if (data.expires) {
      formData.append('expires', String(data.expires))
    }

    const response = await apiClient.post('/api/storage/get-upload-url', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    })
    return response.data.data
  },

  // 上传文件到 MinIO（通过预签名 URL）
  async uploadToMinIO(uploadUrl: string, file: File): Promise<void> {
    // 直接 PUT 到 MinIO，不使用 apiClient（不需要 JWT）
    const response = await fetch(uploadUrl, {
      method: 'PUT',
      headers: {
        'Content-Type': file.type,
      },
      body: file,
    })

    if (!response.ok) {
      throw new Error(`上传到 MinIO 失败: ${response.status}`)
    }
  },

  // 保存作品封面 URL
  async saveWorkCover(workId: string, coverUrl: string): Promise<void> {
    const response = await apiClient.post(`/api/works/${workId}/cover`, {
      cover_url: coverUrl,
    })
    return response.data
  },

  // 删除作品封面
  async deleteWorkCover(workId: string): Promise<void> {
    const response = await apiClient.delete(`/api/works/${workId}/cover`)
    return response.data
  },
}

