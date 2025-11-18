/**
 * 导入大纲模板对话框
 * 支持从阅文创作导入思维导图模板
 */

import { useState, useEffect } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Download, Loader2, AlertCircle, CheckCircle } from 'lucide-react'
import { cn } from '@/lib/utils'

interface ImportTemplateDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onImportSuccess: (template: any) => void
}

export function ImportTemplateDialog({
  open,
  onOpenChange,
  onImportSuccess
}: ImportTemplateDialogProps) {
  const [url, setUrl] = useState('')
  const [cookies, setCookies] = useState('')
  const [xCheckToken, setXCheckToken] = useState('')
  const [timestamp, setTimestamp] = useState('')
  const [importing, setImporting] = useState(false)
  const [error, setError] = useState<string>('')
  const [success, setSuccess] = useState(false)
  const [rawInput, setRawInput] = useState('')
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [category, setCategory] = useState<'general' | 'detailed' | 'opening'>('general')

  // 监听对话框打开状态，打开时清空所有数据
  useEffect(() => {
    if (open) {
      setUrl('')
      setCookies('')
      setXCheckToken('')
      setTimestamp('')
      setRawInput('')
      setError('')
      setSuccess(false)
      setCategory('general')
      setShowAdvanced(false)
    }
  }, [open])

  // 智能解析开发者工具内容
  const parseDevToolsContent = (content: string) => {
    try {
      // 提取 URL (支持多种格式)
      const urlMatch = content.match(/(?:Request URL|URL)[:\s]*\n?\s*(https?:\/\/[^\s\n]+)/i) ||
                      content.match(/(https?:\/\/pcwrite\.yuewen\.com[^\s\n]+)/i)
      if (urlMatch) {
        const extractedUrl = urlMatch[1].trim()
        // 转换 API URL 为模板页面 URL
        if (extractedUrl.includes('/getInviteTemplateInfo')) {
          const shareIdMatch = extractedUrl.match(/shareId=([A-Za-z0-9]+)/)
          if (shareIdMatch) {
            setUrl(`https://pcwrite.yuewen.com/authorh5/templateshare/${shareIdMatch[1]}`)
          }
        } else {
          setUrl(extractedUrl)
        }
      }

      // 提取 Cookie
      const cookieMatch = content.match(/(?:cookie|Cookie)[:\s]*\n?\s*([^\n]+)/i)
      if (cookieMatch) {
        setCookies(cookieMatch[1].trim())
      }

      // 提取 x-check-token
      const tokenMatch = content.match(/(?:x-check-token)[:\s]*\n?\s*([^\n]+)/i)
      if (tokenMatch) {
        setXCheckToken(tokenMatch[1].trim())
      }

      // 提取 timestamp
      const timestampMatch = content.match(/(?:timestamp)[:\s]*\n?\s*([^\n]+)/i)
      if (timestampMatch) {
        setTimestamp(timestampMatch[1].trim())
      }

      setError('')
    } catch (err) {
      setError('解析失败，请检查输入内容')
    }
  }

  // 处理原始输入变化
  const handleRawInputChange = (value: string) => {
    setRawInput(value)
    if (value.trim()) {
      parseDevToolsContent(value)
    }
  }

  const handleImport = async () => {
    if (!url.trim()) {
      setError('请输入阅文创作模板链接')
      return
    }

    // 验证 URL 格式
    const urlPattern = /^https?:\/\/pcwrite\.yuewen\.com\/authorh5\/templateshare\/[A-Za-z0-9]+$/
    if (!urlPattern.test(url.trim())) {
      setError('请输入有效的阅文创作模板链接，格式如：https://pcwrite.yuewen.com/authorh5/templateshare/B7ZKTCd7')
      return
    }

    setImporting(true)
    setError('')
    setSuccess(false)

    try {
      // 提取模板 ID
      const templateId = url.trim().split('/').pop()
      
      // 调用后端 API 解析模板
      const response = await fetch(`http://localhost:8888/api/outline/import-yuewen-template`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${localStorage.getItem('authToken')}`
        },
        body: JSON.stringify({ 
          template_id: templateId,
          cookies: cookies.trim() || undefined,
          x_check_token: xCheckToken.trim() || undefined,
          timestamp: timestamp.trim() || undefined
        })
      })

      if (!response.ok) {
        const errorData = await response.json()
        throw new Error(errorData.detail || '导入失败')
      }

      const data = await response.json()
      
      if (data.success) {
        setSuccess(true)
        setTimeout(() => {
          // 添加分类信息到模板数据
          const templateWithCategory = {
            ...data.data,
            category: category
          }
          onImportSuccess(templateWithCategory)
          onOpenChange(false)
          // 重置状态
          setUrl('')
          setCookies('')
          setXCheckToken('')
          setError('')
          setSuccess(false)
          setTimestamp('') // 成功后清空 timestamp
          setCategory('general') // 重置分类
        }, 1500)
      } else {
        throw new Error(data.message || '导入失败')
      }
    } catch (err: any) {
      console.error('导入失败:', err)
      setError(err.message || '导入失败，请重试')
    } finally {
      setImporting(false)
    }
  }

  const handleClose = () => {
    if (!importing) {
      onOpenChange(false)
      setUrl('')
      setCookies('')
      setXCheckToken('')
      setTimestamp('')
      setError('')
      setSuccess(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="sm:max-w-[500px]">
        <DialogHeader>
          <DialogTitle>导入阅文创作模板</DialogTitle>
          <DialogDescription>
            从阅文创作平台导入思维导图模板
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {/* 智能输入框 */}
          <div className="space-y-2">
            <label className="text-sm font-medium flex items-center justify-between">
              <span>智能导入（推荐）</span>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setShowAdvanced(!showAdvanced)}
                className="h-6 text-xs"
              >
                {showAdvanced ? '隐藏' : '显示'}高级选项
              </Button>
            </label>
            <textarea
              placeholder="粘贴浏览器开发者工具中的完整请求信息（包含 URL、Cookie、Headers 等）..."
              value={rawInput}
              onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => handleRawInputChange(e.target.value)}
              disabled={importing}
              rows={6}
              className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs"
            />
            <div className="p-3 bg-blue-50 border border-blue-200 rounded text-xs text-blue-700">
              <p className="font-medium mb-1">💡 使用说明</p>
              <ol className="list-decimal list-inside space-y-1">
                <li>在浏览器中打开阅文创作模板页面并登录</li>
                <li>按 F12 打开开发者工具，切换到 Network 标签</li>
                <li>刷新页面，找到 <code className="bg-blue-100 px-1 rounded">getInviteTemplateInfo</code> 请求</li>
                <li>右键点击该请求，选择"Copy" → "Copy all as text"</li>
                <li>粘贴到上方输入框，系统会自动解析所需参数</li>
              </ol>
            </div>
          </div>

          {/* 分类选择 */}
          <div className="space-y-2">
            <label className="text-sm font-medium">模板分类</label>
            <div className="grid grid-cols-3 gap-2">
              <button
                type="button"
                onClick={() => setCategory('general')}
                disabled={importing}
                className={cn(
                  "px-4 py-2 rounded-lg border text-sm font-medium transition-colors",
                  category === 'general'
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-background hover:bg-accent hover:text-accent-foreground",
                  importing && "opacity-50 cursor-not-allowed"
                )}
              >
                总纲模板
              </button>
              <button
                type="button"
                onClick={() => setCategory('detailed')}
                disabled={importing}
                className={cn(
                  "px-4 py-2 rounded-lg border text-sm font-medium transition-colors",
                  category === 'detailed'
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-background hover:bg-accent hover:text-accent-foreground",
                  importing && "opacity-50 cursor-not-allowed"
                )}
              >
                细纲模板
              </button>
              <button
                type="button"
                onClick={() => setCategory('opening')}
                disabled={importing}
                className={cn(
                  "px-4 py-2 rounded-lg border text-sm font-medium transition-colors",
                  category === 'opening'
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-background hover:bg-accent hover:text-accent-foreground",
                  importing && "opacity-50 cursor-not-allowed"
                )}
              >
                开头模板
              </button>
            </div>
            <p className="text-xs text-muted-foreground">
              选择导入模板的分类，便于后续查找和管理
            </p>
          </div>

          {/* 高级选项 - 手动输入 */}
          {showAdvanced && (
            <>
              {/* URL 输入 */}
              <div className="space-y-2">
                <label className="text-sm font-medium">模板链接</label>
                <input
                  type="url"
                  placeholder="https://pcwrite.yuewen.com/authorh5/templateshare/B7ZKTCd7"
                  value={url}
                  onChange={(e: React.ChangeEvent<HTMLInputElement>) => {
                    setUrl(e.target.value)
                    setError('')
                  }}
                  disabled={importing}
                  className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed"
                />
              </div>

              {/* Cookie 输入 */}
              <div className="space-y-2">
                <label className="text-sm font-medium">Cookie（必需）</label>
                <textarea
                  placeholder="粘贴从浏览器开发者工具中复制的 Cookie..."
                  value={cookies}
                  onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) => {
                    setCookies(e.target.value)
                    setError('')
                  }}
                  disabled={importing}
                  rows={3}
                  className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs"
                />
              </div>

              {/* x-check-token 和 timestamp 输入 */}
              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-2">
                  <label className="text-sm font-medium">x-check-token（必需）</label>
                  <input
                    type="text"
                    placeholder="x-check-token..."
                    value={xCheckToken}
                    onChange={(e: React.ChangeEvent<HTMLInputElement>) => {
                      setXCheckToken(e.target.value)
                      setError('')
                    }}
                    disabled={importing}
                    className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs"
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-sm font-medium">timestamp（必需）</label>
                  <input
                    type="text"
                    placeholder="timestamp..."
                    value={timestamp}
                    onChange={(e: React.ChangeEvent<HTMLInputElement>) => {
                      setTimestamp(e.target.value)
                      setError('')
                    }}
                    disabled={importing}
                    className="w-full px-3 py-2 border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed font-mono text-xs"
                  />
                </div>
              </div>
            </>
          )}

          {/* 错误提示 */}
          {error && (
            <div className="flex items-start gap-2 p-3 bg-red-50 border border-red-200 rounded-lg">
              <AlertCircle className="w-4 h-4 text-red-600 flex-none mt-0.5" />
              <p className="text-sm text-red-600">{error}</p>
            </div>
          )}

          {/* 成功提示 */}
          {success && (
            <div className="flex items-start gap-2 p-3 bg-green-50 border border-green-200 rounded-lg">
              <CheckCircle className="w-4 h-4 text-green-600 flex-none mt-0.5" />
              <div className="text-sm text-green-600">
                <p className="font-medium">导入成功！</p>
                <p className="text-xs mt-1 text-green-600/80">
                  已创建基础模板结构，你可以在详情页中编辑和完善思维导图
                </p>
              </div>
            </div>
          )}

          {/* 操作按钮 */}
          <div className="flex justify-end gap-2 pt-4 border-t">
            <Button
              type="button"
              variant="outline"
              onClick={handleClose}
              disabled={importing}
            >
              取消
            </Button>
            <Button
              type="button"
              onClick={handleImport}
              disabled={!url.trim() || importing}
              className={cn(
                "min-w-[100px]",
                importing && "cursor-not-allowed"
              )}
            >
              {importing ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  导入中...
                </>
              ) : (
                <>
                  <Download className="w-4 h-4 mr-2" />
                  导入模板
                </>
              )}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
