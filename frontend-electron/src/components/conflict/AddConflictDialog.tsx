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
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg p-6 max-w-md w-full">
        <h3 className="text-lg font-semibold mb-4">新建矛盾</h3>
        <p className="text-sm text-gray-500 mb-4">
          新建矛盾功能开发中...
        </p>
        <div className="flex justify-end">
          <Button onClick={onClose}>关闭</Button>
        </div>
      </div>
    </div>
  )
}
