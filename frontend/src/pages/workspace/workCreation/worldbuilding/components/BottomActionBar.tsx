import React from 'react';
import { ArrowLeftIcon, ArrowRightIcon, BookmarkIcon } from '@heroicons/react/24/outline';

interface BottomActionBarProps {
  isFormValid?: boolean|string;
  saving?: boolean;
  onBack: () => void;
  onSaveAndContinue: () => void;
  onSaveOnly?: () => void;  // 新增独立保存功能
}

const BottomActionBar: React.FC<BottomActionBarProps> = ({
  isFormValid,
  saving = false,
  onBack,
  onSaveAndContinue,
  onSaveOnly
}) => {
  return (
    <div className="mt-8 bg-white rounded-lg shadow-sm border border-gray-200 p-6">
      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center px-4 py-2 border border-gray-300 text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 transition-colors"
        >
          <ArrowLeftIcon className="w-4 h-4 mr-2" />
          返回上一步
        </button>
        
        <div className="flex items-center space-x-4">
          <div className="text-sm text-gray-500">
            {isFormValid ? '已创建世界观数据，可以进入下一步' : `请至少创建一条世界观数据`}
          </div>
          
          <div className="flex items-center space-x-3">
            {/* 独立保存按钮 */}
            {onSaveOnly && (
              <button
                type="button"
                onClick={onSaveOnly}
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
                    保存世界观
                  </>
                )}
              </button>
            )}
            
            {/* 下一步按钮 */}
            <button
              type="button"
              onClick={onSaveAndContinue}
              disabled={!isFormValid || saving}
              className={`inline-flex items-center px-6 py-2 text-sm font-medium rounded-md transition-colors ${
                isFormValid && !saving
                  ? 'bg-blue-600 text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500'
                  : 'bg-gray-300 text-gray-500 cursor-not-allowed'
              }`}
            >
              {saving ? (
                <>
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                  保存中...
                </>
              ) : (
                <>
                  下一步
                  <ArrowRightIcon className="w-4 h-4 ml-2" />
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default BottomActionBar;