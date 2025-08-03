import React from 'react';
import { CheckIcon } from '@heroicons/react/24/solid';
import { 
  BookOpenIcon,
  GlobeAltIcon,
  DocumentTextIcon,
  UserGroupIcon,
  ExclamationTriangleIcon,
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
export const WORKFLOW_MENU_STEPS: WorkFlowStep[] = [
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
    title: '矛盾体系',
    subtitle: '构建故事冲突框架',
    icon: ExclamationTriangleIcon,
    status: 'pending',
    path: '/workspace/works/create/conflicts'
  },
  {
    id: 3,
    title: '人物塑造',
    subtitle: '创建主要角色设定',
    icon: UserGroupIcon,
    status: 'pending',
    path: '/workspace/works/create/characters'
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

interface WorkflowMenuProps {
  steps?: WorkFlowStep[];
  currentStep: number;
  onStepClick: (stepId: number) => void;
  className?: string;
}

// 获取步骤状态样式
const getStepStatusStyles = (step: WorkFlowStep, index: number) => {
  switch (step.status) {
    case 'completed':
      return {
        container: 'border-green-300 bg-green-50 text-green-800 shadow-sm',
        number: 'bg-green-500 text-white'
      };
    case 'active':
      return {
        container: 'border-blue-400 bg-blue-50 text-blue-900 shadow-md ring-2 ring-blue-200',
        number: 'bg-blue-500 text-white'
      };
    default:
      return {
        container: 'border-gray-200 bg-gray-50 text-gray-600',
        number: 'bg-gray-400 text-white'
      };
  }
};

const WorkflowMenu: React.FC<WorkflowMenuProps> = ({
  steps = WORKFLOW_MENU_STEPS,
  currentStep,
  onStepClick,
  className = ''
}) => {
  return (
    <div className={`w-full overflow-hidden ${className}`}>
      {/* 响应式步骤指示器 */}
      <div className="bg-white rounded-2xl shadow-lg border border-gray-100 p-3 sm:p-4 lg:p-5">
        {/* 移动端和小屏幕：弹性布局，自动换行 */}
        <div className="flex flex-wrap lg:hidden gap-3 sm:gap-4 justify-center">
          {steps.map((step, index) => {
            const styles = getStepStatusStyles(step, index);
            const StepIcon = step.icon;
            const isActive = currentStep === index;
            const isCompleted = step.status === 'completed';
            const isClickable = true;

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
                
                {/* 图标 */}
                <div className="mb-2 flex justify-center">
                  <StepIcon className="w-6 h-6 sm:w-7 sm:h-7" />
                </div>
                
                {/* 标题 */}
                <h3 className="text-xs sm:text-sm font-semibold mb-1 leading-tight">
                  {step.title}
                </h3>
                
                {/* 副标题 */}
                <p className="text-xs text-gray-500 leading-tight line-clamp-2">
                  {step.subtitle}
                </p>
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
            const isClickable = true;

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
                    
                    {/* 图标 */}
                    <div className="mb-3 flex justify-center">
                      <StepIcon className="w-8 h-8 xl:w-10 xl:h-10" />
                    </div>
                    
                    {/* 标题 */}
                    <h3 className="text-sm xl:text-base font-semibold mb-2 leading-tight">
                      {step.title}
                    </h3>
                    
                    {/* 副标题 */}
                    <p className="text-xs xl:text-sm text-gray-500 leading-tight line-clamp-2">
                      {step.subtitle}
                    </p>
                  </div>
                  
                  {/* 连接线（除了最后一个步骤） */}
                  {index < steps.length - 1 && (
                    <div className="absolute top-1/2 left-full w-4 xl:w-6 h-0.5 bg-gray-300 transform -translate-y-1/2 z-0" />
                  )}
              </div>
            );
          })}
        </div>

        {/* 进度条 */}
        <div className="mt-4 sm:mt-6 flex items-center justify-center">
          <div className="flex items-center space-x-2 text-xs sm:text-sm text-gray-600">
            <span>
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
    </div>
  );
};

export default WorkflowMenu;