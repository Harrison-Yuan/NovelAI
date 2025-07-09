import React from 'react';
import { useAtom } from 'jotai';
import { currentStepAtom } from './createWorkAtoms';
import { 
  CheckCircleIcon,
  ClockIcon,
  RectangleStackIcon,
  UserGroupIcon
} from '@heroicons/react/24/outline';
import { StepSidebar, StepContainer } from '@/components/works';
import { Breadcrumb, createBreadcrumb } from '@/components/common';
import Step1BasicConfig from './Step1BasicConfig';
import Step2OutlineConfig from './Step2OutlineConfig';
import Step3LogicCheck from './Step3LogicCheck';
import Step4OptionalConfig from './Step4OptionalConfig';

const CreateWorkPage: React.FC = () => {
  const [currentStep, setCurrentStep] = useAtom(currentStepAtom);

  // 步骤配置
  const steps = [
    {
      id: 0,
      title: '基础配置',
      subtitle: '作品信息、世界观构建、人物塑造、矛盾体系搭建',
      icon: UserGroupIcon,
      status: currentStep > 0 ? 'completed' as const : currentStep === 0 ? 'active' as const : 'pending' as const
    },
    {
      id: 1,
      title: '大纲架构',
      subtitle: '构建故事结构和章节大纲',
      icon: RectangleStackIcon,
      status: currentStep > 1 ? 'completed' as const : currentStep === 1 ? 'active' as const : 'pending' as const
    },
    {
      id: 2,
      title: '逻辑检查',
      subtitle: '验证设定的合理性',
      icon: CheckCircleIcon,
      status: currentStep > 2 ? 'completed' as const : currentStep === 2 ? 'active' as const : 'pending' as const
    },
    {
      id: 3,
      title: '可选配置',
      subtitle: '添加额外设置',
      icon: ClockIcon,
      status: currentStep > 3 ? 'completed' as const : currentStep === 3 ? 'active' as const : 'pending' as const
    }
  ];

  const renderStepContent = () => {
    switch (currentStep) {
      case 0:
        return <Step1BasicConfig />;
      case 1:
        return <Step2OutlineConfig />;
      case 2:
        return <Step3LogicCheck />;
      case 3:
        return <Step4OptionalConfig />;
      default:
        return null;
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {/* 顶部导航栏 */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            {/* 面包屑导航 */}
            <Breadcrumb items={createBreadcrumb('createWork')} />
            
            {/* 步骤指示器 */}
            <div className="flex items-center space-x-2">
              <span className="text-sm text-gray-500">步骤</span>
              <span className="text-sm font-semibold text-blue-600">{currentStep + 1}</span>
              <span className="text-sm text-gray-400">/</span>
              <span className="text-sm text-gray-500">{steps.length}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-12 gap-8">
          {/* 左侧步骤导航 */}
          <div className="col-span-3">
            <StepSidebar
              steps={steps}
              currentStep={currentStep}
              onStepClick={setCurrentStep}
            />
          </div>

          {/* 右侧内容区域 */}
          <div className="col-span-9">
            <StepContainer
              title={steps[currentStep]?.title}
              subtitle={steps[currentStep]?.subtitle}
              currentStep={currentStep}
              totalSteps={steps.length}
            >
              {renderStepContent()}
            </StepContainer>
          </div>
        </div>
      </div>
    </div>
  );
};

export default CreateWorkPage;