import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Check, X, Plus, Minus, Edit3 } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { EditOperation } from '@/stores/chat.store'

interface EditOperationCardProps {
  operation: EditOperation
  onApply?: (operation: EditOperation) => void
  onReject?: (operation: EditOperation) => void
}

export function EditOperationCard({
  operation,
  onApply,
  onReject,
}: EditOperationCardProps) {
  const [applied, setApplied] = useState(false)
  const [rejected, setRejected] = useState(false)

  const handleApply = () => {
    setApplied(true)
    onApply?.(operation)
  }

  const handleReject = () => {
    setRejected(true)
    onReject?.(operation)
  }

  const getOperationIcon = () => {
    switch (operation.type) {
      case 'insert':
        return <Plus className="w-3.5 h-3.5" />
      case 'delete':
        return <Minus className="w-3.5 h-3.5" />
      case 'replace':
      case 'edit':
        return <Edit3 className="w-3.5 h-3.5" />
    }
  }

  const getOperationLabel = () => {
    switch (operation.type) {
      case 'insert':
        return 'Insert'
      case 'delete':
        return 'Delete'
      case 'replace':
        return 'Replace'
      case 'edit':
        return 'Edit'
    }
  }

  if (applied) {
    return (
      <div className="bg-green-500/10 border border-green-500/30 rounded-lg p-3 flex items-center gap-2">
        <div className="flex items-center justify-center w-5 h-5 rounded-full bg-green-500/20">
          <Check className="w-3 h-3 text-green-600 dark:text-green-400" />
        </div>
        <span className="text-[12px] font-medium text-green-700 dark:text-green-300">
          Applied successfully
        </span>
      </div>
    )
  }

  if (rejected) {
    return null // Cursor 风格：拒绝后直接隐藏
  }

  return (
    <div className="border border-border/60 rounded-lg overflow-hidden bg-muted/30 hover:bg-muted/50 transition-colors edit-card">
      {/* 操作头部 */}
      <div className="flex items-center justify-between px-3 py-2 bg-muted/50 border-b border-border/40">
        <div className="flex items-center gap-2">
          <div
            className={cn(
              'flex items-center justify-center w-5 h-5 rounded',
              operation.type === 'insert' && 'bg-green-500/20 text-green-600 dark:text-green-400',
              operation.type === 'delete' && 'bg-red-500/20 text-red-600 dark:text-red-400',
              (operation.type === 'replace' || operation.type === 'edit') &&
                'bg-blue-500/20 text-blue-600 dark:text-blue-400'
            )}
          >
            {getOperationIcon()}
          </div>
          <span className="text-[11px] font-semibold text-foreground/80">
            {getOperationLabel()}
          </span>
        </div>
        {operation.confidence && (
          <span className="text-[10px] text-muted-foreground font-mono">
            {Math.round(operation.confidence * 100)}%
          </span>
        )}
      </div>

      {/* 内容区域 */}
      <div className="p-3 space-y-2">
        {/* 删除的内容 (红色背景) */}
        {operation.old_text && (
          <div className="relative group">
            <div className="absolute left-0 top-0 bottom-0 w-0.5 bg-red-500/50" />
            <div className="pl-3 py-1.5 bg-red-500/5 rounded border-l-2 border-red-500/30">
              <code className="text-[11px] text-red-700 dark:text-red-300 font-mono leading-relaxed block whitespace-pre-wrap break-words">
                {operation.old_text}
              </code>
            </div>
          </div>
        )}

        {/* 添加的内容 (绿色背景) */}
        {operation.new_text && (
          <div className="relative group">
            <div className="absolute left-0 top-0 bottom-0 w-0.5 bg-green-500/50" />
            <div className="pl-3 py-1.5 bg-green-500/5 rounded border-l-2 border-green-500/30">
              <code className="text-[11px] text-green-700 dark:text-green-300 font-mono leading-relaxed block whitespace-pre-wrap break-words">
                {operation.new_text}
              </code>
            </div>
          </div>
        )}

        {/* 原因说明 */}
        {operation.reasoning && (
          <p className="text-[11px] text-muted-foreground italic px-1">
            "{operation.reasoning}"
          </p>
        )}
      </div>

      {/* 操作按钮 */}
      <div className="flex items-center gap-2 px-3 pb-3">
        <Button
          size="sm"
          onClick={handleApply}
          className="flex-1 h-8 text-[11px] font-medium bg-blue-600 hover:bg-blue-700 text-white"
        >
          <Check className="w-3.5 h-3.5 mr-1.5" />
          Apply
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={handleReject}
          className="flex-1 h-8 text-[11px] font-medium"
        >
          <X className="w-3.5 h-3.5 mr-1.5" />
          Reject
        </Button>
      </div>
    </div>
  )
}
