import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { X, Eye, EyeOff, Mail, Lock } from 'lucide-react'
import { authApi } from '@/api/auth.api'
import { handleApiError } from '@/api/error-handler'

interface LoginDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

type AuthMode = 'login' | 'register' | 'forgot'

export function LoginDialog({ open, onOpenChange }: LoginDialogProps) {
  const [mode, setMode] = useState<AuthMode>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [username, setUsername] = useState('')
  const [verificationCode, setVerificationCode] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [codeLoading, setCodeLoading] = useState(false)
  const [codeCountdown, setCodeCountdown] = useState(0)

  const handleLogin = async () => {
    if (!email || !password) {
      setError('请输入邮箱和密码')
      return
    }

    setLoading(true)
    setError('')
    
    try {
      const result = await authApi.login({ email, password })
      
      localStorage.setItem('authToken', result.access_token)
      localStorage.setItem('user', JSON.stringify(result.user))
      
      setEmail('')
      setPassword('')
      setSuccess('登录成功')
      
      setTimeout(() => {
        onOpenChange(false)
        window.location.reload()
      }, 1000)
    } catch (err) {
      setError(handleApiError(err))
    } finally {
      setLoading(false)
    }
  }

  const handleRequestCode = async () => {
    if (!email) {
      setError('请输入邮箱地址')
      return
    }

    setCodeLoading(true)
    setError('')
    
    try {
      // 调用请求验证码的接口
      const response = await fetch('http://localhost:8888/api/users/verify-email', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ email }),
      })

      const data = await response.json()

      if (!response.ok || !data.success) {
        throw new Error(data.message || data.detail || '发送验证码失败')
      }

      // 显示成功提示，包含邮箱信息
      const successMsg = data.message || `验证码已发送到 ${data.data?.email || email}`
      setSuccess(successMsg)
      
      // 开始 60 秒倒计时
      setCodeCountdown(60)
      const timer = setInterval(() => {
        setCodeCountdown((prev) => {
          if (prev <= 1) {
            clearInterval(timer)
            return 0
          }
          return prev - 1
        })
      }, 1000)
      
      // 3 秒后清除成功提示
      setTimeout(() => setSuccess(''), 3000)
    } catch (err) {
      setError(handleApiError(err))
    } finally {
      setCodeLoading(false)
    }
  }

  const handleRegister = async () => {
    if (!email || !password || !confirmPassword || !username || !verificationCode) {
      setError('请填写所有字段')
      return
    }

    if (password !== confirmPassword) {
      setError('两次输入的密码不一致')
      return
    }

    if (password.length < 6) {
      setError('密码至少需要6个字符')
      return
    }

    // 检查密码长度限制（bcrypt 限制为 72 字节）
    if (new TextEncoder().encode(password).length > 72) {
      setError('密码过长，请输入不超过 72 字节的密码')
      return
    }

    setLoading(true)
    setError('')
    
    try {
      await authApi.register({ 
        email, 
        password,
        code: verificationCode,
        name: username
      })
      
      setSuccess('注册成功，请登录')
      setEmail('')
      setPassword('')
      setConfirmPassword('')
      setUsername('')
      setVerificationCode('')
      setCodeCountdown(0)
      setTimeout(() => {
        setMode('login')
        setSuccess('')
      }, 1500)
    } catch (err) {
      const errorMsg = handleApiError(err)
      // 特殊处理密码长度错误
      if (errorMsg.includes('password cannot be longer than 72 bytes')) {
        setError('密码过长，请输入不超过 72 字节的密码')
      } else {
        setError(errorMsg)
      }
    } finally {
      setLoading(false)
    }
  }

  const handleForgotPassword = async () => {
    if (!email) {
      setError('请输入邮箱地址')
      return
    }

    setLoading(true)
    setError('')
    
    try {
      await authApi.forgotPassword({ email })
      
      setSuccess('重置链接已发送到您的邮箱，请检查邮件')
      setEmail('')
      setTimeout(() => {
        setMode('login')
        setSuccess('')
      }, 2000)
    } catch (err) {
      setError(handleApiError(err))
    } finally {
      setLoading(false)
    }
  }

  if (!open) return null

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-lg w-full max-w-md mx-4 max-h-[90vh] overflow-y-auto">
        {/* 头部 */}
        <div className="flex items-center justify-between p-6 border-b">
          <h2 className="text-xl font-semibold">
            {mode === 'login' && '登录'}
            {mode === 'register' && '注册'}
            {mode === 'forgot' && '忘记密码'}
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
          {/* 邮箱输入 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              邮箱地址
            </label>
            <div className="relative">
              <Mail className="absolute left-3 top-3 w-5 h-5 text-gray-400" />
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="请输入邮箱"
                className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                disabled={loading}
              />
            </div>
          </div>

          {/* 密码输入 */}
          {mode !== 'forgot' && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                密码
              </label>
              <div className="relative">
                <Lock className="absolute left-3 top-3 w-5 h-5 text-gray-400" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="请输入密码"
                  className="w-full pl-10 pr-10 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                  disabled={loading}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-3 text-gray-400 hover:text-gray-600"
                >
                  {showPassword ? (
                    <EyeOff className="w-5 h-5" />
                  ) : (
                    <Eye className="w-5 h-5" />
                  )}
                </button>
              </div>
            </div>
          )}

          {/* 确认密码输入（注册时） */}
          {mode === 'register' && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                确认密码
              </label>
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

          {/* 用户名输入（注册时） */}
          {mode === 'register' && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                用户名
              </label>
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

          {/* 验证码输入（注册时） */}
          {mode === 'register' && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                验证码
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={verificationCode}
                  onChange={(e) => setVerificationCode(e.target.value)}
                  placeholder="请输入验证码"
                  className="flex-1 px-4 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                  disabled={loading || codeLoading}
                />
                <button
                  onClick={handleRequestCode}
                  disabled={codeLoading || loading || codeCountdown > 0}
                  className="px-4 py-2 bg-gray-500 hover:bg-gray-600 disabled:bg-gray-300 text-white rounded-md transition-colors whitespace-nowrap"
                >
                  {codeLoading ? '发送中...' : codeCountdown > 0 ? `${codeCountdown}s 后重试` : '获取验证码'}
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
            {mode === 'login' && (
              <>
                <Button
                  onClick={handleLogin}
                  disabled={loading}
                  className="w-full bg-blue-500 hover:bg-blue-600 text-white"
                >
                  {loading ? '登录中...' : '登录'}
                </Button>
                <div className="flex gap-2 text-sm">
                  <button
                    onClick={() => {
                      setMode('register')
                      setError('')
                      setSuccess('')
                    }}
                    className="flex-1 text-blue-500 hover:text-blue-600"
                  >
                    注册新账户
                  </button>
                  <button
                    onClick={() => {
                      setMode('forgot')
                      setError('')
                      setSuccess('')
                    }}
                    className="flex-1 text-blue-500 hover:text-blue-600"
                  >
                    忘记密码
                  </button>
                </div>
              </>
            )}

            {mode === 'register' && (
              <>
                <Button
                  onClick={handleRegister}
                  disabled={loading}
                  className="w-full bg-blue-500 hover:bg-blue-600 text-white"
                >
                  {loading ? '注册中...' : '注册'}
                </Button>
                <Button
                  onClick={() => {
                    setMode('login')
                    setError('')
                    setSuccess('')
                  }}
                  variant="outline"
                  className="w-full"
                  disabled={loading}
                >
                  返回登录
                </Button>
              </>
            )}

            {mode === 'forgot' && (
              <>
                <Button
                  onClick={handleForgotPassword}
                  disabled={loading}
                  className="w-full bg-blue-500 hover:bg-blue-600 text-white"
                >
                  {loading ? '发送中...' : '发送重置链接'}
                </Button>
                <Button
                  onClick={() => {
                    setMode('login')
                    setError('')
                    setSuccess('')
                  }}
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
