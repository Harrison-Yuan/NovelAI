import React from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { workCreationSteps } from '../index';

interface WorkStepNavigationProps {
  currentStep?: string;
}

const WorkStepNavigation: React.FC<WorkStepNavigationProps> = ({ currentStep }) => {
  const navigate = useNavigate();
  const location = useLocation();
  
  // 如果没有提供currentStep，则从当前URL中解析
  const activeStep = currentStep || location.pathname.split('/').pop() || 'inspiration';
  
  // 获取当前步骤索引
  const currentStepIndex = workCreationSteps.findIndex(step => step.id === activeStep);
  
  return (
    <div className="mb-6">
      <div className="flex items-center justify-between">
        {workCreationSteps.map((step, index) => (
          <React.Fragment key={step.id}>
            {/* 步骤点 */}
            <div className="flex flex-col items-center">
              <div 
                className={`flex items-center justify-center w-10 h-10 rounded-full border-2 ${
                  index < currentStepIndex 
                    ? 'bg-indigo-600 border-indigo-600 text-white' // 已完成
                    : index === currentStepIndex
                      ? 'bg-white border-indigo-600 text-indigo-600' // 当前
                      : 'bg-gray-700 border-gray-500 text-gray-400' // 未完成
                } transition-colors`}
                onClick={() => {
                  // 只允许点击已完成的步骤
                  if (index <= currentStepIndex) {
                    navigate(step.path);
                  }
                }}
                style={{ cursor: index <= currentStepIndex ? 'pointer' : 'default' }}
              >
                {index < currentStepIndex ? (
                  // 已完成步骤显示对勾
                  <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                  </svg>
                ) : (
                  // 未完成或当前步骤显示数字
                  <span>{index + 1}</span>
                )}
              </div>
              <span 
                className={`mt-2 text-sm font-medium ${
                  index === currentStepIndex 
                    ? 'text-white' // 当前步骤
                    : 'text-gray-400' // 其他步骤
                }`}
              >
                {step.title}
              </span>
            </div>
            
            {/* 连接线 */}
            {index < workCreationSteps.length - 1 && (
              <div 
                className={`flex-1 border-t-2 mx-4 ${
                  index < currentStepIndex 
                    ? 'border-indigo-600' // 已完成
                    : 'border-gray-600' // 未完成
                }`}
              />
            )}
          </React.Fragment>
        ))}
      </div>
      
      {/* 当前步骤描述 */}
      <div className="mt-4 text-center text-sm text-gray-300">
        {workCreationSteps[currentStepIndex]?.description}
      </div>
    </div>
  );
};

export default WorkStepNavigation; 