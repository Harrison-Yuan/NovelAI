import { useEffect, useRef, useState } from 'react'
import { SlidersHorizontal, X, RotateCcw } from 'lucide-react'
import { useEditorSettingsStore, LINE_WIDTH_RANGE } from '@/stores/editorSettings.store'
import { cn } from '@/lib/utils'

// 单条滑块配置行
function SliderRow({
  label,
  value,
  min,
  max,
  step = 1,
  unit = '',
  hint,
  disabled = false,
  onChange,
}: {
  label: string
  value: number
  min: number
  max: number
  step?: number
  unit?: string
  /** 数值右侧的补充说明，如「受编辑区限制」 */
  hint?: string
  disabled?: boolean
  onChange: (v: number) => void
}) {
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between">
        <label className="text-xs text-foreground/70">{label}</label>
        <span className="text-[11px] tabular-nums text-muted-foreground">
          {value}
          {unit}
          {hint ? <span className="ml-1 text-muted-foreground/70">· {hint}</span> : null}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value))}
        className={cn(
          'w-full h-1.5 bg-muted rounded-full appearance-none accent-brand-500',
          disabled ? 'opacity-40 cursor-not-allowed' : 'cursor-pointer'
        )}
      />
    </div>
  )
}

/**
 * 编辑器排版配置浮块：贴右侧边缘，点击展开字体/字号/行距/行宽四项配置。
 * @param availableWidth 编辑区实测宽度（px），由 NovelEditor 的 ResizeObserver 提供；
 *                       0 表示尚未测量。只用于给「行宽」收上限。
 */
export function EditorSettingsFloating({ availableWidth }: { availableWidth: number }) {
  const {
    fontFamily,
    fontSize,
    lineHeight,
    lineWidth,
    setFontFamily,
    setFontSize,
    setLineHeight,
    setLineWidth,
    resetSettings,
  } = useEditorSettingsStore()
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)

  // 🔥 行宽是 max-width —— 设得比编辑区还宽时它根本不绑定，滑杆上半段拖了毫无反应，
  // 看起来就像"行宽不生效"。这里按实测编辑区宽度收上限，让滑杆每一步都能在屏上看见。
  // 刻意不回写 lineWidth：缩放窗口/收起面板只是暂时不绑定，不该顺手毁掉读者的偏好。
  const rawCap =
    availableWidth > 0
      ? Math.min(LINE_WIDTH_RANGE.max, Math.floor(availableWidth))
      : LINE_WIDTH_RANGE.max
  // 上限对齐到 step 的整数倍：否则滑到最右端时读数（编辑区宽度）与滑块（最近的可取值）
  // 会错开半格，看起来又像"数字和画面不符"。
  const widthCap = Math.max(
    LINE_WIDTH_RANGE.min,
    LINE_WIDTH_RANGE.min +
      Math.floor((rawCap - LINE_WIDTH_RANGE.min) / LINE_WIDTH_RANGE.step) * LINE_WIDTH_RANGE.step
  )
  const isWidthCapped = availableWidth > 0 && rawCap < LINE_WIDTH_RANGE.max
  const isWidthTooNarrow = isWidthCapped && widthCap <= LINE_WIDTH_RANGE.min

  // 点击外部关闭
  useEffect(() => {
    if (!open) return
    const handler = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  return (
    // 🔥 定位容器必须 pointer-events-none：收起态下面板只是「隐形」（opacity-0 +
    // translate-x-3），它的 w-60 + mr-3 仍然把这个盒子撑到约 292px 宽、贴着编辑区右缘。
    // 元素盒子的命中与背景是否透明无关 —— 这块 z-30 的透明区域会截走滚轮，
    // 而它的祖先链（本组件 → NovelEditor 根 → main）跳过了 overflow-y-auto 那层，
    // 滚动链就此断掉，表现为「靠近右侧就滚不动」。
    // 真正需要交互的后代（按钮 / 展开面板）各自再打开 pointer-events-auto。
    <div
      ref={rootRef}
      className="pointer-events-none absolute right-2 top-1/2 flex -translate-y-1/2 items-center z-30"
    >
      {/* 展开面板：毛玻璃卡片，从右向左滑入 */}
      <div
        className={cn(
          'mr-3 w-60 rounded-2xl border border-line-1',
          'bg-paper-card/85 backdrop-blur-2xl',
          'shadow-xl shadow-black/10 p-4 space-y-3',
          'transition-all duration-200 ease-out origin-right',
          open
            ? 'opacity-100 translate-x-0 scale-100 pointer-events-auto'
            : 'opacity-0 translate-x-3 scale-95 pointer-events-none'
        )}
        style={{ transitionTimingFunction: 'cubic-bezier(0.22, 1, 0.36, 1)' }}
      >
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold tracking-wide text-muted-foreground">
            排版设置
          </span>
          <div className="flex items-center gap-1">
            <button
              onClick={resetSettings}
              title="恢复默认"
              className="p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => setOpen(false)}
              className="p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* 字体 */}
        <div className="space-y-1">
          <label className="text-xs text-foreground/70">字体</label>
          <select
            value={fontFamily}
            onChange={(e) => setFontFamily(e.target.value)}
            className="w-full h-8 px-2 text-xs rounded-lg border border-border bg-background/60 focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="system-ui">系统默认</option>
            <option value="serif">宋体</option>
            <option value="sans-serif">黑体</option>
          </select>
        </div>

        <SliderRow
          label="字号"
          value={fontSize}
          min={12}
          max={24}
          step={1}
          unit="px"
          onChange={setFontSize}
        />
        <SliderRow
          label="行距"
          value={lineHeight}
          min={1.2}
          max={2.5}
          step={0.1}
          onChange={setLineHeight}
        />
        <SliderRow
          label="行宽"
          value={Math.min(lineWidth, widthCap)}
          min={LINE_WIDTH_RANGE.min}
          max={widthCap}
          step={LINE_WIDTH_RANGE.step}
          unit="px"
          hint={isWidthTooNarrow ? '编辑区过窄' : isWidthCapped ? '受编辑区限制' : undefined}
          disabled={isWidthTooNarrow}
          onChange={setLineWidth}
        />
      </div>

      {/* 贴边浮块按钮 */}
      <button
        onClick={() => setOpen((o) => !o)}
        title="排版设置"
        className={cn(
          // 🔥 容器是 pointer-events-none（见上方注释），可点的后代必须自己打开
          'pointer-events-auto w-10 h-10 rounded-full flex items-center justify-center flex-shrink-0',
          'bg-paper-card/70 backdrop-blur-xl',
          'border border-line-1',
          'shadow-lg shadow-black/10',
          'transition-all duration-200 ease-out cursor-pointer',
          open
            ? 'text-brand-500 scale-105 ring-2 ring-brand-500/30'
            : 'text-foreground/60 hover:text-foreground hover:scale-105 active:scale-95'
        )}
      >
        {open ? <X className="h-4 w-4" /> : <SlidersHorizontal className="h-4 w-4" />}
      </button>
    </div>
  )
}
