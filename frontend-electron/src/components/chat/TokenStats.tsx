/**
 * Token 统计显示组件（紧凑版 — 对齐项目 text-[10px] 辅助信息标准）
 * 统一展示：输入/输出/总量/缓存命中/上下文估算/成本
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
    <span
      className={`flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[10px] leading-none text-muted-foreground/60 ${className}`}
    >
      <span className="flex items-center gap-0.5">
        <TokenIcon.Coins size={7} />
        <span className="text-green-500/70">{formatTokens(prompt_tokens)}</span>
        <span>/</span>
        <span className="text-orange-500/70">{formatTokens(completion_tokens)}</span>
        <span>= {formatTokens(tokens_used)}</span>
      </span>
      {cache_hit_rate > 0 && (
        <span
          className="flex items-center gap-0.5 text-purple-500/70"
          title={`缓存命中 ${formatTokens(cache_hit_tokens)} tokens，节省 ${formatTokens(tokens_saved)} tokens`}
        >
          <TokenIcon.Cache size={7} />
          {cache_hit_rate.toFixed(0)}%
        </span>
      )}
      {context_estimated > 0 && (
        <span
          className="flex items-center gap-0.5 text-blue-500/70"
          title={`上下文估算（混合记账：API 权威 + 新增消息估算）${formatTokens(context_estimated)} tokens`}
        >
          <TokenIcon.Context size={7} />
          上下文 {formatTokens(context_estimated)}
        </span>
      )}
      {showCost && cost_rmb > 0 && (
        <span title="实际用量成本（后端按官方定价换算，含缓存折扣）">≈ ¥{cost_rmb.toFixed(4)}</span>
      )}
    </span>
  )
}
