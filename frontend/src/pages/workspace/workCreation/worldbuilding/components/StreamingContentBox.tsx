import React, { useEffect, useRef } from 'react';

interface StreamingContentBoxProps {
  content: string;
  className?: string;
  isBatchGeneration?: boolean;
}

const StreamingContentBox: React.FC<StreamingContentBoxProps> = ({ 
  content, 
  className = "max-h-24", 
  isBatchGeneration = false 
}) => {
  const contentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (contentRef.current) {
      contentRef.current.scrollTop = contentRef.current.scrollHeight;
    }
    // 内容更新时自动滚动到底部
  }, [content]);

  return (
    <div ref={contentRef} className={`overflow-y-auto ${className}`}>
      <div className={`${isBatchGeneration ? 'text-sm' : 'text-xs'} text-gray-600 leading-relaxed whitespace-pre-wrap`}>
        {content}
      </div>
    </div>
  );
};

export default StreamingContentBox; 