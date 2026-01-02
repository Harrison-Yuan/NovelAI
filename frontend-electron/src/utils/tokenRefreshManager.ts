/**
 * Token 刷新管理器
 * 
 * 功能：
 * 1. 避免多个请求同时刷新 Token
 * 2. 使用队列机制管理等待刷新的请求
 * 3. 刷新成功后通知所有等待的请求
 */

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
     * 刷新 Token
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
            // 获取 refresh_token
            const refreshToken = localStorage.getItem('refresh_token')

            if (!refreshToken) {
                throw new Error('没有 refresh_token')
            }

            // 调用刷新 Token API
            const response = await fetch('http://localhost:8888/api/auth/refresh', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    refresh_token: refreshToken,
                }),
            })

            if (!response.ok) {
                throw new Error('Token 刷新失败')
            }

            const data = await response.json()

            // 检查响应格式
            if (!data.success || !data.data?.access_token) {
                throw new Error('Token 刷新响应格式错误')
            }

            const newToken = data.data.access_token

            // 保存新 Token
            localStorage.setItem('authToken', newToken)

            // 如果返回了新的 refresh_token，也保存
            if (data.data.refresh_token) {
                localStorage.setItem('refresh_token', data.data.refresh_token)
            }

            // 更新 auth store
            const { useAuthStore } = await import('@/stores/auth.store')
            useAuthStore.getState().setToken(newToken)

            console.log('✅ Token 刷新成功')

            // 记录刷新时间
            localStorage.setItem('last_token_refresh', new Date().toISOString())

            // 处理队列中的请求
            this.processQueue(null, newToken)

            return newToken
        } catch (error) {
            console.error('❌ Token 刷新失败:', error)

            // 刷新失败，清空队列
            this.processQueue(error, null)

            // 清除所有 Token
            localStorage.removeItem('authToken')
            localStorage.removeItem('refresh_token')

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

// 记录刷新时间（用于定时调度器）
export function recordTokenRefresh() {
  localStorage.setItem('last_token_refresh', new Date().toISOString())
}
