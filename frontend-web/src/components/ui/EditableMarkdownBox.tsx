import React, { useState, useRef, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Components } from 'react-markdown';
import { PencilIcon, EyeIcon } from '@heroicons/react/24/outline';

interface EditableMarkdownBoxProps {
  content: string;
  onChange: (content: string) => void;
  className?: string;
  maxHeight?: string;
  placeholder?: string;
  title?: string;
}

const EditableMarkdownBox: React.FC<EditableMarkdownBoxProps> = ({
  content,
  onChange,
  className = '',
  maxHeight = 'max-h-[600px]',
  placeholder = '请输入内容...',
  title = 'Markdown 编辑器'
}) => {
  const [isEditing, setIsEditing] = useState(false);
  const [editContent, setEditContent] = useState(content);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const previewRef = useRef<HTMLDivElement>(null);

  // 同步外部内容变化
  useEffect(() => {
    setEditContent(content);
  }, [content]);

  // 自动调整textarea高度
  useEffect(() => {
    if (textareaRef.current && isEditing) {
      const textarea = textareaRef.current;
      textarea.style.height = 'auto';
      textarea.style.height = `${Math.min(textarea.scrollHeight, 600)}px`;
    }
  }, [editContent, isEditing]);

  const handleSave = () => {
    onChange(editContent);
    setIsEditing(false);
  };

  const handleCancel = () => {
    setEditContent(content);
    setIsEditing(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      handleCancel();
    } else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      handleSave();
    }
  };

  return (
    <div className={`space-y-3 ${className}`}>
      {/* 标题和操作栏 */}
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-2">
          <span className="text-sm font-medium text-gray-700">{title}</span>
          <span className="text-xs text-gray-500">({content.length} 字符)</span>
        </div>
        <div className="flex items-center space-x-2">
          {isEditing ? (
            <>
              <button
                onClick={handleSave}
                className="inline-flex items-center px-3 py-1.5 border border-transparent text-xs font-medium rounded-md text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 transition-colors"
              >
                保存 (Ctrl+Enter)
              </button>
              <button
                onClick={handleCancel}
                className="inline-flex items-center px-3 py-1.5 border border-gray-300 text-xs font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-gray-500 transition-colors"
              >
                取消 (Esc)
              </button>
            </>
          ) : (
            <button
              onClick={() => setIsEditing(true)}
              className="inline-flex items-center px-3 py-1.5 border border-gray-300 text-xs font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500 transition-colors"
            >
              <PencilIcon className="w-3 h-3 mr-1" />
              编辑
            </button>
          )}
        </div>
      </div>

      {/* 内容区域 */}
      <div className={`${maxHeight} border border-gray-200 rounded-lg overflow-hidden flex flex-col`}>
        {isEditing ? (
          /* 编辑模式 */
          <div className="flex-1 flex flex-col">
            <textarea
              ref={textareaRef}
              value={editContent}
              onChange={(e) => setEditContent(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={placeholder}
              className="flex-1 w-full min-h-[400px] p-4 border-0 resize-none focus:outline-none focus:ring-0 text-sm font-mono leading-relaxed overflow-y-auto"
              autoFocus
            />
            <div className="px-4 py-2 bg-gray-50 border-t border-gray-200 text-xs text-gray-500 flex-shrink-0">
              提示：使用 Ctrl+Enter 保存，Esc 取消编辑。支持 Markdown 语法。
            </div>
          </div>
        ) : (
          /* 预览模式 */
          <div 
            ref={previewRef}
            className="flex-1 overflow-y-auto p-4 bg-white"
          >
            {content ? (
              <div className="text-sm text-gray-700 leading-relaxed">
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
            ) : (
              <div className="text-gray-400 text-sm italic">
                {placeholder}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default EditableMarkdownBox;