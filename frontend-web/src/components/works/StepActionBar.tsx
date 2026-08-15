import React from 'react';
import { ArrowLeftIcon, ArrowRightIcon } from '@heroicons/react/24/outline';
import ProgressBar from './ProgressBar';

interface StepActionBarProps {
  // 进度相关
  currentProgress: number;
  totalProgress: number;
  progressLabel?: string;
  
  // 按钮控制
  canGoNext: boolean;
  canGoPrev: boolean;
  nextLabel?: string;
  prevLabel?: string;
  
  // 事件处理
  onNext: () => void;
  onPrev?: () => void;
  
  // 样式定制
  className?: string;
  showProgress?: boolean;
}

const StepActionBar: React.FC<StepActionBarProps> = ({
  currentProgress,
  totalProgress,
  progressLabel = '完成进度',
  canGoNext,
  canGoPrev = true,
  nextLabel = '下一步',
  prevLabel = '上一步',
  onNext,
  onPrev,
  className = '',
  showProgress = true
}) => {
  return (
    <div className={`bg-gray-50 rounded-lg p-6 border border-gray-200 ${className}`}>
      <div className="flex items-center justify-between">
        {/* 左侧：进度信息 */}
        <div className="flex items-center space-x-4">
          {showProgress && (
            <>
              <div className="text-sm text-gray-500">{progressLabel}:</div>
              <ProgressBar
                current={currentProgress}
                total={totalProgress}
                showFraction
                color="blue"
                size="md"
              />
            </>
          )}
        </div>
        
        {/* 右侧：操作按钮 */}
        <div className="flex items-center space-x-3">
          {onPrev && (
            <button
              className={`inline-flex items-center px-4 py-2 rounded-md text-sm font-medium transition-all ${
                canGoPrev
                  ? 'bg-gray-100 text-gray-700 hover:bg-gray-200 border border-gray-300'
                  : 'bg-gray-50 text-gray-400 cursor-not-allowed border border-gray-200'
              }`}
              disabled={!canGoPrev}
              onClick={onPrev}
            >
              <ArrowLeftIcon className="w-4 h-4 mr-2" />
              {prevLabel}
            </button>
          )}
          
          <button
            className={`inline-flex items-center px-6 py-2 rounded-md text-sm font-medium transition-all ${
              canGoNext
                ? 'bg-blue-600 text-white hover:bg-blue-700 shadow-sm'
                : 'bg-gray-300 text-gray-500 cursor-not-allowed'
            }`}
            disabled={!canGoNext}
            onClick={onNext}
          >
            {nextLabel}
            <ArrowRightIcon className="w-4 h-4 ml-2" />
          </button>
        </div>
      </div>
    </div>
  );
};

export default StepActionBar; 