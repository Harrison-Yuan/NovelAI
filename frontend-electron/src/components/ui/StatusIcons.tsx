/**
 * 状态图标组件
 * 使用 Lucide React 替换 emoji 图标
 */

import {
  Clock,
  RefreshCw,
  CheckCircle2,
  XCircle,
  AlertCircle,
  Brain,
  Search,
  ClipboardList,
  Wrench,
  Eye,
  RotateCw,
  FileText,
  MessageCircle,
  Coins,
  ArrowUp,
  ArrowDown,
  Loader2,
} from 'lucide-react'

// 图标大小类型
type IconSize = 'xs' | 'sm' | 'md' | 'lg'

const sizeMap: Record<IconSize, number> = {
  xs: 12,
  sm: 14,
  md: 16,
  lg: 20,
}

// 状态图标组件
export const StatusIcon = ({
  status,
  size = 'sm',
  className = '',
}: {
  status: string
  size?: IconSize
  className?: string
}) => {
  const iconSize = sizeMap[size]
  const baseClass = `inline-flex items-center justify-center ${className}`

  switch (status) {
    case 'pending':
      return <Clock size={iconSize} className={`${baseClass} text-ink-secondary`} />
    case 'running':
      return <Loader2 size={iconSize} className={`${baseClass} text-brand-500 animate-spin`} />
    case 'success':
      return <CheckCircle2 size={iconSize} className={`${baseClass} text-success`} />
    case 'failed':
      return <XCircle size={iconSize} className={`${baseClass} text-error`} />
    case 'corrected':
      return (
        <span className={`${baseClass} flex items-center gap-0.5`}>
          <AlertCircle size={iconSize - 2} className="text-warning" />
          <span className="text-xs">→</span>
          <CheckCircle2 size={iconSize - 2} className="text-success" />
        </span>
      )
    default:
      return <Clock size={iconSize} className={`${baseClass} text-ink-secondary`} />
  }
}

// 阶段图标组件
export const PhaseIcon = ({
  phase,
  size = 'sm',
  className = '',
}: {
  phase: string
  size?: IconSize
  className?: string
}) => {
  const iconSize = sizeMap[size]
  const baseClass = `inline-flex items-center justify-center ${className}`

  switch (phase) {
    case 'analyzing':
      return <Brain size={iconSize} className={`${baseClass} text-brand-400`} />
    case 'planning':
      return <ClipboardList size={iconSize} className={`${baseClass} text-brand-500`} />
    case 'executing':
      return <Wrench size={iconSize} className={`${baseClass} text-warning`} />
    case 'reviewing':
      return <Eye size={iconSize} className={`${baseClass} text-info`} />
    case 'replanning':
      return <RotateCw size={iconSize} className={`${baseClass} text-warning`} />
    case 'summarizing':
      return <FileText size={iconSize} className={`${baseClass} text-success`} />
    case 'reflecting':
      return <MessageCircle size={iconSize} className={`${baseClass} text-brand-600`} />
    default:
      return <Search size={iconSize} className={`${baseClass} text-ink-secondary`} />
  }
}

// Token 统计图标组件
export const TokenIcon = {
  Coins: ({ size = 14, className = '' }) => (
    <Coins size={size} className={`text-brand-500 ${className}`} />
  ),
  Up: ({ size = 12, className = '' }) => (
    <ArrowUp size={size} className={`text-success ${className}`} />
  ),
  Down: ({ size = 12, className = '' }) => (
    <ArrowDown size={size} className={`text-warning ${className}`} />
  ),
  Cache: ({ size = 12, className = '' }) => (
    <RefreshCw size={size} className={`text-brand-400 ${className}`} />
  ),
  Context: ({ size = 12, className = '' }) => (
    <FileText size={size} className={`text-brand-500 ${className}`} />
  ),
}

// 工具执行状态图标
export const ToolStatusIcon = ({
  status,
  size = 'sm',
}: {
  status: 'completed' | 'failed' | 'failed_then_corrected'
  size?: IconSize
}) => {
  const iconSize = sizeMap[size]

  switch (status) {
    case 'completed':
      return <CheckCircle2 size={iconSize} className="text-success" />
    case 'failed':
      return <XCircle size={iconSize} className="text-error" />
    case 'failed_then_corrected':
      return (
        <span className="flex items-center gap-0.5">
          <AlertCircle size={iconSize - 2} className="text-warning" />
          <span className="text-xs">→</span>
          <CheckCircle2 size={iconSize - 2} className="text-success" />
        </span>
      )
  }
}
