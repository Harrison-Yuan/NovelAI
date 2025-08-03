import React, { useRef, useEffect } from 'react';
import { SparklesIcon } from '@heroicons/react/24/outline';

interface GenerationProcessCardProps {
  text: string;
  color: string;
  isGenerating: boolean;
  onCancel?: () => void;
}

const GenerationProcessCard: React.FC<GenerationProcessCardProps> = ({ 
  text, 
  color, 
  isGenerating,
  onCancel 
}) => {
  const scrollContainerRef = useRef<HTMLDivElement>(null);

  // 自动滚动到底部的函数
  const scrollToBottom = () => {
    if (scrollContainerRef.current) {
      const container = scrollContainerRef.current;
      // 使用requestAnimationFrame确保DOM已更新
      requestAnimationFrame(() => {
        container.scrollTop = container.scrollHeight;
      });
    }
  };

  // 监听text变化，每次内容更新都滚动到底部
  useEffect(() => {
    if (text) {
      // 多重保障，确保滚动能够执行
      setTimeout(() => {
        scrollToBottom();
      }, 50);
      
      // 额外的延迟滚动，确保内容完全渲染
      setTimeout(() => {
        scrollToBottom();
      }, 150);
    }
  }, [text]);

  // 在生成状态变化时也滚动到底部
  useEffect(() => {
    if (isGenerating) {
      setTimeout(() => {
        scrollToBottom();
      }, 100);
    }
  }, [isGenerating]);

  return (
    <div className={`bg-gradient-to-br from-${color}-50 to-${color}-100/50 border border-${color}-200 rounded-xl p-6 shadow-lg relative overflow-hidden`}>
      {/* 背景动效 */}
      <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/10 to-transparent transform -skew-x-12 animate-shimmer"></div>
      
      {/* 生成状态头部 */}
      <div className="relative flex items-center mb-6">
        <div className={`w-12 h-12 rounded-xl bg-gradient-to-br from-${color}-500 to-${color}-600 flex items-center justify-center mr-4 shadow-lg relative`}>
          {isGenerating ? (
            <>
              <svg className="animate-spin w-6 h-6 text-white" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
              {/* 脉冲环效果 */}
              <div className={`absolute inset-0 rounded-xl bg-${color}-400 animate-ping opacity-20`}></div>
            </>
          ) : (
            <SparklesIcon className="w-6 h-6 text-white" />
          )}
        </div>
        
        <div className="flex-1">
          <h4 className={`text-xl font-bold text-${color}-900 mb-1`}>
            {isGenerating ? 'AI正在创作中...' : '生成已完成'}
          </h4>
          <p className={`text-sm text-${color}-700 font-medium`}>
            {isGenerating 
              ? '内容正在实时流式生成，滚动条会自动跟随最新内容 ✨' 
              : '内容生成完毕，正在解析为精美卡片格式...'}
          </p>
        </div>

        {/* 取消按钮 */}
        {isGenerating && onCancel && (
          <button
            onClick={onCancel}
            className={`ml-4 px-3 py-1.5 text-xs font-medium text-${color}-600 bg-white border border-${color}-300 rounded-lg hover:bg-${color}-50 transition-colors`}
          >
            取消生成
          </button>
        )}
      </div>
      
      {/* 内容展示区域 - 添加ref用于自动滚动 */}
      <div 
        ref={scrollContainerRef}
        className="relative bg-white/80 backdrop-blur-sm rounded-xl p-5 shadow-sm border border-white/50 max-h-80 overflow-y-auto"
        style={{ scrollBehavior: 'smooth' }}
      >
        <div className={`text-sm text-gray-700 whitespace-pre-wrap leading-relaxed ${isGenerating ? 'animate-pulse' : ''}`}>
          {text || (isGenerating ? '🎯 开始生成内容...' : '✅ 生成完成，正在处理...')}
          {isGenerating && (
            <span className={`inline-block w-3 h-5 bg-${color}-500 animate-pulse ml-1 rounded-sm`}></span>
          )}
        </div>
        
        {/* 滚动指示器 - 帮助用户了解自动滚动状态 */}
        {isGenerating && text && (
          <div className="mt-2 flex justify-end">
            <div className={`text-xs text-${color}-500 bg-white/80 px-2 py-1 rounded-full border border-${color}-200`}>
              📜 自动滚动中...
            </div>
          </div>
        )}
      </div>
      
      {/* 进度提示区域 */}
      {isGenerating && (
        <div className="mt-4 flex items-center justify-between">
          <div className={`flex items-center space-x-3 text-xs text-${color}-700`}>
            <div className={`flex space-x-1`}>
              <div className={`w-2 h-2 bg-${color}-500 rounded-full animate-bounce`}></div>
              <div className={`w-2 h-2 bg-${color}-500 rounded-full animate-bounce`} style={{animationDelay: '0.1s'}}></div>
              <div className={`w-2 h-2 bg-${color}-500 rounded-full animate-bounce`} style={{animationDelay: '0.2s'}}></div>
            </div>
            <span className="font-medium">正在生成内容，完成后将展示为精美卡片</span>
          </div>
          
          <div className={`text-xs text-${color}-600 bg-white/60 px-2 py-1 rounded-full`}>
            预计 1-2 分钟
          </div>
        </div>
      )}

      {/* 完成后的提示 */}
      {!isGenerating && (
        <div className={`mt-4 text-center text-sm text-${color}-600 bg-white/60 px-4 py-2 rounded-lg`}>
          🎉 内容生成完毕！正在转换为结构化卡片展示...
        </div>
      )}
    </div>
  );
};

export default GenerationProcessCard; 