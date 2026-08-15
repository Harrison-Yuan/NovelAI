/**
 * Token 刷新管理器（自建标准 JWT 认证）
 *
 * 1. 避免多个请求同时刷新 Token（single-flight + 队列）
 * 2. refresh token 从主进程安全存储读取，轮换后写回
 * 3. 刷新成功后通知所有等待的请求
 */

import { useAuthStore } from '@/stores/auth.store'
import { tokenSecureStore } from '@/utils/tokenSecureStore'

// API 配置
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8888'

class TokenRefreshManager {
  private isRefreshing = false
  private failedQueue: Array<{
    resolve: (token: string) => void
    reject: (error: any) => void
  }> = []

  /**
   * 处理队列中的请求
   */
  private processQueue(error: any = null, token: string | null = null) {
    this.failedQueue.forEach((promise) => {
      if (error) {
        promise.reject(error)
      } else {
        promise.resolve(token!)
      }
    })
    this.failedQueue = []
  }

  /**
   * 刷新 Token（自建 /api/auth/refresh，rotation）
   *
   * @returns 新的 access_token
   */
  async refreshToken(): Promise<string> {
    // single-flight：正在刷新时复用同一刷新 Promise
    if (this.isRefreshing) {
      return new Promise((resolve, reject) => {
        this.failedQueue.push({ resolve, reject })
      })
    }

    this.isRefreshing = true

    try {
      // 从主进程安全存储读取 refresh token（不落 localStorage）
      const refreshToken = await tokenSecureStore.get()

      if (!refreshToken) {
        throw new Error('没有 refresh token，请重新登录')
      }

      const response = await fetch(`${API_BASE_URL}/api/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      })

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}))
        throw new Error(errorData.detail || errorData.message || 'Token 刷新失败')
      }

      const data = await response.json()
      const authData = data.data
      const newAccessToken = authData?.access_token
      const newRefreshToken = authData?.refresh_token
      const user = authData?.user

      if (!newAccessToken) {
        throw new Error('刷新响应中没有 access_token')
      }

      // rotation：新 refresh token 写回主进程安全存储
      if (newRefreshToken) {
        await tokenSecureStore.save(newRefreshToken)
      }

      // 更新 store（access token 仅内存；用户信息随刷新更新）
      const authStore = useAuthStore.getState()
      if (user) {
        authStore.setAuth(newAccessToken, user.id, user.name || '', user.email || '')
      } else {
        authStore.setToken(newAccessToken)
      }

      this.processQueue(null, newAccessToken)
      return newAccessToken
    } catch (error) {
      console.error('❌ Token 刷新失败:', error)
      this.processQueue(error, null)
      throw error
    } finally {
      this.isRefreshing = false
    }
  }

  /**
   * 检查是否正在刷新
   */
  isCurrentlyRefreshing(): boolean {
    return this.isRefreshing
  }
}

export const tokenRefreshManager = new TokenRefreshManager()
