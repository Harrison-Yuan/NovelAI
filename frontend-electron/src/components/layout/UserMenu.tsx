import { useState, useEffect } from 'react'
import { LoginDialog } from '@/components/dialogs/LoginDialog'
import { User, LogOut, Settings } from 'lucide-react'
import { useAuthStore } from '@/stores/auth.store'
import { authApi } from '@/api/auth.api'

export function UserMenu() {
  // 与首页 Dashboard 使用相同的逻辑：直接从 authStore 获取 name
  // 注意：使用解构赋值方式，与首页 Dashboard 保持一致
  const { name, token, email } = useAuthStore()

  const [loginDialogOpen, setLoginDialogOpen] = useState(false)
  const [showMenu, setShowMenu] = useState(false)

  // 判断是否已登录：只要有 token 就认为已登录（与首页逻辑一致）
  const isAuthenticated = !!token

  // 调试：监听状态变化
  useEffect(() => {
    if (import.meta.env.DEV) {
      console.log('🔍 UserMenu: 状态更新', {
        name,
        token: token ? token.substring(0, 20) + '...' : null,
        email,
        isAuthenticated
      })
    }
  }, [name, token, email, isAuthenticated])

  const clearAuth = useAuthStore((state) => state.clearAuth)

  const handleLogout = async () => {
    try {
      // 调用退出登录接口
      await authApi.logout()
    } catch (error) {
      // 即使接口调用失败，也要清除本地信息
      console.error('退出登录接口调用失败:', error)
    } finally {
      // 🔥 停止 Token 定时刷新调度器
      try {
        const { tokenScheduler } = await import('@/utils/tokenScheduler')
        tokenScheduler.stopAutoRefresh()
        console.log('⏹️ 已停止 Token 定时刷新调度器')
      } catch (error) {
        console.error('停止调度器失败:', error)
      }

      // 清除所有登录信息
      console.log('🔐 开始清除登录信息...')
      clearAuth()

      // 强制清除所有可能的存储
      localStorage.removeItem('authToken')
      localStorage.removeItem('refresh_token')  // 🔥 清除 refresh_token
      localStorage.removeItem('last_token_refresh')  // 🔥 清除刷新时间记录
      localStorage.removeItem('auth-storage')
      localStorage.removeItem('user')

      // 等待一下确保清除完成
      await new Promise(resolve => setTimeout(resolve, 100))

      // 验证清除结果
      if (import.meta.env.DEV) {
        const { token, userId, name, email } = useAuthStore.getState()
        console.log('🔐 退出登录后验证:', {
          token,
          userId,
          name,
          email,
          localStorageToken: localStorage.getItem('authToken'),
          refreshToken: localStorage.getItem('refresh_token'),
          persistStorage: localStorage.getItem('auth-storage')
        })
      }
      setShowMenu(false)
      // 不再刷新页面，使用状态管理更新
    }
  }

  // 未登录状态（与首页逻辑一致：没有 token 就显示登录按钮）
  if (!isAuthenticated) {
    return (
      <>
        <button
          onClick={() => setLoginDialogOpen(true)}
          className="p-2 hover:bg-gray-100 rounded-md transition-colors flex items-center gap-2 border border-red-500 text-red-600"
          title="登录"
        >
          <User className="w-5 h-5 text-red-600" />
          <span className="text-sm text-red-600 font-medium">登录</span>
        </button>
        <LoginDialog open={loginDialogOpen} onOpenChange={setLoginDialogOpen} />
      </>
    )
  }

  // 已登录状态（与首页逻辑一致：直接使用 name，如果没有则显示默认值）
  // 显示名称：与首页一致，name || '用户'（首页显示 '作家'，这里显示 '用户'）
  const displayName = name || '用户'

  return (
    <div className="relative">
      <button
        onClick={() => setShowMenu(!showMenu)}
        className="p-2 hover:bg-gray-100 rounded-md transition-colors flex items-center gap-2"
        title={displayName}
      >
        {/* 头像：与首页一致，显示 name 的首字母 */}
        <div className="w-6 h-6 bg-gradient-to-br from-blue-400 to-purple-500 rounded-full flex items-center justify-center text-white text-xs font-bold">
          {name ? name.charAt(0).toUpperCase() : 'U'}
        </div>
        <span className="text-sm text-gray-600 hidden sm:inline max-w-[100px] truncate">
          {displayName}
        </span>
      </button>

      {/* 下拉菜单 */}
      {showMenu && (
        <div className="absolute right-0 mt-2 w-48 bg-white rounded-lg shadow-lg border border-gray-200 z-50">
          {/* 用户信息 */}
          <div className="px-4 py-3 border-b border-gray-100">
            <p className="text-sm font-medium text-gray-900">{displayName}</p>
            {email && (
              <p className="text-xs text-gray-500 truncate">{email}</p>
            )}
          </div>

          {/* 菜单项 */}
          <div className="py-1">
            <button
              onClick={() => {
                // TODO: 打开设置页面
                setShowMenu(false)
              }}
              className="w-full px-4 py-2 text-sm text-gray-700 hover:bg-gray-100 flex items-center gap-2 transition-colors"
            >
              <Settings className="w-4 h-4" />
              设置
            </button>
          </div>

          {/* 分割线 */}
          <div className="border-t border-gray-100"></div>

          {/* 登出按钮 */}
          <div className="py-1">
            <button
              onClick={handleLogout}
              className="w-full px-4 py-2 text-sm text-red-600 hover:bg-red-50 flex items-center gap-2 transition-colors"
            >
              <LogOut className="w-4 h-4" />
              登出
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
