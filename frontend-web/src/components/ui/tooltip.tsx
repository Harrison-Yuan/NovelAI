import React, { useState } from 'react';

interface TooltipProps {
  content: React.ReactNode;
  children: React.ReactNode;
  position?: 'top' | 'bottom';
  className?: string;
  maxWidth?: string;
}

const Tooltip: React.FC<TooltipProps> = ({
  content,
  children,
  position = 'top',
  className = '',
  maxWidth = 'max-w-xs'
}) => {
  const [isVisible, setIsVisible] = useState(false);

  return (
    <div 
      className={`relative ${className}`}
      onMouseEnter={() => setIsVisible(true)}
      onMouseLeave={() => setIsVisible(false)}
    >
      {children}
      
      {isVisible && (
        <div className={`
          absolute z-50 ${maxWidth} 
          ${position === 'top' 
            ? 'bottom-full left-1/2 transform -translate-x-1/2 mb-2' 
            : 'top-full left-1/2 transform -translate-x-1/2 mt-2'
          }
        `}>
          <div className="bg-gray-900 text-white text-sm rounded-lg px-3 py-2 shadow-xl border border-gray-700">
            {content}
          </div>
          {/* 简化的箭头 */}
          <div className={`
            absolute w-2 h-2 bg-gray-900 border border-gray-700 transform rotate-45
            ${position === 'top' 
              ? 'top-full left-1/2 -translate-x-1/2 -translate-y-1/2' 
              : 'bottom-full left-1/2 -translate-x-1/2 translate-y-1/2'
            }
          `} />
        </div>
      )}
    </div>
  );
};

export { Tooltip }; 