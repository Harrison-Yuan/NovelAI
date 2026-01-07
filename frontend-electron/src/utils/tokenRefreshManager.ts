/**
 * Token 刷新管理器
 * 
 * 功能：
 * 1. 避免多个请求同时刷新 Token
 * 2. 使用队列机制管理等待刷新的请求
 * 3. 刷新成功后通知所有等待的请求
 * 4. 支持 Casdoor OAuth2 Token 刷新
 */

import { useAuthStore } from '@/stores/auth.store'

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
        this.failedQueue.forEach(promise => {
            if (error) {
                promise.reject(error)
            } else {
                promise.resolve(token!)
            }
        })
        this.failedQueue = []
    }

    /**
     * 刷新 Token（使用 Casdoor OAuth2）
     * 
     * @returns 新的 access_token
     */
    async refreshToken(): Promise<string> {
        // 如果正在刷新，将请求加入队列
        if (this.isRefreshing) {
            return new Promise((resolve, reject) => {
                this.failedQueue.push({ resolve, reject })
            })
        }

        this.isRefreshing = true

        try {
            // 从 store 或 localStorage 获取 refresh_token
            const refreshToken = useAuthStore.getState().refreshToken || localStorage.getItem('refreshToken')

            if (!refreshToken) {
                throw new Error('没有 refresh_token，请重新登录')
            }

            console.log('🔄 正在刷新 Token...')

            // 调用 Casdoor OAuth 刷新端点
            const response = await fetch(`${API_BASE_URL}/api/oauth/refresh?refresh_token=${encodeURIComponent(refreshToken)}`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
            })

            if (!response.ok) {
                const errorData = await response.json().catch(() => ({}))
                throw new Error(errorData.detail || 'Token 刷新失败')
            }

            const data = await response.json()

            // Casdoor 返回格式
            const newAccessToken = data.access_token
            const newRefreshToken = data.refresh_token
            const idToken = data.id_token

            if (!newAccessToken) {
                throw new Error('刷新响应中没有 access_token')
            }

            // 保存新 Token 到 localStorage
            localStorage.setItem('authToken', newAccessToken)
            if (newRefreshToken) {
                localStorage.setItem('refreshToken', newRefreshToken)
            }

            // 更新 auth store
            const authStore = useAuthStore.getState()

            // 如果有 id_token，解析用户信息
            if (idToken) {
                const user = this.parseIdToken(idToken)
                if (user) {
                    authStore.setAuth(
                        newAccessToken,
                        user.sub,
                        user.name,
                        user.email || '',
                        newRefreshToken
                    )
                } else {
                    authStore.setToken(newAccessToken, newRefreshToken)
                }
            } else {
                authStore.setToken(newAccessToken, newRefreshToken)
            }

            console.log('✅ Token 刷新成功')

            // 记录刷新时间
            localStorage.setItem('lastTokenRefresh', new Date().toISOString())

            // 处理队列中的请求
            this.processQueue(null, newAccessToken)

            return newAccessToken
        } catch (error) {
            console.error('❌ Token 刷新失败:', error)

            // 刷新失败，清空队列
            this.processQueue(error, null)

            // 🔥 不再自动清除认证数据！
            // 用户可能刚登录成功，Token 还有效，只是刷新失败
            // 让用户保持当前状态，直到 Token 真正过期
            console.warn('⚠️ Token 刷新失败，但不清除现有认证数据')

            throw error
        } finally {
            this.isRefreshing = false
        }
    }

    /**
     * 解析 JWT Token（不验证签名，仅解码）
     */
    private parseIdToken(token: string): { sub: string; name: string; email?: string } | null {
        try {
            const base64Url = token.split('.')[1]
            const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/')
            const jsonPayload = decodeURIComponent(
                atob(base64)
                    .split('')
                    .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
                    .join('')
            )
            const payload = JSON.parse(jsonPayload)
            return {
                sub: payload.sub || '',
                name: payload.name || payload.preferred_username || '',
                email: payload.email,
            }
        } catch {
            return null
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

// 记录刷新时间（用于定时调度器）
export function recordTokenRefresh() {
    localStorage.setItem('lastTokenRefresh', new Date().toISOString())
}

