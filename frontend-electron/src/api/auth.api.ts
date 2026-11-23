import authClient from './auth-client'

/**
 * 统一的用户认证 API（自建标准 JWT 认证）
 * 所有认证接口直接调用 backend（18888）的 /api/auth/*
 */

export interface AuthUser {
  id: number
  email: string
  name?: string
  is_admin?: boolean
  /** 这个账号是否已绑定微信（决定界面上还要不要出现「绑定微信」） */
  wechat_bound?: boolean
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
 * 认证 API（桌面端仅用设备授权登录，无本地密码表单）
 */
export const authApi = {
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

  // ==================== 设备授权（网页登录 → 桌面授权）====================

  /**
   * 创建设备授权会话
   */
  async createDeviceSession(): Promise<{
    device_code: string
    user_code: string
    verification_uri: string
    expires_in: number
    interval: number
  }> {
    const response = await authClient.post<ApiResponse<any>>('/api/auth/device')
    if (!response.data.success || !response.data.data) {
      throw new Error(response.data.message || '发起设备授权失败')
    }
    return response.data.data
  },

  /**
   * 轮询设备授权状态；已授权返回完整 token 数据
   */
  async pollDeviceToken(deviceCode: string): Promise<{ status: 'pending' } | AuthData> {
    const response = await authClient.post<ApiResponse<any>>('/api/auth/device/token', {
      device_code: deviceCode,
    })
    if (!response.data.success || !response.data.data) {
      throw new Error(response.data.message || '查询授权状态失败')
    }
    const data = response.data.data
    if (data.status === 'pending') {
      return { status: 'pending' }
    }
    // 已授权：access_token + refresh_token + user
    return data as AuthData
  },

  // ==================== 微信扫码登录（推荐）====================

  /**
   * 创建微信扫码登录会话
   */
  async createWechatQRCode(): Promise<{
    session_id: string
    appid: string
    redirect_uri: string
    qr_code_url: string
    expires_in: number
  }> {
    const response = await authClient.post<ApiResponse<any>>('/api/auth/wechat/qrcode')
    if (!response.data.success || !response.data.data) {
      throw new Error(response.data.message || '获取微信二维码失败')
    }
    return response.data.data
  },

  /**
   * 已登录用户创建微信绑定会话（扫码后将 openid 绑定到当前账号）
   */
  async createWechatBindQRCode(): Promise<{
    session_id: string
    appid: string
    redirect_uri: string
    qr_code_url: string
    expires_in: number
  }> {
    const response = await authClient.post<ApiResponse<any>>('/api/auth/wechat/bind/qrcode')
    if (!response.data.success || !response.data.data) {
      throw new Error(response.data.message || '获取微信绑定二维码失败')
    }
    return response.data.data
  },

  /**
   * 轮询微信扫码登录状态；已登录返回完整 token 数据
   * bind 模式（绑定微信）成功时返回 { status: 'success' }，不签发 token
   */
  async pollWechatLoginStatus(
    sessionId: string
  ): Promise<{ status: 'pending' | 'expired' | 'success' } | AuthData> {
    const response = await authClient.get<ApiResponse<any>>(
      `/api/auth/wechat/status/${sessionId}`
    )
    if (!response.data.success || !response.data.data) {
      throw new Error(response.data.message || '查询微信登录状态失败')
    }
    const data = response.data.data
    if (data.status === 'pending' || data.status === 'expired') {
      return { status: data.status }
    }
    return data as AuthData
  },
}

export default authApi
