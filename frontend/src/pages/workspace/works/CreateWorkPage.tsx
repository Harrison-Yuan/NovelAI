import React from 'react';
import { useSearchParams } from 'react-router-dom';
import { WorkCreationMenu, WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';
import { getWorkThemeConfig } from '@/api/works';
import { validateWorkId } from '@/utils/workIdValidator';
import Step1BasicConfig from './Step1BasicConfig';
import Step2OutlineConfig from './Step2OutlineConfig';
import Step3LogicCheck from './Step3LogicCheck';
import Step4OptionalConfig from './Step4OptionalConfig';
import { useEffect, useState } from 'react';
import { useAtom } from 'jotai';
import { currentStepAtom } from './createWorkAtoms';
import { Alert, Card } from '@/components/ui';
import { Loader2, Users, Layers, CheckCircle, Clock } from 'lucide-react';

const CreateWorkPage = () => {
  const [currentStep, setCurrentStep] = useAtom(currentStepAtom);
  const [searchParams] = useSearchParams();
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isMenuCollapsed, setIsMenuCollapsed] = useState(false);
  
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
          // 使用验证工具验证workId
          const validation = validateWorkId(workId);
          if (!validation.isValid) {
            setError(validation.message || '无效的作品ID');
            setIsLoading(false);
            return;
          }
          
          // 获取作品主题配置
          const response = await getWorkThemeConfig(workId);
          // 处理响应数据
          if (response.success && response.data) {
            // 注意：新的主题配置接口只包含基础主题信息
            // 可以根据主题配置数据判断一些基本的完成状态
            const stepTheme = response.data;
            
            // 简单判断第一步是否完成
            const step1Completed = stepTheme.work_name && stepTheme.novel_genre && stepTheme.writing_style;
            if (step1Completed) {
              setCurrentStep(1); // 如果基础配置完成，默认进入第二步
            }
            
            // 作品主题配置加载成功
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

  // 当前步骤ID映射
  const getCurrentStepId = () => {
    switch (currentStep) {
      case 0: return 'genre';
      case 1: return 'outline';
      case 2: return 'logic-check';
      case 3: return 'optional-config';
      default: return 'genre';
    }
  };
  
  const currentStepId = getCurrentStepId();

  // 渲染当前步骤内容
  const renderStepContent = () => {
    const stepProps = {
      workId: workId || undefined,
      isEditMode
    } as any;
    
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

  // 渲染函数
  const renderContent = () => {
    if (isLoading) {
      return (
        <div className="flex items-center justify-center h-64">
          <Loader2 className="w-8 h-8 animate-spin text-indigo-500" />
          <span className="ml-2">加载中...</span>
        </div>
      );
    }

    if (error) {
      return (
        <Card className="my-4 p-4">
          <Alert variant="destructive">
            <p className="font-medium">加载失败</p>
            <p>{error}</p>
          </Alert>
          <div className="mt-4">
            <a href="/workspace/works" className="text-blue-500 hover:underline">
              返回作品列表
            </a>
          </div>
        </Card>
      );
    }

    // 正常内容渲染
    return (
      <div className="flex min-h-screen bg-gray-50">
        {/* 左侧导航菜单 */}
        <div className={`${isMenuCollapsed ? 'w-16' : 'w-80'} bg-white shadow-sm border-r border-gray-200 transition-all duration-300`}>
          <WorkCreationMenu
            currentStep={currentStepId}
            isCollapsed={isMenuCollapsed}
            onToggleCollapse={() => setIsMenuCollapsed(!isMenuCollapsed)}
            onStepClick={(stepId, path) => {
              // 对于逻辑检查和可选配置步骤，映射到当前页面的步骤
              if (stepId === 'logic-check') {
                setCurrentStep(2);
              } else if (stepId === 'optional-config') {
                setCurrentStep(3);
              } else {
                // 其他步骤跳转到对应页面
                const targetUrl = workId 
                  ? `${path}?workId=${workId}`
                  : path;
                window.location.href = targetUrl;
              }
            }}
            showProgress={true}
          />
        </div>
        
        {/* 右侧主内容区域 */}
        <div className="flex-1" style={{ paddingLeft: '30px', paddingRight: '24px', paddingTop: '24px', paddingBottom: '24px' }}>
          {renderStepContent()}
        </div>
      </div>
    );
  };

  return renderContent();
};

export default CreateWorkPage;