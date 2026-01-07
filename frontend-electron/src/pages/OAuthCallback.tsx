/**
 * OAuth2 回调页面
 * 处理 Casdoor 登录回调，用授权码换取 Token
 */
import { useEffect, useState } from 'react'
import { oauthApi } from '@/api/oauth.api'
import { useAuthStore } from '@/stores/auth.store'
import { Loader2, CheckCircle, XCircle } from 'lucide-react'

type CallbackStatus = 'processing' | 'success' | 'error'

export function OAuthCallback() {
    const setAuth = useAuthStore((state) => state.setAuth)

    const [status, setStatus] = useState<CallbackStatus>('processing')
    const [errorMessage, setErrorMessage] = useState<string>('')

    useEffect(() => {
        const handleCallback = async () => {
            try {
                // 处理 OAuth 回调
                const { accessToken, refreshToken, user, returnUrl } = await oauthApi.handleCallback()

                // 确定显示名称
                const displayName = user.name || user.preferred_username || user.email?.split('@')[0] || '用户'

                // 保存 token 和用户信息到 store
                setAuth(
                    accessToken,
                    user.sub,
                    displayName,
                    user.email || '',
                    refreshToken
                )

                // 直接保存到 localStorage，确保数据持久化
                localStorage.setItem('authToken', accessToken)
                if (refreshToken) {
                    localStorage.setItem('refreshToken', refreshToken)
                }
                localStorage.setItem('user', JSON.stringify(user))

                // 手动构建 auth-storage 对象并保存（zustand persist 格式）
                const authStorageData = {
                    state: {
                        token: accessToken,
                        refreshToken: refreshToken || null,
                        userId: user.sub,
                        name: displayName,
                        email: user.email || null
                    },
                    version: 0
                }
                localStorage.setItem('auth-storage', JSON.stringify(authStorageData))

                // 如果保存失败，报错
                if (!localStorage.getItem('authToken') || !localStorage.getItem('auth-storage')) {
                    throw new Error('localStorage 保存失败！请检查浏览器设置。')
                }

                // 记录刷新时间，防止 tokenScheduler 立即尝试刷新
                localStorage.setItem('lastTokenRefresh', new Date().toISOString())

                setStatus('success')

                // 登录成功后跳转回登录前的页面
                setTimeout(() => {
                    window.location.href = returnUrl
                }, 1500)

            } catch (error) {
                console.error('OAuth 回调处理失败:', error)
                setStatus('error')
                setErrorMessage(error instanceof Error ? error.message : '登录失败')
            }
        }

        handleCallback()
    }, [setAuth])

    const handleRetry = () => {
        // 清除 URL 参数并返回主页
        window.history.replaceState({}, document.title, window.location.pathname)
        window.location.reload()
    }

    return (
        <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-900 to-slate-800">
            <div className="bg-white/10 backdrop-blur-lg rounded-2xl p-8 shadow-2xl max-w-md w-full mx-4">
                {status === 'processing' && (
                    <div className="text-center">
                        <Loader2 className="w-16 h-16 text-blue-400 animate-spin mx-auto mb-4" />
                        <h2 className="text-xl font-semibold text-white mb-2">正在登录...</h2>
                        <p className="text-gray-400">请稍候，正在验证您的身份</p>
                    </div>
                )}

                {status === 'success' && (
                    <div className="text-center">
                        <CheckCircle className="w-16 h-16 text-green-400 mx-auto mb-4" />
                        <h2 className="text-xl font-semibold text-white mb-2">登录成功！</h2>
                        <p className="text-gray-400">正在跳转到主页...</p>
                    </div>
                )}

                {status === 'error' && (
                    <div className="text-center">
                        <XCircle className="w-16 h-16 text-red-400 mx-auto mb-4" />
                        <h2 className="text-xl font-semibold text-white mb-2">登录失败</h2>
                        <p className="text-gray-400 mb-4">{errorMessage}</p>
                        <button
                            onClick={handleRetry}
                            className="px-6 py-2 bg-blue-500 hover:bg-blue-600 text-white rounded-lg transition-colors"
                        >
                            返回重试
                        </button>
                    </div>
                )}
            </div>
        </div>
    )
}

export default OAuthCallback
