import authClient from './auth-client'

/**
 * 统一的用户认证 API
 * 所有认证相关的接口都在这里定义
 * 
 * 注意：所有认证接口统一通过 backend 服务访问（端口 8888）
 * backend 会将请求转发到 auth-service（端口 8887）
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
    name?: string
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
    const response = await authClient.post<ApiResponse<LoginResponse>>(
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
    const response = await authClient.post<ApiResponse>(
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
    const response = await authClient.post<ApiResponse>(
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
    const response = await authClient.get<ApiResponse>(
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
    const response = await authClient.post<ApiResponse<{ email: string }>>(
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
      await authClient.post<ApiResponse>('/api/users/logout')
    } catch (error) {
      // 登出失败也要清除本地 token
      console.error('登出失败:', error)
    }
  },

  /**
   * 微信登录：创建二维码
   */
  async createWeChatQRCode(): Promise<{ session_id: string; qr_token: string; qr_code_url: string; expires_in: number }> {
    const response = await authClient.post<ApiResponse<{
      session_id: string
      qr_token: string
      qr_code_url: string
      expires_in: number
    }>>('/api/users/wechat/qrcode')
    
    if (!response.data.success) {
      throw new Error(response.data.message || '创建二维码失败')
    }
    
    return response.data.data!
  },

  /**
   * 微信登录：获取登录状态
   */
  async getWeChatLoginStatus(sessionId: string): Promise<{
    status: string
    message?: string
    access_token?: string
    user?: any
  }> {
    const response = await authClient.get<ApiResponse<{
      status: string
      message?: string
      access_token?: string
      user?: any
    }>>(`/api/users/wechat/status/${sessionId}`)
    
    if (!response.data.success) {
      throw new Error(response.data.message || '获取状态失败')
    }
    
    return response.data.data!
  },
}

export default authApi
