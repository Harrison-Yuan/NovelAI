/**
 * 阶段卡片组件 - Cursor/Windsurf 风格
 * 简洁的状态消息 + 可折叠详情
 */

import React from 'react'
import { PhaseInfo } from '@/types/chat.types'
import { ToolExecution } from './ToolExecution'
import { FileReadIndicator } from './FileReadIndicator'
import { CheckCircle2, XCircle, Loader2, ChevronRight, ChevronDown } from 'lucide-react'

interface PhaseCardProps {
  phase: PhaseInfo
  isActive?: boolean
}

export const PhaseCard: React.FC<PhaseCardProps> = ({ phase, isActive = false }) => {
  const [showDetails, setShowDetails] = React.useState(false)

  // 获取简洁的状态消息
  const getStatusMessage = () => {
    if (phase.status === 'running' && isActive) {
      switch (phase.name) {
        case 'analyzing': return '正在分析您的请求...'
        case 'executing': return '正在执行操作...'
        case 'summarizing': return '正在生成总结...'
        default: return null  // 其他阶段不显示
      }
    }

    if (phase.status === 'success') {
      switch (phase.name) {
        case 'analyzing': return '好的，我理解了您的需求'
        case 'executing': return null  // 不显示累积的操作数量，工具会单独展示
        case 'summarizing': return null  // 总结阶段不显示状态消息
        default: return null  // 其他阶段不显示
      }
    }

    if (phase.status === 'failed') {
      return `${phase.display}失败`
    }

    return null
  }

  // 判断是否应该显示这个阶段
  const shouldShow = () => {
    // 进行中的阶段始终显示
    if (phase.status === 'running' && isActive) {
      return true
    }

    // 只显示关键阶段
    if (phase.status === 'success') {
      // analyzing 需要有状态消息
      if (phase.name === 'analyzing') return true
      // executing 只在有工具时显示（不需要状态消息）
      if (phase.name === 'executing') return phase.tools.length > 0
    }

    // 失败的阶段显示
    if (phase.status === 'failed') {
      return true
    }

    return false
  }

  const statusMessage = getStatusMessage()

  // 如果不应该显示，返回 null
  if (!shouldShow()) {
    return null
  }

  // executing 阶段成功时，只显示工具列表，不显示状态消息
  if (phase.name === 'executing' && phase.status === 'success' && !statusMessage) {
    // 直接渲染工具列表
    return (
      <div className="mb-2 space-y-1">
        {phase.tools.map((tool, idx) => (
          <ToolExecution key={`${tool.tool_name}-${idx}`} tool={tool} compact />
        ))}
      </div>
    )
  }

  const hasDetails = phase.tools.length > 0
  const isRunning = phase.status === 'running' && isActive

  // 提取文件阅读信息
  const getFileReadInfo = (tool: any) => {
    const observation = tool.observation || ''
    const summary = typeof tool.summary === 'string' ? tool.summary : ''
    const text = observation + summary

    // 匹配文件名和行号
    const fileMatch = text.match(/(?:Read|读取|查看)\s+([^\s]+\.(?:py|ts|tsx|js|jsx|md))\s*(?:#L(\d+)(?:-(\d+))?)?/i)
    if (fileMatch) {
      return {
        fileName: fileMatch[1],
        lineStart: fileMatch[2] ? parseInt(fileMatch[2]) : undefined,
        lineEnd: fileMatch[3] ? parseInt(fileMatch[3]) : undefined
      }
    }
    return null
  }

  return (
    <div className="mb-3">
      {/* 状态消息 */}
      <div className="flex items-start gap-2">
        <div className="flex-1">
          <div className="text-[15px] leading-relaxed text-gray-900 dark:text-gray-100">
            {statusMessage}
            {phase.status === 'success' && statusMessage && (
              <span className="ml-1 inline-flex"><CheckCircle2 size={14} className="text-green-600 dark:text-green-400" /></span>
            )}
            {phase.status === 'failed' && (
              <span className="ml-1 inline-flex"><XCircle size={14} className="text-red-600 dark:text-red-400" /></span>
            )}
            {isRunning && (
              <span className="ml-1 inline-flex"><Loader2 size={14} className="text-blue-500 animate-spin" /></span>
            )}
          </div>

          {/* 文件阅读记录 */}
          {hasDetails && phase.status === 'success' && !showDetails && (
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {phase.tools.map((tool, idx) => {
                const fileInfo = getFileReadInfo(tool)
                if (fileInfo) {
                  return (
                    <FileReadIndicator
                      key={idx}
                      fileName={fileInfo.fileName}
                      lineStart={fileInfo.lineStart}
                      lineEnd={fileInfo.lineEnd}
                    />
                  )
                }
                return null
              })}
            </div>
          )}

          {/* 工具摘要 - 一行显示（非文件阅读工具） */}
          {hasDetails && phase.status === 'success' && !showDetails && (
            <div className="mt-1 text-xs text-gray-500 dark:text-gray-400">
              {phase.tools.filter(t => !getFileReadInfo(t)).map(t => t.tool_display).join(', ')}
            </div>
          )}

          {/* 详情切换按钮 */}
          {hasDetails && phase.status === 'success' && (
            <button
              onClick={() => setShowDetails(!showDetails)}
              className="mt-1 text-xs text-blue-600 dark:text-blue-400 hover:underline inline-flex items-center gap-1"
            >
              {showDetails ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
              <span>{showDetails ? '隐藏详情' : '查看详情'}</span>
            </button>
          )}
        </div>
      </div>

      {/* 详细内容 - 折叠显示 */}
      {showDetails && hasDetails && (
        <div className="mt-2 ml-4 pl-3 border-l-2 border-gray-200 dark:border-gray-700">
          <div className="space-y-1.5">
            {phase.tools.map((tool, index) => (
              <ToolExecution key={`${tool.tool_name}-${index}`} tool={tool} compact />
            ))}
          </div>
        </div>
      )}

      {/* 进行中的工具 - 实时显示 */}
      {isRunning && hasDetails && (
        <div className="mt-2 ml-4 pl-3 border-l-2 border-blue-400 dark:border-blue-500">
          <div className="space-y-1.5">
            {phase.tools.map((tool, index) => (
              <ToolExecution key={`${tool.tool_name}-${index}`} tool={tool} compact />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
