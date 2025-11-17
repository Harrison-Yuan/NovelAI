/**
 * 任务列表组件
 * 显示 Agent 规划的任务列表，固定在输入框上方
 */

import React from 'react'
import { cn } from '@/lib/utils'

export interface Task {
  id: string
  description: string
  tool_name?: string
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
      'border-t border-gray-200 dark:border-gray-800 bg-gray-50 dark:bg-gray-900/50 px-4 py-3',
      className
    )}>
      <div className="max-w-4xl mx-auto">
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
              <span className={cn('flex-shrink-0 mt-0.5', getStatusColor(task.status))}>
                {getStatusIcon(task.status)}
              </span>
              <span className="flex-1 text-gray-700 dark:text-gray-300">
                {index + 1}. {task.description}
              </span>
              {task.tool_name && (
                <span className="text-xs text-gray-500 dark:text-gray-500 font-mono">
                  {task.tool_name}
                </span>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
