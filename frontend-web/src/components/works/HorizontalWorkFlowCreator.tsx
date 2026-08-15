import React from 'react';
import { CheckIcon } from '@heroicons/react/24/solid';
import { 
  BookOpenIcon,
  GlobeAltIcon,
  DocumentTextIcon,
  UserGroupIcon,
  ExclamationTriangleIcon,
  ShieldCheckIcon,
  SparklesIcon,
  ClipboardDocumentListIcon,
  DocumentDuplicateIcon,
  PencilSquareIcon,
  CheckCircleIcon,
  CogIcon
} from '@heroicons/react/24/outline';

export interface WorkFlowStep {
  id: number;
  title: string;
  subtitle: string;
  icon: React.ComponentType<any>;
  status: 'pending' | 'active' | 'completed';
  path?: string;
}

// 完整的工作流程步骤定义
export const COMPLETE_WORKFLOW_STEPS: WorkFlowStep[] = [
  {
    id: 0,
    title: '主题与类型',
    subtitle: '选择作品类型和写作风格',
    icon: BookOpenIcon,
    status: 'pending',
    path: '/workspace/works/create/genre'
  },
  {
    id: 1,
    title: '世界观构建',
    subtitle: '构建故事世界观设定',
    icon: GlobeAltIcon,
    status: 'pending',
    path: '/workspace/works/create/worldbuilding'
  },
  {
    id: 2,
    title: '人物塑造',
    subtitle: '创建主要角色设定',
    icon: UserGroupIcon,
    status: 'pending',
    path: '/workspace/works/create/characters'
  },
  {
    id: 3,
    title: '矛盾体系',
    subtitle: '构建故事冲突框架',
    icon: ExclamationTriangleIcon,
    status: 'pending',
    path: '/workspace/works/create/conflicts'
  },
  {
    id: 4,
    title: '大纲架构',
    subtitle: '设计故事结构框架',
    icon: DocumentTextIcon,
    status: 'pending',
    path: '/workspace/works/create/outline'
  },
  {
    id: 5,
    title: '章节摘要',
    subtitle: '基于元大纲生成各章节摘要',
    icon: ClipboardDocumentListIcon,
    status: 'pending',
    path: '/workspace/works/create/summary'
  },
  {
    id: 6,
    title: '章节细纲',
    subtitle: '基于章节摘要生成详细场景细纲',
    icon: DocumentDuplicateIcon,
    status: 'pending',
    path: '/workspace/works/create/detailed-outline'
  },
  {
    id: 7,
    title: '正文内容',
    subtitle: '基于章节细纲生成最终正文内容',
    icon: PencilSquareIcon,
    status: 'pending',
    path: '/workspace/works/create/content'
  },
  {
    id: 8,
    title: '逻辑检查',
    subtitle: '检查故事逻辑完整性',
    icon: CheckCircleIcon,
    status: 'pending',
    path: '/workspace/works/create/logic-check'
  },
  {
    id: 9,
    title: '可选配置',
    subtitle: '完善作品细节外设置',
    icon: CogIcon,
    status: 'pending',
    path: '/workspace/works/create/optional-config'
  }
];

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
    <div className={`w-full overflow-hidden ${className}`}>
      {/* 响应式步骤指示器 */}
      <div className="bg-white rounded-2xl shadow-lg border border-gray-100 p-3 sm:p-4 lg:p-5 mb-4">
        {/* 移动端和小屏幕：弹性布局，自动换行 */}
        <div className="flex flex-wrap lg:hidden gap-3 sm:gap-4 justify-center">
          {steps.map((step, index) => {
            const styles = getStepStatusStyles(step, index);
            const StepIcon = step.icon;
            const isActive = currentStep === index;
            const isCompleted = step.status === 'completed';
            const isClickable = true; // 移除依赖限制，允许点击任何步骤进行调试

            return (
              <div
                key={step.id}
                className={`
                  relative p-3 sm:p-4 rounded-xl border-2 transition-all duration-300 cursor-pointer
                  text-center flex-shrink-0 w-32 sm:w-36 md:w-40
                  ${styles.container}
                  ${isClickable ? 'hover:transform hover:-translate-y-1' : 'cursor-not-allowed opacity-60'}
                `}
                onClick={() => isClickable && onStepClick(index)}
              >
                {/* 步骤编号角标 */}
                <div className={`
                  absolute -top-2 -right-2 w-6 h-6 rounded-full flex items-center justify-center
                  text-xs font-bold shadow-lg transition-all duration-300
                  ${styles.number}
                `}>
                  {isCompleted ? (
                    <CheckIcon className="w-3 h-3" />
                  ) : (
                    index + 1
                  )}
                </div>

                {/* 图标区域 */}
                <div className={`
                  w-10 h-10 sm:w-12 sm:h-12 rounded-xl flex items-center justify-center mx-auto mb-2
                  shadow-md transition-all duration-300
                  ${styles.iconBg}
                `}>
                  {isCompleted ? (
                    <CheckIcon className="w-5 h-5 sm:w-6 sm:h-6 text-white" />
                  ) : (
                    <StepIcon className={`w-5 h-5 sm:w-6 sm:h-6 ${styles.iconColor}`} />
                  )}
                </div>

                {/* 标题区域 */}
                <div>
                  <h3 className={`text-xs sm:text-sm font-bold mb-1 transition-colors duration-300 ${styles.title}`}>
                    {step.title}
                  </h3>
                  <p className={`text-xs leading-tight transition-colors duration-300 ${styles.subtitle} hidden sm:block`}>
                    {step.subtitle}
                  </p>
                </div>

                {/* 活跃状态的装饰 */}
                {isActive && (
                  <div className="absolute inset-0 rounded-xl bg-gradient-to-br from-blue-400/10 to-indigo-500/10 animate-pulse"></div>
                )}
              </div>
            );
          })}
        </div>

        {/* 大屏幕：网格布局 */}
        <div className="hidden lg:grid grid-cols-1 xl:grid-cols-6 lg:grid-cols-4 gap-4 xl:gap-6 relative">
          {steps.map((step, index) => {
            const styles = getStepStatusStyles(step, index);
            const StepIcon = step.icon;
            const isActive = currentStep === index;
            const isCompleted = step.status === 'completed';
            const isClickable = true; // 移除依赖限制，允许点击任何步骤进行调试

            return (
              <div key={step.id} className="relative z-10 flex flex-col items-center group">
                  {/* 步骤卡片 */}
                  <div
                    className={`
                      relative p-3 xl:p-4 rounded-2xl border-2 transition-all duration-300 cursor-pointer
                      w-full text-center
                      ${styles.container}
                      ${isClickable ? 'hover:transform hover:-translate-y-1' : 'cursor-not-allowed opacity-60'}
                    `}
                    onClick={() => isClickable && onStepClick(index)}
                  >
                    {/* 步骤编号角标 */}
                    <div className={`
                      absolute -top-3 -right-3 w-7 h-7 xl:w-8 xl:h-8 rounded-full flex items-center justify-center
                      text-sm font-bold shadow-lg transition-all duration-300
                      ${styles.number}
                    `}>
                      {isCompleted ? (
                        <CheckIcon className="w-4 h-4 xl:w-5 xl:h-5" />
                      ) : (
                        index + 1
                      )}
                    </div>

                    {/* 图标区域 */}
                    <div className={`
                      w-12 h-12 xl:w-16 xl:h-16 rounded-2xl flex items-center justify-center mx-auto mb-3 xl:mb-4
                      shadow-lg transition-all duration-300
                      ${styles.iconBg}
                    `}>
                      {isCompleted ? (
                        <CheckIcon className="w-6 h-6 xl:w-8 xl:h-8 text-white" />
                      ) : (
                        <StepIcon className={`w-6 h-6 xl:w-8 xl:h-8 ${styles.iconColor}`} />
                      )}
                    </div>

                    {/* 标题区域 */}
                    <div>
                      <h3 className={`text-sm xl:text-lg font-bold mb-1 xl:mb-2 transition-colors duration-300 ${styles.title}`}>
                        {step.title}
                      </h3>
                      <p className={`text-xs xl:text-sm leading-relaxed transition-colors duration-300 ${styles.subtitle}`}>
                        {step.subtitle}
                      </p>
                    </div>

                    {/* 活跃状态的装饰 */}
                    {isActive && (
                      <div className="absolute inset-0 rounded-2xl bg-gradient-to-br from-blue-400/10 to-indigo-500/10 animate-pulse"></div>
                    )}
                  </div>

                  {/* 状态标签 */}
                  <div className="mt-3 xl:mt-4">
                    {isCompleted && (
                      <span className="inline-flex items-center px-2 xl:px-3 py-1 rounded-full text-xs font-medium bg-green-100 text-green-800 border border-green-200">
                        <CheckIcon className="w-3 h-3 mr-1" />
                        已完成
                      </span>
                    )}
                    {isActive && !isCompleted && (
                      <span className="inline-flex items-center px-2 xl:px-3 py-1 rounded-full text-xs font-medium bg-blue-100 text-blue-800 border border-blue-200">
                        <div className="w-2 h-2 bg-blue-500 rounded-full mr-2 animate-pulse"></div>
                        进行中
                      </span>
                    )}
                    {!isActive && !isCompleted && (
                      <span className="inline-flex items-center px-2 xl:px-3 py-1 rounded-full text-xs font-medium bg-gray-100 text-gray-600 border border-gray-200">
                        待进行
                      </span>
                    )}
                  </div>
                </div>
            );
          })}
        </div>

        {/* 进度提示 */}
        <div className="mt-3 text-center">
          <div className="inline-flex items-center space-x-1.5 px-2.5 py-1.5 bg-gray-50 rounded-full border border-gray-200">
            <span className="text-xs text-gray-600">总进度:</span>
            <span className="text-xs font-semibold text-gray-800">
              第 {currentStep + 1} 步，共 {steps.length} 步
            </span>
            <div className="w-12 bg-gray-200 rounded-full h-1.5 ml-1.5">
              <div 
                className="bg-gradient-to-r from-blue-500 to-indigo-600 h-1.5 rounded-full transition-all duration-500"
                style={{ width: `${((currentStep + 1) / steps.length) * 100}%` }}
              ></div>
            </div>
          </div>
        </div>
      </div>

      {/* 内容区域 */}
      <div className="bg-white rounded-2xl shadow-lg border border-gray-100 overflow-hidden">
        {/* 内容头部 */}
        <div className="bg-gradient-to-r from-gray-50 to-white border-b border-gray-100 px-4 sm:px-6 lg:px-8 py-4 sm:py-6">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 sm:gap-0">
            <div>
              <h2 className="text-xl sm:text-2xl font-bold text-gray-900 mb-1 sm:mb-2">
                {steps[currentStep]?.title}
              </h2>
              <p className="text-sm sm:text-base text-gray-600">
                {steps[currentStep]?.subtitle}
              </p>
            </div>
            <div className="flex items-center space-x-2 text-xs sm:text-sm text-gray-500">
              <span>步骤</span>
              <span className="font-semibold text-blue-600">{currentStep + 1}</span>
              <span>/</span>
              <span>{steps.length}</span>
            </div>
          </div>
        </div>

        {/* 内容主体 */}
        <div className="p-4 sm:p-6 lg:p-8">
          {children}
        </div>
      </div>
    </div>
  );
};

export default HorizontalWorkFlowCreator;