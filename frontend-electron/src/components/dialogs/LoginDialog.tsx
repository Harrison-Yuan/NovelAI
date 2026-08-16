import { useCallback, useEffect, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { X, MonitorSmartphone, RefreshCw, Loader2, AlertCircle, CheckCircle2, Clock } from 'lucide-react'
import { authApi, type AuthData } from '@/api/auth.api'
import { useAuthStore } from '@/stores/auth.store'

interface LoginDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

// 官网地址（设备授权页承载，开发默认 localhost:5173，生产配置为官网域名）
const WEB_BASE_URL = import.meta.env.VITE_WEB_BASE_URL || 'http://localhost:5173'

// 登录方式：微信扫码（推荐）/ 浏览器授权（兜底）
type LoginMode = 'wechat' | 'device'
type WechatStatus = 'loading' | 'pending' | 'expired' | 'error' | 'success'

const WECHAT_POLL_INTERVAL = 2000

/**
 * 登录对话框
 * 推荐：微信扫码（桌面端内嵌二维码，扫码即登录）
 * 兜底：浏览器设备授权（官网登录后确认授权）
 * 预留：Google 等国际账号入口（暂不开放）
 */
export function LoginDialog({ open, onOpenChange }: LoginDialogProps) {
  const setAuth = useAuthStore((state) => state.setAuth)

  // 微信扫码状态
  const [mode, setMode] = useState<LoginMode>('wechat')
  const [wechatStatus, setWechatStatus] = useState<WechatStatus>('loading')
  const [wechatMsg, setWechatMsg] = useState('')
  const [expiresIn, setExpiresIn] = useState(0)

  // 设备授权状态
  const [userCode, setUserCode] = useState('')
  const [deviceExpired, setDeviceExpired] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const countdownRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const sessionRef = useRef('')
  const qrContainerRef = useRef<HTMLDivElement | null>(null)
  const wxScriptLoadedRef = useRef(false)

  const stopAllTimers = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
    if (countdownRef.current) {
      clearInterval(countdownRef.current)
      countdownRef.current = null
    }
  }, [])

  // 登录成功：写入 store（refresh token 自动加密存主进程）
  const finishAuth = (data: AuthData) => {
    const user = data.user
    const displayName =
      (user?.name && user.name.trim()) || (user?.email && user.email.split('@')[0]) || '用户'
    setAuth(data.access_token, user?.id, displayName, user?.email, data.refresh_token)
    setSuccess('登录成功')
    setTimeout(() => onOpenChange(false), 800)
  }

  // ==================== 微信扫码 ====================

  // 动态加载微信官方 WxLogin SDK（渲染二维码 iframe，self_redirect 使扫码后 iframe 自身跳转）
  const loadWxLoginScript = useCallback(() => {
    return new Promise<void>((resolve) => {
      if ((window as any).WxLogin || wxScriptLoadedRef.current) {
        wxScriptLoadedRef.current = true
        resolve()
        return
      }
      const script = document.createElement('script')
      script.src = 'https://res.wx.qq.com/connect/zh_CN/htmledition/js/wxLogin.js'
      script.async = true
      script.onload = () => {
        wxScriptLoadedRef.current = true
        resolve()
      }
      script.onerror = () => {
        wxScriptLoadedRef.current = true
        resolve()
      }
      document.head.appendChild(script)
    })
  }, [])

  // 渲染二维码（官方 SDK：self_redirect=true 让 iframe 内部跳转回调，规避跨域 SecurityError）
  const renderWechatQR = useCallback(
    async (qr: { appid: string; redirect_uri: string; session_id: string }) => {
      if (!qrContainerRef.current) return
      await loadWxLoginScript()
      const WxLogin = (window as any).WxLogin
      if (!WxLogin) {
        setWechatStatus('error')
        setWechatMsg('微信登录组件加载失败，请刷新重试')
        return
      }
      qrContainerRef.current.innerHTML = ''
      new WxLogin({
        self_redirect: true,
        id: 'wechat-qr-container',
        appid: qr.appid,
        scope: 'snsapi_login',
        redirect_uri: encodeURIComponent(qr.redirect_uri),
        state: qr.session_id,
        style: 'black',
        href: '',
      })
    },
    [loadWxLoginScript]
  )

  const startWechatPolling = useCallback((sessionId: string) => {
    pollRef.current = setInterval(async () => {
      try {
        const result = await authApi.pollWechatLoginStatus(sessionId)
        if ('access_token' in result) {
          stopAllTimers()
          finishAuth(result as AuthData)
        } else if (result.status === 'expired') {
          stopAllTimers()
          setWechatStatus('expired')
          setWechatMsg('二维码已过期，请刷新')
        }
      } catch {
        // 轮询失败不中断，下次继续
      }
    }, WECHAT_POLL_INTERVAL)
  }, [stopAllTimers])

  const startWechatCountdown = useCallback(
    (seconds: number) => {
      setExpiresIn(seconds)
      countdownRef.current = setInterval(() => {
        setExpiresIn((prev) => {
          if (prev <= 1) {
            stopAllTimers()
            setWechatStatus('expired')
            setWechatMsg('二维码已过期，请刷新')
            return 0
          }
          return prev - 1
        })
      }, 1000)
    },
    [stopAllTimers]
  )

  const createWechatQRCode = useCallback(async () => {
    stopAllTimers()
    setWechatStatus('loading')
    try {
      const qr = await authApi.createWechatQRCode()
      sessionRef.current = qr.session_id
      setWechatStatus('pending')
      startWechatPolling(qr.session_id)
      startWechatCountdown(qr.expires_in)
      renderWechatQR(qr)
    } catch (err: any) {
      setWechatStatus('error')
      setWechatMsg(err?.message || '生成二维码失败')
    }
  }, [renderWechatQR, startWechatCountdown, startWechatPolling, stopAllTimers])

  // ==================== 浏览器设备授权（兜底） ====================

  const openBrowser = async (code?: string) => {
    const targetCode = code || userCode
    if (!targetCode) return
    const electronAPI = (window as any)?.electronAPI
    const url = `${WEB_BASE_URL}/device?user_code=${targetCode}`
    if (electronAPI?.openExternal) {
      await electronAPI.openExternal(url)
    } else {
      window.open(url, '_blank')
    }
  }

  const startDeviceSession = async () => {
    stopAllTimers()
    setError('')
    setSuccess('')
    setDeviceExpired(false)
    setLoading(true)
    try {
      const session = await authApi.createDeviceSession()
      setUserCode(session.user_code)
      const expiresAt = Date.now() + session.expires_in * 1000
      pollRef.current = setInterval(
        () => pollDeviceStatus(session.device_code, expiresAt),
        (session.interval || 5) * 1000
      )
      setLoading(false)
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
        stopAllTimers()
        finishAuth(result as AuthData)
      } else if (Date.now() > expiresAt) {
        stopAllTimers()
        setDeviceExpired(true)
        setError('授权已过期，请点击"重新发起"重试')
      }
    } catch (err: any) {
      stopAllTimers()
      setDeviceExpired(true)
      setError(err?.message || '授权查询失败，请重新发起')
    }
  }

  // 打开时默认进入微信扫码
  useEffect(() => {
    if (open) {
      setMode('wechat')
      setSuccess('')
      createWechatQRCode()
    } else {
      stopAllTimers()
      sessionRef.current = ''
      // 清空二维码容器（关闭后重开时重新渲染）
      if (qrContainerRef.current) qrContainerRef.current.innerHTML = ''
    }
    return stopAllTimers
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  if (!open) return null

  const formatTime = (s: number) => {
    const m = Math.floor(s / 60)
    const sec = s % 60
    return `${m}:${sec.toString().padStart(2, '0')}`
  }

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

        <div className="space-y-4 p-5">
          {/* 成功提示 */}
          {success && (
            <div className="rounded-md border border-success/30 bg-success/10 p-3">
              <p className="text-center text-[13px] text-success">{success}</p>
            </div>
          )}

          {/* ============ 微信扫码（推荐） ============ */}
          {mode === 'wechat' && (
            <>
              <div className="flex items-center justify-center gap-1.5">
                <span className="rounded-full bg-[#07C160]/10 px-2 py-0.5 text-xs font-medium text-[#07C160]">
                  推荐
                </span>
                <span className="text-sm font-medium text-ink-primary">微信扫码登录</span>
              </div>

              <div className="flex flex-col items-center">
                {/* 二维码容器：iframe 直接展示，不带包裹样式（微信官方渲染内容不可配置） */}
                <div className="relative overflow-hidden">
                  <div
                    ref={qrContainerRef}
                    id="wechat-qr-container"
                    className="min-h-[400px] w-[300px] shrink-0"
                  />
                  {wechatStatus === 'loading' && (
                    <div className="absolute inset-0 flex items-center justify-center bg-surface-2/90 backdrop-blur-sm">
                      <div className="flex flex-col items-center gap-2.5">
                        <Loader2 className="h-7 w-7 animate-spin text-[#07C160]" />
                        <span className="text-xs text-ink-tertiary">正在生成二维码...</span>
                      </div>
                    </div>
                  )}
                  {wechatStatus === 'error' && (
                    <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-surface-2/95 backdrop-blur-sm">
                      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-red-500/10">
                        <AlertCircle className="h-6 w-6 text-red-400" />
                      </div>
                      <p className="max-w-[220px] px-4 text-center text-xs leading-relaxed text-ink-secondary">
                        {wechatMsg}
                      </p>
                    </div>
                  )}
                  {wechatStatus === 'expired' && (
                    <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-black/65 backdrop-blur-sm">
                      <AlertCircle className="h-10 w-10 text-white/90" />
                      <p className="text-sm font-medium text-white">二维码已过期</p>
                    </div>
                  )}
                  {wechatStatus === 'success' && (
                    <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-black/45 backdrop-blur-[2px]">
                      <div className="flex h-14 w-14 items-center justify-center rounded-full bg-[#07C160] shadow-lg shadow-[#07C160]/30">
                        <CheckCircle2 className="h-7 w-7 text-white" />
                      </div>
                      <p className="text-sm font-medium text-white">登录成功</p>
                    </div>
                  )}
                </div>
              </div>

              {/* 倒计时：仅 pending 显示；其余状态由二维码遮罩反馈（iframe 自带微信文案，不重复） */}
              <div className="flex min-h-[40px] items-center justify-center">
                {wechatStatus === 'pending' && (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-line-1 bg-surface-2 px-3 py-1 text-xs text-ink-tertiary">
                    <Clock className="h-3.5 w-3.5" />
                    {formatTime(expiresIn)} 后过期
                  </span>
                )}
              </div>

              {/* 操作区：刷新 + 浏览器授权兜底 */}
              <div className="flex items-center justify-center gap-6 border-t border-line-1 pt-3">
                <button
                  onClick={createWechatQRCode}
                  className="inline-flex items-center text-sm text-[#07C160] transition-colors hover:text-[#059652]"
                >
                  <RefreshCw className="mr-1.5 h-4 w-4" />
                  刷新
                </button>
                <button
                  onClick={() => {
                    stopAllTimers()
                    setMode('device')
                    startDeviceSession()
                  }}
                  className="text-sm text-ink-tertiary transition-colors hover:text-ink-primary"
                >
                  使用浏览器授权登录
                </button>
              </div>
            </>
          )}

          {/* ============ 浏览器设备授权（兜底） ============ */}
          {mode === 'device' && (
            <>
              <p className="text-center text-[13px] text-ink-secondary">
                已打开浏览器，请在官网登录后确认授权，桌面应用将自动完成登录
              </p>

              <div>
                <div className="mb-1 text-center text-xs text-ink-tertiary">授权码</div>
                <div className="rounded-lg bg-surface-2 py-4 text-center text-3xl font-bold tracking-[0.3em] text-ink-primary">
                  {userCode || '--------'}
                </div>
              </div>

              {error && (
                <div className="rounded-md border border-error/30 bg-error/10 p-3">
                  <p className="text-[13px] text-error">{error}</p>
                </div>
              )}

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

              <button
                onClick={() => {
                  stopAllTimers()
                  setMode('wechat')
                  createWechatQRCode()
                }}
                className="w-full pt-1 text-center text-sm text-ink-tertiary transition-colors hover:text-ink-primary"
              >
                返回微信扫码登录
              </button>
            </>
          )}

          {/* 更多登录方式（预留国际账号入口，暂不开放） */}
          <div className="flex items-center gap-3 pt-1">
            <div className="h-px flex-1 bg-line-1" />
            <span className="text-xs text-ink-tertiary">更多登录方式</span>
            <div className="h-px flex-1 bg-line-1" />
          </div>
          <Button
            disabled
            variant="outline"
            size="lg"
            className="w-full cursor-not-allowed border-line-2 text-ink-tertiary"
          >
            <svg viewBox="0 0 24 24" className="mr-2 h-4 w-4" aria-hidden="true">
              <path
                fill="#4285F4"
                d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1z"
              />
              <path
                fill="#34A853"
                d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
              />
              <path
                fill="#FBBC05"
                d="M5.84 14.1c-.22-.66-.35-1.36-.35-2.1s.13-1.44.35-2.1V7.06H2.18A10.97 10.97 0 0 0 1 12c0 1.77.43 3.45 1.18 4.94l3.66-2.84z"
              />
              <path
                fill="#EA4335"
                d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
              />
            </svg>
            Google 登录（即将上线）
          </Button>
        </div>
      </div>
    </div>
  )
}
