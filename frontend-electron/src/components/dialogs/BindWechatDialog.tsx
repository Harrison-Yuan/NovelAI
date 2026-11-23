import { useCallback, useEffect, useRef, useState } from 'react'
import { X, RefreshCw, Loader2, AlertCircle, CheckCircle2 } from 'lucide-react'
import { authApi } from '@/api/auth.api'
import { useAuthStore } from '@/stores/auth.store'

interface BindWechatDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

type BindStatus = 'loading' | 'pending' | 'expired' | 'error' | 'success'

const WECHAT_POLL_INTERVAL = 2000

/**
 * 绑定微信对话框（已登录账号）
 * 微信扫码后将 openid 绑定到当前账号，以后可用微信扫码直接登录
 */
export function BindWechatDialog({ open, onOpenChange }: BindWechatDialogProps) {
  const [status, setStatus] = useState<BindStatus>('loading')
  const [msg, setMsg] = useState('')
  const markWechatBound = useAuthStore((state) => state.markWechatBound)

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const sessionRef = useRef('')
  const qrContainerRef = useRef<HTMLDivElement | null>(null)
  const wxScriptLoadedRef = useRef(false)

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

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
        setStatus('error')
        setMsg('微信登录组件加载失败，请刷新重试')
        return
      }
      qrContainerRef.current.innerHTML = ''
      new WxLogin({
        self_redirect: true,
        id: 'wechat-bind-qr-container',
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

  // bind 模式：轮询到 { status: 'success' } 即绑定成功（后端不签发 token）
  const startPolling = useCallback(
    (sessionId: string) => {
      pollRef.current = setInterval(async () => {
        try {
          const result = await authApi.pollWechatLoginStatus(sessionId)
          if ('status' in result && result.status === 'success') {
            stopPolling()
            setStatus('success')
            // 绑定成功后菜单里的入口立即消失（下一次刷新也会从后端带回同一结论）
            markWechatBound()
          } else if ('status' in result && result.status === 'expired') {
            stopPolling()
            setStatus('expired')
            setMsg('二维码已过期，请刷新')
          }
        } catch {
          // 轮询失败不中断，下次继续
        }
      }, WECHAT_POLL_INTERVAL)
    },
    [stopPolling]
  )

  const createBindQRCode = useCallback(async () => {
    stopPolling()
    setStatus('loading')
    try {
      const qr = await authApi.createWechatBindQRCode()
      sessionRef.current = qr.session_id
      setStatus('pending')
      startPolling(qr.session_id)
      renderWechatQR(qr)
    } catch (err: any) {
      setStatus('error')
      setMsg(err?.message || '生成绑定二维码失败')
    }
  }, [renderWechatQR, startPolling, stopPolling])

  // 打开时自动生成绑定二维码
  useEffect(() => {
    if (open) {
      setStatus('loading')
      createBindQRCode()
    } else {
      stopPolling()
      sessionRef.current = ''
      if (qrContainerRef.current) qrContainerRef.current.innerHTML = ''
    }
    return stopPolling
  }, [open])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-overlay/60 backdrop-blur-[2px]">
      <div className="mx-4 flex w-full max-w-md flex-col rounded-xl border border-line-1 bg-surface-1 shadow-apple">
        {/* 头部 */}
        <div className="flex items-center justify-between border-b border-line-1 px-5 py-4">
          <h2 className="flex-1 text-center text-[15px] font-semibold tracking-tight text-ink-primary">
            绑定微信
          </h2>
          <button
            onClick={() => onOpenChange(false)}
            className="rounded-md p-1 text-ink-tertiary transition-colors hover:bg-surface-2 hover:text-ink-primary"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 p-5">
          <div className="flex flex-col items-center">
            {/* 二维码容器 */}
            <div className="relative overflow-hidden">
              <div
                ref={qrContainerRef}
                id="wechat-bind-qr-container"
                className="min-h-[300px] w-[300px] shrink-0"
              />
              {status === 'loading' && (
                <div className="absolute inset-0 flex items-center justify-center bg-paper-card/90 backdrop-blur-sm">
                  <div className="flex flex-col items-center gap-2.5">
                    <Loader2 className="h-7 w-7 animate-spin text-oauth-wechat" />
                    <span className="text-xs text-ink-tertiary">正在生成二维码...</span>
                  </div>
                </div>
              )}
              {status === 'error' && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-paper-card/95 backdrop-blur-sm">
                  <div className="flex h-12 w-12 items-center justify-center rounded-full bg-error/10">
                    <AlertCircle className="h-6 w-6 text-error" />
                  </div>
                  <p className="max-w-[220px] px-4 text-center text-xs leading-relaxed text-ink-secondary">
                    {msg}
                  </p>
                </div>
              )}
              {status === 'expired' && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-overlay/65 backdrop-blur-sm">
                  <AlertCircle className="h-10 w-10 text-on-overlay/90" />
                  <p className="text-sm font-medium text-on-overlay">二维码已过期</p>
                </div>
              )}
              {status === 'success' && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2.5 bg-overlay/45 backdrop-blur-[2px]">
                  <div className="flex h-14 w-14 items-center justify-center rounded-full bg-oauth-wechat shadow-lg shadow-oauth-wechat/30">
                    <CheckCircle2 className="h-7 w-7 text-on-overlay" />
                  </div>
                  <p className="text-sm font-medium text-on-overlay">绑定成功</p>
                </div>
              )}
            </div>
          </div>

          <p className="text-center text-xs leading-relaxed text-ink-tertiary">
            使用微信「扫一扫」扫描二维码，即可将该微信绑定到当前账号
            {status === 'success' && (
              <span className="text-success">，以后可直接扫码登录本账号</span>
            )}
          </p>

          {/* 操作区 */}
          <div className="flex items-center justify-center border-t border-line-1 pt-3">
            <button
              onClick={createBindQRCode}
              className="inline-flex items-center text-sm text-oauth-wechat transition-colors hover:text-oauth-wechat-hover"
            >
              <RefreshCw className="mr-1.5 h-4 w-4" />
              刷新
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
