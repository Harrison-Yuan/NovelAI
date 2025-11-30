import { useState, useEffect, useRef } from 'react'
import { X, RefreshCw, CheckCircle2, AlertCircle } from 'lucide-react'
import authApi from '@/api/auth.api'
import QRCode from 'qrcode'

interface WeChatLoginDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onSuccess: (token: string, user: any) => void
}

type LoginStatus = 'loading' | 'pending' | 'scanning' | 'success' | 'expired' | 'error'

export function WeChatLoginDialog({ open, onOpenChange, onSuccess }: WeChatLoginDialogProps) {
  const [qrCodeUrl, setQrCodeUrl] = useState<string>('')
  const [sessionId, setSessionId] = useState<string>('')
  const [status, setStatus] = useState<LoginStatus>('loading')
  const [message, setMessage] = useState<string>('')
  const [expiresIn, setExpiresIn] = useState<number>(300)
  const pollIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const countdownRef = useRef<NodeJS.Timeout | null>(null)

  // 创建二维码
  const createQRCode = async () => {
    try {
      setStatus('loading')
      setMessage('正在生成二维码...')
      
      const result = await authApi.createWeChatQRCode()
      setSessionId(result.session_id)
      setExpiresIn(result.expires_in)
      
      // 检查是否为模拟模式
      const isMock = (result as any).is_mock === true
      if (isMock) {
        setStatus('error')
        setMessage('未配置微信AppID，无法使用微信登录。请在后台配置 WECHAT_APP_ID 和 WECHAT_APP_SECRET')
        return
      }
      
      // 验证二维码URL是否有效
      if (!result.qr_code_url || !result.qr_code_url.startsWith('https://open.weixin.qq.com')) {
        setStatus('error')
        setMessage('二维码URL格式错误，请检查配置')
        return
      }
      
      // 生成二维码图片
      const qrDataUrl = await QRCode.toDataURL(result.qr_code_url, {
        width: 256,
        margin: 2,
        color: {
          dark: '#000000',
          light: '#FFFFFF',
        },
        errorCorrectionLevel: 'M',
      })
      
      setQrCodeUrl(qrDataUrl)
      setStatus('pending')
      setMessage('请使用微信扫一扫登录')
      
      // 开始轮询状态（使用 sessionId state 存储，但轮询函数使用参数）
      startPolling(result.session_id)
      // sessionId state 用于清理时重置
      
      // 开始倒计时
      startCountdown(result.expires_in)
    } catch (error: any) {
      setStatus('error')
      setMessage(error.message || '生成二维码失败')
      console.error('创建二维码失败:', error)
    }
  }

  // 开始轮询登录状态
  const startPolling = (sessionIdParam: string) => {
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current)
    }
    
    pollIntervalRef.current = setInterval(async () => {
      try {
        const result = await authApi.getWeChatLoginStatus(sessionIdParam)
        
        if (result.status === 'success' && result.access_token && result.user) {
          // 登录成功
          stopPolling()
          setStatus('success')
          setMessage('登录成功')
          
          setTimeout(() => {
            onSuccess(result.access_token!, result.user!)
            onOpenChange(false)
          }, 1000)
        } else if (result.status === 'scanning') {
          setStatus('scanning')
          setMessage('请在手机上确认登录')
        } else if (result.status === 'expired') {
          setStatus('expired')
          setMessage('二维码已过期，请刷新')
          stopPolling()
        } else if (result.status === 'pending') {
          setStatus('pending')
          setMessage('请使用微信扫一扫登录')
        }
      } catch (error: any) {
        console.error('轮询状态失败:', error)
        // 继续轮询，不中断
      }
    }, 2000) // 每2秒轮询一次
  }

  // 停止轮询
  const stopPolling = () => {
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current)
      pollIntervalRef.current = null
    }
    if (countdownRef.current) {
      clearInterval(countdownRef.current)
      countdownRef.current = null
    }
  }

  // 开始倒计时
  const startCountdown = (seconds: number) => {
    let remaining = seconds
    
    if (countdownRef.current) {
      clearInterval(countdownRef.current)
    }
    
    countdownRef.current = setInterval(() => {
      remaining--
      setExpiresIn(remaining)
      
      if (remaining <= 0) {
        stopPolling()
        setStatus('expired')
        setMessage('二维码已过期，请刷新')
      }
    }, 1000)
  }

  // 刷新二维码
  const refreshQRCode = () => {
    stopPolling()
    createQRCode()
  }

  // 组件挂载时创建二维码
  useEffect(() => {
    if (open) {
      createQRCode()
    } else {
      stopPolling()
      setQrCodeUrl('')
      setSessionId('') // 用于轮询状态
      setStatus('loading')
      setMessage('')
    }
    
    return () => {
      stopPolling()
    }
  }, [open])

  if (!open) return null

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md mx-4 relative">
        {/* 顶部绿色条 */}
        <div className="h-1 bg-green-500 rounded-t-lg"></div>
        
        {/* 关闭按钮 */}
        <button
          onClick={() => onOpenChange(false)}
          className="absolute top-4 right-4 text-gray-400 hover:text-gray-600 transition-colors"
        >
          <X className="w-5 h-5" />
        </button>
        
        {/* 内容 */}
        <div className="p-8">
          {/* 标题 */}
          <h2 className="text-2xl font-bold text-center mb-2">微信扫码登录</h2>
          <p className="text-sm text-gray-500 text-center mb-6">
            推荐使用微信扫码,安全快捷登录
          </p>
          
          {/* 二维码区域 */}
          <div className="flex flex-col items-center mb-6">
            {status === 'loading' && (
              <div className="w-64 h-64 flex items-center justify-center bg-gray-100 rounded-lg">
                <RefreshCw className="w-8 h-8 text-gray-400 animate-spin" />
              </div>
            )}
            
            {status === 'error' && (
              <div className="w-64 h-64 flex flex-col items-center justify-center bg-gray-100 rounded-lg">
                <AlertCircle className="w-12 h-12 text-red-500 mb-2" />
                <p className="text-sm text-gray-600">{message}</p>
              </div>
            )}
            
            {qrCodeUrl && status !== 'loading' && status !== 'error' && (
              <div className="relative">
                <img src={qrCodeUrl} alt="微信登录二维码" className="w-64 h-64" />
                {status === 'expired' && (
                  <div className="absolute inset-0 bg-black/50 flex items-center justify-center rounded-lg">
                    <div className="text-center text-white">
                      <AlertCircle className="w-12 h-12 mx-auto mb-2" />
                      <p className="text-sm">二维码已过期</p>
                    </div>
                  </div>
                )}
                {status === 'success' && (
                  <div className="absolute inset-0 bg-green-500/20 flex items-center justify-center rounded-lg">
                    <div className="text-center">
                      <CheckCircle2 className="w-12 h-12 text-green-500 mx-auto mb-2" />
                      <p className="text-sm text-green-600 font-medium">登录成功</p>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
          
          {/* 提示信息 */}
          <div className="text-center mb-6">
            <p className="text-sm text-gray-600 mb-1">{message}</p>
            {status === 'pending' && (
              <p className="text-xs text-gray-500">
                打开微信 &gt; 扫一扫 &gt; 扫描二维码
              </p>
            )}
            {status === 'scanning' && (
              <p className="text-xs text-blue-500">
                请在手机上确认登录
              </p>
            )}
            {status === 'pending' && expiresIn > 0 && (
              <p className="text-xs text-gray-400 mt-2">
                二维码有效期：{Math.floor(expiresIn / 60)}分{expiresIn % 60}秒
              </p>
            )}
          </div>
          
          {/* 刷新按钮 */}
          {(status === 'expired' || status === 'error') && (
            <button
              onClick={refreshQRCode}
              className="w-full flex items-center justify-center gap-2 px-4 py-2 text-green-600 hover:bg-green-50 rounded-md transition-colors"
            >
              <RefreshCw className="w-4 h-4" />
              <span>刷新二维码</span>
            </button>
          )}
          
          {/* 使用账号密码登录 */}
          <div className="mt-6 pt-6 border-t border-gray-200">
            <button
              onClick={() => {
                stopPolling()
                onOpenChange(false)
                // 触发切换到账号密码登录
                const event = new CustomEvent('switch-to-password-login')
                window.dispatchEvent(event)
              }}
              className="w-full text-sm text-gray-600 hover:text-gray-800 transition-colors"
            >
              使用账号密码登录
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

