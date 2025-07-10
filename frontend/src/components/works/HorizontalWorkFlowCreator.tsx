import React from 'react';
import { CheckIcon } from '@heroicons/react/24/solid';

export interface WorkFlowStep {
  id: number;
  title: string;
  subtitle: string;
  icon: React.ComponentType<any>;
  status: 'pending' | 'active' | 'completed';
}

interface HorizontalWorkFlowCreatorProps {
  steps: WorkFlowStep[];
  currentStep: number;
  onStepClick: (stepId: number) => void;
  children: React.ReactNode;
  className?: string;
}

export const HorizontalWorkFlowCreator: React.FC<HorizontalWorkFlowCreatorProps> = ({
  steps,
  currentStep,
  onStepClick,
  children,
  className = ''
}) => {
  const getStepStatusStyles = (step: WorkFlowStep, index: number) => {
    const isActive = currentStep === index;
    const isCompleted = step.status === 'completed';
    
    if (isCompleted) {
      return {
        container: 'bg-gradient-to-br from-green-50 to-emerald-50 border-green-200 shadow-green-100',
        iconBg: 'bg-gradient-to-br from-green-500 to-emerald-600',
        iconColor: 'text-white',
        title: 'text-green-800',
        subtitle: 'text-green-600',
        number: 'bg-green-500 text-white'
      };
    } else if (isActive) {
      return {
        container: 'bg-gradient-to-br from-blue-50 to-indigo-50 border-blue-300 shadow-blue-200 ring-2 ring-blue-200',
        iconBg: 'bg-gradient-to-br from-blue-500 to-indigo-600',
        iconColor: 'text-white',
        title: 'text-blue-900',
        subtitle: 'text-blue-700',
        number: 'bg-blue-500 text-white'
      };
    } else {
      return {
        container: 'bg-white border-gray-200 hover:border-gray-300 hover:shadow-md',
        iconBg: 'bg-gray-100',
        iconColor: 'text-gray-400',
        title: 'text-gray-500',
        subtitle: 'text-gray-400',
        number: 'bg-gray-300 text-gray-600'
      };
    }
  };

  const getConnectorStyles = (index: number) => {
    const currentStepCompleted = steps[index]?.status === 'completed';
    const nextStepActive = currentStep === index + 1;
    const nextStepCompleted = steps[index + 1]?.status === 'completed';
    
    if (currentStepCompleted || nextStepCompleted) {
      return 'border-green-300 bg-gradient-to-r from-green-300 to-green-400';
    } else if (nextStepActive) {
      return 'border-blue-300 bg-gradient-to-r from-blue-300 to-blue-400';
    } else {
      return 'border-gray-200 bg-gray-200';
    }
  };

  return (
    <div className={`w-full ${className}`}>
      {/* 横向步骤指示器 */}
      <div className="bg-white rounded-2xl shadow-lg border border-gray-100 p-8 mb-8">
        <div className="flex items-center justify-between relative">
          {steps.map((step, index) => {
            const styles = getStepStatusStyles(step, index);
            const StepIcon = step.icon;
            const isActive = currentStep === index;
            const isCompleted = step.status === 'completed';
            const isClickable = index <= currentStep || step.status === 'completed';

            return (
              <React.Fragment key={step.id}>
                {/* 步骤项 */}
                <div className="relative z-10 flex flex-col items-center group">
                  {/* 步骤卡片 */}
                  <div
                    className={`
                      relative p-6 rounded-2xl border-2 transition-all duration-300 cursor-pointer
                      min-w-[200px] text-center
                      ${styles.container}
                      ${isClickable ? 'hover:transform hover:-translate-y-1' : 'cursor-not-allowed opacity-60'}
                    `}
                    onClick={() => isClickable && onStepClick(index)}
                  >
                    {/* 步骤编号角标 */}
                    <div className={`
                      absolute -top-3 -right-3 w-8 h-8 rounded-full flex items-center justify-center
                      text-sm font-bold shadow-lg transition-all duration-300
                      ${styles.number}
                    `}>
                      {isCompleted ? (
                        <CheckIcon className="w-5 h-5" />
                      ) : (
                        index + 1
                      )}
                    </div>

                    {/* 图标区域 */}
                    <div className={`
                      w-16 h-16 rounded-2xl flex items-center justify-center mx-auto mb-4
                      shadow-lg transition-all duration-300
                      ${styles.iconBg}
                    `}>
                      {isCompleted ? (
                        <CheckIcon className="w-8 h-8 text-white" />
                      ) : (
                        <StepIcon className={`w-8 h-8 ${styles.iconColor}`} />
                      )}
                    </div>

                    {/* 标题区域 */}
                    <div>
                      <h3 className={`text-lg font-bold mb-2 transition-colors duration-300 ${styles.title}`}>
                        {step.title}
                      </h3>
                      <p className={`text-sm leading-relaxed transition-colors duration-300 ${styles.subtitle}`}>
                        {step.subtitle}
                      </p>
                    </div>

                    {/* 活跃状态的装饰 */}
                    {isActive && (
                      <div className="absolute inset-0 rounded-2xl bg-gradient-to-br from-blue-400/10 to-indigo-500/10 animate-pulse"></div>
                    )}
                  </div>

                  {/* 状态标签 */}
                  <div className="mt-4">
                    {isCompleted && (
                      <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-green-100 text-green-800 border border-green-200">
                        <CheckIcon className="w-3 h-3 mr-1" />
                        已完成
                      </span>
                    )}
                    {isActive && !isCompleted && (
                      <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-blue-100 text-blue-800 border border-blue-200">
                        <div className="w-2 h-2 bg-blue-500 rounded-full mr-2 animate-pulse"></div>
                        进行中
                      </span>
                    )}
                    {!isActive && !isCompleted && (
                      <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-gray-100 text-gray-600 border border-gray-200">
                        待进行
                      </span>
                    )}
                  </div>
                </div>

                {/* 连接线 */}
                {index < steps.length - 1 && (
                  <div className="flex-1 relative px-4">
                    <div className={`
                      h-1 w-full rounded-full transition-all duration-500 border-t-2
                      ${getConnectorStyles(index)}
                    `}>
                      {/* 连接线上的装饰点 */}
                      <div className="absolute top-1/2 left-1/2 transform -translate-x-1/2 -translate-y-1/2">
                        <div className={`
                          w-3 h-3 rounded-full border-2 border-white shadow-sm
                          ${getConnectorStyles(index).includes('green') ? 'bg-green-400' : 
                            getConnectorStyles(index).includes('blue') ? 'bg-blue-400' : 'bg-gray-300'}
                        `}></div>
                      </div>
                    </div>
                  </div>
                )}
              </React.Fragment>
            );
          })}
        </div>

        {/* 进度提示 */}
        <div className="mt-8 text-center">
          <div className="inline-flex items-center space-x-2 px-4 py-2 bg-gray-50 rounded-full border border-gray-200">
            <span className="text-sm text-gray-600">总进度:</span>
            <span className="text-sm font-semibold text-gray-800">
              第 {currentStep + 1} 步，共 {steps.length} 步
            </span>
            <div className="w-20 bg-gray-200 rounded-full h-2 ml-2">
              <div 
                className="bg-gradient-to-r from-blue-500 to-indigo-600 h-2 rounded-full transition-all duration-500"
                style={{ width: `${((currentStep + 1) / steps.length) * 100}%` }}
              ></div>
            </div>
          </div>
        </div>
      </div>

      {/* 内容区域 */}
      <div className="bg-white rounded-2xl shadow-lg border border-gray-100 overflow-hidden">
        {/* 内容头部 */}
        <div className="bg-gradient-to-r from-gray-50 to-white border-b border-gray-100 px-8 py-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-2xl font-bold text-gray-900 mb-2">
                {steps[currentStep]?.title}
              </h2>
              <p className="text-gray-600">
                {steps[currentStep]?.subtitle}
              </p>
            </div>
            <div className="flex items-center space-x-2 text-sm text-gray-500">
              <span>步骤</span>
              <span className="font-semibold text-blue-600">{currentStep + 1}</span>
              <span>/</span>
              <span>{steps.length}</span>
            </div>
          </div>
        </div>

        {/* 内容主体 */}
        <div className="p-8">
          {children}
        </div>
      </div>
    </div>
  );
};

export default HorizontalWorkFlowCreator; 