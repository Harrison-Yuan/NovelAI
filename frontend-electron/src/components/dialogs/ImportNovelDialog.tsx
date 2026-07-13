import { useState, useRef } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog'
import { Button } from '../ui/button'
import { Input } from '../ui/input'
import { Upload, FileText, AlertCircle, CheckCircle } from 'lucide-react'
import { apiClient } from '@/api/client'
import { ImportPreviewDialog } from './ImportPreviewDialog'

interface ImportNovelDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  onImportSuccess?: (taskIdOrWorkId: string, workName?: string) => void
}

export function ImportNovelDialog({ open, onOpenChange, onImportSuccess }: ImportNovelDialogProps) {
  const [file, setFile] = useState<File | null>(null)
  const [workName, setWorkName] = useState('')
  const [importing, setImporting] = useState(false)
  const [importResult, setImportResult] = useState<any>(null)
  const [error, setError] = useState('')
  const fileInputRef = useRef<HTMLInputElement>(null)

  // 🔥 预览确认流程
  const [showPreview, setShowPreview] = useState(false)
  const [pendingFile, setPendingFile] = useState<File | null>(null)
  const [pendingWorkName, setPendingWorkName] = useState('')

  // 处理文件选择
  const handleFileSelect = (event: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFile = event.target.files?.[0]
    if (selectedFile) {
      // 验证文件类型
      const allowedTypes = ['.txt']
      const fileExtension = selectedFile.name.toLowerCase().substring(selectedFile.name.lastIndexOf('.'))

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

  // 🔥 预览确认后执行实际导入
  const handlePreviewConfirm = async (chapters: any[]) => {
    if (!pendingFile || !pendingWorkName) {
      setShowPreview(false)
      return
    }

    try {
      setImporting(true)
      setError('')
      setImportResult(null)
      setShowPreview(false)

      const formData = new FormData()
      formData.append('file', pendingFile)
      formData.append('work_name', pendingWorkName)
      formData.append('author', '')
      formData.append('chapters', JSON.stringify(chapters))

      const response = await apiClient.post('/api/project/import-txt', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })

      if (response.data.success) {
        setImportResult({
          success: true,
          work_name: response.data.work_name,
          work_id: response.data.work_id,
          project_path: response.data.project_path,
          chapter_count: chapters.length,
        })
        if (onImportSuccess) {
          onImportSuccess(response.data.work_id, response.data.work_name)
        }
      }
    } catch (err: any) {
      const errorMsg = err.response?.data?.detail || err.message || '导入失败，请重试'
      setError(errorMsg)
    } finally {
      setImporting(false)
      setPendingFile(null)
      setPendingWorkName('')
    }
  }

  // 重置状态
  const handleClose = () => {
    if (!importing) {
      setFile(null)
      setWorkName('')
      setError('')
      setImportResult(null)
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
          {/* 导入成功结果 */}
          {importResult && (
            <div className="space-y-4">
              <div className="flex items-center gap-2 text-green-600">
                <CheckCircle className="w-5 h-5" />
                <span className="font-medium">
                  {importResult.task_id ? '上传成功！' : '导入成功！'}
                </span>
              </div>

              {/* 后台任务提示 */}
              {importResult.task_id && (
                <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                  <p className="text-sm text-blue-800">
                    文件已上传，正在后台处理章节拆分...
                  </p>
                  <p className="text-sm text-blue-700 mt-2">
                    您可以在作品列表中查看处理进度
                  </p>
                  <Button
                    onClick={handleClose}
                    className="mt-3 w-full"
                  >
                    关闭
                  </Button>
                </div>
              )}

              {/* 同步导入结果 */}
              {!importResult.task_id && (
                <>
                  {/* 编码转换提示 */}
                  {importResult.encoding_info?.converted_to_utf8 && (
                    <div className="bg-blue-50 border border-blue-200 rounded-lg p-3">
                      <div className="flex items-start gap-2">
                        <div className="w-4 h-4 bg-blue-500 rounded-full flex-shrink-0 mt-0.5"></div>
                        <div className="text-sm">
                          <p className="text-blue-800 font-medium">编码自动转换</p>
                          <p className="text-blue-700">
                            文件原始编码：{importResult.encoding_info.original_encoding}，已自动转换为 UTF-8 确保正确显示
                          </p>
                        </div>
                      </div>
                    </div>
                  )}

                  <div className="bg-green-50 border border-green-200 rounded-lg p-4">
                    <h4 className="font-medium text-green-800 mb-2">导入统计</h4>
                    <div className="grid grid-cols-2 gap-4 text-sm">
                      <div>
                        <span className="text-green-700">章节数：</span>
                        <span className="font-medium">{importResult.import_stats?.total_chapters || 0}</span>
                      </div>
                      <div>
                        <span className="text-green-700">总字数：</span>
                        <span className="font-medium">{importResult.import_stats?.total_words || 0}</span>
                      </div>
                      <div>
                        <span className="text-green-700">角色数：</span>
                        <span className="font-medium">{importResult.import_stats?.characters_found || 0}</span>
                      </div>
                      <div>
                        <span className="text-green-700">矛盾数：</span>
                        <span className="font-medium">{importResult.import_stats?.conflicts_found || 0}</span>
                      </div>
                    </div>
                  </div>
                </>
              )}
            </div>
          )}

          {/* 导入表单 */}
          {!importResult && (
            <>
              {/* 文件选择 */}
              <div className="space-y-2">
                <label htmlFor="file-upload" className="text-sm font-medium">选择文件</label>
                <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-blue-400 transition-colors">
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
                      <FileText className="w-8 h-8 text-blue-500 mx-auto" />
                      <div>
                        <p className="font-medium text-gray-900">{file.name}</p>
                        <p className="text-sm text-gray-500">{formatFileSize(file.size)}</p>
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
                      <Upload className="w-8 h-8 text-gray-400 mx-auto" />
                      <div>
                        <p className="font-medium text-gray-700">点击选择文件</p>
                        <p className="text-sm text-gray-500">仅支持 .txt 格式，最大 50MB</p>
                      </div>
                      <Button
                        variant="outline"
                        onClick={() => fileInputRef.current?.click()}
                      >
                        选择文件
                      </Button>
                    </div>
                  )}
                </div>
              </div>

              {/* 作品名称 */}
              <div className="space-y-2">
                <label htmlFor="work-name" className="text-sm font-medium">作品名称</label>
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
                <div className="bg-red-50 border border-red-200 rounded-lg p-3">
                  <div className="flex items-start gap-2">
                    <AlertCircle className="w-4 h-4 text-red-600 flex-shrink-0 mt-0.5" />
                    <p className="text-sm text-red-700">{error}</p>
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
                  {importing ? (
                    <>
                      <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" />
                      导入中...
                    </>
                  ) : (
                    '开始导入'
                  )}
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
