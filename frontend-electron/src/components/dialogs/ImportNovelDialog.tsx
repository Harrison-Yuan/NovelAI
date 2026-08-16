import { useState, useRef, useCallback } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog'
import { Button } from '../ui/button'
import { Input } from '../ui/input'
import { Upload, FileText, AlertCircle, CheckCircle, Loader2 } from 'lucide-react'
import { ImportPreviewDialog } from './ImportPreviewDialog'

interface ImportNovelDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onImportSuccess?: (workId: string, workName: string, projectPath: string) => void
}

export function ImportNovelDialog({ open, onOpenChange, onImportSuccess }: ImportNovelDialogProps) {
  const [file, setFile] = useState<File | null>(null)
  const [workName, setWorkName] = useState('')
  const [importing, setImporting] = useState(false)
  const [importResult, setImportResult] = useState<any>(null)
  const [error, setError] = useState('')
  const fileInputRef = useRef<HTMLInputElement>(null)

  // 🔥 进度条状态
  const [importProgress, setImportProgress] = useState(0)
  const [importMessage, setImportMessage] = useState('')
  const [importPhase, setImportPhase] = useState('')

  // 🔥 预览确认流程
  const [showPreview, setShowPreview] = useState(false)
  const [pendingFile, setPendingFile] = useState<File | null>(null)
  const [pendingWorkName, setPendingWorkName] = useState('')

  // API Base URL
  const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || 'http://localhost:8888'

  // 处理文件选择
  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFile = event.target.files?.[0]
    if (selectedFile) {
      // 验证文件类型
      const allowedTypes = ['.txt']
      const fileExtension = selectedFile.name
        .toLowerCase()
        .substring(selectedFile.name.lastIndexOf('.'))

      if (!allowedTypes.includes(fileExtension)) {
        setError('仅支持 .txt 格式的文件')
        return
      }

      // 验证文件大小 (最大 50MB)
      if (selectedFile.size > 50 * 1024 * 1024) {
        setError('文件大小不能超过 50MB')
        return
      }

      setFile(selectedFile)
      setError('')

      // 如果没有设置作品名，使用文件名
      if (!workName) {
        const nameWithoutExt = selectedFile.name.substring(0, selectedFile.name.lastIndexOf('.'))
        setWorkName(nameWithoutExt)
      }
    }
  }

  // 处理导入（先预览确认）
  const handleImport = () => {
    if (!file || !workName.trim()) {
      setError('请选择文件并输入作品名称')
      return
    }
    // 🔥 先打开预览弹窗，让用户确认章节结构
    setPendingFile(file)
    setPendingWorkName(workName.trim())
    setShowPreview(true)
  }

  // 🔥 使用 SSE 流式导入（展示实时进度）
  const handlePreviewConfirm = useCallback(
    async (chapters: any[]) => {
      if (!pendingFile || !pendingWorkName) {
        setShowPreview(false)
        return
      }

      setImporting(true)
      setImportProgress(0)
      setImportMessage('正在准备导入...')
      setImportPhase('preparing')
      setError('')
      setImportResult(null)
      setShowPreview(false)

      try {
        const formData = new FormData()
        formData.append('file', pendingFile)
        formData.append('work_name', pendingWorkName)
        formData.append('author', '')
        formData.append('chapters', JSON.stringify(chapters))

        const response = await fetch(`${API_BASE}/api/project/import-txt`, {
          method: 'POST',
          body: formData,
        })

        if (!response.ok) {
          throw new Error(`HTTP ${response.status}: ${response.statusText}`)
        }

        if (!response.body) {
          throw new Error('响应没有 body 流')
        }

        // 读取 SSE 流
        const reader = response.body.getReader()
        const decoder = new TextDecoder()
        let buffer = ''

        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })

          // 解析 SSE 事件（按 \n\n 分隔）
          const lines = buffer.split('\n\n')
          buffer = lines.pop() || '' // 最后一个可能不完整

          for (const block of lines) {
            const trimmed = block.trim()
            if (!trimmed || !trimmed.startsWith('data: ')) continue

            try {
              const data = JSON.parse(trimmed.slice(6))

              if (data.type === 'progress') {
                // 更新进度条
                setImportProgress(data.progress || 0)
                setImportMessage(data.message || '')
                setImportPhase(data.phase || '')

                // 如果有 current/total，也更新消息
                if (data.current !== undefined && data.total) {
                  setImportMessage(`正在保存章节 (${data.current}/${data.total})...`)
                }
              } else if (data.type === 'complete' && data.success) {
                // 导入完成
                setImportResult({
                  success: true,
                  work_name: data.work_name,
                  work_id: data.work_id,
                  project_path: data.project_path,
                  chapter_count: data.chapter_count,
                })
                setImportProgress(100)
                setImportMessage(`导入完成！共 ${data.chapter_count} 章`)
                if (onImportSuccess) {
                  onImportSuccess(data.work_id, data.work_name, data.project_path)
                }
              } else if (data.type === 'error') {
                setError(data.message || '导入失败')
              }
            } catch (e) {
              console.error('解析 SSE 事件失败:', e)
            }
          }
        }
      } catch (err: any) {
        const errorMsg = err.message || '导入失败，请检查网络连接'
        setError(errorMsg)
      } finally {
        setImporting(false)
        setPendingFile(null)
        setPendingWorkName('')
      }
    },
    [pendingFile, pendingWorkName, onImportSuccess, API_BASE]
  )

  // 重置状态
  const handleClose = () => {
    if (!importing) {
      setFile(null)
      setWorkName('')
      setError('')
      setImportResult(null)
      setImportProgress(0)
      setImportMessage('')
      setImportPhase('')
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
      onOpenChange(false)
    }
  }

  // 格式化文件大小
  const formatFileSize = (bytes: number) => {
    if (bytes === 0) return '0 B'
    const k = 1024
    const sizes = ['B', 'KB', 'MB', 'GB']
    const i = Math.floor(Math.log(bytes) / Math.log(k))
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i]
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Upload className="w-5 h-5" />
            导入小说
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-4">
          {/* 🔥 导入进度条（导入中显示） */}
          {importing && !importResult && (
            <div className="space-y-3 py-2">
              <div className="flex items-center justify-between text-[13px]">
                <span className="text-ink-secondary dark:text-ink-tertiary">
                  {importMessage || '导入中...'}
                </span>
                <span className="font-medium text-brand">{importProgress}%</span>
              </div>
              <div className="w-full h-2 bg-surface-2 rounded-full overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-brand to-brand-purple rounded-full transition-all duration-300 ease-out"
                  style={{ width: `${importProgress}%` }}
                />
              </div>
              <div className="flex items-center gap-2 text-xs text-ink-secondary">
                <Loader2 className="w-3 h-3 animate-spin" />
                <span>
                  {importPhase === 'creating_project' && '创建项目目录...'}
                  {importPhase === 'analyzing' && '分析章节结构...'}
                  {importPhase === 'splitting' && '拆分章节内容...'}
                  {importPhase === 'saving_chapters' && '保存章节文件到磁盘...'}
                  {importPhase === 'finalizing' && '更新项目配置...'}
                  {importPhase === 'opening_project' && '打开项目...'}
                  {importPhase === 'complete' && '已完成'}
                  {![
                    'creating_project',
                    'analyzing',
                    'splitting',
                    'saving_chapters',
                    'finalizing',
                    'opening_project',
                    'complete',
                  ].includes(importPhase) && '处理中...'}
                </span>
              </div>
            </div>
          )}

          {/* 导入成功结果 */}
          {importResult && (
            <div className="space-y-4">
              <div className="flex items-center gap-2 text-success">
                <CheckCircle className="w-5 h-5" />
                <span className="font-medium">导入成功！</span>
              </div>

              <div className="bg-success/10 border border-success/30 rounded-lg p-4">
                <h4 className="font-medium text-success mb-2">导入统计</h4>
                <div className="grid grid-cols-2 gap-4 text-[13px]">
                  <div>
                    <span className="text-success">章节数：</span>
                    <span className="font-medium">{importResult.chapter_count || 0}</span>
                  </div>
                  <div>
                    <span className="text-success">作品：</span>
                    <span className="font-medium">{importResult.work_name}</span>
                  </div>
                </div>
              </div>

              <Button onClick={handleClose} className="w-full">
                开始创作
              </Button>
            </div>
          )}

          {/* 导入表单/进度条（未导入且非导入中且无结果时显示） */}
          {!importResult && !importing && (
            <>
              {/* 文件选择 */}
              <div className="space-y-2">
                <label htmlFor="file-upload" className="text-[13px] font-medium">
                  选择文件
                </label>
                <div className="border-2 border-dashed border-line-1 rounded-lg p-6 text-center hover:border-brand/50 transition-colors">
                  <input
                    ref={fileInputRef}
                    id="file-upload"
                    type="file"
                    accept=".txt"
                    onChange={handleFileSelect}
                    className="hidden"
                  />

                  {file ? (
                    <div className="space-y-2">
                      <FileText className="w-8 h-8 text-brand mx-auto" />
                      <div>
                        <p className="font-medium text-ink-primary">{file.name}</p>
                        <p className="text-[13px] text-ink-secondary">{formatFileSize(file.size)}</p>
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => fileInputRef.current?.click()}
                      >
                        重新选择
                      </Button>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      <Upload className="w-8 h-8 text-ink-tertiary mx-auto" />
                      <div>
                        <p className="font-medium text-ink-primary">点击选择文件</p>
                        <p className="text-[13px] text-ink-secondary">仅支持 .txt 格式，最大 50MB</p>
                      </div>
                      <Button variant="outline" onClick={() => fileInputRef.current?.click()}>
                        选择文件
                      </Button>
                    </div>
                  )}
                </div>
              </div>

              {/* 作品名称 */}
              <div className="space-y-2">
                <label htmlFor="work-name" className="text-[13px] font-medium">
                  作品名称
                </label>
                <Input
                  id="work-name"
                  value={workName}
                  onChange={(e) => setWorkName(e.target.value)}
                  placeholder="输入作品名称"
                  disabled={importing}
                />
              </div>

              {/* 错误信息 */}
              {error && (
                <div className="bg-error/10 border border-error/30 rounded-lg p-3">
                  <div className="flex items-start gap-2">
                    <AlertCircle className="w-4 h-4 text-error flex-shrink-0 mt-0.5" />
                    <p className="text-[13px] text-error">{error}</p>
                  </div>
                </div>
              )}

              {/* 操作按钮 */}
              <div className="flex gap-2 pt-2">
                <Button
                  variant="outline"
                  onClick={handleClose}
                  disabled={importing}
                  className="flex-1"
                >
                  取消
                </Button>
                <Button
                  onClick={handleImport}
                  disabled={!file || !workName.trim() || importing}
                  className="flex-1"
                >
                  开始导入
                </Button>
              </div>
            </>
          )}
        </div>

        {/* 🔥 预览确认弹窗 */}
        <ImportPreviewDialog
          open={showPreview}
          file={pendingFile}
          workName={pendingWorkName}
          onOpenChange={setShowPreview}
          onConfirm={handlePreviewConfirm}
        />
      </DialogContent>
    </Dialog>
  )
}
