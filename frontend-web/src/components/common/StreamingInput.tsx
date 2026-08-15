import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Input } from '@/components/ui/input';
import type { InputRef } from 'antd';
import { message } from '@/components/ui';
import { Zap, Settings, FileText } from 'lucide-react';
import { PromptTemplateEditor } from '@/components/common';
import { getPromptTemplateByCallType } from '@/api/deepseek';
import { StreamingDataProcessor, StreamingCallbacks } from '@/utils/streamingUtils';

import MarkdownEditor, { type MarkdownEditorRef } from '@/components/ui/MarkdownEditor';

interface StreamingInputProps {
  // 基础属性
  label: string;
  placeholder: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  required?: boolean;
  description?: string;
  
  // 输入框类型
  inputType?: 'input' | 'textarea';
  rows?: number; // textarea的行数
  
  // Markdown支持
  supportMarkdown?: boolean; // 是否支持markdown
  showMarkdownToggle?: boolean; // 是否显示Markdown切换按钮，默认隐藏
  defaultViewMode?: 'edit' | 'preview' | 'split'; // 默认视图模式
  showModeToggle?: boolean; // 是否显示模式切换按钮
  markdownPreviewHeight?: string | number; // markdown预览区域高度
  
  // 流式生成相关
  generateFunction: (callbacks: StreamingCallbacks) => Promise<void>;
  
  // 生成条件检查
  canGenerate?: boolean;
  generateDisabledMessage?: string;
  
  // 提示词模板相关
  promptTemplateCallType?: string;
  promptTemplateTitle?: string;
  
  // 样式相关
  className?: string;
  inputClassName?: string;
}

const StreamingInput: React.FC<StreamingInputProps> = ({
  label,
  placeholder,
  value,
  onChange,
  disabled = false,
  required = false,
  description,
  inputType = 'input',
  rows = 4,
  supportMarkdown = false,
  showMarkdownToggle = false,
  defaultViewMode = 'edit',
  showModeToggle = true,
  markdownPreviewHeight = 400,
  generateFunction,
  canGenerate = true,
  generateDisabledMessage = '请先完成前置条件',
  promptTemplateCallType,
  promptTemplateTitle,
  className = '',
  inputClassName = ''
}) => {
  // 流式生成状态
  const [generating, setGenerating] = useState(false);
  const [streamingContent, setStreamingContent] = useState('');
  
  // 使用ref跟踪生成状态，避免在生成过程中被重新渲染影响
  const generatingRef = useRef(false);
  useEffect(() => {
    generatingRef.current = generating;
  }, [generating]);
  
  // 提示词模板状态
  const [showTemplateEditor, setShowTemplateEditor] = useState(false);
  const [templateCache, setTemplateCache] = useState<any>(null);
  
  // Markdown模式状态（用于动态切换）
  const [isMarkdownMode, setIsMarkdownMode] = useState(supportMarkdown);
  
  // Markdown编辑器引用
  const markdownEditorRef = useRef<MarkdownEditorRef>(null);
  
  // 输入框引用，用于光标控制
  const inputRef = useRef<InputRef>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  
  // 使用useRef保存onChange回调，避免在流式生成过程中因为props变化导致重新渲染
  const onChangeRef = useRef(onChange);
  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);
  
  // 使用useRef保存generateFunction，避免在流式生成过程中因为props变化导致重新渲染
  const generateFunctionRef = useRef(generateFunction);
  useEffect(() => {
    generateFunctionRef.current = generateFunction;
  }, [generateFunction]);
  
  // 加载提示词模板（点击编辑按钮时触发）
  const loadTemplate = async () => {
    if (promptTemplateCallType && !templateCache) {
      try {
        const template = await getPromptTemplateByCallType(promptTemplateCallType);
        setTemplateCache(template);
      } catch (error) {
        console.error('加载提示词模板失败:', error);
      }
    }
  };
  
  // 防抖的滚动到光标位置
  const scrollToEndRef = useRef<NodeJS.Timeout | null>(null);
  
  const scrollToEnd = () => {
    if (inputType === 'textarea' && textareaRef.current) {
      const textarea = textareaRef.current;
      const length = textarea.value.length;
      textarea.setSelectionRange(length, length);
      textarea.scrollTop = textarea.scrollHeight;
      // 移除focus()调用，避免多个组件同时生成时的焦点冲突
    } else if (inputRef.current?.input) {
      const input = inputRef.current.input;
      const length = input.value.length;
      input.setSelectionRange(length, length);
      input.scrollLeft = input.scrollWidth;
      // 移除focus()调用，避免多个组件同时生成时的焦点冲突
    }
  };
  
  // 当流式内容更新时，使用防抖机制自动滚动到最后
  useEffect(() => {
    if (generating && streamingContent) {
      // 清除之前的定时器
      if (scrollToEndRef.current) {
        clearTimeout(scrollToEndRef.current);
      }
      
      // 设置防抖延迟，减少频繁的DOM操作
      scrollToEndRef.current = setTimeout(() => {
        scrollToEnd();
      }, 100); // 100ms防抖延迟
    }
    
    // 清理函数
    return () => {
      if (scrollToEndRef.current) {
        clearTimeout(scrollToEndRef.current);
      }
    };
  }, [streamingContent, generating, inputType]);
  
  // 组件卸载时清理定时器
  useEffect(() => {
    return () => {
      if (scrollToEndRef.current) {
        clearTimeout(scrollToEndRef.current);
      }
    };
  }, []);
  
  // 生成内容 - 使用useCallback避免不必要的重新渲染
  const handleGenerate = useCallback(async () => {
    if (!canGenerate) {
      message.warning(generateDisabledMessage);
      return;
    }
    
    // 防止重复生成
    if (generatingRef.current) {
      return;
    }
    
    setGenerating(true);
    setStreamingContent('');
    
    try {
      await generateFunctionRef.current({
        // onChunk - 实时更新内容
        onChunk: (chunk: string) => {
          setStreamingContent(prev => {
            const newContent = prev + chunk;
            // 在流式生成过程中不更新父组件，避免重新渲染干扰
            return newContent;
          });
        },
        // onComplete - 生成完成
        onComplete: (finalContent: string, tokensUsed?: number) => {
          // 先清理流式内容状态
          setStreamingContent('');
          setGenerating(false);
          
          // 立即更新父组件的值，确保生成的内容能够回显到输入框中
          onChangeRef.current(finalContent);
          
          const successMsg = tokensUsed 
            ? `${label}生成成功 (使用 ${tokensUsed} tokens)` 
            : `${label}生成成功`;
          message.success(successMsg);
        },
        // onError - 错误处理
        onError: (error: string) => {
          message.error(error || `生成${label}失败`);
          setStreamingContent('');
          setGenerating(false);
        }
      });
    } catch (error: any) {
      console.error(`生成${label}失败:`, error);
      message.error(error.message || `生成${label}失败`);
      setStreamingContent('');
      setGenerating(false);
    }
  }, [canGenerate, generateDisabledMessage, label]);
  
  // 处理输入变化
  const handleInputChange = (newValue: string) => {
    if (!generating) {
      onChange(newValue);
    }
  };
  
  // 强制重新渲染当streamingContent更新时
  useEffect(() => {
    if (generating && streamingContent) {
      // 强制组件重新渲染
      // 这里不需要做任何事情，useEffect的存在就足以触发重新渲染
    }
  }, [streamingContent, generating]);
  
  // 获取当前显示的值
  const displayValue = generating ? streamingContent : value;
  
  return (
    <div className={`space-y-2 ${className}`}>
      <div className="flex items-center justify-between mb-3">
        <label className="block text-base font-medium text-gray-900">
          {label}
          {required && <span className="text-red-500 ml-1">*</span>}
        </label>
      </div>
      
      {/* 根据是否支持Markdown选择不同的输入组件 */}
      {isMarkdownMode ? (
        <div className="relative">
          <MarkdownEditor
            ref={markdownEditorRef}
            value={displayValue}
            onChange={handleInputChange}
            disabled={disabled || generating}
            readOnly={generating}
            placeholder={placeholder}
            rows={rows}
            mode="preview"
            showModeToggle={false}
            showToolbar={false}
            allowCopy={true}
            allowClear={false}
            previewHeight={markdownPreviewHeight}
            className={`bg-white text-gray-900 ${inputClassName}`}
          />
          
          {/* 浮动的按钮 */}
          <div className="absolute top-3 right-3 flex items-center space-x-1 bg-white/90 backdrop-blur-sm rounded-lg p-1 shadow-sm z-10">
            {/* Markdown模式切换按钮 */}
            <button
              type="button"
              onClick={() => setIsMarkdownMode(!isMarkdownMode)}
              className="p-2 rounded-md transition-all duration-200 bg-blue-100 text-blue-600 shadow-sm"
              title="切换到普通模式"
            >
              <FileText className="w-4 h-4" />
            </button>
            
            {/* 提示词模板编辑按钮 */}
            {promptTemplateCallType && (
              <button
                type="button"
                onClick={async () => {
                  await loadTemplate();
                  setShowTemplateEditor(true);
                }}
                className="p-1 text-gray-500 hover:text-gray-600 transition-colors"
                title="编辑提示词模板"
              >
                <Settings className="w-4 h-4" />
              </button>
            )}
            
            {/* AI生成按钮 */}
            <button
              type="button"
              onClick={handleGenerate}
              disabled={generating || !canGenerate}
              className="p-1 text-blue-500 hover:text-blue-600 disabled:text-gray-400 disabled:cursor-not-allowed transition-colors"
              title={`AI生成${label}`}
            >
              {generating ? (
                <div className="animate-spin w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full"></div>
              ) : (
                <Zap className="w-4 h-4" />
              )}
            </button>
          </div>
        </div>
      ) : (
        <div className="relative">
          {inputType === 'textarea' ? (
            <textarea
              ref={textareaRef}
              placeholder={placeholder}
              value={displayValue}
              onChange={(e) => handleInputChange(e.target.value)}
              disabled={disabled}
              readOnly={generating}
              rows={rows}
              className={`w-full text-lg px-4 pr-20 py-3 rounded-xl border-2 border-gray-200 focus:border-blue-500 focus:ring-4 focus:ring-blue-500/20 transition-all duration-200 bg-white/80 backdrop-blur-sm resize-none text-gray-900 placeholder:text-gray-500 ${generating ? 'cursor-default' : ''} ${inputClassName}`}
            />
          ) : (
            <Input
              ref={inputRef}
              type="text"
              placeholder={placeholder}
              value={displayValue}
              onChange={(e) => handleInputChange(e.target.value)}
              disabled={disabled || generating}
              className={`text-lg px-4 pr-20 rounded-xl border-2 border-gray-200 focus:border-blue-500 focus:ring-4 focus:ring-blue-500/20 transition-all duration-200 bg-white/80 backdrop-blur-sm text-gray-900 placeholder:text-gray-500 ${inputClassName}`}
            />
          )}
          
          <div className={`absolute right-3 ${inputType === 'textarea' ? 'top-3' : 'top-1/2 transform -translate-y-1/2'} flex items-center space-x-1`}>
            {/* Markdown模式切换按钮 - 可配置显示/隐藏 */}
            {showMarkdownToggle && (
              <button
                type="button"
                onClick={() => setIsMarkdownMode(!isMarkdownMode)}
                className={`p-2 rounded-md transition-all duration-200 ${
                  isMarkdownMode 
                    ? 'bg-blue-100 text-blue-600 shadow-sm' 
                    : 'text-gray-500 hover:text-gray-600 hover:bg-gray-100'
                }`}
                title={isMarkdownMode ? '切换到普通模式' : '切换到Markdown模式'}
              >
                <FileText className="w-4 h-4" />
              </button>
            )}
            
            {/* 只在非Markdown模式下显示其他按钮 */}
            {!isMarkdownMode && (
              <>
                {/* 提示词模板编辑按钮 */}
                {promptTemplateCallType && (
                  <button
                    type="button"
                    onClick={async () => {
                      await loadTemplate();
                      setShowTemplateEditor(true);
                    }}
                    className="p-1 text-gray-500 hover:text-gray-600 transition-colors"
                    title="编辑提示词模板"
                  >
                    <Settings className="w-4 h-4" />
                  </button>
                )}
                
                {/* AI生成按钮 */}
                <button
                  type="button"
                  onClick={handleGenerate}
                  disabled={generating || !canGenerate}
                  className="p-1 text-blue-500 hover:text-blue-600 disabled:text-gray-400 disabled:cursor-not-allowed transition-colors"
                  title={`AI生成${label}`}
                >
                  {generating ? (
                    <div className="animate-spin w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full"></div>
                  ) : (
                    <Zap className="w-4 h-4" />
                  )}
                </button>
              </>
            )}
          </div>
        </div>
      )}
      
      {description && (
        <p className="text-sm text-gray-500 mt-2 leading-relaxed">{description}</p>
      )}
      
      {/* 提示词模板编辑器 */}
      {promptTemplateCallType && (
        <PromptTemplateEditor
          isOpen={showTemplateEditor}
          onClose={() => {
            setShowTemplateEditor(false);
            // 清除缓存，确保下次打开时重新加载最新模板
            setTemplateCache(null);
          }}
          callType={promptTemplateCallType}
          title={promptTemplateTitle || label}
          preloadedTemplate={templateCache}
        />
      )}
    </div>
  );
};

export default StreamingInput;