import React from 'react';
import { ArrowLeftIcon, ArrowRightIcon, BookmarkIcon } from '@heroicons/react/24/outline';

interface UniversalActionBarProps {
  // 表单验证
  isFormValid?: boolean;
  
  // 保存状态
  saving?: boolean;
  
  // 按钮配置
  showBackButton?: boolean;
  showSaveButton?: boolean;
  showNextButton?: boolean;
  
  // 按钮文本
  backButtonText?: string;
  saveButtonText?: string;
  nextButtonText?: string;
  
  // 状态提示文本
  validText?: string;
  invalidText?: string;
  
  // 事件处理
  onBack?: () => void;
  onSave?: () => void;
  onNext?: () => void;
  
  // 样式定制
  className?: string;
  
  // 进度显示
  showProgress?: boolean;
  currentProgress?: number;
  totalProgress?: number;
  progressLabel?: string;
}

const UniversalActionBar: React.FC<UniversalActionBarProps> = ({
  isFormValid = false,
  saving = false,
  showBackButton = true,
  showSaveButton = false,
  showNextButton = true,
  backButtonText = '返回上一步',
  saveButtonText = '保存',
  nextButtonText = '下一步',
  validText = '配置已完成，可以继续',
  invalidText = '请完成必要的配置',
  onBack,
  onSave,
  onNext,
  className = '',
  showProgress = false,
  currentProgress = 0,
  totalProgress = 1,
  progressLabel = '完成度'
}) => {
  const isValid = isFormValid;
  const statusText = isValid ? validText : invalidText;

  return (
    <div className={`mt-8 bg-white rounded-lg shadow-sm border border-gray-200 p-6 ${className}`}>
      <div className="flex items-center justify-between">
        {/* 左侧：返回按钮 */}
        {showBackButton && onBack && (
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center px-4 py-2 border border-gray-300 text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 transition-colors"
          >
            <ArrowLeftIcon className="w-4 h-4 mr-2" />
            {backButtonText}
          </button>
        )}
        
        {/* 如果没有返回按钮，显示空的div保持布局 */}
        {(!showBackButton || !onBack) && <div />}
        
        <div className="flex items-center space-x-4">
          {/* 进度显示 */}
          {showProgress && (
            <div className="hidden md:flex items-center space-x-3">
              <span className="text-sm text-gray-500">{progressLabel}</span>
              <div className="flex items-center space-x-2">
                <div className="w-24 bg-gray-200 rounded-full h-2">
                  <div 
                    className="bg-gradient-to-r from-blue-500 to-indigo-600 h-2 rounded-full transition-all duration-500"
                    style={{ width: `${(currentProgress / totalProgress) * 100}%` }}
                  />
                </div>
                <span className="text-sm font-medium text-gray-700">{currentProgress}/{totalProgress}</span>
              </div>
            </div>
          )}
          
          {/* 状态提示 */}
          <div className="text-sm text-gray-500">
            {statusText}
          </div>
          
          <div className="flex items-center space-x-3">
            {/* 保存按钮 */}
            {showSaveButton && onSave && (
              <button
                type="button"
                onClick={onSave}
                disabled={saving}
                className={`inline-flex items-center px-4 py-2 text-sm font-medium rounded-md border transition-colors ${
                  !saving
                    ? 'border-gray-300 text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500'
                    : 'border-gray-200 text-gray-400 bg-gray-100 cursor-not-allowed'
                }`}
              >
                {saving ? (
                  <>
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-gray-400 mr-2"></div>
                    保存中...
                  </>
                ) : (
                  <>
                    <BookmarkIcon className="w-4 h-4 mr-2" />
                    {saveButtonText}
                  </>
                )}
              </button>
            )}
            
            {/* 下一步按钮 */}
            {showNextButton && onNext && (
              <button
                type="button"
                onClick={onNext}
                disabled={!isValid || saving}
                className={`inline-flex items-center px-6 py-2 text-sm font-medium rounded-md transition-colors ${
                  isValid && !saving
                    ? 'bg-blue-600 text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500'
                    : 'bg-gray-300 text-gray-500 cursor-not-allowed'
                }`}
              >
                {saving ? (
                  <>
                    <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                    处理中...
                  </>
                ) : (
                  <>
                    {nextButtonText}
                    <ArrowRightIcon className="w-4 h-4 ml-2" />
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default UniversalActionBar;