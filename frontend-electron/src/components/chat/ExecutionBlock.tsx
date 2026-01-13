/**
 * ExecutionBlock 组件
 * 
 * 按顺序展示独立的执行块：思考、工具调用、输出
 */

import { ExecutionBlock as ExecutionBlockType } from '@/types/chat.types'
import { Brain, Wrench, FileText, Check, X, Loader2 } from 'lucide-react'

interface ExecutionBlockProps {
    block: ExecutionBlockType
}

// 获取块图标
function getBlockIcon(type: ExecutionBlockType['type']) {
    switch (type) {
        case 'thinking':
            return <Brain className="w-4 h-4" />
        case 'tool_call':
            return <Wrench className="w-4 h-4" />
        case 'output':
            return <FileText className="w-4 h-4" />
        default:
            return <FileText className="w-4 h-4" />
    }
}

// 获取状态图标
function getStatusIcon(status: ExecutionBlockType['status']) {
    switch (status) {
        case 'running':
            return <Loader2 className="w-3 h-3 animate-spin text-blue-500" />
        case 'completed':
            return <Check className="w-3 h-3 text-green-500" />
        case 'failed':
            return <X className="w-3 h-3 text-red-500" />
        default:
            return null
    }
}

// 获取块样式
function getBlockStyle(type: ExecutionBlockType['type'], status: ExecutionBlockType['status']) {
    const baseStyle = 'rounded-lg border p-3 mb-2 transition-all'

    let typeStyle = ''
    switch (type) {
        case 'thinking':
            typeStyle = 'bg-blue-50 border-blue-200 dark:bg-blue-900/20 dark:border-blue-800'
            break
        case 'tool_call':
            typeStyle = 'bg-purple-50 border-purple-200 dark:bg-purple-900/20 dark:border-purple-800'
            break
        case 'output':
            typeStyle = 'bg-green-50 border-green-200 dark:bg-green-900/20 dark:border-green-800'
            break
    }

    let statusStyle = ''
    if (status === 'failed') {
        statusStyle = 'border-red-300 dark:border-red-700'
    } else if (status === 'running') {
        statusStyle = 'border-l-2 border-l-blue-500'
    }

    return `${baseStyle} ${typeStyle} ${statusStyle}`
}

export function ExecutionBlock({ block }: ExecutionBlockProps) {
    return (
        <div className={getBlockStyle(block.type, block.status)}>
            {/* 块头部 */}
            <div className="flex items-center gap-2 mb-1">
                <span className="text-gray-600 dark:text-gray-400">
                    {getBlockIcon(block.type)}
                </span>
                <span className="font-medium text-sm text-gray-800 dark:text-gray-200">
                    {block.title}
                </span>
                <span className="ml-auto">
                    {getStatusIcon(block.status)}
                </span>
            </div>

            {/* 块内容 */}
            {block.content && (
                <div className="text-sm text-gray-600 dark:text-gray-400 mt-1 whitespace-pre-wrap">
                    {block.content}
                </div>
            )}

            {/* 工具调用特有信息 */}
            {block.type === 'tool_call' && block.tool_result && (
                <div className={`text-xs mt-2 px-2 py-1 rounded ${block.tool_result.success
                    ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
                    : 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'
                    }`}>
                    {block.tool_result.message}
                </div>
            )}
        </div>
    )
}

/**
 * ExecutionBlockList 组件
 * 
 * 渲染执行块列表
 */
interface ExecutionBlockListProps {
    blocks: ExecutionBlockType[]
}

export function ExecutionBlockList({ blocks }: ExecutionBlockListProps) {
    if (!blocks || blocks.length === 0) return null

    return (
        <div className="execution-blocks space-y-1">
            {blocks.map(block => (
                <ExecutionBlock key={block.id} block={block} />
            ))}
        </div>
    )
}

export default ExecutionBlock
