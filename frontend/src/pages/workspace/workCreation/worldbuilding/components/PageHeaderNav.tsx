import React from 'react';

interface PageHeaderNavProps {
  completionProgress: number;
  totalSteps: number;
  isEditMode?: boolean;
  workTitle?: string;
}

const PageHeaderNav: React.FC<PageHeaderNavProps> = ({
  completionProgress,
  totalSteps,
  isEditMode = false,
  workTitle
}) => {
  return (
    <div className="bg-white border-b border-gray-200">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* 页面标题 */}
          <div className="flex items-center space-x-3">
            <h1 className="text-xl font-semibold text-gray-900">
              {isEditMode ? '编辑世界观' : '世界观构建'}
            </h1>
            {isEditMode && workTitle && (
              <span className="text-sm text-gray-500">- {workTitle}</span>
            )}
          </div>
          
          {/* 步骤指示器和进度 */}
          <div className="flex items-center space-x-4">
            {isEditMode && workTitle && (
              <div className="text-sm text-gray-600">
                <span className="font-medium">编辑作品:</span> {workTitle}
              </div>
            )}
            <div className="flex items-center space-x-2">
              <span className="text-sm text-gray-500">完成度</span>
              <div className="w-16 bg-gray-200 rounded-full h-2">
                <div 
                  className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${(completionProgress / totalSteps) * 100}%` }}
                />
              </div>
              <span className="text-sm font-medium text-gray-700">{completionProgress}/{totalSteps}</span>
            </div>
            
            <div className="flex items-center space-x-2">
              <span className="text-sm text-gray-500">步骤</span>
              <span className="text-sm font-semibold text-blue-600">2</span>
              <span className="text-sm text-gray-400">/</span>
              <span className="text-sm text-gray-500">2</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default PageHeaderNav;