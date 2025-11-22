import apiClient from './client'

/**
 * 统一的用户认证 API
 * 所有认证相关的接口都在这里定义
 */

export interface LoginRequest {
  email: string
  password: string
}

export interface LoginResponse {
  access_token: string
  user: {
    id: number
    email: string
    username?: string
  }
}

export interface RegisterRequest {
  email: string
  password: string
  code: string  // 验证码
  name: string  // 用户名
}

export interface ForgotPasswordRequest {
  email: string
}

export interface ApiResponse<T = any> {
  success: boolean
  message: string
  data?: T
  detail?: string
}

/**
 * 认证 API
 */
export const authApi = {
  /**
   * 登录
   */
  async login(data: LoginRequest): Promise<LoginResponse> {
    const response = await apiClient.post<ApiResponse<LoginResponse>>(
      '/api/users/login',
      data
    )
    
    if (!response.data.success) {
      throw new Error(response.data.message || '登录失败')
    }
    
    return response.data.data!
  },

  /**
   * 注册
   */
  async register(data: RegisterRequest): Promise<void> {
    const response = await apiClient.post<ApiResponse>(
      '/api/users/register',
      data
    )
    
    if (!response.data.success) {
      throw new Error(response.data.message || '注册失败')
    }
  },

  /**
   * 忘记密码
   */
  async forgotPassword(data: ForgotPasswordRequest): Promise<void> {
    const response = await apiClient.post<ApiResponse>(
      '/api/users/forgot-password',
      data
    )
    
    if (!response.data.success) {
      throw new Error(response.data.message || '请求失败')
    }
  },

  /**
   * 获取当前用户信息
   */
  async getCurrentUser(): Promise<any> {
    const response = await apiClient.get<ApiResponse>(
      '/api/users/me'
    )
    
    if (!response.data.success) {
      throw new Error(response.data.message || '获取用户信息失败')
    }
    
    return response.data.data
  },

  /**
   * 发送验证码
   */
  async sendVerificationCode(email: string): Promise<{ email: string; message: string }> {
    const response = await apiClient.post<ApiResponse<{ email: string }>>(
      '/api/users/verify-email',
      { email }
    )
    
    if (!response.data.success) {
      throw new Error(response.data.message || '发送验证码失败')
    }
    
    return {
      email: response.data.data?.email || email,
      message: response.data.message || '验证码已发送'
    }
  },

  /**
   * 登出
   */
  async logout(): Promise<void> {
    try {
      await apiClient.post<ApiResponse>('/api/users/logout')
    } catch (error) {
      // 登出失败也要清除本地 token
      console.error('登出失败:', error)
    }
  },
}

export default authApi
