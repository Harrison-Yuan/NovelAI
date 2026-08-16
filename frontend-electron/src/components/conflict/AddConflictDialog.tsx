/**
 * 新建矛盾对话框（占位）
 */

import { Button } from '@/components/ui/button'

interface AddConflictDialogProps {
  projectPath: string
  onClose: () => void
  onSuccess: () => void
}

export function AddConflictDialog({ onClose }: AddConflictDialogProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-[2px]">
      <div className="w-full max-w-md rounded-xl border border-line-1 bg-surface-1 p-5 shadow-apple">
        <h3 className="mb-4 text-[15px] font-semibold leading-none tracking-tight text-ink-primary">新建矛盾</h3>
        <p className="mb-4 text-[13px] text-ink-secondary">
          新建矛盾功能开发中...
        </p>
        <div className="flex justify-end">
          <Button onClick={onClose}>关闭</Button>
        </div>
      </div>
    </div>
  )
}
