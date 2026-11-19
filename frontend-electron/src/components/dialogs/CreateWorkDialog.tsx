/**
 * 新建作品对话框
 *
 * 只创建空白作品（标准目录树 + 一个空第一章）并立即打开；
 * 已有 TXT 入库请走 ImportNovelDialog（导入）。
 */

import { useState } from 'react'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../ui/dialog'
import { Button } from '../ui/button'
import { Input } from '../ui/input'
import { FilePlus2, Loader2 } from 'lucide-react'
import { projectApi } from '@/api/project.api'
import { loadWorkByPath } from '@/utils/workLoader'
import { toast } from '@/stores/toast.store'

interface CreateWorkDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function CreateWorkDialog({ open, onOpenChange }: CreateWorkDialogProps) {
  const [workName, setWorkName] = useState('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  const handleClose = () => {
    if (creating) return
    setWorkName('')
    setError('')
    onOpenChange(false)
  }

  const handleCreate = async () => {
    const name = workName.trim()
    if (!name) {
      setError('请输入作品名称')
      return
    }
    setCreating(true)
    setError('')
    try {
      const res = await projectApi.createProject(name)
      const path: string | undefined = res?.project?.path
      if (!res?.success || !path) {
        throw new Error(res?.detail || '新建作品失败')
      }
      // 创建即打开（失败原因由 loadWorkByPath 统一提示）
      const novel = await loadWorkByPath(path)
      if (!novel) return
      toast.success(`已创建《${name}》`)
      setWorkName('')
      onOpenChange(false)
    } catch (err: any) {
      setError(err?.backendMessage || err?.message || '新建作品失败')
    } finally {
      setCreating(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={handleClose}>
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FilePlus2 className="w-5 h-5" />
            新建作品
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <label htmlFor="new-work-name" className="text-[13px] font-medium">
              作品名称
            </label>
            <Input
              id="new-work-name"
              autoFocus
              value={workName}
              onChange={(e) => {
                setWorkName(e.target.value)
                if (error) setError('')
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void handleCreate()
              }}
              placeholder="例如：长夜将明"
              disabled={creating}
            />
            <p className="text-xs text-ink-secondary">
              创建一个空白作品，含一个空第一章，可直接开始写作。
            </p>
          </div>

          {error && (
            <div className="bg-error/10 border border-error/30 rounded-lg p-3">
              <p className="text-[13px] text-error">{error}</p>
            </div>
          )}

          <div className="flex gap-2 pt-2">
            <Button variant="outline" onClick={handleClose} disabled={creating} className="flex-1">
              取消
            </Button>
            <Button
              onClick={handleCreate}
              disabled={!workName.trim() || creating}
              className="flex-1"
            >
              {creating ? (
                <>
                  <Loader2 className="w-4 h-4 mr-1.5 animate-spin" />
                  创建中...
                </>
              ) : (
                '创建并打开'
              )}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
