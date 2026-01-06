/**
 * 任务列表组件
 * 显示 Agent 规划的任务列表
 */

import React from 'react'
import { cn } from '@/lib/utils'
import { CheckCircle2, XCircle, Loader2, Circle } from 'lucide-react'

export interface Task {
  id: string
  description: string
  status: 'pending' | 'running' | 'completed' | 'failed'
}

interface TaskListProps {
  tasks: Task[]
  className?: string
}

export const TaskList: React.FC<TaskListProps> = ({ tasks, className }) => {
  if (tasks.length === 0) {
    return null
  }

  const StatusIcon = ({ status }: { status: Task['status'] }) => {
    const size = 14
    switch (status) {
      case 'completed': return <CheckCircle2 size={size} className="text-green-600 dark:text-green-400" />
      case 'running': return <Loader2 size={size} className="text-blue-600 dark:text-blue-400 animate-spin" />
      case 'failed': return <XCircle size={size} className="text-red-600 dark:text-red-400" />
      default: return <Circle size={size} className="text-gray-400 dark:text-gray-500" />
    }
  }

  return (
    <div className={cn(
      'rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/50 p-3 mb-2',
      className
    )}>
      <div className="text-xs font-medium text-gray-600 dark:text-gray-400 mb-2">
        任务规划
      </div>
      <div className="space-y-1.5">
        {tasks.map((task, index) => (
          <div
            key={task.id}
            className={cn(
              'flex items-start gap-2 text-sm transition-all',
              task.status === 'running' && 'font-medium'
            )}
          >
            <span className="flex-shrink-0 mt-0.5">
              <StatusIcon status={task.status} />
            </span>
            <span className="flex-1 text-gray-700 dark:text-gray-300">
              {index + 1}. {task.description}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}
