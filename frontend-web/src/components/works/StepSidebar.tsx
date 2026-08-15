import React from 'react';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';

interface Step {
  id: number;
  title: string;
  subtitle: string;
  icon: React.ComponentType<{ className?: string }>;
  status: 'completed' | 'active' | 'pending';
}

interface StepSidebarProps {
  steps: Step[];
  currentStep: number;
  onStepClick: (stepId: number) => void;
  className?: string;
}

const StepSidebar: React.FC<StepSidebarProps> = ({
  steps,
  currentStep,
  onStepClick,
  className = ''
}) => {
  const getStatusIcon = (status: string, stepIndex: number) => {
    switch (status) {
      case 'completed':
        return <CheckCircleIconSolid className="w-5 h-5 text-white" />;
      case 'active':
        return <span className="text-white font-semibold text-sm">{stepIndex + 1}</span>;
      case 'pending':
        return <span className="text-gray-400 font-semibold text-sm">{stepIndex + 1}</span>;
      default:
        return null;
    }
  };

  const getStatusStyle = (status: string) => {
    switch (status) {
      case 'completed':
        return 'bg-green-500 border-green-500';
      case 'active':
        return 'bg-blue-500 border-blue-500';
      case 'pending':
        return 'bg-gray-100 border-gray-200';
      default:
        return 'bg-gray-100 border-gray-200';
    }
  };

  return (
    <div className={`bg-white rounded-lg shadow-sm border border-gray-200 ${className}`}>
      <div className="p-6 border-b border-gray-100">
        <h3 className="text-lg font-semibold text-gray-900">创建流程</h3>
        <p className="text-sm text-gray-500 mt-1">按步骤完成作品创建</p>
      </div>
      
      <div className="p-6 space-y-4">
        {steps.map((step, index) => (
          <div 
            key={step.id}
            className={`relative flex items-start cursor-pointer group transition-all ${
              step.status === 'active' 
                ? 'bg-blue-50 rounded-lg p-3 -m-3' 
                : 'p-3 -m-3 hover:bg-gray-50 rounded-lg'
            }`}
            onClick={() => onStepClick(step.id)}
          >
            {/* 连接线 */}
            {index < steps.length - 1 && (
              <div className="absolute left-[22px] top-[46px] w-0.5 h-8 bg-gray-200" />
            )}
            
            {/* 步骤图标 */}
            <div className={`flex-shrink-0 w-10 h-10 rounded-full border-2 flex items-center justify-center ${getStatusStyle(step.status)}`}>
              {getStatusIcon(step.status, index)}
            </div>
            
            {/* 步骤内容 */}
            <div className="ml-4 flex-1">
              <h4 className={`text-sm font-medium ${
                step.status === 'active' ? 'text-blue-900' : 
                step.status === 'completed' ? 'text-gray-900' : 'text-gray-500'
              }`}>
                {step.title}
              </h4>
              <p className={`text-xs mt-1 ${
                step.status === 'active' ? 'text-blue-600' : 'text-gray-400'
              }`}>
                {step.subtitle}
              </p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default StepSidebar; 