/**
 * 情节时间线组件（占位）
 */

import type { Plot } from '@/types/plot.types'

interface PlotTimelineProps {
  workId: string
  plot: Plot | null
  onUpdate: () => void
}

export function PlotTimeline({ plot }: PlotTimelineProps) {
  return (
    <div className="flex-1 flex items-center justify-center p-8">
      <div className="text-center space-y-4">
        <div className="text-6xl">📈</div>
        <h3 className="text-lg font-semibold">情节时间线</h3>
        <p className="text-sm text-gray-500">
          {plot 
            ? '时间线可视化功能开发中...' 
            : '请选择一个情节查看时间线'}
        </p>
      </div>
    </div>
  )
}
