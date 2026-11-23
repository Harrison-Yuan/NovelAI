/**
 * Token 刷新管理器（自建标准 JWT 认证）—— 渲染进程这一侧
 *
 * 真正的刷新与轮换**不在这一层做**：它由主进程统一执行（`electron/main.js` 的
 * `auth:refreshSession`）。这里只做三件事：
 * · 一次刷新在**本窗口内**只发一次（single-flight + 队列，避免 401 拦截器与启动恢复抢）；
 * · 把主进程给回来的 access token 写进 store（token 只在内存，用户信息持久化）；
 * · 把失败原因（`reason` / `status`）原样往上抛，让上层分得清"没登过""解不开""网络"。
 *
 * 为什么必须收进主进程：每个渲染进程各刷各的时，编辑台/画布/作品窗口共用同一个
 * refresh token 文件；两个窗口同时恢复会触发后端 reuse detection，后到的那个 401
 * 还会把前一个刚轮换好的令牌清掉 —— 表现就是"更新之后所有窗口一起掉登录"。
 * 详见 `electron/main.js` 认证那一段的注释。
 */

import { isWechatBound } from '@/lib/authIdentity'
import { useAuthStore } from '@/stores/auth.store'
import { tokenSecureStore } from '@/utils/tokenSecureStore'

/** 刷新失败的原因码（与主进程那一侧同名）。 */
type RefreshReason =
  | 'missing' | 'unreadable' | 'undecryptable' | 'rejected' | 'network' | 'malformed' | 'cancelled'

type RefreshFailure = Error & { status?: number; reason?: RefreshReason }

function failure(message: string, extra: { status?: number; reason?: RefreshReason } = {}): RefreshFailure {
  const error = new Error(message) as RefreshFailure
  if (extra.status) error.status = extra.status
  if (extra.reason) error.reason = extra.reason
  return error
}

class TokenRefreshManager {
  private isRefreshing = false

  private failedQueue: Array<{
    resolve: (token: string) => void
    reject: (error: any) => void
  }> = []

  private processQueue(error: any = null, token: string | null = null) {
    this.failedQueue.forEach((promise) => {
      if (error) promise.reject(error)
      else promise.resolve(token!)
    })
    this.failedQueue = []
  }

  /**
   * 拿一枚可用的 access token。
   *
   * @param force `false` = 启动/定时这类"续期"（主进程临期才真轮换，否则给缓存）；
   *              `true` = 手上这枚已被服务端 401 拒了（缓存救不了，必须真轮换）。
   * @returns 新的 access token
   */
  async refreshToken(force = false): Promise<string> {
    // 本窗口内 single-flight：正在刷新时复用同一刷新 Promise
    if (this.isRefreshing) {
      return new Promise((resolve, reject) => {
        this.failedQueue.push({ resolve, reject })
      })
    }

    this.isRefreshing = true

    try {
      const bridge = window.electronAPI?.auth?.refreshSession
      if (!bridge) {
        // 浏览器 dev：refresh token 只存在主进程，浏览器里根本没有可持久化的那一枚
        throw failure('当前环境没有可持久化的刷新令牌，请重新登录', { reason: 'missing' })
      }

      const result = await bridge(force)
      if (!result.ok || !result.accessToken) {
        throw failure(result.message || '会话刷新失败', { status: result.status, reason: result.reason })
      }

      const authStore = useAuthStore.getState()
      if (result.user) {
        authStore.setAuth(
          result.accessToken,
          result.user.id,
          result.user.name || '',
          result.user.email || '',
          undefined,
          isWechatBound(result.user)
        )
      } else {
        authStore.setToken(result.accessToken)
      }

      this.processQueue(null, result.accessToken)
      return result.accessToken
    } catch (error) {
      this.processQueue(error, null)
      throw error
    } finally {
      this.isRefreshing = false
    }
  }

  /**
   * 启动时静默恢复会话。
   *
   * 四种下落分开处理（以前它们都折成一句"请重新登录"，真正的原因每次都再犯）：
   * · 令牌被服务端明确拒了（401/403）⇒ 清掉本地凭证；
   * · 密文解不开（应用签名/包名变过）⇒ 清掉旧密文，让下一次登录重新写一份；
   * · 从没登录过 / 浏览器环境 ⇒ 安静地返回 false；
   * · 网络或 5xx ⇒ **保留**凭证，下次再试，不打扰用户。
   *
   * @returns true 恢复成功；false 未恢复（不等于凭证被清）
   */
  async restoreSession(): Promise<boolean> {
    try {
      await this.refreshToken(false)
      console.log('✅ 会话已静默恢复')
      return true
    } catch (error: any) {
      if (error?.status === 401 || error?.status === 403) {
        console.warn('⚠️ 会话恢复失败（令牌已失效），已清除本地凭证:', error.message)
        await tokenSecureStore.clear()
      } else if (error?.reason === 'undecryptable') {
        // 留着这团解不开的密文只会每次启动都撞一次；清掉，让下一次登录重写
        console.error('⚠️ 刷新令牌解不开（应用签名或包名变过？），已清掉旧密文，请重新登录:', error.message)
        await tokenSecureStore.clear()
      } else if (error?.reason === 'missing') {
        // 从没登录过 / 浏览器环境：不打扰
      } else if (error?.reason === 'cancelled') {
        // 刷新途中有人重新登录/退出：这一次结果作废，不打扰
      } else {
        console.warn('⚠️ 会话恢复失败（网络或服务器问题），保留凭证待下次重试:', error?.message || error)
      }
      return false
    }
  }
}

export const tokenRefreshManager = new TokenRefreshManager()
