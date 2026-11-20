
import React, { useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Components } from 'react-markdown';

interface MarkdownStreamingBoxProps {
  content: string;
  className?: string;
  isBatchGeneration?: boolean;
  showRawText?: boolean; // 是否显示原始文本而非markdown渲染
  isStreaming?: boolean; // 是否正在流式生成
  title?: string; // 标题
  maxHeight?: string; // 最大高度
  onCopy?: () => void; // 复制回调
  onClear?: () => void; // 清空回调
}



const MarkdownStreamingBox: React.FC<MarkdownStreamingBoxProps> = ({ 
  content, 
  className = "max-h-96", 
  isBatchGeneration = false,
  showRawText = false,
  isStreaming = false,
  title,
  maxHeight,
  onCopy,
  onClear
}) => {
  const contentRef = useRef<HTMLDivElement>(null);
  const scrollTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  useEffect(() => {
    if (contentRef.current && isStreaming) {
      // 清除之前的定时器
      if (scrollTimeoutRef.current) {
        clearTimeout(scrollTimeoutRef.current);
      }
      
      // 使用防抖机制减少频繁的滚动操作
      scrollTimeoutRef.current = setTimeout(() => {
        // 使用requestAnimationFrame确保DOM已更新后再滚动
        requestAnimationFrame(() => {
          if (contentRef.current) {
            contentRef.current.scrollTop = contentRef.current.scrollHeight;
          }
        });
      }, 100); // 100ms防抖延迟
    }
    
    // 清理函数
    return () => {
      if (scrollTimeoutRef.current) {
        clearTimeout(scrollTimeoutRef.current);
      }
    };
  }, [content, isStreaming]);
  
  // 组件卸载时清理定时器
  useEffect(() => {
    return () => {
      if (scrollTimeoutRef.current) {
        clearTimeout(scrollTimeoutRef.current);
      }
    };
  }, []);

  const finalMaxHeight = maxHeight || (className.includes('max-h-') ? '' : 'max-h-96');
  const containerClass = `${className} ${finalMaxHeight}`;

  return (
    <div className="space-y-3">
      {/* 标题和操作栏 */}
      {(title || isStreaming) && (
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2">
            {isStreaming && (
              <div className="w-3 h-3 border border-gray-400 border-t-transparent rounded-full animate-spin"></div>
            )}
            <span className="text-sm text-gray-600">
              {title || '内容展示'} {content && `(${content.length} 字符)`}
            </span>
          </div>
          <div className="flex items-center space-x-2">
            <button
               onClick={() => {
                 navigator.clipboard.writeText(content);
                 onCopy?.();
               }}
               className="inline-flex items-center px-2 py-1 border border-gray-300 shadow-sm text-xs font-medium rounded text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500 transition-colors"
             >
               📋 复制
             </button>
             <button
               onClick={() => {
                 onClear?.();
               }}
               className="inline-flex items-center px-2 py-1 border border-gray-300 shadow-sm text-xs font-medium rounded text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-gray-500 transition-colors"
             >
               🗑️ 清空
             </button>
          </div>
        </div>
      )}
      
      {/* 内容区域 */}
      <div 
        ref={contentRef} 
        className={`overflow-y-auto ${containerClass} bg-white border border-gray-200 rounded-lg p-4`}
      >
        {showRawText ? (
          // 显示原始文本
          <div className={`${isBatchGeneration ? 'text-sm' : 'text-sm'} text-gray-700 leading-relaxed whitespace-pre-wrap font-mono`}>
            {content}
          </div>
        ) : (
           // 渲染Markdown
            <div className={`${isBatchGeneration ? 'text-sm' : 'text-sm'} text-gray-700 leading-relaxed`}>
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                   // 自定义标题样式
                   h1: ({children}) => <h1 className="text-xl font-bold text-gray-900 mb-4 border-b border-gray-200 pb-2">{children}</h1>,
                   h2: ({children}) => <h2 className="text-lg font-semibold text-gray-800 mb-3 mt-6">{children}</h2>,
                   h3: ({children}) => <h3 className="text-base font-medium text-gray-800 mb-2 mt-4">{children}</h3>,
                   h4: ({children}) => <h4 className="text-sm font-medium text-gray-700 mb-2 mt-3">{children}</h4>,
                   
                   // 自定义段落样式
                   p: ({children}) => <p className="mb-3 leading-relaxed">{children}</p>,
                   
                   // 自定义列表样式
                   ul: ({children}) => <ul className="list-disc list-inside mb-3 space-y-1">{children}</ul>,
                   ol: ({children}) => <ol className="list-decimal list-inside mb-3 space-y-1">{children}</ol>,
                   li: ({children}) => <li className="text-gray-700">{children}</li>,
                   
                   // 自定义代码块样式
                   code: ({children, className}) => {
                     const isInline = !className;
                     if (isInline) {
                       return <code className="bg-gray-100 text-gray-800 px-1 py-0.5 rounded text-xs font-mono">{children}</code>;
                     }
                     return <code className="block bg-gray-50 p-3 rounded-md text-xs font-mono overflow-x-auto">{children}</code>;
                   },
                   
                   // 自定义引用样式
                   blockquote: ({children}) => (
                     <blockquote className="border-l-4 border-blue-500 pl-4 py-2 mb-3 bg-blue-50 text-gray-700 italic">
                       {children}
                     </blockquote>
                   ),
                   
                   // 自定义表格样式
                   table: ({children}) => (
                     <div className="overflow-x-auto mb-3">
                       <table className="min-w-full border border-gray-200 rounded-md">{children}</table>
                     </div>
                   ),
                   thead: ({children}) => <thead className="bg-gray-50">{children}</thead>,
                   th: ({children}) => <th className="border border-gray-200 px-3 py-2 text-left text-xs font-medium text-gray-700 uppercase">{children}</th>,
                   td: ({children}) => <td className="border border-gray-200 px-3 py-2 text-sm text-gray-700">{children}</td>,
                   
                   // 自定义分割线样式
                   hr: () => <hr className="my-6 border-gray-200" />,
                   
                   // 自定义强调样式
                   strong: ({children}) => <strong className="font-semibold text-gray-900">{children}</strong>,
                   em: ({children}) => <em className="italic text-gray-700">{children}</em>,
                 } as Components}
              >
                {content}
              </ReactMarkdown>
            </div>
        )}
      </div>
    </div>
  );
};

export default MarkdownStreamingBox;