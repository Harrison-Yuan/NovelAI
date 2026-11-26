import * as React from "react"
import * as SelectPrimitive from "@radix-ui/react-select"
import { Check, ChevronDown, X, Loader2 } from "lucide-react"
import { cn } from "@/lib/utils"

// Option interface for Ant Design Select
export interface SelectOption {
  label: React.ReactNode
  value: string | number
  disabled?: boolean
  key?: string | number
  className?: string
  style?: React.CSSProperties
  title?: string
  [key: string]: any
}

// Ant Design Select API
export interface SelectProps {
  // Core props
  allowClear?: boolean | { clearIcon?: React.ReactNode }
  autoClearSearchValue?: boolean
  autoFocus?: boolean
  defaultActiveFirstOption?: boolean
  defaultOpen?: boolean
  defaultValue?: string | number | Array<string | number>
  disabled?: boolean
  loading?: boolean
  mode?: 'multiple' | 'tags'
  open?: boolean
  placeholder?: React.ReactNode
  size?: 'large' | 'middle' | 'small'
  status?: 'error' | 'warning'
  value?: string | number | Array<string | number>
  variant?: 'outlined' | 'borderless' | 'filled' | 'underlined'
  
  // Dropdown props
  popupClassName?: string
  popupMatchSelectWidth?: boolean | number
  popupRender?: (originNode: React.ReactNode) => React.ReactNode
  getPopupContainer?: (triggerNode: Element) => HTMLElement
  listHeight?: number
  placement?: 'bottomLeft' | 'bottomRight' | 'topLeft' | 'topRight'
  
  // Options props
  options?: SelectOption[]
  fieldNames?: { label?: string; value?: string; options?: string }
  filterOption?: boolean | ((input: string, option: SelectOption) => boolean)
  filterSort?: (optionA: SelectOption, optionB: SelectOption, info: { searchValue: string }) => number
  labelInValue?: boolean
  notFoundContent?: React.ReactNode
  optionFilterProp?: string
  optionLabelProp?: string
  optionRender?: (option: SelectOption, info: { index: number }) => React.ReactNode
  
  // Search props
  showSearch?: boolean
  searchValue?: string
  
  // Multiple/Tags props
  maxCount?: number
  maxTagCount?: number | 'responsive'
  maxTagPlaceholder?: React.ReactNode | ((omittedValues: (string | number)[]) => React.ReactNode)
  maxTagTextLength?: number
  tagRender?: (props: {
    label: React.ReactNode
    value: string | number
    disabled: boolean
    onClose: (event?: React.MouseEvent) => void
    closable: boolean
  }) => React.ReactNode
  tokenSeparators?: string[]
  
  // Icons
  clearIcon?: React.ReactNode
  removeIcon?: React.ReactNode
  suffixIcon?: React.ReactNode
  prefix?: React.ReactNode
  
  // Semantic props
  classNames?: Record<string, string>
  styles?: Record<string, React.CSSProperties>
  
  // Deprecated props (kept for compatibility)
  bordered?: boolean
  dropdownClassName?: string
  dropdownRender?: (originNode: React.ReactNode) => React.ReactNode
  dropdownStyle?: React.CSSProperties
  showArrow?: boolean
  
  // Events
  onBlur?: (event: React.FocusEvent) => void
  onChange?: (value: any, option: SelectOption | SelectOption[]) => void
  onClear?: () => void
  onDeselect?: (value: string | number, option: SelectOption) => void
  onDropdownVisibleChange?: (open: boolean) => void // deprecated, use onOpenChange
  onOpenChange?: (open: boolean) => void
  onFocus?: (event: React.FocusEvent) => void
  onInputKeyDown?: (event: React.KeyboardEvent) => void
  onPopupScroll?: (event: React.UIEvent) => void
  onSearch?: (value: string) => void
  onSelect?: (value: string | number, option: SelectOption) => void
  
  // Additional compatibility props
  className?: string
  style?: React.CSSProperties
  children?: React.ReactNode
  onValueChange?: (value: any) => void // 向后兼容
}

const Select = React.forwardRef<
  React.ElementRef<typeof SelectPrimitive.Root>,
  SelectProps
>(({
  className,
  children,
  options = [],
  placeholder = "Please select",
  size = 'middle',
  variant = 'outlined',
  disabled = false,
  allowClear = false,
  showSearch = false,
  loading = false,
  mode,
  value,
  defaultValue,
  open,
  defaultOpen,
  status,
  notFoundContent = 'No data',
  maxTagCount,
  maxTagPlaceholder,
  showArrow = true,
  bordered = true, // deprecated
  prefix,
  suffixIcon,
  clearIcon,
  removeIcon,
  autoClearSearchValue = true,
  filterOption = true,
  labelInValue = false,
  onChange,
  onValueChange, // 向后兼容
  onOpenChange,
  onDropdownVisibleChange, // deprecated
  onSearch,
  onClear,
  onSelect,
  onDeselect,
  onFocus,
  onBlur,
  popupClassName,
  dropdownClassName, // deprecated
  classNames,
  styles,
  ...props
}, ref) => {
  const [internalValue, setInternalValue] = React.useState<string | number | Array<string | number>>(
    value !== undefined ? value : defaultValue || (mode ? [] : '')
  )
  const [searchValue, setSearchValue] = React.useState('')
  const [isOpen, setIsOpen] = React.useState(open || defaultOpen || false)
  const [filteredOptions, setFilteredOptions] = React.useState(options)
  
  const currentValue = value !== undefined ? value : internalValue
  const isMultiple = mode === 'multiple' || mode === 'tags'
  
  // 同步外部value变化到内部状态
  React.useEffect(() => {
    if (value !== undefined) {
      setInternalValue(value)
    }
  }, [value])
  
  // 尺寸样式 - Ant Design标准
  const sizeClasses = {
    small: "h-6 px-2 text-xs min-h-6", // 24px
    middle: "h-8 px-3 text-sm min-h-8", // 32px
    large: "h-10 px-3 text-base min-h-10" // 40px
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
    error: "border-red-500 focus-within:border-red-500 focus-within:shadow-sm focus-within:shadow-red-200",
    warning: "border-orange-400 focus-within:border-orange-400 focus-within:shadow-sm focus-within:shadow-orange-200"
  }
  
  const triggerClasses = cn(
    "flex w-full items-center justify-between transition-all duration-200 cursor-pointer",
    "text-gray-900 placeholder:text-gray-400",
    "hover:border-blue-400",
    "focus-within:border-blue-500 focus-within:shadow-sm focus-within:shadow-blue-200",
    variant !== 'borderless' && variantClasses[variant],
    sizeClasses[size],
    disabled && "cursor-not-allowed opacity-50 bg-gray-50 hover:border-gray-300",
    status && statusClasses[status],
    className
  )
  
  // 过滤选项
  React.useEffect(() => {
    if (!showSearch || !searchValue) {
      setFilteredOptions(options)
      return
    }
    
    const filtered = options.filter(option => {
      if (typeof filterOption === 'function') {
        return filterOption(searchValue, option)
      }
      if (filterOption === false) {
        return true
      }
      // 默认按label过滤
      const label = String(option.label || option.value || '').toLowerCase()
      return label.includes(searchValue.toLowerCase())
    })
    
    setFilteredOptions(filtered)
  }, [searchValue, options, filterOption, showSearch])
  
  // 处理值变化
  const handleValueChange = (newValue: string | number) => {
    let finalValue: any
    let selectedOption: SelectOption | SelectOption[]
    
    if (isMultiple) {
      const currentArray = Array.isArray(currentValue) ? currentValue : []
      if (currentArray.includes(newValue)) {
        // 移除值
        finalValue = currentArray.filter(v => v !== newValue)
        selectedOption = options.filter(opt => finalValue.includes(opt.value))
        onDeselect?.(newValue, options.find(opt => opt.value === newValue)!)
      } else {
        // 添加值
        finalValue = [...currentArray, newValue]
        selectedOption = options.filter(opt => finalValue.includes(opt.value))
        onSelect?.(newValue, options.find(opt => opt.value === newValue)!)
      }
    } else {
      finalValue = newValue
      selectedOption = options.find(opt => opt.value === newValue) || { label: newValue, value: newValue }
      setIsOpen(false)
      onSelect?.(newValue, selectedOption as SelectOption)
    }
    
    if (value === undefined) {
      setInternalValue(finalValue)
    }
    
    // 处理labelInValue
    let changeValue = finalValue
    if (labelInValue) {
      if (isMultiple) {
        changeValue = (selectedOption as SelectOption[]).map(opt => ({
          value: opt.value,
          label: opt.label
        }))
      } else {
        const opt = selectedOption as SelectOption
        changeValue = { value: opt.value, label: opt.label }
      }
    }
    
    onChange?.(changeValue, selectedOption)
    onValueChange?.(changeValue) // 向后兼容
    
    // 多选时清除搜索
    if (isMultiple && autoClearSearchValue) {
      setSearchValue('')
    }
  }
  
  // 处理清除
  const handleClear = (e: React.MouseEvent) => {
    e.stopPropagation()
    const emptyValue = isMultiple ? [] : ''
    
    if (value === undefined) {
      setInternalValue(emptyValue)
    }
    
    onChange?.(emptyValue, isMultiple ? [] : null as any)
    onValueChange?.(emptyValue) // 向后兼容
    onClear?.()
    setSearchValue('')
  }
  
  // 处理搜索
  const handleSearch = (searchText: string) => {
    setSearchValue(searchText)
    onSearch?.(searchText)
  }
  
  // 处理打开状态变化
  const handleOpenChange = (newOpen: boolean) => {
    if (open === undefined) {
      setIsOpen(newOpen)
    }
    onOpenChange?.(newOpen)
    onDropdownVisibleChange?.(newOpen) // deprecated compatibility
  }
  
  // 获取显示值
  const getDisplayValue = () => {
    if (isMultiple) {
      const values = Array.isArray(currentValue) ? currentValue : []
      return values.map(val => {
        const option = options.find(opt => opt.value === val)
        return option?.label || val
      })
    } else {
      if (!currentValue && currentValue !== 0) return placeholder
      const option = options.find(opt => opt.value === currentValue)
      return option?.label || currentValue
    }
  }
  
  // 渲染标签
  const renderTags = () => {
    if (!isMultiple) return null
    
    const values = Array.isArray(currentValue) ? currentValue : []
    if (values.length === 0) return placeholder
    
    const displayValues = values.slice(0, maxTagCount === 'responsive' ? values.length : maxTagCount)
    const omittedCount = values.length - displayValues.length
    
    return (
      <div className="flex flex-wrap gap-1">
        {displayValues.map((val) => {
          const option = options.find(opt => opt.value === val)
          return (
            <span
              key={val}
              className="inline-flex items-center px-2 py-0.5 text-xs bg-blue-50 text-blue-700 rounded border"
            >
              {option?.label || val}
              {!disabled && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation()
                    handleValueChange(val)
                  }}
                  className="ml-1 hover:text-blue-900"
                >
                  {removeIcon || <X size={12} />}
                </button>
              )}
            </span>
          )
        })}
        {omittedCount > 0 && (
          <span className="inline-flex items-center px-2 py-0.5 text-xs text-gray-500">
            {typeof maxTagPlaceholder === 'function' 
              ? maxTagPlaceholder(values.slice(displayValues.length))
              : maxTagPlaceholder || `+${omittedCount}`
            }
          </span>
        )}
      </div>
    )
  }
  
  const showClearIcon = allowClear && currentValue && (
    isMultiple ? Array.isArray(currentValue) && currentValue.length > 0 : currentValue !== ''
  ) && !disabled
  
  const actualSuffixIcon = loading ? <Loader2 size={14} className="animate-spin" /> : 
    (suffixIcon || (showArrow !== false ? <ChevronDown size={14} /> : null))
  
  return (
    <SelectPrimitive.Root
      open={open !== undefined ? open : isOpen}
      onOpenChange={handleOpenChange}
      value={isMultiple ? undefined : String(currentValue || '')}
      onValueChange={isMultiple ? undefined : (val) => handleValueChange(val)}
      disabled={disabled}
      {...props}
    >
      <SelectPrimitive.Trigger
        ref={ref}
        className={triggerClasses}
        style={styles?.selector}
      >
        <div className="flex items-center flex-1 min-w-0">
          {prefix && (
            <span className="flex items-center text-gray-400 mr-2">
              {prefix}
            </span>
          )}
          
          <div className="flex-1 min-w-0">
            {showSearch && isOpen ? (
              <input
                type="text"
                value={searchValue}
                onChange={(e) => handleSearch(e.target.value)}
                className="w-full bg-transparent border-none outline-none text-gray-900 placeholder:text-gray-400"
                placeholder={!currentValue ? String(placeholder) : ''}
                autoFocus
                onClick={(e) => e.stopPropagation()}
              />
            ) : (
              <span className={cn(
                "block truncate text-left",
                (!currentValue || (isMultiple && Array.isArray(currentValue) && currentValue.length === 0)) && "text-gray-400"
              )}>
                {isMultiple ? renderTags() : getDisplayValue()}
              </span>
            )}
          </div>
        </div>
        
        <div className="flex items-center space-x-1">
          {showClearIcon && (
            <button
              type="button"
              onClick={handleClear}
              className="flex items-center justify-center hover:text-gray-600 transition-colors"
            >
              {typeof allowClear === 'object' && allowClear.clearIcon ? 
                allowClear.clearIcon : 
                <X size={12} />
              }
            </button>
          )}
          {actualSuffixIcon && (
            <span className="flex items-center text-gray-400">
              {actualSuffixIcon}
            </span>
          )}
        </div>
      </SelectPrimitive.Trigger>

      <SelectPrimitive.Portal>
        <SelectPrimitive.Content
          className={cn(
            "relative z-50 max-h-96 min-w-[8rem] overflow-hidden rounded-md border bg-white text-gray-900 shadow-md",
            "data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2",
            popupClassName || dropdownClassName,
            classNames?.popup
          )}
          position="popper"
          sideOffset={4}
          style={{ 
            minWidth: 'var(--radix-select-trigger-width)',
            ...styles?.popup
          }}
        >
          <SelectPrimitive.Viewport className="p-1">
            {filteredOptions.length === 0 ? (
              <div className="py-2 px-3 text-sm text-gray-500 text-center">
                {notFoundContent}
              </div>
            ) : (
              filteredOptions.map((option) => (
                <SelectPrimitive.Item
                  key={option.key || option.value}
                  value={String(option.value)}
                  disabled={option.disabled}
                  className={cn(
                    "relative flex w-full cursor-default select-none items-center rounded-sm py-1.5 px-2 text-sm outline-none",
                    "focus:bg-blue-50 focus:text-blue-900 data-[disabled]:pointer-events-none data-[disabled]:opacity-50",
                    isMultiple && Array.isArray(currentValue) && currentValue.includes(option.value) && "bg-blue-50 text-blue-900",
                    option.className
                  )}
                  style={option.style}
                  onSelect={(e) => {
                    if (isMultiple) {
                      e.preventDefault()
                      handleValueChange(option.value)
                    }
                  }}
                >
                  <span className="flex-1">{option.label}</span>
                  {!isMultiple && String(currentValue) === String(option.value) && (
                    <span className="flex h-3.5 w-3.5 items-center justify-center">
                      <Check size={12} />
                    </span>
                  )}
                  {isMultiple && Array.isArray(currentValue) && currentValue.includes(option.value) && (
                    <span className="flex h-3.5 w-3.5 items-center justify-center">
                      <Check size={12} />
                    </span>
                  )}
                </SelectPrimitive.Item>
              ))
            )}
          </SelectPrimitive.Viewport>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  )
})

Select.displayName = "Select"

export { Select }
export default Select