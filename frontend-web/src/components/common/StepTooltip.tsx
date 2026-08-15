import React, { useState, useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';

interface StepTooltipProps {
  title: string;
  description: string;
  children: React.ReactNode;
  delay?: number;
}

export const StepTooltip: React.FC<StepTooltipProps> = ({
  title,
  description,
  children,
  delay = 300
}) => {
  const [isVisible, setIsVisible] = useState(false);
  const [position, setPosition] = useState({ x: 0, y: 0 });
  const triggerRef = useRef<HTMLDivElement>(null);
  const timeoutRef = useRef<NodeJS.Timeout | null>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);

  const showTooltip = (event: React.MouseEvent) => {
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
    }
    
    timeoutRef.current = setTimeout(() => {
      if (triggerRef.current) {
        const rect = triggerRef.current.getBoundingClientRect();
        const tooltipX = rect.right + 16; // 右侧偏移16px
        const tooltipY = rect.top + (rect.height / 2); // 垂直居中
        
        setPosition({ x: tooltipX, y: tooltipY });
        setIsVisible(true);
      }
    }, delay);
  };

  const hideTooltip = () => {
    if (timeoutRef.current) {
      clearTimeout(timeoutRef.current);
      timeoutRef.current = null;
    }
    setIsVisible(false);
  };

  useEffect(() => {
    return () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
      }
    };
  }, []);

  // 调整tooltip位置，确保不超出屏幕边界
  useEffect(() => {
    if (isVisible && tooltipRef.current) {
      const tooltip = tooltipRef.current;
      const rect = tooltip.getBoundingClientRect();
      const viewportWidth = window.innerWidth;
      const viewportHeight = window.innerHeight;
      
      let adjustedX = position.x;
      let adjustedY = position.y - (rect.height / 2); // 垂直居中对齐
      
      // 检查右边界
      if (adjustedX + rect.width > viewportWidth - 16) {
        adjustedX = viewportWidth - rect.width - 16;
      }
      
      // 检查上边界
      if (adjustedY < 16) {
        adjustedY = 16;
      }
      
      // 检查下边界
      if (adjustedY + rect.height > viewportHeight - 16) {
        adjustedY = viewportHeight - rect.height - 16;
      }
      
      if (adjustedX !== position.x || adjustedY !== position.y - (rect.height / 2)) {
        setPosition({ x: adjustedX, y: adjustedY + (rect.height / 2) });
      }
    }
  }, [isVisible, position]);

  const tooltip = isVisible ? (
    <div
      ref={tooltipRef}
      className="fixed z-50 bg-white border border-gray-200 rounded-lg shadow-lg p-4 max-w-xs transform -translate-y-1/2"
      style={{
        left: position.x,
        top: position.y,
        pointerEvents: 'none'
      }}
    >
      <div className="space-y-2">
        <h3 className="font-semibold text-gray-900 text-sm">{title}</h3>
        <p className="text-gray-600 text-xs leading-relaxed">{description}</p>
      </div>
      
      {/* 左侧箭头 */}
      <div 
        className="absolute left-0 top-1/2 transform -translate-x-full -translate-y-1/2"
        style={{ 
          width: 0, 
          height: 0, 
          borderTop: '6px solid transparent',
          borderBottom: '6px solid transparent',
          borderRight: '6px solid white'
        }}
      />
      <div 
        className="absolute left-0 top-1/2 transform -translate-x-full -translate-y-1/2"
        style={{ 
          width: 0, 
          height: 0, 
          borderTop: '7px solid transparent',
          borderBottom: '7px solid transparent',
          borderRight: '7px solid #e5e7eb',
          marginLeft: '-1px'
        }}
      />
    </div>
  ) : null;

  return (
    <>
      <div
        ref={triggerRef}
        onMouseEnter={showTooltip}
        onMouseLeave={hideTooltip}
        className="relative"
      >
        {children}
      </div>
      {tooltip && createPortal(tooltip, document.body)}
    </>
  );
};

export default StepTooltip;