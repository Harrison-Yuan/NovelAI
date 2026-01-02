/**
 * Token 定时刷新调度器
 * 
 * 功能：
 * 1. 在 refresh_token 过期前主动刷新
 * 2. 用户活跃时自动续期
 * 3. 避免用户遇到 401 错误
 */

import { tokenRefreshManager } from './tokenRefreshManager'

class TokenScheduler {
    private refreshTimer: NodeJS.Timeout | null = null
    private readonly REFRESH_INTERVAL = 6 * 24 * 60 * 60 * 1000 // 6 天（在 7 天过期前刷新）
    private readonly CHECK_INTERVAL = 60 * 60 * 1000 // 每小时检查一次

    /**
     * 启动定时刷新
     */
    startAutoRefresh() {
        // 如果已经在运行，先停止
        if (this.refreshTimer) {
            this.stopAutoRefresh()
        }

        console.log('🔄 启动 Token 定时刷新调度器')

        // 立即检查一次
        this.checkAndRefresh()

        // 每小时检查一次
        this.refreshTimer = setInterval(() => {
            this.checkAndRefresh()
        }, this.CHECK_INTERVAL)
    }

    /**
     * 停止定时刷新
     */
    stopAutoRefresh() {
        if (this.refreshTimer) {
            clearInterval(this.refreshTimer)
            this.refreshTimer = null
            console.log('⏹️ 停止 Token 定时刷新调度器')
        }
    }

    /**
     * 检查并刷新 Token
     */
    private async checkAndRefresh() {
        try {
            // 检查是否有 refresh_token
            const refreshToken = localStorage.getItem('refresh_token')
            if (!refreshToken) {
                console.log('⚠️ 没有 refresh_token，跳过定时刷新')
                return
            }

            // 检查是否已登录
            const { useAuthStore } = await import('@/stores/auth.store')
            const isAuthenticated = useAuthStore.getState().isAuthenticated()

            if (!isAuthenticated) {
                console.log('⚠️ 用户未登录，跳过定时刷新')
                this.stopAutoRefresh()
                return
            }

            // 检查 Token 是否需要刷新
            if (this.shouldRefreshToken()) {
                console.log('🔄 开始定时刷新 Token...')

                await tokenRefreshManager.refreshToken()

                console.log('✅ 定时刷新成功')
            } else {
                console.log('ℹ️ Token 仍然有效，无需刷新')
            }
        } catch (error) {
            console.error('❌ 定时刷新失败:', error)

            // 刷新失败，停止定时器
            this.stopAutoRefresh()
        }
    }

    /**
     * 判断是否需要刷新 Token
     * 
     * 策略：如果距离上次刷新超过 6 天，则刷新
     */
    private shouldRefreshToken(): boolean {
        const lastRefreshTime = localStorage.getItem('last_token_refresh')

        if (!lastRefreshTime) {
            // 没有记录，需要刷新
            return true
        }

        const lastRefresh = new Date(lastRefreshTime).getTime()
        const now = Date.now()
        const timeSinceLastRefresh = now - lastRefresh

        // 如果距离上次刷新超过 6 天，则刷新
        return timeSinceLastRefresh >= this.REFRESH_INTERVAL
    }

    /**
     * 记录刷新时间
     */
    recordRefreshTime() {
        localStorage.setItem('last_token_refresh', new Date().toISOString())
    }
}

export const tokenScheduler = new TokenScheduler()
