import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { X, Eye, EyeOff, Mail, Lock } from 'lucide-react'
import { authApi } from '@/api/auth.api'
import { useAuthStore } from '@/stores/auth.store'

interface LoginDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

type AuthMode = 'login' | 'register'

/**
 * 登录/注册对话框（自建标准 JWT 认证）
 * 注册成功即自动登录
 */
export function LoginDialog({ open, onOpenChange }: LoginDialogProps) {
  const setAuth = useAuthStore((state) => state.setAuth)
  const [mode, setMode] = useState<AuthMode>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [username, setUsername] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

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

  return (
    <div className="fixed inset-0 bg-gray-100/80 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-lg w-full max-w-md mx-4 max-h-[90vh] overflow-y-auto flex flex-col">
        {/* 头部 */}
        <div className="flex items-center justify-between p-6 border-b">
          <h2 className="text-2xl font-bold text-center flex-1">
            {mode === 'login' ? '登录' : '注册'}
          </h2>
          <button
            onClick={() => onOpenChange(false)}
            className="p-1 hover:bg-gray-100 rounded-md transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 内容 */}
        <div className="p-6 space-y-4">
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
        </div>
      </div>
    </div>
  )
}
