import * as React from "react"
import { X } from "lucide-react"
import { cn } from "@/lib/utils"

// Count Config for Ant Design TextArea
export interface CountConfig {
  show?: boolean | {
    formatter?: (info: { value: string; count: number; maxLength?: number }) => React.ReactNode
  }
  max?: number
  strategy?: (value: string) => number
  exceedFormatter?: (value: string, config: { max: number }) => string
}

// Ant Design Input.TextArea API
export interface TextareaProps extends Omit<React.TextareaHTMLAttributes<HTMLTextAreaElement>, 'onChange' | 'onResize'> {
  // Core props
  allowClear?: boolean | { clearIcon?: React.ReactNode }
  autoSize?: boolean | { minRows?: number; maxRows?: number }
  count?: CountConfig
  defaultValue?: string
  maxLength?: number
  size?: 'large' | 'middle' | 'small'
  status?: 'error' | 'warning'
  value?: string
  variant?: 'outlined' | 'borderless' | 'filled' | 'underlined'
  
  // Semantic props
  classNames?: Record<string, string>
  styles?: Record<string, React.CSSProperties>
  rootClassName?: string
  
  // Events
  onChange?: (e: React.ChangeEvent<HTMLTextAreaElement>) => void
  onPressEnter?: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void
  onResize?: (size: { width: number; height: number }) => void
  onClear?: () => void
  
  // Deprecated props (kept for compatibility)
  bordered?: boolean
  showCount?: boolean | { 
    formatter?: (info: { value: string; count: number; maxLength?: number }) => React.ReactNode 
  }
  
  // Additional compatibility props
  onValueChange?: (value: string) => void // 向后兼容
}

const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ 
    className,
    rootClassName,
    autoSize = false,
    allowClear = false,
    count,
    showCount, // deprecated, use count instead
    size = 'middle',
    variant = 'outlined',
    status,
    bordered = true, // deprecated
    disabled = false,
    maxLength,
    value,
    defaultValue,
    onChange,
    onValueChange, // 向后兼容
    onPressEnter,
    onKeyDown,
    onResize,
    onClear,
    rows = 4,
    classNames,
    styles,
    ...props 
  }, ref) => {
    const [textareaValue, setTextareaValue] = React.useState(value || defaultValue || '')
    const [textareaHeight, setTextareaHeight] = React.useState<number | undefined>(undefined)
    const textareaRef = React.useRef<HTMLTextAreaElement>(null)
    const hiddenTextareaRef = React.useRef<HTMLTextAreaElement>(null)
    const resizeObserverRef = React.useRef<ResizeObserver | null>(null)
    
    React.useImperativeHandle(ref, () => textareaRef.current!)
    
    const currentValue = value !== undefined ? value : textareaValue
    
    const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
      const newValue = e.target.value
      if (maxLength && newValue.length > maxLength) return
      
      if (value === undefined) {
        setTextareaValue(newValue)
      }
      onChange?.(e)
      onValueChange?.(newValue) // 向后兼容
      
      // 自动调整高度
      if (autoSize) {
        updateHeight(newValue)
      }
    }
    
    const handleClear = () => {
      const e = {
        target: { value: '' },
        currentTarget: { value: '' }
      } as React.ChangeEvent<HTMLTextAreaElement>
      
      if (value === undefined) {
        setTextareaValue('')
      }
      onChange?.(e)
      onValueChange?.('') // 向后兼容
      onClear?.()
      
      if (autoSize) {
        updateHeight('')
      }
      
      // 聚焦到输入框
      textareaRef.current?.focus()
    }
    
    const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === 'Enter') {
        onPressEnter?.(e)
      }
      onKeyDown?.(e)
    }
    
    // 更新高度的函数
    const updateHeight = React.useCallback((text: string) => {
      if (!autoSize || !hiddenTextareaRef.current || !textareaRef.current) return
      
      const hiddenTextarea = hiddenTextareaRef.current
      const textarea = textareaRef.current
      
      hiddenTextarea.value = text || ' ' // 确保至少有一个字符
      
      const computedStyle = window.getComputedStyle(textarea)
      const lineHeight = parseFloat(computedStyle.lineHeight)
      const paddingTop = parseFloat(computedStyle.paddingTop)
      const paddingBottom = parseFloat(computedStyle.paddingBottom)
      const borderTop = parseFloat(computedStyle.borderTopWidth)
      const borderBottom = parseFloat(computedStyle.borderBottomWidth)
      
      // 获取内容的实际高度
      let height = hiddenTextarea.scrollHeight
      
      if (typeof autoSize === 'object') {
        const { minRows = 1, maxRows } = autoSize
        const singleRowHeight = lineHeight
        const minHeight = singleRowHeight * minRows + paddingTop + paddingBottom + borderTop + borderBottom
        const maxHeight = maxRows ? singleRowHeight * maxRows + paddingTop + paddingBottom + borderTop + borderBottom : Infinity
        
        height = Math.max(minHeight, Math.min(height, maxHeight))
      }
      
      if (height !== textareaHeight) {
        setTextareaHeight(height)
        
        // 调用onResize回调
        requestAnimationFrame(() => {
          if (onResize && textarea) {
            const { offsetWidth, offsetHeight } = textarea
            onResize({ width: offsetWidth, height: offsetHeight })
          }
        })
      }
    }, [autoSize, textareaHeight, onResize])
    
    // 监听内容变化和窗口大小变化
    React.useEffect(() => {
      if (autoSize) {
        updateHeight(currentValue)
      }
    }, [autoSize, currentValue, updateHeight])
    
    // 监听窗口大小变化
    React.useEffect(() => {
      if (!autoSize || !textareaRef.current) return
      
      const resizeObserver = new ResizeObserver(() => {
        updateHeight(currentValue)
      })
      
      resizeObserverRef.current = resizeObserver
      resizeObserver.observe(textareaRef.current)
      
      return () => {
        resizeObserver.disconnect()
      }
    }, [autoSize, updateHeight, currentValue])
    
    // 尺寸样式 - Ant Design标准
    const sizeClasses = {
      small: "py-1 px-2 text-xs min-h-6", // 24px min height
      middle: "py-2 px-3 text-sm min-h-8", // 32px min height
      large: "py-3 px-3 text-base min-h-10" // 40px min height
    }
    
    // 变体样式 - Ant Design标准
    const variantClasses = {
      outlined: "border border-gray-300 bg-white rounded-md",
      borderless: "border-none bg-transparent",
      filled: "border-none bg-gray-50 rounded-md",
      underlined: "border-0 border-b border-gray-300 bg-transparent rounded-none"
    }
    
    // 状态样式
    const statusClasses = {
      error: "border-red-500 focus:border-red-500 focus:shadow-sm focus:shadow-red-200",
      warning: "border-orange-400 focus:border-orange-400 focus:shadow-sm focus:shadow-orange-200"
    }
    
    const baseClasses = cn(
      "w-full transition-all duration-200 resize-none",
      "text-gray-900 placeholder:text-gray-400",
      "hover:border-blue-400",
      "focus:outline-none focus:border-blue-500 focus:shadow-sm focus:shadow-blue-200",
      variant !== 'borderless' && variantClasses[variant],
      sizeClasses[size],
      disabled && "cursor-not-allowed opacity-50 bg-gray-50 hover:border-gray-300",
      status && statusClasses[status],
      className
    )
    
    // 渲染字符计数
    const renderCount = () => {
      // 优先使用新的count API
      const countConfig = count || (showCount ? { show: showCount } : null)
      if (!countConfig?.show) return null
      
      const countValue = currentValue.length
      const showConfig = countConfig.show
      const maxCount = countConfig.max || maxLength
      
      const formatter = typeof showConfig === 'object' ? showConfig.formatter : undefined
      
      if (formatter) {
        return formatter({ value: currentValue, count: countValue, maxLength })
      }
      
      const isExceeded = maxCount && countValue > maxCount
      
      return (
        <span className={cn(
          "text-xs",
          isExceeded ? "text-red-500" : "text-gray-400"
        )}>
          {maxCount ? `${countValue}/${maxCount}` : countValue}
        </span>
      )
    }
    
    const showClearIcon = allowClear && currentValue && !disabled
    const hasFooter = (count?.show || showCount) || showClearIcon
    
    return (
      <div className={cn("relative w-full", rootClassName)} style={styles?.root}>
        {/* 隐藏的textarea用于计算高度 */}
        {autoSize && (
          <textarea
            ref={hiddenTextareaRef}
            className={cn(
              baseClasses,
              "absolute top-0 left-0 z-[-1000] opacity-0 pointer-events-none overflow-hidden whitespace-pre-wrap"
            )}
            rows={typeof autoSize === 'object' ? autoSize.minRows || 1 : 1}
            tabIndex={-1}
            readOnly
            aria-hidden="true"
            style={{
              height: 'auto',
              minHeight: 'auto',
              maxHeight: 'none',
              resize: 'none'
            }}
          />
        )}
        
        <textarea
          className={baseClasses}
          ref={textareaRef}
          disabled={disabled}
          value={currentValue}
          maxLength={maxLength}
          rows={autoSize ? undefined : rows}
          style={{
            ...(autoSize && textareaHeight ? { height: textareaHeight } : {}),
            ...styles?.textarea
          }}
          onChange={handleChange}
          onKeyDown={handleKeyDown}
          {...props}
        />
        
        {hasFooter && (
          <div 
            className="flex justify-between items-center mt-1 px-1"
            style={styles?.count}
          >
            <div className="flex-1">
              {renderCount()}
            </div>
            {showClearIcon && (
              <button
                type="button"
                onClick={handleClear}
                className="flex items-center justify-center hover:text-gray-600 transition-colors ml-2"
                style={{ fontSize: '12px' }}
              >
                {typeof allowClear === 'object' && allowClear.clearIcon ? 
                  allowClear.clearIcon : 
                  <X size={12} />
                }
              </button>
            )}
          </div>
        )}
      </div>
    )
  }
)

Textarea.displayName = "Textarea"

export { Textarea }
export default Textarea