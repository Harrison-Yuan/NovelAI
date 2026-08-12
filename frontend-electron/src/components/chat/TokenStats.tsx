/**
 * Token 统计显示组件
 * 统一的 Token 使用情况展示，使用图标样式
 */

import { TokenIcon } from '../ui/StatusIcons'

interface TokenStatsProps {
  tokens_used: number
  prompt_tokens?: number
  completion_tokens?: number
  cache_hit_tokens?: number
  cache_hit_rate?: number
  tokens_saved?: number
  context_estimated?: number   // 混合记账：当前消息链估算 token 数（上下文占用）
  cost_rmb?: number            // 实际用量 RMB 成本（后端按官方定价换算，含缓存折扣）
  showCost?: boolean
  className?: string
}

export function TokenStats({
  tokens_used,
  prompt_tokens = 0,
  completion_tokens = 0,
  cache_hit_tokens = 0,
  cache_hit_rate = 0,
  tokens_saved = 0,
  context_estimated = 0,
  cost_rmb = 0,
  showCost = true,
  className = ''
}: TokenStatsProps) {
  // 格式化tokens显示
  const formatTokens = (tokens: number) => {
    if (tokens >= 1000) {
      return `${(tokens / 1000).toFixed(1)}k`
    }
    return tokens.toString()
  }

  if (tokens_used === 0) {
    return null
  }

  return (
    <span className={`flex items-center gap-1.5 text-xs text-gray-400 dark:text-gray-500 ${className}`}>
      <TokenIcon.Coins size={10} />
      <span className="flex items-center gap-0.5 text-green-500">
        <TokenIcon.Up size={8} />
        {formatTokens(prompt_tokens)}
      </span>
      <span className="flex items-center gap-0.5 text-orange-500">
        <TokenIcon.Down size={8} />
        {formatTokens(completion_tokens)}
      </span>
      <span>= {formatTokens(tokens_used)}</span>
      {cache_hit_rate > 0 && (
        <span
          className="flex items-center gap-0.5 text-purple-500"
          title={`缓存命中 ${formatTokens(cache_hit_tokens)} tokens，节省 ${formatTokens(tokens_saved)} tokens`}
        >
          <TokenIcon.Cache size={8} />
          {cache_hit_rate.toFixed(0)}%
        </span>
      )}
      {context_estimated > 0 && (
        <span
          className="flex items-center gap-0.5 text-blue-500"
          title={`上下文估算（混合记账：API 权威 + 新增消息估算）${formatTokens(context_estimated)} tokens`}
        >
          <TokenIcon.Context size={8} />
          上下文 {formatTokens(context_estimated)}
        </span>
      )}
      {showCost && cost_rmb > 0 && (
        <span title="实际用量成本（后端按官方定价换算，含缓存折扣）">≈ ¥{cost_rmb.toFixed(4)}</span>
      )}
    </span>
  )
}

