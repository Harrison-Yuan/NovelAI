/**
 * 状态图标组件
 * 使用 Lucide React 替换 emoji 图标
 */

import React from 'react'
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
    Package,
    Loader2
} from 'lucide-react'

// 图标大小类型
type IconSize = 'xs' | 'sm' | 'md' | 'lg'

const sizeMap: Record<IconSize, number> = {
    xs: 12,
    sm: 14,
    md: 16,
    lg: 20
}

// 状态图标组件
export const StatusIcon = ({
    status,
    size = 'sm',
    className = ''
}: {
    status: string
    size?: IconSize
    className?: string
}) => {
    const iconSize = sizeMap[size]
    const baseClass = `inline-flex items-center justify-center ${className}`

    switch (status) {
        case 'pending':
            return <Clock size={iconSize} className={`${baseClass} text-gray-400`} />
        case 'running':
            return <Loader2 size={iconSize} className={`${baseClass} text-blue-500 animate-spin`} />
        case 'success':
            return <CheckCircle2 size={iconSize} className={`${baseClass} text-green-500`} />
        case 'failed':
            return <XCircle size={iconSize} className={`${baseClass} text-red-500`} />
        case 'corrected':
            return (
                <span className={`${baseClass} flex items-center gap-0.5`}>
                    <AlertCircle size={iconSize - 2} className="text-yellow-500" />
                    <span className="text-xs">→</span>
                    <CheckCircle2 size={iconSize - 2} className="text-green-500" />
                </span>
            )
        default:
            return <Clock size={iconSize} className={`${baseClass} text-gray-400`} />
    }
}

// 阶段图标组件
export const PhaseIcon = ({
    phase,
    size = 'sm',
    className = ''
}: {
    phase: string
    size?: IconSize
    className?: string
}) => {
    const iconSize = sizeMap[size]
    const baseClass = `inline-flex items-center justify-center ${className}`

    switch (phase) {
        case 'analyzing':
            return <Brain size={iconSize} className={`${baseClass} text-purple-500`} />
        case 'planning':
            return <ClipboardList size={iconSize} className={`${baseClass} text-blue-500`} />
        case 'executing':
            return <Wrench size={iconSize} className={`${baseClass} text-orange-500`} />
        case 'reviewing':
            return <Eye size={iconSize} className={`${baseClass} text-cyan-500`} />
        case 'replanning':
            return <RotateCw size={iconSize} className={`${baseClass} text-yellow-500`} />
        case 'summarizing':
            return <FileText size={iconSize} className={`${baseClass} text-green-500`} />
        case 'reflecting':
            return <MessageCircle size={iconSize} className={`${baseClass} text-indigo-500`} />
        default:
            return <Search size={iconSize} className={`${baseClass} text-gray-500`} />
    }
}

// Token 统计图标组件
export const TokenIcon = {
    Coins: ({ size = 14, className = '' }) => (
        <Coins size={size} className={`text-blue-500 ${className}`} />
    ),
    Up: ({ size = 12, className = '' }) => (
        <ArrowUp size={size} className={`text-green-500 ${className}`} />
    ),
    Down: ({ size = 12, className = '' }) => (
        <ArrowDown size={size} className={`text-orange-500 ${className}`} />
    ),
    Cache: ({ size = 12, className = '' }) => (
        <RefreshCw size={size} className={`text-purple-500 ${className}`} />
    ),
    Context: ({ size = 12, className = '' }) => (
        <FileText size={size} className={`text-blue-500 ${className}`} />
    ),
}

// 工具执行状态图标
export const ToolStatusIcon = ({
    status,
    size = 'sm'
}: {
    status: 'completed' | 'failed' | 'failed_then_corrected'
    size?: IconSize
}) => {
    const iconSize = sizeMap[size]

    switch (status) {
        case 'completed':
            return <CheckCircle2 size={iconSize} className="text-green-500" />
        case 'failed':
            return <XCircle size={iconSize} className="text-red-500" />
        case 'failed_then_corrected':
            return (
                <span className="flex items-center gap-0.5">
                    <AlertCircle size={iconSize - 2} className="text-yellow-500" />
                    <span className="text-xs">→</span>
                    <CheckCircle2 size={iconSize - 2} className="text-green-500" />
                </span>
            )
    }
}
