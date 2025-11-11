import apiClient from './client'
import { Novel, Chapter } from '../stores/novel.store'

// 作品相关 API
export const novelApi = {
  // 获取所有作品
  async getWorks(): Promise<Novel[]> {
    const response = await apiClient.get('/api/works')
    return response.data
  },

  // 获取单个作品
  async getWork(id: number): Promise<Novel> {
    const response = await apiClient.get(`/api/works/${id}`)
    return response.data
  },

  // 创建作品
  async createWork(data: Partial<Novel>): Promise<Novel> {
    const response = await apiClient.post('/api/works', data)
    return response.data
  },

  // 更新作品
  async updateWork(id: number, data: Partial<Novel>): Promise<Novel> {
    const response = await apiClient.put(`/api/works/${id}`, data)
    return response.data
  },

  // 删除作品
  async deleteWork(id: number): Promise<void> {
    await apiClient.delete(`/api/works/${id}`)
  },

  // 获取作品章节列表
  async getChapters(workId: number): Promise<Chapter[]> {
    const response = await apiClient.get(`/api/works/${workId}/chapters`)
    return response.data
  },

  // 获取单个章节
  async getChapter(workId: number, chapterId: number): Promise<Chapter> {
    const response = await apiClient.get(`/api/works/${workId}/chapters/${chapterId}`)
    return response.data
  },

  // 创建章节
  async createChapter(workId: number, data: Partial<Chapter>): Promise<Chapter> {
    const response = await apiClient.post(`/api/works/${workId}/chapters`, data)
    return response.data
  },

  // 更新章节
  async updateChapter(
    workId: number,
    chapterId: number,
    data: Partial<Chapter>
  ): Promise<Chapter> {
    const response = await apiClient.put(
      `/api/works/${workId}/chapters/${chapterId}`,
      data
    )
    return response.data
  },

  // 删除章节
  async deleteChapter(workId: number, chapterId: number): Promise<void> {
    await apiClient.delete(`/api/works/${workId}/chapters/${chapterId}`)
  },

  // 保存章节内容
  async saveChapterContent(
    workId: number,
    chapterId: number,
    content: string
  ): Promise<Chapter> {
    const response = await apiClient.patch(
      `/api/works/${workId}/chapters/${chapterId}/content`,
      { content }
    )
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
  // 登录
  async login(username: string, password: string): Promise<{ token: string; user: any }> {
    const response = await apiClient.post('/api/users/login', {
      username,
      password,
    })
    return response.data
  },

  // 注册
  async register(data: {
    username: string
    email: string
    password: string
  }): Promise<{ token: string; user: any }> {
    const response = await apiClient.post('/api/users/register', data)
    return response.data
  },

  // 获取当前用户信息
  async getCurrentUser(): Promise<any> {
    const response = await apiClient.get('/api/users/me')
    return response.data
  },

  // 登出
  logout(): void {
    localStorage.removeItem('authToken')
  },
}

