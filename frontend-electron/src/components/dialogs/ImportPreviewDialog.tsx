/**
 * 导入预览对话框 — 微信读书风格
 *
 * TXT 文件上传后，先扫描章节结构，展示给用户确认。
 * 用户可以：
 * - 查看每个章节的标题和开头预览
 * - 手动编辑章节标题
 * - 合并/拆分章节
 * - 确认后执行导入
 */

import { useState, useEffect } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog'
import { Button } from '../ui/button'
import { ScrollArea } from '../ui/scroll-area'
import { apiClient } from '@/api/client'
import { CheckCircle, AlertCircle, FileText, Loader2, Trash2, Merge } from 'lucide-react'

interface ChapterCandidate {
  position: number
  title: string
  preview: string
}

interface ImportPreviewDialogProps {
  open: boolean
  file: File | null
  workName: string
  onOpenChange: (open: boolean) => void
  onConfirm: (chapters: ChapterCandidate[]) => void
}

export function ImportPreviewDialog({
  open,
  file,
  workName,
  onOpenChange,
  onConfirm,
}: ImportPreviewDialogProps) {
  const [candidates, setCandidates] = useState<ChapterCandidate[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [confirming, setConfirming] = useState(false)
  const [totalChars, setTotalChars] = useState(0)
  const [detectedEncoding, setDetectedEncoding] = useState('')
  const [mergeMode, setMergeMode] = useState(false)

  // 扫描文件
  useEffect(() => {
    if (!open || !file) return

    const scan = async () => {
      setLoading(true)
      setError('')

      try {
        const formData = new FormData()
        formData.append('file', file)

        const response = await apiClient.post('/api/project/preview-txt', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })

        if (response.data.success) {
          setCandidates(response.data.data.candidates || [])
          setTotalChars(response.data.data.total_chars || 0)
          setDetectedEncoding(response.data.data.detected_encoding || '')
        } else {
          setError(response.data.message || '扫描失败')
        }
      } catch (err: any) {
        setError(err.response?.data?.detail || err.message || '扫描文件失败')
      } finally {
        setLoading(false)
      }
    }

    scan()
  }, [open, file])

  // 删除某个候选
  const handleDelete = (index: number) => {
    setCandidates(prev => prev.filter((_, i) => i !== index))
  }

  // 合并相邻候选（合并 index 到 index+1）
  const handleMerge = (index: number) => {
    if (index + 1 >= candidates.length) return
    setCandidates(prev => {
      const next = [...prev]
      next[index] = {
        ...next[index],
        title: next[index].title + ' | ' + next[index + 1].title,
        preview: next[index + 1].preview,
      }
      next.splice(index + 1, 1)
      return next
    })
  }

  // 更新标题
  const handleTitleChange = (index: number, title: string) => {
    setCandidates(prev => {
      const next = [...prev]
      next[index] = { ...next[index], title }
      return next
    })
  }

  // 确认导入
  const handleConfirm = async () => {
    if (candidates.length === 0) {
      setError('至少需要保留一个章节')
      return
    }
    setConfirming(true)
    onConfirm(candidates)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[85vh] flex flex-col">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FileText className="w-5 h-5" />
            确认章节结构 — {workName}
          </DialogTitle>
        </DialogHeader>

        {/* 文件信息 */}
        <div className="flex items-center gap-3 text-xs text-muted-foreground px-1">
          <span>📄 {file?.name}</span>
          <span>{(totalChars / 10000).toFixed(1)} 万字</span>
          <span>编码: {detectedEncoding}</span>
          <span className="font-medium text-foreground">
            识别到 {candidates.length} 章
          </span>
        </div>

        {/* 操作提示 */}
        <div className="flex items-center gap-2 text-xs text-muted-foreground px-1">
          <button
            onClick={() => setMergeMode(!mergeMode)}
            className={`px-2 py-0.5 rounded border transition-colors ${
              mergeMode
                ? 'bg-blue-50 border-blue-300 text-blue-700'
                : 'border-transparent hover:border-gray-300'
            }`}
          >
            🔗 合并模式
          </button>
          <span className="text-muted-foreground/60">
            {mergeMode
              ? '点击章节右侧的「合并」将其与下一章合并'
              : '鼠标悬停可编辑标题或删除'}
          </span>
        </div>

        {/* 章节列表 */}
        <ScrollArea className="flex-1 border rounded-lg mt-2">
          {loading ? (
            <div className="flex items-center justify-center py-16">
              <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />
              <span className="ml-2 text-sm text-muted-foreground">扫描章节结构...</span>
            </div>
          ) : error ? (
            <div className="flex items-center justify-center py-16">
              <AlertCircle className="w-5 h-5 text-red-500 mr-2" />
              <span className="text-sm text-red-600">{error}</span>
            </div>
          ) : candidates.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
              <FileText className="w-8 h-8 mb-2 opacity-40" />
              <p className="text-sm">未识别到章节标题</p>
              <p className="text-xs mt-1">文件将作为一整章导入</p>
            </div>
          ) : (
            <div className="divide-y">
              {/* 表头 */}
              <div className="flex items-center px-3 py-1.5 text-[10px] text-muted-foreground/50 bg-muted/30 font-medium">
                <span className="w-10 text-center">#</span>
                <span className="flex-1">标题</span>
                <span className="w-20 text-right">字数</span>
                <span className="w-24 text-right">操作</span>
              </div>

              {candidates.map((cand, i) => {
                // 估算该章字数
                const contentEnd = i + 1 < candidates.length
                  ? candidates[i + 1].position
                  : totalChars
                const estWords = contentEnd - cand.position - cand.title.length
                const isLast = i === candidates.length - 1

                return (
                  <div
                    key={`${cand.position}-${i}`}
                    className="group hover:bg-muted/30 transition-colors"
                  >
                    <div className="flex items-center px-3 py-2 gap-2">
                      <span className="w-6 text-center text-xs text-muted-foreground/60 font-mono">
                        {i + 1}
                      </span>

                      <div className="flex-1 min-w-0">
                        <input
                          key={cand.title}
                          defaultValue={cand.title}
                          onChange={(e) => handleTitleChange(i, e.target.value)}
                          className="w-full bg-transparent text-sm border-b border-transparent hover:border-gray-300 focus:border-blue-400 focus:outline-none px-0 py-0.5 truncate"
                        />
                        <div className="text-[10px] text-muted-foreground/60 truncate mt-0.5">
                          预览: {cand.preview || '(标题后无内容)'}
                        </div>
                      </div>

                      <span className="text-[11px] text-muted-foreground/60 w-16 text-right font-mono shrink-0">
                        {estWords > 0 ? `${Math.round(estWords / 100) / 10}k` : '-'}
                      </span>

                      <div className="flex items-center gap-0.5 w-20 justify-end shrink-0">
                        {mergeMode && !isLast ? (
                          <button
                            onClick={() => handleMerge(i)}
                            className="p-1 rounded hover:bg-blue-100 text-blue-600 transition-colors"
                            title="合并到下一章"
                          >
                            <Merge className="w-3.5 h-3.5" />
                          </button>
                        ) : (
                          <button
                            onClick={() => handleDelete(i)}
                            className="p-1 rounded hover:bg-red-100 text-red-500 opacity-0 group-hover:opacity-100 transition-all"
                            title="删除此章节标记"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </ScrollArea>

        {/* 底部操作 */}
        <div className="flex items-center justify-between pt-3 border-t">
          <div className="text-xs text-muted-foreground">
            {candidates.length > 0
              ? `共 ${candidates.length} 章，预计 ${Math.round(totalChars / candidates.length / 100) / 10}k 字/章`
              : ''}
          </div>
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => onOpenChange(false)} disabled={confirming}>
              取消
            </Button>
            <Button onClick={handleConfirm} disabled={loading || !!error || confirming}>
              {confirming ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin mr-1" />
                  导入中...
                </>
              ) : (
                <>
                  <CheckCircle className="w-4 h-4 mr-1" />
                  确认导入 {candidates.length > 0 ? `(${candidates.length}章)` : ''}
                </>
              )}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
