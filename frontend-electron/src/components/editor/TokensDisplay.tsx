import { useIndexProgressStore } from '@/stores/indexProgress.store'

// DeepSeek-V3.2 2025年价格：输入约2元/百万，输出约8元/百万，平均约5元/百万tokens
const PRICE_PER_MILLION_TOKENS_RMB = 5

/**
 * 显示 L1 提取消耗的 tokens 和费用（实时统计）
 */
export function TokensDisplay() {
    const { progress } = useIndexProgressStore()

    // 获取累计 tokens
    const tokensUsed = progress.progress?.tokens_used || 0

    // 计算RMB费用
    const costRmb = (tokensUsed / 1_000_000) * PRICE_PER_MILLION_TOKENS_RMB

    // 格式化显示tokens（k 为单位）
    const formatTokens = (tokens: number) => {
        if (tokens >= 1000) {
            return `${(tokens / 1000).toFixed(1)}k`
        }
        return tokens.toString()
    }

    // 格式化费用（保留2位小数）
    const formatCost = (cost: number) => {
        if (cost < 0.01) {
            return '<0.01'
        }
        return cost.toFixed(2)
    }

    // 如果没有 tokens 消耗且不在构建中，不显示
    if (tokensUsed === 0 && progress.status !== 'building') {
        return null
    }

    return (
        <div className="flex items-center gap-2 text-xs text-ink-secondary">
            <span>L1:</span>
            <span className="font-medium text-ink-primary">
                {formatTokens(tokensUsed)} tokens
            </span>
            <span className="text-warning font-medium">
                ≈¥{formatCost(costRmb)}
            </span>
            {progress.status === 'building' && (
                <span className="text-brand-500 animate-pulse">●</span>
            )}
        </div>
    )
}
