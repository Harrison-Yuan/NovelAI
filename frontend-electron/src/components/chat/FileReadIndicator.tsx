/**
 * 文件阅读指示器 - Cursor/Windsurf 风格
 * 显示 Agent 阅读的文件和行号
 */

import React from 'react'
import { FileText } from 'lucide-react'

interface FileReadIndicatorProps {
  fileName: string
  lineStart?: number
  lineEnd?: number
}

export const FileReadIndicator: React.FC<FileReadIndicatorProps> = ({ 
  fileName, 
  lineStart, 
  lineEnd 
}) => {
  const getLineRange = () => {
    if (lineStart && lineEnd) {
      return `#L${lineStart}-${lineEnd}`
    }
    if (lineStart) {
      return `#L${lineStart}`
    }
    return ''
  }
  
  return (
    <div className="inline-flex items-center gap-1.5 px-2 py-1 bg-gray-100 dark:bg-gray-800 rounded text-xs text-gray-700 dark:text-gray-300 font-mono">
      <FileText className="h-3.5 w-3.5 text-blue-600 dark:text-blue-400" />
      <span>Read</span>
      <span className="font-semibold">{fileName}</span>
      {getLineRange() && (
        <span className="text-gray-500 dark:text-gray-400">{getLineRange()}</span>
      )}
    </div>
  )
}
