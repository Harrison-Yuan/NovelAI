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
    if (!electronAPI?.auth?.getRefreshToken) return null
    const result = await electronAPI.auth.getRefreshToken()
    // `success: false` 与"没登过"必须分开：解不开的密文如果静默折成 null，
    // 界面上就只剩一句"请重新登录"，真正的原因（签名/包名变过）每次更新都会再犯。
    if (result && result.success === false) {
      console.warn('[auth] 读刷新令牌失败:', result.reason || result.error || '主进程没给原因')
    }
    return result?.token || null
  },

  async clear(): Promise<void> {
    if (electronAPI?.auth?.clearRefreshToken) {
      await electronAPI.auth.clearRefreshToken()
    }
  },
}
