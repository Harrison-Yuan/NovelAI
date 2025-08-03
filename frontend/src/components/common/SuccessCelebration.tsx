import React, { forwardRef, useImperativeHandle, useState, useEffect } from 'react';
import { CheckCircleIcon, SparklesIcon } from '@heroicons/react/24/solid';
import ConfettiAnimation, { ConfettiAnimationRef } from './ConfettiAnimation';
import { useConfetti } from '@/hooks/useConfetti';

interface SuccessCelebrationProps {
  className?: string;
  message?: string;
  subMessage?: string;
  duration?: number;
  confettiOptions?: {
    particleCount?: number;
    colors?: string[];
    duration?: number;
    gravity?: number;
    spread?: number;
    startVelocity?: number;
    shapes?: Array<'rect' | 'circle' | 'star' | 'heart'>;
  };
}

export interface SuccessCelebrationRef {
  celebrate: (message?: string, subMessage?: string, originX?: number, originY?: number) => void;
  stop: () => void;
}

const SuccessCelebration = forwardRef<SuccessCelebrationRef, SuccessCelebrationProps>(({
  className = '',
  message = '保存成功！',
  subMessage = '恭喜您完成了这一步配置',
  duration = 3000,
  confettiOptions = {}
}, ref) => {
  const [isVisible, setIsVisible] = useState(false);
  const [currentMessage, setCurrentMessage] = useState(message);
  const [currentSubMessage, setCurrentSubMessage] = useState(subMessage);
  const [isAnimating, setIsAnimating] = useState(false);

  const { confettiRef, celebrate: triggerConfetti, stop: stopConfetti } = useConfetti(confettiOptions);

  // 隐藏消息的定时器
  useEffect(() => {
    let timeoutId: NodeJS.Timeout;
    
    if (isVisible) {
      timeoutId = setTimeout(() => {
        setIsVisible(false);
        setIsAnimating(false);
      }, duration);
    }

    return () => {
      if (timeoutId) {
        clearTimeout(timeoutId);
      }
    };
  }, [isVisible, duration]);

  // 开始庆祝
  const celebrate = (
    newMessage?: string, 
    newSubMessage?: string, 
    originX?: number, 
    originY?: number
  ) => {
    // 更新消息
    if (newMessage) setCurrentMessage(newMessage);
    if (newSubMessage) setCurrentSubMessage(newSubMessage);

    // 显示消息
    setIsVisible(true);
    setIsAnimating(true);

    // 触发烟花动画
    triggerConfetti(originX, originY);
  };

  // 停止庆祝
  const stop = () => {
    setIsVisible(false);
    setIsAnimating(false);
    stopConfetti();
  };

  // 暴露方法给父组件
  useImperativeHandle(ref, () => ({
    celebrate,
    stop
  }));

  const defaultConfettiOptions = {
    particleCount: 120,
    colors: ['#10b981', '#3b82f6', '#8b5cf6', '#f59e0b', '#ef4444', '#06b6d4'],
    duration: 4000,
    gravity: 0.4,
    spread: 80,
    startVelocity: 18,
    shapes: ['rect', 'circle', 'star'] as Array<'rect' | 'circle' | 'star' | 'heart'>,
    ...confettiOptions
  };

  return (
    <>
      {/* 烟花动画层 */}
      <ConfettiAnimation
        ref={confettiRef}
        width={window.innerWidth}
        height={window.innerHeight}
        className="fixed inset-0 pointer-events-none"
        {...defaultConfettiOptions}
      />

      {/* 成功消息层 */}
      {isVisible && (
        <div 
          className={`fixed inset-0 flex items-center justify-center pointer-events-none z-50 ${className}`}
        >
          <div 
            className={`
              bg-white/95 backdrop-blur-sm rounded-2xl shadow-2xl border border-green-100
              px-8 py-6 max-w-md mx-4 text-center
              transform transition-all duration-500 ease-out
              ${isAnimating ? 'scale-100 opacity-100 translate-y-0' : 'scale-95 opacity-0 translate-y-4'}
            `}
          >
            {/* 成功图标 */}
            <div className="flex items-center justify-center mb-4">
              <div className="relative">
                <CheckCircleIcon className="w-16 h-16 text-green-500" />
                <SparklesIcon 
                  className={`
                    w-6 h-6 text-yellow-400 absolute -top-1 -right-1
                    ${isAnimating ? 'animate-pulse' : ''}
                  `} 
                />
              </div>
            </div>

            {/* 主要消息 */}
            <h3 className="text-xl font-bold text-gray-900 mb-2">
              {currentMessage}
            </h3>

            {/* 副消息 */}
            {currentSubMessage && (
              <p className="text-gray-600 text-sm">
                {currentSubMessage}
              </p>
            )}

            {/* 装饰性进度条 */}
            <div className="mt-4 w-full bg-gray-200 rounded-full h-1">
              <div 
                className={`
                  bg-gradient-to-r from-green-400 to-green-600 h-1 rounded-full
                  transition-all duration-${duration} ease-linear
                  ${isAnimating ? 'w-full' : 'w-0'}
                `}
              />
            </div>
          </div>
        </div>
      )}
    </>
  );
});

SuccessCelebration.displayName = 'SuccessCelebration';

export default SuccessCelebration; 