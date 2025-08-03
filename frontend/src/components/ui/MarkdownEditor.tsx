import React, { useState, useRef, useEffect, forwardRef, useImperativeHandle } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Components } from 'react-markdown';
import { Eye, Edit3, Copy, Trash2 } from 'lucide-react';
import { cn } from '@/lib/utils';
import { message } from '@/components/ui';

// 参考 Ant Design 的 API 设计模式
interface MarkdownEditorProps {
  // 基础属性 - 参考 Input 组件
  value?: string;
  defaultValue?: string;
  onChange?: (value: string) => void;
  onBlur?: (e: React.FocusEvent<HTMLTextAreaElement>) => void;
  onFocus?: (e: React.FocusEvent<HTMLTextAreaElement>) => void;
  onPressEnter?: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  
  // 状态属性 - 参考 Input 组件
  disabled?: boolean;
  readOnly?: boolean;
  
  // 样式属性 - 参考 Input 组件
  size?: 'small' | 'middle' | 'large';
  variant?: 'outlined' | 'borderless' | 'filled';
  status?: 'error' | 'warning';
  
  // 布局属性 - 参考 TextArea 组件
  rows?: number;
  minRows?: number;
  maxRows?: number;
  autoSize?: boolean | { minRows?: number; maxRows?: number };
  
  // 占位符和提示 - 参考 Input 组件
  placeholder?: string;
  
  // Markdown 特有属性
  mode?: 'edit' | 'preview' | 'split'; // 编辑模式、预览模式、分屏模式
  defaultMode?: 'edit' | 'preview' | 'split';
  showModeToggle?: boolean; // 是否显示模式切换按钮
  showToolbar?: boolean; // 是否显示工具栏
  previewHeight?: string | number; // 预览区域高度
  
  // 功能属性
  allowCopy?: boolean; // 是否允许复制
  allowClear?: boolean; // 是否允许清空
  
  // 样式定制 - 参考 Input 组件
  className?: string;
  style?: React.CSSProperties;
  
  // 回调函数
  onModeChange?: (mode: 'edit' | 'preview' | 'split') => void;
  onCopy?: () => void;
  onClear?: () => void;
}

// 组件实例方法 - 参考 Input 组件
interface MarkdownEditorRef {
  focus: () => void;
  blur: () => void;
  select: () => void;
  setSelectionRange: (start: number, end: number) => void;
  getValue: () => string;
  setValue: (value: string) => void;
  getMode: () => 'edit' | 'preview' | 'split';
  setMode: (mode: 'edit' | 'preview' | 'split') => void;
}

const MarkdownEditor = forwardRef<MarkdownEditorRef, MarkdownEditorProps>((
  {
    value,
    defaultValue = '',
    onChange,
    onBlur,
    onFocus,
    onPressEnter,
    disabled = false,
    readOnly = false,
    size = 'middle',
    variant = 'outlined',
    status,
    rows = 6,
    minRows,
    maxRows,
    autoSize = false,
    placeholder = '请输入 Markdown 内容...',
    mode: controlledMode,
    defaultMode = 'edit',
    showModeToggle = true,
    showToolbar = true,
    previewHeight = 'auto',
    allowCopy = true,
    allowClear = true,
    className,
    style,
    onModeChange,
    onCopy,
    onClear,
  },
  ref
) => {
  // 内部状态管理
  const [internalValue, setInternalValue] = useState(defaultValue);
  const [internalMode, setInternalMode] = useState(defaultMode);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const previewRef = useRef<HTMLDivElement>(null);
  
  // 受控/非受控模式处理
  const isControlled = value !== undefined;
  const currentValue = isControlled ? value : internalValue;
  const currentMode = controlledMode !== undefined ? controlledMode : internalMode;
  
  // 暴露组件方法
  useImperativeHandle(ref, () => ({
    focus: () => textareaRef.current?.focus(),
    blur: () => textareaRef.current?.blur(),
    select: () => textareaRef.current?.select(),
    setSelectionRange: (start: number, end: number) => {
      textareaRef.current?.setSelectionRange(start, end);
    },
    getValue: () => currentValue,
    setValue: (newValue: string) => {
      if (!isControlled) {
        setInternalValue(newValue);
      }
      onChange?.(newValue);
    },
    getMode: () => currentMode,
    setMode: (newMode: 'edit' | 'preview' | 'split') => {
      if (controlledMode === undefined) {
        setInternalMode(newMode);
      }
      onModeChange?.(newMode);
    },
  }));
  
  // 处理值变化
  const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const newValue = e.target.value;
    if (!isControlled) {
      setInternalValue(newValue);
    }
    onChange?.(newValue);
  };
  
  // 处理模式切换
  const handleModeChange = (newMode: 'edit' | 'preview' | 'split') => {
    if (controlledMode === undefined) {
      setInternalMode(newMode);
    }
    onModeChange?.(newMode);
  };
  
  // 处理复制
  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(currentValue);
      message.success('内容已复制到剪贴板');
      onCopy?.();
    } catch (error) {
      message.error('复制失败');
    }
  };
  
  // 处理清空
  const handleClear = () => {
    const newValue = '';
    if (!isControlled) {
      setInternalValue(newValue);
    }
    onChange?.(newValue);
    onClear?.();
  };
  
  // 处理按键事件
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      onPressEnter?.(e);
    }
  };
  
  // 获取尺寸样式
  const getSizeStyles = () => {
    switch (size) {
      case 'small':
        return 'text-sm px-2 py-1';
      case 'large':
        return 'text-lg px-4 py-3';
      default:
        return 'text-base px-3 py-2';
    }
  };
  
  // 获取变体样式
  const getVariantStyles = () => {
    const baseStyles = 'transition-all duration-200';
    
    switch (variant) {
      case 'borderless':
        return `${baseStyles} border-0 bg-transparent focus:bg-gray-50`;
      case 'filled':
        return `${baseStyles} border-0 bg-gray-50 focus:bg-white focus:ring-2 focus:ring-blue-500/20`;
      default:
        return `${baseStyles} border border-gray-300 bg-white focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20`;
    }
  };
  
  // 获取状态样式
  const getStatusStyles = () => {
    switch (status) {
      case 'error':
        return 'border-red-500 focus:border-red-500 focus:ring-red-500/20';
      case 'warning':
        return 'border-yellow-500 focus:border-yellow-500 focus:ring-yellow-500/20';
      default:
        return '';
    }
  };
  
  // Markdown 渲染组件配置
  const markdownComponents: Components = {
    h1: ({ children }) => <h1 className="text-2xl font-bold text-gray-900 mb-4 border-b border-gray-200 pb-2">{children}</h1>,
    h2: ({ children }) => <h2 className="text-xl font-semibold text-gray-800 mb-3 mt-6">{children}</h2>,
    h3: ({ children }) => <h3 className="text-lg font-medium text-gray-800 mb-2 mt-4">{children}</h3>,
    h4: ({ children }) => <h4 className="text-base font-medium text-gray-700 mb-2 mt-3">{children}</h4>,
    p: ({ children }) => <p className="mb-3 leading-relaxed text-gray-700">{children}</p>,
    ul: ({ children }) => <ul className="list-disc list-inside mb-3 space-y-1">{children}</ul>,
    ol: ({ children }) => <ol className="list-decimal list-inside mb-3 space-y-1">{children}</ol>,
    li: ({ children }) => <li className="text-gray-700">{children}</li>,
    code: ({ children, className }) => {
      const isInline = !className;
      if (isInline) {
        return <code className="bg-gray-100 text-gray-800 px-1 py-0.5 rounded text-sm font-mono">{children}</code>;
      }
      return <code className="block bg-gray-50 p-3 rounded-md text-sm font-mono overflow-x-auto">{children}</code>;
    },
    blockquote: ({ children }) => (
      <blockquote className="border-l-4 border-blue-500 pl-4 py-2 mb-3 bg-blue-50 text-gray-700 italic">
        {children}
      </blockquote>
    ),
    table: ({ children }) => (
      <div className="overflow-x-auto mb-3">
        <table className="min-w-full border border-gray-200 rounded-md">{children}</table>
      </div>
    ),
    thead: ({ children }) => <thead className="bg-gray-50">{children}</thead>,
    th: ({ children }) => <th className="border border-gray-200 px-3 py-2 text-left text-xs font-medium text-gray-700 uppercase">{children}</th>,
    td: ({ children }) => <td className="border border-gray-200 px-3 py-2 text-sm text-gray-700">{children}</td>,
    hr: () => <hr className="my-6 border-gray-200" />,
    strong: ({ children }) => <strong className="font-semibold text-gray-900">{children}</strong>,
    em: ({ children }) => <em className="italic text-gray-700">{children}</em>,
  };
  
  return (
    <div className={cn('markdown-editor', className)} style={style}>
      {/* 工具栏 */}
      {showToolbar && (
        <div className="flex items-center justify-between mb-2 p-2 bg-gray-50 rounded-t-md border border-b-0 border-gray-300">
          {/* 模式切换按钮 */}
          {showModeToggle && (
            <div className="flex items-center space-x-1">
              <button
                type="button"
                onClick={() => handleModeChange('edit')}
                className={cn(
                  'flex items-center space-x-1 px-2 py-1 rounded text-sm transition-colors',
                  currentMode === 'edit'
                    ? 'bg-blue-100 text-blue-700'
                    : 'text-gray-600 hover:bg-gray-100'
                )}
                disabled={disabled}
              >
                <Edit3 className="w-4 h-4" />
                <span>编辑</span>
              </button>
              <button
                type="button"
                onClick={() => handleModeChange('preview')}
                className={cn(
                  'flex items-center space-x-1 px-2 py-1 rounded text-sm transition-colors',
                  currentMode === 'preview'
                    ? 'bg-blue-100 text-blue-700'
                    : 'text-gray-600 hover:bg-gray-100'
                )}
                disabled={disabled}
              >
                <Eye className="w-4 h-4" />
                <span>预览</span>
              </button>
              <button
                type="button"
                onClick={() => handleModeChange('split')}
                className={cn(
                  'flex items-center space-x-1 px-2 py-1 rounded text-sm transition-colors',
                  currentMode === 'split'
                    ? 'bg-blue-100 text-blue-700'
                    : 'text-gray-600 hover:bg-gray-100'
                )}
                disabled={disabled}
              >
                <span>分屏</span>
              </button>
            </div>
          )}
          
          {/* 操作按钮 */}
          <div className="flex items-center space-x-1">
            {allowCopy && (
              <button
                type="button"
                onClick={handleCopy}
                className="flex items-center space-x-1 px-2 py-1 rounded text-sm text-gray-600 hover:bg-gray-100 transition-colors"
                disabled={disabled || !currentValue}
                title="复制内容"
              >
                <Copy className="w-4 h-4" />
              </button>
            )}
            {allowClear && (
              <button
                type="button"
                onClick={handleClear}
                className="flex items-center space-x-1 px-2 py-1 rounded text-sm text-gray-600 hover:bg-gray-100 transition-colors"
                disabled={disabled || readOnly || !currentValue}
                title="清空内容"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      )}
      
      {/* 内容区域 */}
      <div className={cn(
        'markdown-editor-content',
        currentMode === 'split' ? 'grid grid-cols-2 gap-2' : ''
      )}>
        {/* 编辑区域 */}
        {(currentMode === 'edit' || currentMode === 'split') && (
          <div className="markdown-editor-input">
            <textarea
              ref={textareaRef}
              value={currentValue}
              onChange={handleChange}
              onBlur={onBlur}
              onFocus={onFocus}
              onKeyDown={handleKeyDown}
              disabled={disabled}
              readOnly={readOnly}
              placeholder={placeholder}
              rows={rows}
              className={cn(
                'w-full resize-none rounded-md outline-none',
                getSizeStyles(),
                getVariantStyles(),
                getStatusStyles(),
                disabled && 'cursor-not-allowed opacity-50',
                readOnly && 'cursor-default'
              )}
              style={{
                minHeight: autoSize && minRows ? `${minRows * 1.5}em` : undefined,
                maxHeight: autoSize && maxRows ? `${maxRows * 1.5}em` : undefined,
              }}
            />
          </div>
        )}
        
        {/* 预览区域 */}
        {(currentMode === 'preview' || currentMode === 'split') && (
          <div
            ref={previewRef}
            className={cn(
              'markdown-editor-preview overflow-y-auto rounded-md border border-gray-300 bg-white',
              getSizeStyles()
            )}
            style={{
              height: typeof previewHeight === 'number' ? `${previewHeight}px` : previewHeight,
              minHeight: rows ? `${rows * 1.5}em` : '150px',
            }}
          >
            {currentValue ? (
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={markdownComponents}
              >
                {currentValue}
              </ReactMarkdown>
            ) : (
              <div className="text-gray-400 italic">暂无内容</div>
            )}
          </div>
        )}
      </div>
    </div>
  );
});

MarkdownEditor.displayName = 'MarkdownEditor';

export default MarkdownEditor;
export type { MarkdownEditorProps, MarkdownEditorRef };