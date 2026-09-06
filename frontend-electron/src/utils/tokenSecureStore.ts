/**
 * 刷新令牌安全存储
 *
 * refresh token 明文不进 localStorage，由 Electron 主进程 safeStorage
 * 加密持久化（渲染进程只能通过 IPC 存取，XSS 无法窃取明文）。
 * 非 Electron 环境（浏览器 dev）降级为内存存储——不持久化。
 */

const electronAPI = window.electronAPI

export const tokenSecureStore = {
  async save(token: string | null): Promise<void> {
    if (electronAPI?.auth?.saveRefreshToken) {
      await electronAPI.auth.saveRefreshToken(token)
    }
  },

  async get(): Promise<string | null> {
    if (electronAPI?.auth?.getRefreshToken) {
      const result = await electronAPI.auth.getRefreshToken()
      return result?.token || null
    }
    return null
  },

  async clear(): Promise<void> {
    if (electronAPI?.auth?.clearRefreshToken) {
      await electronAPI.auth.clearRefreshToken()
    }
  },
}
