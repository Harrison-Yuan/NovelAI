/**
 * 视图层 · 容器尺寸
 *
 * 裁切与"以光标/容器中心为锚缩放"都要吃容器那对像素尺寸，而它**不是** store 里的东西
 * （那是展示层的输入，不是内容）。ResizeObserver 关掉必须解绑，否则换一份数据就漏一只观察器。
 */
import { useEffect, useRef, useState } from 'react'
import type { MutableRefObject } from 'react'

import type { Size } from '../engine/viewportMath.ts'

export function useMeasuredBox(): [MutableRefObject<HTMLDivElement | null>, Size] {
  const boxRef = useRef<HTMLDivElement | null>(null)
  const [size, setSize] = useState<Size>({ width: 960, height: 640 })

  useEffect(() => {
    const el = boxRef.current
    if (!el) return
    const read = () => setSize({ width: el.clientWidth, height: el.clientHeight })
    const ro = new ResizeObserver(read)
    ro.observe(el)
    read()
    return () => ro.disconnect()
  }, [])

  return [boxRef, size]
}
