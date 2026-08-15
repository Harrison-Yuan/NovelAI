import React from 'react';

interface StepContainerProps {
  title: string;
  subtitle: string;
  currentStep: number;
  totalSteps: number;
  children: React.ReactNode;
  className?: string;
}

const StepContainer: React.FC<StepContainerProps> = ({
  title,
  subtitle,
  currentStep,
  totalSteps,
  children,
  className = ''
}) => {
  const progressPercentage = ((currentStep + 1) / totalSteps) * 100;

  return (
    <div className={`bg-white rounded-lg shadow-sm border border-gray-200 ${className}`}>
      {/* 内容头部 */}
      <div className="p-6 border-b border-gray-100">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl font-semibold text-gray-900">
              {title}
            </h2>
            <p className="text-sm text-gray-500 mt-1">
              {subtitle}
            </p>
          </div>
          
          {/* 进度条 */}
          <div className="flex items-center space-x-3">
            <div className="w-32 bg-gray-200 rounded-full h-2">
              <div 
                className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                style={{ width: `${progressPercentage}%` }}
              />
            </div>
            <span className="text-sm text-gray-500 font-medium">
              {Math.round(progressPercentage)}%
            </span>
          </div>
        </div>
      </div>
      
      {/* 内容主体 */}
      <div className="p-6">
        {children}
      </div>
    </div>
  );
};

export default StepContainer; 