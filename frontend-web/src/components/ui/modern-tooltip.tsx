import React, { ReactNode, useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';

interface ModernTooltipProps {
  children: ReactNode;
  content: ReactNode;
  position?: 'top' | 'bottom' | 'left' | 'right';
  delay?: number;
  className?: string;
}

export const ModernTooltip: React.FC<ModernTooltipProps> = ({
  children,
  content,
  position = 'top',
  delay = 300,
  className = ''
}) => {
  const [isVisible, setIsVisible] = useState(false);
  const [coords, setCoords] = useState({ x: 0, y: 0 });
  const timeoutRef = useRef<NodeJS.Timeout>();
  const triggerRef = useRef<HTMLDivElement>(null);

  const handleMouseEnter = (e: React.MouseEvent) => {
    if (timeoutRef.current) clearTimeout(timeoutRef.current);
    
    const rect = (e.target as HTMLElement).getBoundingClientRect();
    setCoords({
      x: rect.left + rect.width / 2,
      y: rect.top
    });
    
    timeoutRef.current = setTimeout(() => {
      setIsVisible(true);
    }, delay);
  };

  const handleMouseLeave = () => {
    if (timeoutRef.current) clearTimeout(timeoutRef.current);
    setIsVisible(false);
  };

  useEffect(() => {
    return () => {
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
    };
  }, []);

  const getTooltipPosition = () => {
    switch (position) {
      case 'top':
        return { x: coords.x, y: coords.y - 10 };
      case 'bottom':
        return { x: coords.x, y: coords.y + 60 };
      case 'left':
        return { x: coords.x - 10, y: coords.y + 30 };
      case 'right':
        return { x: coords.x + 60, y: coords.y + 30 };
      default:
        return { x: coords.x, y: coords.y - 10 };
    }
  };

  const getTransformOrigin = () => {
    switch (position) {
      case 'top':
        return 'bottom center';
      case 'bottom':
        return 'top center';
      case 'left':
        return 'right center';
      case 'right':
        return 'left center';
      default:
        return 'bottom center';
    }
  };

  return (
    <>
      <div
        ref={triggerRef}
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
        className={className}
      >
        {children}
      </div>

      <AnimatePresence>
        {isVisible && (
          <motion.div
            initial={{ 
              opacity: 0, 
              scale: 0.8,
              y: position === 'top' ? 10 : position === 'bottom' ? -10 : 0,
              x: position === 'left' ? 10 : position === 'right' ? -10 : 0
            }}
            animate={{ 
              opacity: 1, 
              scale: 1,
              y: 0,
              x: 0
            }}
            exit={{ 
              opacity: 0, 
              scale: 0.9,
              y: position === 'top' ? 5 : position === 'bottom' ? -5 : 0,
              x: position === 'left' ? 5 : position === 'right' ? -5 : 0
            }}
            transition={{
              type: "spring",
              stiffness: 300,
              damping: 25,
              mass: 0.5
            }}
            style={{
              position: 'fixed',
              left: getTooltipPosition().x,
              top: getTooltipPosition().y,
              transform: 'translateX(-50%)',
              transformOrigin: getTransformOrigin(),
              zIndex: 9999,
              pointerEvents: 'none'
            }}
            className="max-w-xs"
          >
            {/* 现代浮窗设计 */}
            <div className="relative">
              {/* 主体 */}
              <div className="bg-white/95 backdrop-blur-xl border border-gray-200/50 rounded-2xl shadow-2xl shadow-black/10 p-4 relative overflow-hidden">
                {/* 渐变背景 */}
                <div className="absolute inset-0 bg-gradient-to-br from-white/40 via-gray-50/30 to-gray-100/20 pointer-events-none" />
                
                {/* 内容 */}
                <div className="relative z-10">
                  {content}
                </div>
                
                {/* 微妙的内阴影 */}
                <div className="absolute inset-0 rounded-2xl shadow-inner shadow-black/5 pointer-events-none" />
              </div>

              {/* 箭头 */}
              {position === 'top' && (
                <div className="absolute left-1/2 bottom-[-6px] transform -translate-x-1/2">
                  <div className="w-3 h-3 bg-white/95 border-r border-b border-gray-200/50 rotate-45 backdrop-blur-xl" />
                </div>
              )}
              {position === 'bottom' && (
                <div className="absolute left-1/2 top-[-6px] transform -translate-x-1/2">
                  <div className="w-3 h-3 bg-white/95 border-l border-t border-gray-200/50 rotate-45 backdrop-blur-xl" />
                </div>
              )}
              {position === 'left' && (
                <div className="absolute right-[-6px] top-1/2 transform -translate-y-1/2">
                  <div className="w-3 h-3 bg-white/95 border-t border-r border-gray-200/50 rotate-45 backdrop-blur-xl" />
                </div>
              )}
              {position === 'right' && (
                <div className="absolute left-[-6px] top-1/2 transform -translate-y-1/2">
                  <div className="w-3 h-3 bg-white/95 border-b border-l border-gray-200/50 rotate-45 backdrop-blur-xl" />
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}; 