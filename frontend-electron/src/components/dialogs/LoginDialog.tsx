import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { X, Eye, EyeOff, Mail, Lock, MonitorSmartphone, KeyRound } from 'lucide-react'
import { authApi } from '@/api/auth.api'
import { useAuthStore } from '@/stores/auth.store'

interface LoginDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

type AuthMode = 'login' | 'register'
type AuthView = 'password' | 'device'

// 官网地址（设备授权页承载，开发默认 localhost:5173，生产配置为官网域名）
const WEB_BASE_URL = import.meta.env.VITE_WEB_BASE_URL || 'http://localhost:5173'

/**
 * 登录/注册对话框（自建标准 JWT 认证）
 * - 密码登录：账号密码（注册即登录）
 * - 网页登录：RFC 8628 设备授权流（浏览器登录 → 桌面应用授权）
 */
export function LoginDialog({ open, onOpenChange }: LoginDialogProps) {
  const setAuth = useAuthStore((state) => state.setAuth)
  const [mode, setMode] = useState<AuthMode>('login')
  const [view, setView] = useState<AuthView>('password')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [username, setUsername] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // ---- 设备授权（网页登录）状态 ----
  const [userCode, setUserCode] = useState('')
  const [deviceExpired, setDeviceExpired] = useState(false)
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  // 打开时初始化设备授权会话
  useEffect(() => {
    if (open && view === 'device') {
      startDeviceSession()
    }
    return () => stopPolling()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, view])

  // 关闭时清理
  useEffect(() => {
    if (!open) stopPolling()
  }, [open])

  const stopPolling = () => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current)
      pollTimerRef.current = null
    }
  }

  const startDeviceSession = async () => {
    stopPolling()
    setError('')
    setDeviceExpired(false)
    try {
      const session = await authApi.createDeviceSession()
      setUserCode(session.user_code)
      const expiresAt = Date.now() + session.expires_in * 1000
      // 开始轮询授权状态（expiresAt 显式传入，避免闭包捕获旧 state）
      pollTimerRef.current = setInterval(
        () => pollDeviceStatus(session.device_code, expiresAt),
        (session.interval || 5) * 1000
      )
    } catch (err: any) {
      setError(err?.message || '发起设备授权失败')
    }
  }

  const pollDeviceStatus = async (code: string, expiresAt: number) => {
    try {
      const result = await authApi.pollDeviceToken(code)
      if ('access_token' in result) {
        stopPolling()
        finishAuth(result)
      } else if (Date.now() > expiresAt) {
        stopPolling()
        setDeviceExpired(true)
        setError('授权已过期，请点击"重新发起"重试')
      }
    } catch (err: any) {
      stopPolling()
      setDeviceExpired(true)
      setError(err?.message || '授权查询失败，请重新发起')
    }
  }

  const openBrowser = async () => {
    const electronAPI = (window as any)?.electronAPI
    const url = `${WEB_BASE_URL}/device?user_code=${userCode}`
    if (electronAPI?.openExternal) {
      await electronAPI.openExternal(url)
    } else {
      // 非 Electron 环境：新窗口打开
      window.open(url, '_blank')
    }
  }

  if (!open) return null

  const finishAuth = (data: Awaited<ReturnType<typeof authApi.login>>) => {
    const displayName =
      (data.user.name && data.user.name.trim()) ||
      data.user.email.split('@')[0] ||
      data.user.email
    // refreshToken 由 store 自动写入主进程安全存储
    setAuth(data.access_token, data.user.id, displayName, data.user.email, data.refresh_token)
    setSuccess('登录成功')
    setEmail('')
    setPassword('')
    setTimeout(() => onOpenChange(false), 800)
  }

  const handleLogin = async () => {
    if (!email || !password) {
      setError('请输入邮箱和密码')
      return
    }
    setLoading(true)
    setError('')
    try {
      const data = await authApi.login({ email, password })
      finishAuth(data)
    } catch (err: any) {
      setError(err?.message || '登录失败')
    } finally {
      setLoading(false)
    }
  }

  const handleRegister = async () => {
    if (!email || !password || !username) {
      setError('请填写邮箱、密码和用户名')
      return
    }
    if (password !== confirmPassword) {
      setError('两次输入的密码不一致')
      return
    }
    if (password.length < 6) {
      setError('密码至少需要 6 个字符')
      return
    }
    setLoading(true)
    setError('')
    try {
      const data = await authApi.register({ email, password, name: username })
      finishAuth(data)
    } catch (err: any) {
      setError(err?.message || '注册失败')
    } finally {
      setLoading(false)
    }
  }

  const switchMode = (m: AuthMode) => {
    setMode(m)
    setError('')
    setSuccess('')
  }

  const switchView = (v: AuthView) => {
    setView(v)
    setError('')
    setSuccess('')
  }

  return (
    <div className="fixed inset-0 bg-gray-100/80 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-lg w-full max-w-md mx-4 max-h-[90vh] overflow-y-auto flex flex-col">
        {/* 头部 */}
        <div className="flex items-center justify-between p-6 border-b">
          <h2 className="text-2xl font-bold text-center flex-1">
            {view === 'device' ? '网页登录' : mode === 'login' ? '登录' : '注册'}
          </h2>
          <button
            onClick={() => onOpenChange(false)}
            className="p-1 hover:bg-gray-100 rounded-md transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 登录方式切换 */}
        <div className="flex p-4 pb-0 gap-2">
          <button
            onClick={() => switchView('password')}
            className={`flex-1 flex items-center justify-center gap-1.5 py-2 rounded-md text-sm font-medium transition-colors ${
              view === 'password' ? 'bg-green-50 text-green-700' : 'text-gray-500 hover:bg-gray-50'
            }`}
          >
            <KeyRound className="w-4 h-4" />
            密码登录
          </button>
          <button
            onClick={() => switchView('device')}
            className={`flex-1 flex items-center justify-center gap-1.5 py-2 rounded-md text-sm font-medium transition-colors ${
              view === 'device' ? 'bg-blue-50 text-blue-700' : 'text-gray-500 hover:bg-gray-50'
            }`}
          >
            <MonitorSmartphone className="w-4 h-4" />
            网页登录
          </button>
        </div>

        {/* 内容 */}
        <div className="p-6 space-y-4">
          {/* ============ 网页登录（设备授权） ============ */}
          {view === 'device' ? (
            <div className="text-center space-y-4">
              <p className="text-sm text-gray-600">
                在浏览器中登录后授权，桌面应用将自动完成登录
              </p>

              {/* 授权码 */}
              <div>
                <div className="text-xs text-gray-500 mb-1">授权码</div>
                <div className="text-3xl font-bold tracking-[0.3em] text-center bg-gray-50 rounded-lg py-4">
                  {userCode || '--------'}
                </div>
              </div>

              {/* 打开浏览器按钮 */}
              <Button
                onClick={openBrowser}
                disabled={!userCode || deviceExpired}
                className="w-full bg-blue-500 hover:bg-blue-600 text-white py-2.5 text-base font-medium"
              >
                <MonitorSmartphone className="w-5 h-5 mr-2" />
                打开浏览器授权
              </Button>

              <p className="text-xs text-gray-400">
                浏览器打开后，输入账号完成登录并确认授权
              </p>

              {/* 重新发起 */}
              {deviceExpired && (
                <Button
                  onClick={startDeviceSession}
                  variant="outline"
                  className="w-full"
                >
                  重新发起授权
                </Button>
              )}
            </div>
          ) : (
            <>
              {/* ============ 密码登录 / 注册 ============ */}
              {/* 邮箱 */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">邮箱地址</label>
                <div className="relative">
                  <Mail className="absolute left-3 top-3 w-5 h-5 text-gray-400" />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="请输入邮箱"
                    className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500"
                    disabled={loading}
                  />
                </div>
              </div>

              {/* 用户名（注册时） */}
              {mode === 'register' && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">用户名</label>
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="请输入用户名"
                    className="w-full px-4 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                    disabled={loading}
                  />
                </div>
              )}

              {/* 密码 */}
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">密码</label>
                <div className="relative">
                  <Lock className="absolute left-3 top-3 w-5 h-5 text-gray-400" />
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="请输入密码"
                    className="w-full pl-10 pr-10 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500"
                    disabled={loading}
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="absolute right-3 top-3 text-gray-400 hover:text-gray-600"
                  >
                    {showPassword ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
                  </button>
                </div>
              </div>

              {/* 确认密码（注册时） */}
              {mode === 'register' && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">确认密码</label>
                  <div className="relative">
                    <Lock className="absolute left-3 top-3 w-5 h-5 text-gray-400" />
                    <input
                      type={showConfirmPassword ? 'text' : 'password'}
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="请再次输入密码"
                      className="w-full pl-10 pr-10 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                      disabled={loading}
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                      className="absolute right-3 top-3 text-gray-400 hover:text-gray-600"
                    >
                      {showConfirmPassword ? (
                        <EyeOff className="w-5 h-5" />
                      ) : (
                        <Eye className="w-5 h-5" />
                      )}
                    </button>
                  </div>
                </div>
              )}

              {/* 错误提示 */}
              {error && (
                <div className="bg-red-50 border border-red-200 rounded-md p-3">
                  <p className="text-sm text-red-600">{error}</p>
                </div>
              )}

              {/* 成功提示 */}
              {success && (
                <div className="bg-green-50 border border-green-200 rounded-md p-3">
                  <p className="text-sm text-green-600">{success}</p>
                </div>
              )}

              {/* 操作按钮 */}
              <div className="space-y-3 pt-4">
                {mode === 'login' ? (
                  <>
                    <Button
                      onClick={handleLogin}
                      disabled={loading}
                      className="w-full bg-green-500 hover:bg-green-600 text-white py-2.5 text-base font-medium"
                    >
                      {loading ? '登录中...' : '登录'}
                    </Button>
                    <div className="text-center text-sm">
                      <span className="text-gray-600">还没有账户?</span>
                      <button
                        onClick={() => switchMode('register')}
                        className="ml-1 text-green-600 hover:text-green-700 font-medium"
                      >
                        立即注册
                      </button>
                    </div>
                  </>
                ) : (
                  <>
                    <Button
                      onClick={handleRegister}
                      disabled={loading}
                      className="w-full bg-green-500 hover:bg-green-600 text-white py-2.5 text-base font-medium"
                    >
                      {loading ? '注册中...' : '注册'}
                    </Button>
                    <Button
                      onClick={() => switchMode('login')}
                      variant="outline"
                      className="w-full"
                      disabled={loading}
                    >
                      返回登录
                    </Button>
                  </>
                )}
              </div>
            </>
          )}

          {/* 错误提示（设备视图） */}
          {view === 'device' && error && (
            <div className="bg-red-50 border border-red-200 rounded-md p-3">
              <p className="text-sm text-red-600">{error}</p>
            </div>
          )}

          {/* 成功提示（设备视图） */}
          {view === 'device' && success && (
            <div className="bg-green-50 border border-green-200 rounded-md p-3">
              <p className="text-sm text-green-600">{success}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
