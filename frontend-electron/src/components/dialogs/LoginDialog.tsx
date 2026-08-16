import { useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { X, MonitorSmartphone, RefreshCw } from 'lucide-react'
import { authApi, type AuthData } from '@/api/auth.api'
import { useAuthStore } from '@/stores/auth.store'

interface LoginDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

// 官网地址（设备授权页承载，开发默认 localhost:5173，生产配置为官网域名）
const WEB_BASE_URL = import.meta.env.VITE_WEB_BASE_URL || 'http://localhost:5173'

/**
 * 登录对话框（网页登录模式，Trae 式设备授权流）
 * 桌面端不提供密码表单，点击登录 → 自动发起设备授权并打开浏览器
 * 用户在官网登录/注册并确认授权后，桌面端轮询自动完成登录
 */
export function LoginDialog({ open, onOpenChange }: LoginDialogProps) {
  const setAuth = useAuthStore((state) => state.setAuth)
  const [userCode, setUserCode] = useState('')
  const [deviceExpired, setDeviceExpired] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const stopPolling = () => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current)
      pollTimerRef.current = null
    }
  }

  const finishAuth = (data: AuthData) => {
    const user = data.user
    const displayName =
      (user?.name && user.name.trim()) || (user?.email && user.email.split('@')[0]) || '用户'
    // refreshToken 由 store 自动写入主进程安全存储
    setAuth(data.access_token, user?.id, displayName, user?.email, data.refresh_token)
    setSuccess('登录成功')
    setTimeout(() => onOpenChange(false), 800)
  }

  const openBrowser = async (code?: string) => {
    const targetCode = code || userCode
    if (!targetCode) return
    const electronAPI = (window as any)?.electronAPI
    const url = `${WEB_BASE_URL}/device?user_code=${targetCode}`
    if (electronAPI?.openExternal) {
      await electronAPI.openExternal(url)
    } else {
      // 非 Electron 环境：新窗口打开
      window.open(url, '_blank')
    }
  }

  const startDeviceSession = async () => {
    stopPolling()
    setError('')
    setSuccess('')
    setDeviceExpired(false)
    setLoading(true)
    try {
      const session = await authApi.createDeviceSession()
      setUserCode(session.user_code)
      const expiresAt = Date.now() + session.expires_in * 1000
      // 开始轮询授权状态（expiresAt 显式传入，避免闭包捕获旧 state）
      pollTimerRef.current = setInterval(
        () => pollDeviceStatus(session.device_code, expiresAt),
        (session.interval || 5) * 1000
      )
      setLoading(false)
      // 会话创建成功后自动打开系统浏览器到官网授权页
      await openBrowser(session.user_code)
    } catch (err: any) {
      setLoading(false)
      setError(err?.message || '发起登录失败')
    }
  }

  const pollDeviceStatus = async (code: string, expiresAt: number) => {
    try {
      const result = await authApi.pollDeviceToken(code)
      if ('access_token' in result) {
        stopPolling()
        finishAuth(result as AuthData)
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

  // 打开时自动发起设备授权并跳转浏览器
  useEffect(() => {
    if (open) {
      startDeviceSession()
    }
    return () => stopPolling()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-[2px]">
      <div className="mx-4 flex w-full max-w-md flex-col rounded-xl border border-line-1 bg-surface-1 shadow-apple">
        {/* 头部 */}
        <div className="flex items-center justify-between border-b border-line-1 px-5 py-4">
          <h2 className="flex-1 text-center text-[15px] font-semibold tracking-tight text-ink-primary">登录</h2>
          <button
            onClick={() => onOpenChange(false)}
            className="rounded-md p-1 text-ink-tertiary transition-colors hover:bg-surface-2 hover:text-ink-primary"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* 内容 */}
        <div className="space-y-4 p-5">
          <p className="text-center text-[13px] text-ink-secondary">
            已打开浏览器，请在官网登录后确认授权，桌面应用将自动完成登录
          </p>

          {/* 授权码 */}
          <div>
            <div className="mb-1 text-center text-xs text-ink-tertiary">授权码</div>
            <div className="rounded-lg bg-surface-2 py-4 text-center text-3xl font-bold tracking-[0.3em] text-ink-primary">
              {userCode || '--------'}
            </div>
          </div>

          {/* 错误提示 */}
          {error && (
            <div className="rounded-md border border-error/30 bg-error/10 p-3">
              <p className="text-[13px] text-error">{error}</p>
            </div>
          )}

          {/* 成功提示 */}
          {success && (
            <div className="rounded-md border border-success/30 bg-success/10 p-3">
              <p className="text-[13px] text-success">{success}</p>
            </div>
          )}

          {/* 操作按钮 */}
          <div className="space-y-3 pt-2">
            <Button
              onClick={() => openBrowser()}
              disabled={!userCode || deviceExpired}
              className="w-full bg-brand-gradient py-2.5 text-base font-medium text-white"
            >
              <MonitorSmartphone className="mr-2 h-5 w-5" />
              打开浏览器授权
            </Button>

            {deviceExpired && (
              <Button
                onClick={startDeviceSession}
                disabled={loading}
                variant="outline"
                className="w-full"
              >
                <RefreshCw className="mr-2 h-4 w-4" />
                重新发起授权
              </Button>
            )}
          </div>

          <p className="text-center text-xs text-ink-tertiary">
            未注册的邮箱将自动创建账号
          </p>
        </div>
      </div>
    </div>
  )
}
