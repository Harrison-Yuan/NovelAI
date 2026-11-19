/**
 * 引擎层 · 拖动时的对齐参考线与吸附（纯函数）
 *
 * 参考 Dify 的做法（`workflow/help-line/index.tsx`）：它把当前对齐关系算成
 * **最多一横一竖两条线**，拖动时画出来。这里算的是同一件事，只是坐标留在世界坐标系里
 * （我们的容器本来就套了矩阵，不必再乘一次 zoom）。
 *
 * 三条口径：
 * · 对齐的是**边与中线**（左/中/右、上/中/下）—— 卡片尺寸统一，这三条就是作者真正在看的；
 * · **被拖的那几张不参与比较**（多选一起挪时，不能自己跟自己对齐）；
 * · 阈值给的是**世界坐标距离**，调用方用 `6 / scale` 传进来 → 屏幕上永远是 6px 的手感，
 *   放大之后不会变得"怎么挪都不吸附"。
 */
export interface GuideLine {
  /** `x` = 竖线（对齐 x 坐标），`y` = 横线。 */
  axis: 'x' | 'y'
  /** 那条线在世界坐标里的位置（竖线是 x，横线是 y）。 */
  at: number
  /** 线的两端（沿着另一根轴），用来把它画成"跨过两张卡"的一段，而不是无限长。 */
  from: number
  to: number
}

export interface SnapResult {
  dx: number
  dy: number
  guides: GuideLine[]
}

interface RectLike {
  x: number
  y: number
  width: number
  height: number
}

interface NodeLike extends RectLike {
  id: string
}

interface Candidate {
  delta: number
  at: number
  /** 参与对齐的那张卡（画参考线时用它算长度）。 */
  other: RectLike
}

/** 三条可对齐的坐标：起边 / 中线 / 末边。 */
function edgesOf(rect: RectLike, axis: 'x' | 'y'): number[] {
  const start = axis === 'x' ? rect.x : rect.y
  const size = axis === 'x' ? rect.width : rect.height
  return [start, start + size / 2, start + size]
}

function best(candidates: Candidate[], threshold: number): Candidate | null {
  let picked: Candidate | null = null
  for (const candidate of candidates) {
    if (!Number.isFinite(candidate.delta) || Math.abs(candidate.delta) > threshold) continue
    if (!picked || Math.abs(candidate.delta) < Math.abs(picked.delta)) picked = candidate
  }
  return picked
}

/**
 * 这一张（或多张）拖到 `rect` 时，要不要吸附到别的卡上，以及该画哪几条线。
 */
export function snapToGuides(
  nodes: NodeLike[],
  movingIds: string[],
  rect: RectLike,
  threshold: number
): SnapResult {
  if (!(threshold > 0) || !Number.isFinite(threshold)) return { dx: 0, dy: 0, guides: [] }
  const moving = new Set(movingIds)
  const others = nodes.filter((node) => !moving.has(node.id))
  if (!others.length) return { dx: 0, dy: 0, guides: [] }

  const xCandidates: Candidate[] = []
  const yCandidates: Candidate[] = []
  for (const other of others) {
    for (const axis of ['x', 'y'] as const) {
      const mine = edgesOf(rect, axis)
      const theirs = edgesOf(other, axis)
      const bucket = axis === 'x' ? xCandidates : yCandidates
      for (const target of theirs) {
        for (const value of mine) {
          bucket.push({ delta: target - value, at: target, other })
        }
      }
    }
  }

  const pickX = best(xCandidates, threshold)
  const pickY = best(yCandidates, threshold)
  const dx = pickX ? pickX.delta : 0
  const dy = pickY ? pickY.delta : 0
  const guides: GuideLine[] = []
  const moved = { x: rect.x + dx, y: rect.y + dy, width: rect.width, height: rect.height }
  if (pickX) {
    guides.push({
      axis: 'x',
      at: pickX.at,
      from: Math.min(moved.y, pickX.other.y),
      to: Math.max(moved.y + moved.height, pickX.other.y + pickX.other.height),
    })
  }
  if (pickY) {
    guides.push({
      axis: 'y',
      at: pickY.at,
      from: Math.min(moved.x, pickY.other.x),
      to: Math.max(moved.x + moved.width, pickY.other.x + pickY.other.width),
    })
  }
  return { dx, dy, guides }
}
