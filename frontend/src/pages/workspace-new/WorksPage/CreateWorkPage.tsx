import React, { useEffect, useState } from 'react';
import { useAtom } from 'jotai';
import { useSearchParams } from 'react-router-dom';
import { currentStepAtom } from './createWorkAtoms';
import { 
  CheckCircleIcon,
  ClockIcon,
  RectangleStackIcon,
  UserGroupIcon
} from '@heroicons/react/24/outline';
import { HorizontalWorkFlowCreator, type WorkFlowStep } from '@/components/works';
import { Breadcrumb, createBreadcrumb } from '@/components/common';
import { getWorkBasicConfig } from '@/api/works';
import { WorkCompleteConfig } from '@/types/api';
import Step1BasicConfig from './Step1BasicConfig';
import Step2OutlineConfig from './Step2OutlineConfig';
import Step3LogicCheck from './Step3LogicCheck';
import Step4OptionalConfig from './Step4OptionalConfig';

const CreateWorkPage: React.FC = () => {
  const [currentStep, setCurrentStep] = useAtom(currentStepAtom);
  const [searchParams] = useSearchParams();
  const [workConfig, setWorkConfig] = useState<WorkCompleteConfig | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  // 检测是否为编辑模式
  const workId = searchParams.get('workId');
  const isEditMode = !!workId;
  
  // 获取作品配置数据（编辑模式下）
  useEffect(() => {
    if (isEditMode && workId) {
      const loadWorkConfig = async () => {
        setIsLoading(true);
        setError(null);
        
        try {
          // 获取作品配置
          const response = await getWorkBasicConfig(workId);
          // 处理响应数据
          if (response.success && response.data) {
            // 注意：新的基础配置接口不包含完整的步骤状态信息
            // 可以根据基础配置数据判断一些基本的完成状态
            const stepTheme = response.data.stepTheme;
            const stepWorld = response.data.stepWorld;
            
            // 简单判断第一步是否完成
            const step1Completed = stepTheme.work_name && stepTheme.novel_genre && stepTheme.writing_style;
            if (step1Completed) {
              setCurrentStep(1); // 如果基础配置完成，默认进入第二步
            }
            
            // 作品基础配置加载成功
          } else {
            setError(response.message || '获取作品配置失败');
          }
        } catch (err: any) {
          console.error('获取作品配置失败:', err);
          setError(err.message || '获取作品配置失败');
        } finally {
          setIsLoading(false);
        }
      };
      
      loadWorkConfig();
    }
  }, [workId, isEditMode, setCurrentStep]);

  // 步骤配置 - 适配横向工作流组件
  const steps: WorkFlowStep[] = [
    {
      id: 0,
      title: '基础配置',
      subtitle: '作品信息、世界观构建、人物塑造、矛盾体系搭建',
      icon: UserGroupIcon,
      status: workConfig?.step_status?.steps_completed[0] 
        ? 'completed' as const 
        : currentStep === 0 
          ? 'active' as const 
          : 'pending' as const
    },
    {
      id: 1,
      title: '大纲架构',
      subtitle: '构建故事结构和章节大纲',
      icon: RectangleStackIcon,
      status: workConfig?.step_status?.steps_completed[1] 
        ? 'completed' as const 
        : currentStep === 1 
          ? 'active' as const 
          : 'pending' as const
    },
    {
      id: 2,
      title: '逻辑检查',
      subtitle: '验证设定的合理性',
      icon: CheckCircleIcon,
      status: workConfig?.step_status?.steps_completed[2] 
        ? 'completed' as const 
        : currentStep === 2 
          ? 'active' as const 
          : 'pending' as const
    },
    {
      id: 3,
      title: '可选配置',
      subtitle: '添加额外设置',
      icon: ClockIcon,
      status: workConfig?.step_status?.steps_completed[3] 
        ? 'completed' as const 
        : currentStep === 3 
          ? 'active' as const 
          : 'pending' as const
    }
  ];

  const renderStepContent = () => {
    // 传递workConfig和workId给步骤组件，用于数据回显
    const stepProps = {
      workConfig,
      workId: workId || undefined,
      isEditMode
    };
    
    switch (currentStep) {
      case 0:
        return <Step1BasicConfig {...stepProps} />;
      case 1:
        return <Step2OutlineConfig {...stepProps} />;
      case 2:
        return <Step3LogicCheck {...stepProps} />;
      case 3:
        return <Step4OptionalConfig {...stepProps} />;
      default:
        return null;
    }
  };

  // 如果在编辑模式下且正在加载，显示加载状态
  if (isEditMode && isLoading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-indigo-500 mx-auto mb-4"></div>
          <p className="text-gray-600">正在加载作品配置...</p>
        </div>
      </div>
    );
  }

  // 如果加载失败，显示错误信息
  if (isEditMode && error) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-600 mb-4">加载作品配置失败: {error}</p>
          <button 
            onClick={() => window.history.back()}
            className="px-4 py-2 bg-gray-500 text-white rounded hover:bg-gray-600"
          >
            返回
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-50 to-blue-50/30">
      {/* 顶部导航栏 */}
      <div className="bg-white/90 backdrop-blur-sm border-b border-gray-200 sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            {/* 面包屑导航 */}
            <Breadcrumb items={createBreadcrumb(isEditMode ? 'editWork' : 'createWork')} />
            
            {/* 作品信息 */}
            <div className="flex items-center space-x-4">
              {isEditMode && (
                <div className="hidden sm:flex items-center space-x-2 px-3 py-1.5 bg-blue-50 rounded-lg border border-blue-200">
                  <div className="w-2 h-2 bg-blue-500 rounded-full"></div>
                  <span className="text-sm font-medium text-blue-800">编辑模式</span>
                </div>
              )}
              
              <div className="flex items-center space-x-2 text-sm text-gray-600">
                <span>当前进度:</span>
                <span className="font-semibold text-blue-600">{currentStep + 1}</span>
                <span>/</span>
                <span>{steps.length}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 主要内容区域 */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <HorizontalWorkFlowCreator
          steps={steps}
          currentStep={currentStep}
          onStepClick={setCurrentStep}
          className="animate-fadeIn"
        >
          {renderStepContent()}
        </HorizontalWorkFlowCreator>
      </div>
    </div>
  );
};

export default CreateWorkPage;