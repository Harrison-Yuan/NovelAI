import authClient from './auth-client'

/**
 * 统一的用户认证 API（自建标准 JWT 认证）
 * 所有认证接口直接调用 backend（8888）的 /api/auth/*
 */

export interface LoginRequest {
  email: string
  password: string
}

export interface RegisterRequest {
  email: string
  password: string
  name: string
}

export interface AuthUser {
  id: number
  email: string
  name?: string
  is_admin?: boolean
}

export interface AuthData {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  user: AuthUser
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
  async login(data: LoginRequest): Promise<AuthData> {
    const response = await authClient.post<ApiResponse<AuthData>>('/api/auth/login', data)
    if (!response.data.success || !response.data.data) {
      throw new Error(response.data.message || '登录失败')
    }
    return response.data.data
  },

  /**
   * 注册
   */
  async register(data: RegisterRequest): Promise<AuthData> {
    const response = await authClient.post<ApiResponse<AuthData>>('/api/auth/register', data)
    if (!response.data.success || !response.data.data) {
      throw new Error(response.data.message || '注册失败')
    }
    return response.data.data
  },

  /**
   * 刷新 token（返回新 token 对）
   */
  async refresh(refreshToken: string): Promise<AuthData> {
    const response = await authClient.post<ApiResponse<AuthData>>('/api/auth/refresh', {
      refresh_token: refreshToken,
    })
    if (!response.data.success || !response.data.data) {
      throw new Error(response.data.message || '刷新失败')
    }
    return response.data.data
  },

  /**
   * 登出（吊销 refresh token）
   */
  async logout(refreshToken: string): Promise<void> {
    try {
      await authClient.post<ApiResponse>('/api/auth/logout', { refresh_token: refreshToken })
    } catch {
      // 登出失败不阻断本地清理
    }
  },

  /**
   * 获取当前用户信息
   */
  async getCurrentUser(): Promise<AuthUser> {
    const response = await authClient.get<ApiResponse<AuthUser>>('/api/auth/me')
    if (!response.data.success) {
      throw new Error(response.data.message || '获取用户信息失败')
    }
    return response.data.data!
  },
}

export default authApi
