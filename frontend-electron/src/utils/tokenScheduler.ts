/**
 * Token 定时刷新调度器（自建标准 JWT 认证）
 *
 * access token 有效期 60 分钟，本调度器每 20 分钟静默刷新一次
 * （rotation 换发新 refresh token 并写回主进程安全存储），
 * 确保 access token 不过期、用户不遇到 401。
 */

import { tokenRefreshManager } from './tokenRefreshManager'

class TokenScheduler {
    private refreshTimer: NodeJS.Timeout | null = null
    private readonly REFRESH_INTERVAL = 20 * 60 * 1000 // 20 分钟（access 60min，提前刷新）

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

        // 每 20 分钟刷新一次
        this.refreshTimer = setInterval(() => {
            this.checkAndRefresh()
        }, this.REFRESH_INTERVAL)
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
            // 从主进程安全存储读取 refresh token（不落 localStorage）
            const { tokenSecureStore } = await import('./tokenSecureStore')
            const refreshToken = await tokenSecureStore.get()
            if (!refreshToken) {
                console.log('⚠️ 没有 refresh token，跳过定时刷新')
                return
            }

            // 检查是否已登录
            const { useAuthStore } = await import('@/stores/auth.store')
            if (!useAuthStore.getState().isAuthenticated()) {
                console.log('⚠️ 用户未登录，跳过定时刷新')
                this.stopAutoRefresh()
                return
            }

            console.log('🔄 开始定时刷新 Token...')
            await tokenRefreshManager.refreshToken()
            console.log('✅ 定时刷新成功')
        } catch (error) {
            // 刷新失败不停止调度（access token 可能仍有效）；
            // 真正的会话失效由 401 拦截器统一处理
            console.warn('⚠️ 定时刷新失败（继续等待下次）:', error)
        }
    }
}

export const tokenScheduler = new TokenScheduler()
