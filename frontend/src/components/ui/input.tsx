import * as React from "react"
import { Input as AntdInput } from 'antd'
import type { InputProps as AntdInputProps, InputRef } from 'antd'
import { cn } from "@/lib/utils"

export interface InputProps extends Omit<AntdInputProps, 'onChange'> {
  // 保持原有的自定义属性
  variant?: 'outlined' | 'borderless' | 'filled' | 'underlined'
  onChange?: (e: React.ChangeEvent<HTMLInputElement>) => void
  onValueChange?: (value: string) => void // 向后兼容
}

export interface InputPasswordProps extends InputProps {
  iconRender?: (visible: boolean) => React.ReactNode
  visibilityToggle?: boolean | {
    visible?: boolean
    onVisibleChange?: (visible: boolean) => void
  }
}

const Input = React.forwardRef<InputRef, InputProps>(
  ({ 
    className,
    size = "middle",
    variant = "outlined",
    onChange,
    onValueChange,
    ...props 
  }, ref) => {
    
    const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
      onChange?.(e)
      onValueChange?.(e.target.value) // 向后兼容
    }
    
    // 根据variant设置样式
    const getVariantStyle = () => {
      switch (variant) {
        case 'borderless':
          return { border: 'none', boxShadow: 'none' }
        case 'filled':
          return { backgroundColor: '#f5f5f5', border: '1px solid transparent' }
        case 'underlined':
          return { 
            border: 'none', 
            borderBottom: '1px solid #d9d9d9',
            borderRadius: 0,
            boxShadow: 'none'
          }
        default: // outlined
          return {}
      }
    }
    
    return (
      <AntdInput
        ref={ref}
        size={size}
        className={cn(className)}
        style={{
          ...getVariantStyle(),
          ...props.style
        }}
        onChange={handleChange}
        {...props}
      />
    )
  }
)

Input.displayName = "Input"

// Input.Password 组件
const InputPassword = React.forwardRef<InputRef, InputPasswordProps>(
  ({ 
    className,
    size = "middle",
    variant = "outlined",
    onChange,
    onValueChange,
    iconRender,
    visibilityToggle = true,
    ...props 
  }, ref) => {
    
    const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
      onChange?.(e)
      onValueChange?.(e.target.value) // 向后兼容
    }
    
    // 根据variant设置样式
    const getVariantStyle = () => {
      switch (variant) {
        case 'borderless':
          return { border: 'none', boxShadow: 'none' }
        case 'filled':
          return { backgroundColor: '#f5f5f5', border: '1px solid transparent' }
        case 'underlined':
          return { 
            border: 'none', 
            borderBottom: '1px solid #d9d9d9',
            borderRadius: 0,
            boxShadow: 'none'
          }
        default: // outlined
          return {}
      }
    }
    
    return (
      <AntdInput.Password
        ref={ref}
        size={size}
        className={cn(className)}
        style={{
          ...getVariantStyle(),
          ...props.style
        }}
        onChange={handleChange}
        iconRender={iconRender}
        visibilityToggle={visibilityToggle}
        {...props}
      />
    )
  }
)

InputPassword.displayName = "Input.Password"

// Input.TextArea 组件
const InputTextArea = React.forwardRef<any, any>(
  ({ 
    className,
    variant = "outlined",
    onChange,
    onValueChange,
    ...props 
  }, ref) => {
    
    const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
      onChange?.(e)
      onValueChange?.(e.target.value) // 向后兼容
    }
    
    // 根据variant设置样式
    const getVariantStyle = () => {
      switch (variant) {
        case 'borderless':
          return { border: 'none', boxShadow: 'none' }
        case 'filled':
          return { backgroundColor: '#f5f5f5', border: '1px solid transparent' }
        case 'underlined':
          return { 
            border: 'none', 
            borderBottom: '1px solid #d9d9d9',
            borderRadius: 0,
            boxShadow: 'none'
          }
        default: // outlined
          return {}
      }
    }
    
    return (
      <AntdInput.TextArea
        ref={ref}
        className={cn(className)}
        style={{
          ...getVariantStyle(),
          ...props.style
        }}
        onChange={handleChange}
        {...props}
      />
    )
  }
)

InputTextArea.displayName = "Input.TextArea"

// 复合组件
const CompoundInput = Input as typeof Input & {
  Password: typeof InputPassword
  TextArea: typeof InputTextArea
}

CompoundInput.Password = InputPassword
CompoundInput.TextArea = InputTextArea

export { CompoundInput as Input }
export default CompoundInput