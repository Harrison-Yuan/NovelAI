import { useOperationHistoryStore, Operation } from '@/stores/operation-history.store'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { Undo2, Redo2, Trash2, Clock, CheckCircle, XCircle, AlertCircle } from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'
import { zhCN } from 'date-fns/locale'

export function OperationHistoryPanel() {
  const {
    operations,
    currentIndex,
    canUndo,
    canRedo,
    undo,
    redo,
    clearHistory
  } = useOperationHistoryStore()

  const handleUndo = async () => {
    const operation = undo()
    if (operation) {
      // TODO: 调用后端 API 执行撤销
      console.log('撤销操作:', operation)
    }
  }

  const handleRedo = async () => {
    const operation = redo()
    if (operation) {
      // TODO: 调用后端 API 执行重做
      console.log('重做操作:', operation)
    }
  }

  return (
    <div className="flex flex-col h-full bg-white dark:bg-gray-900 border-l">
      {/* 头部 */}
      <div className="flex items-center justify-between p-4 border-b">
        <h3 className="font-semibold flex items-center gap-2">
          <Clock className="w-4 h-4" />
          操作历史
        </h3>
        
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            onClick={handleUndo}
            disabled={!canUndo()}
            title="撤销 (Ctrl+Z)"
          >
            <Undo2 className="w-4 h-4" />
          </Button>
          
          <Button
            variant="ghost"
            size="sm"
            onClick={handleRedo}
            disabled={!canRedo()}
            title="重做 (Ctrl+Shift+Z)"
          >
            <Redo2 className="w-4 h-4" />
          </Button>
          
          <Button
            variant="ghost"
            size="sm"
            onClick={clearHistory}
            disabled={operations.length === 0}
            title="清空历史"
          >
            <Trash2 className="w-4 h-4" />
          </Button>
        </div>
      </div>

      {/* 操作列表 */}
      <ScrollArea className="flex-1">
        <div className="p-2 space-y-1">
          {operations.length === 0 ? (
            <div className="text-center text-gray-500 py-8">
              <Clock className="w-8 h-8 mx-auto mb-2 opacity-50" />
              <p className="text-sm">暂无操作历史</p>
            </div>
          ) : (
            operations.map((operation, index) => (
              <OperationItem
                key={operation.id}
                operation={operation}
                isActive={index === currentIndex}
                isFuture={index > currentIndex}
              />
            ))
          )}
        </div>
      </ScrollArea>
    </div>
  )
}

interface OperationItemProps {
  operation: Operation
  isActive: boolean
  isFuture: boolean
}

function OperationItem({ operation, isActive, isFuture }: OperationItemProps) {
  const getStatusIcon = () => {
    switch (operation.status) {
      case 'applied':
        return <CheckCircle className="w-4 h-4 text-green-600" />
      case 'rejected':
        return <XCircle className="w-4 h-4 text-red-600" />
      case 'reverted':
        return <Undo2 className="w-4 h-4 text-gray-400" />
      case 'previewing':
        return <AlertCircle className="w-4 h-4 text-yellow-600" />
      default:
        return <Clock className="w-4 h-4 text-gray-400" />
    }
  }

  const getOperationLabel = () => {
    const labels: Record<string, string> = {
      create_volume: '创建卷',
      create_chapter: '创建章节',
      create_volumes_and_chapters: '批量创建',
      update_chapter_content: '更新内容',
      delete_volume: '删除卷',
      delete_chapter: '删除章节',
      rename_volume: '重命名卷',
      rename_chapter: '重命名章节'
    }
    return labels[operation.type] || operation.type
  }

  return (
    <div
      className={`
        p-3 rounded-lg border transition-all
        ${isActive ? 'bg-blue-50 dark:bg-blue-950 border-blue-300' : 'hover:bg-gray-50 dark:hover:bg-gray-800'}
        ${isFuture ? 'opacity-50' : ''}
      `}
    >
      <div className="flex items-start gap-2">
        {getStatusIcon()}
        
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <span className="text-sm font-medium">{getOperationLabel()}</span>
            {isActive && (
              <span className="text-xs bg-blue-600 text-white px-1.5 py-0.5 rounded">
                当前
              </span>
            )}
          </div>
          
          <p className="text-xs text-gray-600 dark:text-gray-400 line-clamp-2">
            {operation.description}
          </p>
          
          <div className="text-xs text-gray-400 mt-1">
            {formatDistanceToNow(operation.timestamp, {
              addSuffix: true,
              locale: zhCN
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
