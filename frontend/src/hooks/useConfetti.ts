import { useRef, useCallback } from 'react';
import { ConfettiAnimationRef } from '@/components/common/ConfettiAnimation';

interface UseConfettiOptions {
  particleCount?: number;
  colors?: string[];
  duration?: number;
  gravity?: number;
  spread?: number;
  startVelocity?: number;
  shapes?: Array<'rect' | 'circle' | 'star' | 'heart'>;
}

interface UseConfettiReturn {
  confettiRef: React.RefObject<ConfettiAnimationRef>;
  celebrate: (originX?: number, originY?: number) => void;
  celebrateFromElement: (element: HTMLElement) => void;
  celebrateFromCenter: () => void;
  celebrateFromButton: (event: React.MouseEvent) => void;
  stop: () => void;
}

export const useConfetti = (options?: UseConfettiOptions): UseConfettiReturn => {
  const confettiRef = useRef<ConfettiAnimationRef>(null);

  // 基础庆祝方法
  const celebrate = useCallback((originX?: number, originY?: number) => {
    confettiRef.current?.celebrate(originX, originY);
  }, []);

  // 从指定元素位置开始庆祝
  const celebrateFromElement = useCallback((element: HTMLElement) => {
    const rect = element.getBoundingClientRect();
    const centerX = rect.left + rect.width / 2;
    const centerY = rect.top + rect.height / 2;
    
    // 转换为相对于视口的坐标
    celebrate(centerX, centerY);
  }, [celebrate]);

  // 从屏幕中心开始庆祝
  const celebrateFromCenter = useCallback(() => {
    const centerX = window.innerWidth / 2;
    const centerY = window.innerHeight / 2;
    celebrate(centerX, centerY);
  }, [celebrate]);

  // 从按钮点击位置开始庆祝
  const celebrateFromButton = useCallback((event: React.MouseEvent) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const centerX = rect.left + rect.width / 2;
    const centerY = rect.top + rect.height / 2;
    celebrate(centerX, centerY);
  }, [celebrate]);

  // 停止动画
  const stop = useCallback(() => {
    confettiRef.current?.stop();
  }, []);

  return {
    confettiRef,
    celebrate,
    celebrateFromElement,
    celebrateFromCenter,
    celebrateFromButton,
    stop
  };
}; 