import { useState, useEffect } from 'react'
import { Button } from '@/components/ui/button'
import { X, Eye, EyeOff, Mail, Lock } from 'lucide-react'
import { authApi } from '@/api/auth.api'
import { handleApiError } from '@/api/error-handler'
import { WeChatLoginDialog } from './WeChatLoginDialog'
import { useAuthStore } from '@/stores/auth.store'

interface LoginDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

type AuthMode = 'login' | 'register' | 'forgot'

export function LoginDialog({ open, onOpenChange }: LoginDialogProps) {
  const setAuth = useAuthStore((state) => state.setAuth)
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
  const [showWeChatLogin, setShowWeChatLogin] = useState(false)
  const [rememberMe, setRememberMe] = useState(false)

  const handleLogin = async () => {
    if (!email || !password) {
      setError('请输入邮箱和密码')
      return
    }

    setLoading(true)
    setError('')
    
    try {
      const result = await authApi.login({ email, password })
      
      // 确定显示名称：优先使用用户名，如果不存在则从邮箱提取
      const displayName = result.user.name && result.user.name.trim() 
        ? result.user.name.trim() 
        : result.user.email.split('@')[0] || result.user.email
      
      // 更新认证状态（不刷新页面）
      setAuth(
        result.access_token,
        result.user.id,
        displayName,
        result.user.email
      )
      localStorage.setItem('user', JSON.stringify(result.user))
      
      // 处理"记住我"功能
      if (rememberMe) {
        localStorage.setItem('rememberedEmail', email)
        localStorage.setItem('rememberedPassword', password)
      } else {
        localStorage.removeItem('rememberedEmail')
        localStorage.removeItem('rememberedPassword')
      }
      
      setEmail('')
      setPassword('')
      setSuccess('登录成功')
      
      // 验证状态已更新
      if (import.meta.env.DEV) {
        setTimeout(() => {
          const currentState = useAuthStore.getState()
          console.log('✅ 登录成功，验证状态:', {
            token: currentState.token ? currentState.token.substring(0, 20) + '...' : null,
            userId: currentState.userId,
            name: currentState.name,
            email: currentState.email
          })
        }, 100)
      }
      
      // 延迟关闭对话框，让用户看到成功提示
      // 注意：不再刷新页面，保持控制台记录可见
      setTimeout(() => {
        onOpenChange(false)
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
      // 使用统一的 API 调用
      const result = await authApi.sendVerificationCode(email)
      
      // 显示成功提示
      setSuccess(`验证码已发送到 ${result.email}`)
      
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

  // 处理微信登录成功
  const handleWeChatLoginSuccess = (token: string, user: any) => {
    // 确定显示名称：优先使用用户名，如果不存在则从邮箱提取
    const displayName = user.name && user.name.trim() 
      ? user.name.trim() 
      : user.email ? user.email.split('@')[0] : '微信用户'
    
    // 更新认证状态（不刷新页面）
    setAuth(
      token,
      user.id,
      displayName,
      user.email || `wechat_${user.id}@wechat.local`
    )
    localStorage.setItem('user', JSON.stringify(user))
    setSuccess('登录成功')
    
    // 延迟关闭对话框，让用户看到成功提示
    // 注意：不再刷新页面，保持控制台记录可见
    setTimeout(() => {
      onOpenChange(false)
    }, 1000)
  }

  // 监听切换到账号密码登录
  useEffect(() => {
    const handleSwitch = () => {
      setShowWeChatLogin(false)
    }
    window.addEventListener('switch-to-password-login', handleSwitch)
    return () => {
      window.removeEventListener('switch-to-password-login', handleSwitch)
    }
  }, [])

  // 加载记住的账号密码
  useEffect(() => {
    if (mode === 'login' && open) {
      const rememberedEmail = localStorage.getItem('rememberedEmail')
      const rememberedPassword = localStorage.getItem('rememberedPassword')
      if (rememberedEmail) {
        setEmail(rememberedEmail)
        setRememberMe(true)
      }
      if (rememberedPassword && rememberedEmail) {
        setPassword(rememberedPassword)
      }
    }
  }, [mode, open])

  if (!open) return null

  // 显示微信登录对话框
  if (showWeChatLogin) {
    return (
      <WeChatLoginDialog
        open={open}
        onOpenChange={(open) => {
          if (!open) {
            setShowWeChatLogin(false)
            onOpenChange(false)
          }
        }}
        onSuccess={handleWeChatLoginSuccess}
      />
    )
  }

  return (
    <div className="fixed inset-0 bg-gray-100/80 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-lg w-full max-w-md mx-4 max-h-[90vh] overflow-y-auto flex flex-col">
        {/* 头部 */}
        <div className="flex items-center justify-between p-6 border-b">
          <h2 className="text-2xl font-bold text-center flex-1">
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
          {/* 账户输入（登录模式） */}
          {mode === 'login' && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                请输入账户
              </label>
              <div className="relative">
                <Mail className="absolute left-3 top-3 w-5 h-5 text-gray-400" />
                <input
                  type="text"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="请输入账户"
                  className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500"
                  disabled={loading}
                />
              </div>
            </div>
          )}
          
          {/* 邮箱输入（注册/忘记密码模式） */}
          {(mode === 'register' || mode === 'forgot') && (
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
                  className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-green-500"
                  disabled={loading}
                />
              </div>
            </div>
          )}

          {/* 密码输入 */}
          {mode !== 'forgot' && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                请输入密码
              </label>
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

          {/* 记住我复选框（仅登录模式） */}
          {mode === 'login' && (
            <div className="flex items-center">
              <input
                type="checkbox"
                id="rememberMe"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="w-4 h-4 text-green-600 border-gray-300 rounded focus:ring-green-500"
              />
              <label htmlFor="rememberMe" className="ml-2 text-sm text-gray-700">
                记住我的账号和密码
              </label>
            </div>
          )}

          {/* 操作按钮 */}
          <div className="space-y-3 pt-4">
            {mode === 'login' && (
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
                    onClick={() => {
                      setMode('register')
                      setError('')
                      setSuccess('')
                    }}
                    className="ml-1 text-green-600 hover:text-green-700 font-medium"
                  >
                    立即注册
                  </button>
                </div>
                
                {/* 分隔线 */}
                <div className="relative my-6">
                  <div className="absolute inset-0 flex items-center">
                    <div className="w-full border-t border-gray-300"></div>
                  </div>
                </div>
                
                {/* 微信登录入口 */}
                <button
                  onClick={() => setShowWeChatLogin(true)}
                  className="w-full flex items-center justify-center gap-2 px-4 py-3 text-green-600 hover:text-green-700 hover:bg-green-50 rounded-md transition-colors"
                >
                  <svg className="w-6 h-6" viewBox="0 0 24 24" fill="currentColor">
                    <path d="M8.691 2.188C3.891 2.188 0 5.476 0 9.53c0 2.212 1.17 4.203 3.002 5.55a.59.59 0 0 1 .213.665l-.39 1.48c-.019.07-.048.141-.048.213 0 .163.13.295.29.295a.326.326 0 0 0 .167-.054l1.903-1.114a.864.864 0 0 1 .717-.098 10.16 10.16 0 0 0 2.837.403c.276 0 .543-.027.811-.042-.857-2.578.157-4.972 1.932-6.446 1.703-1.415 3.882-1.98 5.853-1.838-.576-3.583-4.196-6.348-8.598-6.348zM5.785 5.991c.642 0 1.162.529 1.162 1.18a1.17 1.17 0 0 1-1.162 1.178A1.17 1.17 0 0 1 4.623 7.17c0-.651.52-1.18 1.162-1.18zm5.813 0c.642 0 1.162.529 1.162 1.18a1.17 1.17 0 0 1-1.162 1.178 1.17 1.17 0 0 1-1.162-1.178c0-.651.52-1.18 1.162-1.18zm5.34 2.747c-1.96-.127-4.068.435-5.746 1.81-1.697 1.388-2.642 3.703-1.774 6.176.12.341.208.69.264 1.04a9.22 9.22 0 0 1-2.443-.337.59.59 0 0 0-.492.098l-1.902 1.113a.295.295 0 0 1-.299.054.304.304 0 0 1-.213-.273l.35-1.327a.59.59 0 0 0-.21-.68C1.344 14.527 0 12.576 0 10.53c0-3.87 3.538-7.01 7.901-7.01.276 0 .543.027.811.042C7.33 2.495 7.11 2.188 6.77 2.188c-4.402 0-8.022 2.765-8.598 6.348 1.97-.142 4.15.423 5.853 1.838 1.775 1.474 2.789 3.868 1.932 6.446.268.015.535.042.811.042 4.363 0 7.901-3.14 7.901-7.01 0-.651-.52-1.18-1.162-1.18-.642 0-1.162.529-1.162 1.18a1.17 1.17 0 0 1-1.162 1.178 1.17 1.17 0 0 1-1.162-1.178c0-.651.52-1.18 1.162-1.18z"/>
                  </svg>
                  <span className="text-base">使用微信扫码登录</span>
                </button>
              </>
            )}

            {mode === 'register' && (
              <>
                <Button
                  onClick={handleRegister}
                  disabled={loading}
                  className="w-full bg-green-500 hover:bg-green-600 text-white py-2.5 text-base font-medium"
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
                  className="w-full bg-green-500 hover:bg-green-600 text-white py-2.5 text-base font-medium"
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
