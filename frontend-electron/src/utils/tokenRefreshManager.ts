/**
 * Token 刷新管理器（自建标准 JWT 认证）
 *
 * 1. 避免多个请求同时刷新 Token（single-flight + 队列）
 * 2. refresh token 从主进程安全存储读取，轮换后写回
 * 3. 刷新成功后通知所有等待的请求
 */

import { useAuthStore } from '@/stores/auth.store'
import { tokenSecureStore } from '@/utils/tokenSecureStore'

// 刷新地址：必须指向签发方（服务器）。refresh token 由云端签发，
// 本地后端无此会话，打本地会 401（桌面端本地仅处理业务数据，认证统一走云端）
const AUTH_API_BASE_URL = import.meta.env.VITE_AUTH_API_BASE_URL || 'https://auth.cosvast.com'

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

      const response = await fetch(`${AUTH_API_BASE_URL}/api/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      })

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}))
        // 附加 HTTP status，便于调用方区分「令牌失效」与「网络/服务器错误」
        const err = new Error(
          errorData.detail || errorData.message || 'Token 刷新失败'
        ) as Error & { status?: number }
        err.status = response.status
        throw err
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

  /**
   * 启动时静默恢复会话
   *
   * 复用 refreshToken() 的 single-flight，避免与 401 拦截器/定时刷新
   * 并发刷新时后端 reuse detection 判定泄露、吊销全部 refresh token。
   *
   * @returns true 恢复成功；false 无 refresh token（未登录过）
   */
  async restoreSession(): Promise<boolean> {
    const refreshToken = await tokenSecureStore.get()
    if (!refreshToken) {
      return false
    }

    try {
      await this.refreshToken()
      console.log('✅ 会话已静默恢复')
      return true
    } catch (error: any) {
      if (error?.status === 401 || error?.status === 403) {
        // refresh token 明确失效（过期/吊销/复用检测）→ 清除本地凭证
        console.warn('⚠️ 会话恢复失败（令牌已失效），已清除本地凭证:', error.message)
        await tokenSecureStore.clear()
      } else {
        // 网络错误 / 5xx：保留 refresh token，下次再试，不打扰用户
        console.warn('⚠️ 会话恢复失败（网络或服务器问题），保留凭证待下次重试:', error?.message || error)
      }
      return false
    }
  }
}

export const tokenRefreshManager = new TokenRefreshManager()
