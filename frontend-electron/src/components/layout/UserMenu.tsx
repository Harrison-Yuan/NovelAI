import { useState } from 'react'
import { User, LogOut, Settings, Link2 } from 'lucide-react'
import { useAuthStore } from '@/stores/auth.store'
import { authApi } from '@/api/auth.api'
import { isWechatBound } from '@/lib/authIdentity'
import { tokenSecureStore } from '@/utils/tokenSecureStore'
import { LoginDialog } from '@/components/dialogs/LoginDialog'
import { BindWechatDialog } from '@/components/dialogs/BindWechatDialog'
import { openModelKeyDialog } from '@/stores/modelKeyDialog.store'

export function UserMenu() {
  // 与首页 Dashboard 使用相同的逻辑：直接从 authStore 获取 name
  // 注意：使用解构赋值方式，与首页 Dashboard 保持一致
  const { name, token, email, wechatBound } = useAuthStore()

  const [showMenu, setShowMenu] = useState(false)
  const [showLogin, setShowLogin] = useState(false)
  const [showBindWechat, setShowBindWechat] = useState(false)

  // 判断是否已登录：只要有 token 就认为已登录（与首页逻辑一致）
  const isAuthenticated = !!token
  // 已绑定微信（含扫码登录的账号）不再给「绑定微信」入口。
  // 除了 store 里那格（登录/刷新时写入），这里也认邮箱约定：远端认证服务还没带
  // `wechat_bound` 时，扫码账号的 `wx_…@wechat.local` 也能立即判定。
  const wechatBoundNow = isWechatBound({ wechat_bound: wechatBound, email })

  const clearAuth = useAuthStore((state) => state.clearAuth)

  const handleLogout = async () => {
    try {
      // 吊销 refresh token（从主进程安全存储读取）
      const refreshToken = await tokenSecureStore.get()
      if (refreshToken) {
        await authApi.logout(refreshToken)
      }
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

      // 清除所有登录信息（含主进程加密存储的 refresh token）
      console.log('🔐 开始清除登录信息...')
      clearAuth()

      setShowMenu(false)
      // 不再刷新页面，使用状态管理更新
    }
  }

  // 未登录状态：一颗空头像（与登录后的渐变圆同尺寸），点击打开账号密码弹窗。
  // 与标题栏左侧图标同一口径（h-7 w-7 / hover:bg-surface-3），不再是一枚红框文字按钮。
  if (!isAuthenticated) {
    return (
      <>
        <button
          onClick={() => setShowLogin(true)}
          className="flex h-7 w-7 items-center justify-center rounded-md transition-colors text-ink-secondary hover:bg-surface-3 hover:text-ink-primary"
          title="登录"
          aria-label="登录"
        >
          <span className="flex h-6 w-6 items-center justify-center rounded-full border border-line-2">
            <User className="w-3.5 h-3.5" />
          </span>
        </button>
        <LoginDialog open={showLogin} onOpenChange={setShowLogin} />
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
        className="flex h-7 w-7 items-center justify-center rounded-md transition-colors hover:bg-surface-3"
        title={displayName}
      >
        {/* 头像：与首页一致，显示 name 的首字母。名字不再单独挂在头像右边
            （标题栏要留给两枚工具图标），完整名字在 title 与下拉菜单里 */}
        <div className="w-6 h-6 bg-brand-gradient rounded-full flex items-center justify-center text-on-brand text-xs font-bold">
          {name ? name.charAt(0).toUpperCase() : 'U'}
        </div>
      </button>

      {/* 下拉菜单 */}
      {showMenu && (
        <div className="absolute right-0 mt-2 w-48 bg-paper-card rounded-lg shadow-lg border border-line-1 z-50">
          {/* 用户信息 */}
          <div className="px-4 py-3 border-b border-line-1">
            <p className="text-sm font-medium text-ink-primary">{displayName}</p>
            {email && <p className="text-xs text-ink-secondary truncate">{email}</p>}
          </div>

          {/* 菜单项 */}
          <div className="py-1">
            {/* 已绑定微信（含微信扫码登录的账号）不再显示这一项：再点一次只会被
                后端拒绝「该账号已绑定微信」，入口本身没有意义 */}
            {!wechatBoundNow && (
              <button
                onClick={() => {
                  setShowMenu(false)
                  setShowBindWechat(true)
                }}
                className="w-full px-4 py-2 text-sm text-ink-primary hover:bg-surface-2 flex items-center gap-2 transition-colors"
              >
                <Link2 className="w-4 h-4" />
                绑定微信
              </button>
            )}
            <button
              onClick={() => {
                // 「设置」目前只有这一格可给：BYOK 之后作者在这台机器上唯一要配的东西
                // 就是模型 key（`base_url`/模型 id/静态事实都内置，界面不给改）。
                // 弹窗挂在 App 上（见 stores/modelKeyDialog.store.ts），这里只是唤起。
                setShowMenu(false)
                openModelKeyDialog()
              }}
              className="w-full px-4 py-2 text-sm text-ink-primary hover:bg-surface-2 flex items-center gap-2 transition-colors"
            >
              <Settings className="w-4 h-4" />
              设置
            </button>
          </div>

          {/* 分割线 */}
          <div className="border-t border-line-1"></div>

          {/* 登出按钮 */}
          <div className="py-1">
            <button
              onClick={handleLogout}
              className="w-full px-4 py-2 text-sm text-error hover:bg-error/10 flex items-center gap-2 transition-colors"
            >
              <LogOut className="w-4 h-4" />
              登出
            </button>
          </div>
        </div>
      )}

      {/* 绑定微信对话框 */}
      <BindWechatDialog open={showBindWechat} onOpenChange={setShowBindWechat} />
    </div>
  )
}
