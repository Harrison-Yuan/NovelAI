import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { tokenSecureStore } from '@/utils/tokenSecureStore'

interface AuthState {
  /** access token：仅内存，不持久化（短期令牌，重启后由 refresh token 静默恢复） */
  token: string | null
  userId: string | number | null
  name: string | null
  email: string | null

  /** 登录/恢复：保存 access token 到内存，refresh token 加密存主进程，用户信息持久化 */
  setAuth: (token: string, userId: string | number, name: string, email: string, refreshToken?: string) => void
  /** 刷新后更新 access token（refresh token 已由刷新流程写入安全存储） */
  setToken: (token: string) => void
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

      setAuth: (token, userId, name, email, refreshToken) => {
        // refresh token 由主进程 safeStorage 加密存储（不落 localStorage）
        if (refreshToken) {
          tokenSecureStore.save(refreshToken).catch(() => {
            /* 存储失败不阻断登录 */
          })
        }
        set({ token, userId, name, email })
      },

      setToken: (token) => {
        set({ token })
      },

      clearAuth: () => {
        tokenSecureStore.clear().catch(() => {
          /* 忽略清除失败 */
        })
        set({ token: null, userId: null, name: null, email: null })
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
      }),
    }
  )
)
