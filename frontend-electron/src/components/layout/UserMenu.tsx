import { useState, useEffect } from 'react'
import { LoginDialog } from '@/components/dialogs/LoginDialog'
import { User, LogOut, Settings } from 'lucide-react'

interface UserInfo {
  id: number
  email: string
  username?: string
}

export function UserMenu() {
  const [user, setUser] = useState<UserInfo | null>(null)
  const [loginDialogOpen, setLoginDialogOpen] = useState(false)
  const [showMenu, setShowMenu] = useState(false)

  // 从 localStorage 加载用户信息
  useEffect(() => {
    const userStr = localStorage.getItem('user')
    const token = localStorage.getItem('authToken')
    
    if (userStr && token) {
      try {
        setUser(JSON.parse(userStr))
      } catch (e) {
        console.error('Failed to parse user:', e)
      }
    }
  }, [])

  const handleLogout = () => {
    localStorage.removeItem('authToken')
    localStorage.removeItem('user')
    setUser(null)
    setShowMenu(false)
    window.location.reload()
  }

  // 未登录状态
  if (!user) {
    return (
      <>
        <button
          onClick={() => setLoginDialogOpen(true)}
          className="p-2 hover:bg-gray-100 rounded-md transition-colors flex items-center gap-2"
          title="登录"
        >
          <User className="w-5 h-5 text-gray-600" />
          <span className="text-sm text-gray-600">登录</span>
        </button>
        <LoginDialog open={loginDialogOpen} onOpenChange={setLoginDialogOpen} />
      </>
    )
  }

  // 已登录状态
  return (
    <div className="relative">
      <button
        onClick={() => setShowMenu(!showMenu)}
        className="p-2 hover:bg-gray-100 rounded-md transition-colors flex items-center gap-2"
        title={user.email}
      >
        <div className="w-6 h-6 bg-blue-500 rounded-full flex items-center justify-center text-white text-xs font-bold">
          {user.email?.[0]?.toUpperCase() || 'U'}
        </div>
        <span className="text-sm text-gray-600 hidden sm:inline max-w-[100px] truncate">
          {user.username || user.email}
        </span>
      </button>

      {/* 下拉菜单 */}
      {showMenu && (
        <div className="absolute right-0 mt-2 w-48 bg-white rounded-lg shadow-lg border border-gray-200 z-50">
          {/* 用户信息 */}
          <div className="px-4 py-3 border-b border-gray-100">
            <p className="text-sm font-medium text-gray-900">{user.username || '用户'}</p>
            <p className="text-xs text-gray-500 truncate">{user.email}</p>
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
