/**
 * 视图层 · 拖动时那几条对齐参考线
 *
 * 与 Dify 的 `help-line` 同一件事：最多一横一竖，拖动中才出现。
 * 差别只在坐标系 —— 我们的世界容器本来就套了矩阵，所以线画在**世界坐标**里、
 * 跟着容器一起缩放；`vector-effect: non-scaling-stroke` 保证它永远是一条 1px 细线
 * （放大到 2.5 倍也不变成一根柱子）。
 */
import { memo } from 'react'

import type { GuideLine } from '../engine/alignGuides.ts'

interface GuideLayerProps {
  guides: GuideLine[]
  width: number
  height: number
  className?: string
}

export const GuideLayer = memo(function GuideLayer({ guides, width, height, className }: GuideLayerProps) {
  if (!guides.length) return null
  return (
    <svg
      className={'oc-guides' + (className ? ' ' + className : '')}
      width={width}
      height={height}
      style={{ overflow: 'visible' }}
      aria-hidden="true"
    >
      {guides.map((guide, index) => (
        guide.axis === 'x' ? (
          <line
            key={`x${index}`}
            className="oc-guide"
            x1={guide.at}
            y1={guide.from}
            x2={guide.at}
            y2={guide.to}
            vectorEffect="non-scaling-stroke"
          />
        ) : (
          <line
            key={`y${index}`}
            className="oc-guide"
            x1={guide.from}
            y1={guide.at}
            x2={guide.to}
            y2={guide.at}
            vectorEffect="non-scaling-stroke"
          />
        )
      ))}
    </svg>
  )
})
