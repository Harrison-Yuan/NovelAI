import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { tokenSecureStore } from '@/utils/tokenSecureStore'

interface AuthState {
  /** access token：仅内存，不持久化（短期令牌，重启后由 refresh token 静默恢复） */
  token: string | null
  userId: string | number | null
  name: string | null
  email: string | null
  /** 这个账号绑过微信没有：微信扫码登录 / 已绑定过的账号不再显示「绑定微信」 */
  wechatBound: boolean

  /** 登录/恢复：保存 access token 到内存，refresh token 加密存主进程，用户信息持久化 */
  setAuth: (
    token: string,
    userId: string | number,
    name: string,
    email: string,
    refreshToken?: string,
    wechatBound?: boolean
  ) => void
  /** 刷新后更新 access token（refresh token 已由刷新流程写入安全存储） */
  setToken: (token: string) => void
  /** 刚在绑定弹窗里扫码成功：本地立即认定已绑定，入口随即消失 */
  markWechatBound: () => void
  clearAuth: () => void
  isAuthenticated: () => boolean
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      token: null,
      userId: null,
      name: null,
      email: null,
      wechatBound: false,

      setAuth: (token, userId, name, email, refreshToken, wechatBound = false) => {
        // refresh token 由主进程 safeStorage 加密存储（不落 localStorage）
        if (refreshToken) {
          tokenSecureStore.save(refreshToken).catch(() => {
            /* 存储失败不阻断登录 */
          })
        }
        set({ token, userId, name, email, wechatBound })
      },

      setToken: (token) => {
        set({ token })
      },

      markWechatBound: () => {
        set({ wechatBound: true })
      },

      clearAuth: () => {
        tokenSecureStore.clear().catch(() => {
          /* 忽略清除失败 */
        })
        set({ token: null, userId: null, name: null, email: null, wechatBound: false })
      },

      isAuthenticated: () => {
        return !!get().token
      },
    }),
    {
      name: 'auth-storage',
      // 只持久化用户信息；token（短期）与 refreshToken（安全存储）不持久化
      partialize: (state) => ({
        userId: state.userId,
        name: state.name,
        email: state.email,
        wechatBound: state.wechatBound,
      }),
    }
  )
)
