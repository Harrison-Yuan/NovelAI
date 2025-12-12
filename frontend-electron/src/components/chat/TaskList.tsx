/**
 * 任务列表组件
 * 显示 Agent 规划的任务列表，固定在输入框上方
 */

import React from 'react'
import { cn } from '@/lib/utils'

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

  const getStatusIcon = (status: Task['status']) => {
    switch (status) {
      case 'completed': return '✓'
      case 'running': return '⏳'
      case 'failed': return '✗'
      default: return '○'
    }
  }

  const getStatusColor = (status: Task['status']) => {
    switch (status) {
      case 'completed': return 'text-green-600 dark:text-green-400'
      case 'running': return 'text-blue-600 dark:text-blue-400'
      case 'failed': return 'text-red-600 dark:text-red-400'
      default: return 'text-gray-400 dark:text-gray-500'
    }
  }

  return (
    <div className={cn(
      'rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-900/50 p-3 mb-2',
      className
    )}>
      task.status === 'running' && 'font-medium'
              )}
            >
      <span className={cn('flex-shrink-0 mt-0.5', getStatusColor(task.status))}>
        {getStatusIcon(task.status)}
      </span>
      <div className="space-y-2">
        {tasks.map((task, index) => (
          <div
            key={task.id}
            className={cn(
              'flex items-start gap-2 text-sm',
              task.status === 'running' && 'font-medium'
            )}
          >
            <span className={cn('flex-shrink-0 mt-0.5', getStatusColor(task.status))}>
              {getStatusIcon(task.status)}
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
```
