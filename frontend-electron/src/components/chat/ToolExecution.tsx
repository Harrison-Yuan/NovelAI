/**
 * 工具执行组件 - Cursor/Windsurf 风格
 * 简洁的工具摘要 + 可展开详情
 */

import React, { useState } from 'react'
import { ToolExecution as ToolExecutionType } from '@/types/chat.types'

interface ToolExecutionProps {
  tool: ToolExecutionType
  compact?: boolean  // 紧凑模式
}

export const ToolExecution: React.FC<ToolExecutionProps> = ({ tool, compact = false }) => {
  const [isExpanded, setIsExpanded] = useState(false)
  
  // 获取状态图标
  const getStatusIcon = () => {
    switch (tool.status) {
      case 'completed': return '✓'
      case 'failed': return '✗'
      case 'failed_then_corrected': return '⚠'
      default: return '○'
    }
  }
  
  // 获取状态颜色
  const getStatusColor = () => {
    switch (tool.status) {
      case 'completed': return 'text-green-600 dark:text-green-400'
      case 'failed': return 'text-red-600 dark:text-red-400'
      case 'failed_then_corrected': return 'text-yellow-600 dark:text-yellow-400'
      default: return 'text-gray-600 dark:text-gray-400'
    }
  }
  
  // 获取工具摘要
  const getSummary = () => {
    if (tool.summary) {
      return typeof tool.summary === 'string' ? tool.summary : JSON.stringify(tool.summary)
    }
    return tool.observation || ''
  }
  
  if (compact) {
    // 紧凑模式 - 一行显示
    return (
      <div className="text-xs text-gray-600 dark:text-gray-400 flex items-center gap-1.5">
        <span className={getStatusColor()}>{getStatusIcon()}</span>
        <span>{tool.tool_display}</span>
        {tool.summary && (
          <span className="text-gray-500 dark:text-gray-500 truncate max-w-xs">
            · {getSummary().substring(0, 50)}
          </span>
        )}
      </div>
    )
  }
  
  // 完整模式 - 可展开
  return (
    <div className="text-sm">
      {/* 工具头部 */}
      <div 
        className="flex items-center gap-2 cursor-pointer hover:text-blue-600 dark:hover:text-blue-400 transition-colors"
        onClick={() => setIsExpanded(!isExpanded)}
      >
        <span className={getStatusColor()}>{getStatusIcon()}</span>
        <span className="font-medium">{tool.tool_display}</span>
        {tool.summary && !isExpanded && (
          <span className="text-xs text-gray-500 dark:text-gray-500 truncate flex-1">
            · {getSummary().substring(0, 60)}
          </span>
        )}
        <span className="text-xs text-gray-400">
          {isExpanded ? '▼' : '▶'}
        </span>
      </div>
      
      {/* 详细内容 */}
      {isExpanded && (
        <div className="mt-2 ml-5 pl-3 border-l border-gray-200 dark:border-gray-700 space-y-2">
          {/* 观察结果 */}
          {tool.observation && (
            <div>
              <div className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-1">
                结果:
              </div>
              <div className="text-xs text-gray-700 dark:text-gray-300 whitespace-pre-wrap">
                {tool.observation}
              </div>
            </div>
          )}
          
          {/* 摘要 */}
          {tool.summary && (
            <div>
              <div className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-1">
                详情:
              </div>
              <div className="text-xs text-gray-700 dark:text-gray-300">
                {typeof tool.summary === 'string' ? tool.summary : (
                  <pre className="bg-gray-50 dark:bg-gray-800 p-2 rounded overflow-x-auto">
                    {JSON.stringify(tool.summary, null, 2)}
                  </pre>
                )}
              </div>
            </div>
          )}
          
          {/* 自我纠正 */}
          {tool.correction && (
            <div className="p-2 bg-yellow-50 dark:bg-yellow-900/10 rounded border border-yellow-200 dark:border-yellow-800">
              <div className="text-xs font-medium text-yellow-800 dark:text-yellow-300 mb-1">
                🔧 自动修正
              </div>
              <div className="text-xs text-yellow-700 dark:text-yellow-400">
                {tool.correction.reasoning}
              </div>
              <div className="text-xs text-yellow-600 dark:text-yellow-500 mt-1">
                {tool.correction.retry_status === 'success' ? '✓ 修正成功' : '✗ 修正失败'}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
