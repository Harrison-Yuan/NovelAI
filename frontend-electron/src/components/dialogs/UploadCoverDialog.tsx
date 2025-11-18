/**
 * 上传作品封面对话框
 */

import { useState, useRef } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Upload, X, Image as ImageIcon, Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { storageApi } from '@/api/novel.api'

interface UploadCoverDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  workId: string
  workTitle: string
  currentCoverUrl?: string
  onUploadSuccess: (coverUrl: string) => void
}

export function UploadCoverDialog({
  open,
  onOpenChange,
  workId,
  workTitle,
  currentCoverUrl,
  onUploadSuccess
}: UploadCoverDialogProps) {
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(currentCoverUrl || null)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string>('')
  const fileInputRef = useRef<HTMLInputElement>(null)

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return

    // 验证文件类型
    const allowedTypes = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp']
    if (!allowedTypes.includes(file.type)) {
      setError('不支持的文件格式。请上传 JPG、PNG 或 WebP 格式的图片')
      return
    }

    // 验证文件大小 (5MB)
    const maxSize = 5 * 1024 * 1024
    if (file.size > maxSize) {
      setError('文件大小超过限制（最大5MB）')
      return
    }

    setError('')
    setSelectedFile(file)

    // 生成预览
    const reader = new FileReader()
    reader.onloadend = () => {
      setPreviewUrl(reader.result as string)
    }
    reader.readAsDataURL(file)
  }

  const handleUpload = async () => {
    console.log('=== 开始上传封面 ===')
    
    if (!selectedFile) {
      console.log('没有选择文件')
      return
    }

    console.log('选择的文件:', selectedFile.name, selectedFile.type, selectedFile.size)

    setUploading(true)
    setError('')

    try {
      // 步骤1: 获取预签名上传 URL
      console.log('步骤1: 获取上传URL')
      const { upload_url, access_url } = await storageApi.getUploadUrl({
        filename: selectedFile.name,
        folder: 'covers',
        content_type: selectedFile.type,
        is_public: true
      })

      console.log('上传URL:', upload_url)
      console.log('访问URL:', access_url)

      // 步骤2: 直接 PUT 上传文件到 MinIO
      console.log('步骤2: 上传到 MinIO')
      await storageApi.uploadToMinIO(upload_url, selectedFile)
      console.log('MinIO上传成功')

      // 步骤3: 保存封面 URL 到数据库
      console.log('步骤3: 保存URL到数据库:', access_url)
      await storageApi.saveWorkCover(workId, access_url)
      console.log('保存成功')

      // 成功
      console.log('上传成功，调用回调:', access_url)
      onUploadSuccess(access_url)
      onOpenChange(false)
      // 重置状态
      setSelectedFile(null)
      setPreviewUrl(null)
    } catch (err: any) {
      console.error('=== 上传失败 ===')
      console.error('错误对象:', err)
      console.error('错误消息:', err.message)
      console.error('错误堆栈:', err.stack)
      setError(err.message || '上传失败，请重试')
    } finally {
      console.log('=== 上传流程结束 ===')
      setUploading(false)
    }
  }

  const handleRemoveCover = async () => {
    if (!currentCoverUrl) return

    setUploading(true)
    setError('')

    try {
      await storageApi.deleteWorkCover(workId)
      onUploadSuccess('')
      onOpenChange(false)
      setPreviewUrl(null)
    } catch (err: any) {
      setError(err.message || '删除失败，请重试')
    } finally {
      setUploading(false)
    }
  }

  const handleClear = () => {
    setSelectedFile(null)
    setPreviewUrl(currentCoverUrl || null)
    setError('')
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[500px]">
        <DialogHeader>
          <DialogTitle>编辑作品封面</DialogTitle>
          <DialogDescription>
            为《{workTitle}》上传封面图片（支持 JPG、PNG、WebP，最大5MB）
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {/* 预览区域 */}
          <div className="relative w-full h-64 bg-gray-100 rounded-lg overflow-hidden border-2 border-dashed border-gray-300">
            {previewUrl ? (
              <>
                <img
                  src={previewUrl}
                  alt="封面预览"
                  className="w-full h-full object-cover"
                />
                {selectedFile && (
                  <button
                    onClick={handleClear}
                    className="absolute top-2 right-2 p-1.5 bg-red-500 hover:bg-red-600 rounded-full text-white transition-colors"
                    title="清除选择"
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </>
            ) : (
              <div className="flex flex-col items-center justify-center h-full text-gray-400">
                <ImageIcon className="w-16 h-16 mb-2" />
                <p className="text-sm">暂无封面</p>
              </div>
            )}
          </div>

          {/* 文件选择 */}
          <div className="flex items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/jpg,image/png,image/webp"
              onChange={handleFileSelect}
              className="hidden"
              id="cover-upload"
            />
            <Button
              type="button"
              variant="outline"
              onClick={() => fileInputRef.current?.click()}
              disabled={uploading}
              className="flex-1"
            >
              <Upload className="w-4 h-4 mr-2" />
              选择图片
            </Button>
            
            {currentCoverUrl && !selectedFile && (
              <Button
                type="button"
                variant="destructive"
                onClick={handleRemoveCover}
                disabled={uploading}
              >
                删除封面
              </Button>
            )}
          </div>

          {/* 错误提示 */}
          {error && (
            <div className="p-3 bg-red-50 border border-red-200 rounded-lg">
              <p className="text-sm text-red-600">{error}</p>
            </div>
          )}

          {/* 文件信息 */}
          {selectedFile && (
            <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg">
              <p className="text-sm text-blue-700">
                <span className="font-medium">已选择：</span>
                {selectedFile.name} ({(selectedFile.size / 1024 / 1024).toFixed(2)} MB)
              </p>
            </div>
          )}

          {/* 操作按钮 */}
          <div className="flex justify-end gap-2 pt-4 border-t">
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={uploading}
            >
              取消
            </Button>
            <Button
              type="button"
              onClick={() => {
                console.log('上传按钮被点击')
                handleUpload()
              }}
              disabled={!selectedFile || uploading}
              className={cn(
                "min-w-[100px]",
                uploading && "cursor-not-allowed"
              )}
            >
              {uploading ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  上传中...
                </>
              ) : (
                <>
                  <Upload className="w-4 h-4 mr-2" />
                  上传封面
                </>
              )}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
