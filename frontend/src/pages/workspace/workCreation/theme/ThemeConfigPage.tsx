import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAtom } from 'jotai';
import { 
  BookOpenIcon,
  PencilSquareIcon,
  CheckCircleIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  RectangleStackIcon,
  SparklesIcon
} from '@heroicons/react/24/outline';
import { SuccessCelebration, SuccessCelebrationRef, UniversalActionBar, ConfigPageLayout, PromptTemplateEditor, StreamingInput } from '@/components/common';
import WorkInfoDisplay from '@/components/common/WorkInfoDisplay';
import { WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';
import { message } from '@/components/ui';
import { workBasicInfoAtom } from '@/store/workConfigStore';
import { createWork, updateWork, getWorkStepThemeConfig, WorkCreateData, updateWorkStepThemeConfig } from '@/api/works';
import { useCurrentWork } from '@/hooks/useCurrentWork';
import fetchApi from '@/utils/fetchClient';

// 导入数据和组件

import { Input } from '@/components/ui/input';

// 页面数据结构
interface ThemeConfigData {
  workTitle: string;
  protagonistArchetype: string;
  coreTheme: string;
}

const ThemeConfigPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { currentWork, getCurrentWorkId } = useCurrentWork();
  const [themeConfigData, setThemeConfigData] = useState<ThemeConfigData>({
    workTitle: '',
    protagonistArchetype: '',
    coreTheme: ''
  });
  const [basicInfo, setBasicInfo] = useAtom(workBasicInfoAtom);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const initializedRef = useRef(false);
  
  // 庆祝动画组件引用
  const celebrationRef = useRef<SuccessCelebrationRef>(null);
  
  // 获取全局状态
  const globalWorkId = currentWork?.id;
  const isCreatePath = location.pathname.includes('/create/');
  
  // 判断模式：有全局作品ID则为编辑模式，否则为创建模式
  const isEditMode = !!globalWorkId;
  const isCreateMode = !globalWorkId;
  const workId = globalWorkId;

  // 加载作品数据（响应全局作品状态变化）
  useEffect(() => {
    const loadWorkData = async () => {
      if (isCreateMode) {
        // 创建新作品模式：重置为初始化数据
        const initialData = {
          workTitle: '',
          protagonistArchetype: '',
          coreTheme: ''
        };
        setThemeConfigData(initialData);
        updateGlobalState(initialData);
        setError(null);
        initializedRef.current = true;
      } else if (isEditMode && workId) {
        // 编辑模式：同时获取主题配置和基本配置数据用于回显
        // 如果已经初始化过且数据存在，则跳过API调用
        if (initializedRef.current && themeConfigData.workTitle) {
          return;
        }
        setLoading(true);
        setError(null);
        
        try {
          // 只调用主题配置API，基本配置数据由WorkInfoDisplay组件负责获取
          const themeResponse = await getWorkStepThemeConfig(workId);
          
          // 处理主题配置数据
          if (themeResponse.success && themeResponse.data) {
            const themeData = themeResponse.data;
            const newThemeConfigData = {
              workTitle: themeData.work_name || '',
              protagonistArchetype: themeData.protagonist_archetype || '',
              coreTheme: themeData.core_theme || ''
            };
            setThemeConfigData(newThemeConfigData);
            updateGlobalState(newThemeConfigData);
          }
          
          initializedRef.current = true;
        } catch (error: any) {
          console.error('加载作品数据失败:', error);
          setError(error.message || '加载作品数据失败');
        } finally {
          setLoading(false);
        }
      } else {
        // 其他情况：从全局状态同步到本地状态
        setThemeConfigData({
          workTitle: basicInfo.workTitle || '',
          protagonistArchetype: basicInfo.protagonistArchetype || '',
          coreTheme: basicInfo.coreTheme || ''
        });
        initializedRef.current = true;
      }
    };
    
    loadWorkData();
  }, [workId, isEditMode, isCreateMode]); // 移除basicInfo依赖避免无限循环



  // 手动更新全局状态的函数
  const updateGlobalState = (newData: ThemeConfigData) => {
    setBasicInfo({
      ...basicInfo,
      workTitle: newData.workTitle,
      protagonistArchetype: newData.protagonistArchetype,
      coreTheme: newData.coreTheme
    });
  };

  const handleSaveAndContinue = async () => {
    if (!themeConfigData.workTitle.trim()) {
      message.warning('请填写作品名称');
      return;
    }
    
    setSaving(true);
    
    try {
      // 保存数据到全局状态
      updateGlobalState(themeConfigData);
      
      // 构建主题配置数据，需要包含基本配置信息
      const themeData = {
        work_name: themeConfigData.workTitle,
        novel_genre: basicInfo.selectedGenre || '',
        writing_style: basicInfo.selectedStyle || '',
        core_selling_point: basicInfo.coreSellingPoint || '',
        target_audience: basicInfo.targetAudience || '',
        protagonist_archetype: themeConfigData.protagonistArchetype,
        core_theme: themeConfigData.coreTheme
      };
      
      let response;
      if (isEditMode && workId) {
        // 编辑模式：使用主题配置更新接口
        response = await updateWorkStepThemeConfig(workId, themeData);
      } else {
        // 创建模式：需要先检查是否有临时作品ID
        const tempWorkId = localStorage.getItem('currentWorkId');
        if (tempWorkId) {
          // 如果有临时作品ID，更新该作品
          response = await updateWorkStepThemeConfig(tempWorkId, themeData);
        } else {
          // 如果没有临时作品ID，创建新作品
          const apiData: WorkCreateData = {
            work_name: themeConfigData.workTitle,
            novel_genre: basicInfo.selectedGenre || '',
            writing_style: basicInfo.selectedStyle || '',
            core_selling_point: basicInfo.coreSellingPoint || '',
            target_audience: basicInfo.targetAudience || '',
            protagonist_archetype: themeConfigData.protagonistArchetype,
            core_theme: themeConfigData.coreTheme
          };
          response = await createWork(apiData);
        }
      }
      
      if (response.success) {
        // 保存作品ID到localStorage供后续页面使用（创建模式下）
        if (!isEditMode && response.data?.id) {
          localStorage.setItem('currentWorkId', response.data.id);
        }
        
        // 触发庆祝动画
        celebrationRef.current?.celebrate(
          `🎉 主题配置${isEditMode ? '更新' : '保存'}成功！`,
          '恭喜您完成了主题设定，即将前往世界观构建'
        );
        
        // 延迟导航，让用户看到庆祝动画
        setTimeout(() => {
          // 导航到下一步
          const nextUrl = '/workspace/works/create/worldbuilding';
          navigate(nextUrl);
        }, 2000); // 延迟2秒
      } else {
        console.error(`主题配置${isEditMode ? '更新' : '保存'}失败:`, response.message);
        message.error(`${isEditMode ? '更新' : '保存'}失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error(`${isEditMode ? '更新' : '保存'}主题配置时发生错误:`, error);
      let errorMessage = `${isEditMode ? '更新' : '保存'}失败，请重试`;
      
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      message.error(`${isEditMode ? '更新' : '保存'}失败: ${errorMessage}`);
    } finally {
      setSaving(false);
    }
  };

  // 处理作品名称变化
  const handleWorkTitleChange = (value: string) => {
    const newData = { ...themeConfigData, workTitle: value };
    setThemeConfigData(newData);
    updateGlobalState(newData);
  };

  // 处理主角原型变化
  const handleProtagonistArchetypeChange = (value: string) => {
    const newData = { ...themeConfigData, protagonistArchetype: value };
    setThemeConfigData(newData);
    updateGlobalState(newData);
  };

  // 处理核心主题变化
  const handleCoreThemeChange = (value: string) => {
    const newData = { ...themeConfigData, coreTheme: value };
    setThemeConfigData(newData);
    updateGlobalState(newData);
  };

  const isFormValid: boolean = Boolean(
    themeConfigData.workTitle.trim()
  );

  // 如果在编辑模式下且正在加载，显示加载状态
  if (isEditMode && loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-indigo-500 mx-auto mb-4"></div>
          <p className="text-gray-600">正在加载作品数据...</p>
        </div>
      </div>
    );
  }

  // 如果加载失败，显示错误信息
  if (isEditMode && error) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-600 mb-4">加载作品数据失败: {error}</p>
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
    <ConfigPageLayout
      title={isEditMode ? '编辑主题配置' : '主题配置'}
      description={isEditMode ? '修改作品的主题配置信息' : '设置作品名称、主角原型和核心主题'}
      icon={SparklesIcon}
      contentWidth="standard"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      spacing="comfortable"
      background="secondary"
    >
      <div className="space-y-8">
        
        {/* 作品基本信息展示 */}
        <WorkInfoDisplay 
          workId={workId || localStorage.getItem('currentWorkId') || ''}
          showSections={{
            theme: true,
            world: false
          }}
          onDataLoaded={(data) => {
            // 当WorkInfoDisplay加载基本配置数据后，同步到全局状态
            if (data.theme) {
              setBasicInfo({
                ...basicInfo,
                selectedGenre: data.theme?.novel_genre || '',
                selectedStyle: data.theme?.writing_style || '',
                coreSellingPoint: data.theme?.core_selling_point || '',
                targetAudience: data.theme?.target_audience || ''
              });
            }
          }}
        />
        
        {/* 主题配置信息 - HIG 优化版本 */}
        <div className="bg-white/95 backdrop-blur-sm rounded-2xl shadow-sm border border-gray-200/60 text-gray-900 transition-all duration-300 hover:shadow-md hover:border-gray-300/60">
          <div className="p-8">
            <div className="space-y-6">
              
              {/* 作品名称 */}
              <StreamingInput
                label="作品名称"
                placeholder="为您的作品起一个吸引人的名字"
                value={themeConfigData.workTitle}
                onChange={handleWorkTitleChange}
                description="基于基本配置生成的作品名称，应易于记忆、避免雷同、符合目标读者喜好、激起好奇心并准确传达作品魅力"
                required={true}
                generateFunction={async (callbacks) => {
                  if (!basicInfo.selectedGenre || !basicInfo.selectedStyle || !basicInfo.coreSellingPoint || !basicInfo.targetAudience) {
                    callbacks.onError?.('请先完成基本配置（小说类型、写作风格、核心卖点和目标读者）');
                    return;
                  }
                  
                  let targetWorkId = workId || localStorage.getItem('currentWorkId');
                  if (!targetWorkId) {
                    try {
                      const basicData = {
                        work_name: '临时作品名称',
                        novel_genre: basicInfo.selectedGenre,
                        writing_style: basicInfo.selectedStyle,
                        core_selling_point: basicInfo.coreSellingPoint,
                        target_audience: basicInfo.targetAudience
                      };
                      const response = await createWork(basicData);
                      if (response.success && response.data?.id) {
                        targetWorkId = response.data.id;
                        if (targetWorkId) {
                          localStorage.setItem('currentWorkId', targetWorkId);
                        }
                      } else {
                        callbacks.onError?.('创建作品失败，无法生成名称');
                        return;
                      }
                    } catch (error) {
                      callbacks.onError?.('创建作品失败，无法生成名称');
                      return;
                    }
                  }
                  
                  const { generateWorkTitle } = await import('@/api/works');
                  if (targetWorkId) {
                    await generateWorkTitle(targetWorkId, callbacks);
                  } else {
                    callbacks.onError?.('无法获取作品ID');
                  }
                }}
                canGenerate={!!basicInfo.selectedGenre && !!basicInfo.selectedStyle && !!basicInfo.coreSellingPoint && !!basicInfo.targetAudience}
                generateDisabledMessage="请先完成基本配置（小说类型、写作风格、核心卖点和目标读者）"
                promptTemplateCallType="work_title"
                promptTemplateTitle="作品名称生成器"
              />

              {/* 主角原型 */}
              <StreamingInput
                label="主角原型"
                placeholder="一句话主角的身份或特点"
                value={themeConfigData.protagonistArchetype}
                onChange={handleProtagonistArchetypeChange}
                description="描述主角的身份、性格特点或独特之处，例如：失忆的古代剑客、天才黑客少女"
                generateFunction={async (callbacks) => {
                  const targetWorkId = workId || localStorage.getItem('currentWorkId');
                  if (!targetWorkId) {
                    callbacks.onError?.('请先保存作品后再生成');
                    return;
                  }
                  
                  const { generateProtagonistArchetype: generateProtagonistArchetypeAPI } = await import('@/api/works');
                  await generateProtagonistArchetypeAPI(targetWorkId, callbacks);
                }}
                canGenerate={!!basicInfo.selectedGenre && !!basicInfo.selectedStyle && !!(workId || localStorage.getItem('currentWorkId'))}
                generateDisabledMessage="请先选择小说类型和写作风格，并保存作品"
                promptTemplateCallType="protagonist_archetype"
                promptTemplateTitle="主角原型"
              />

              {/* 核心主题 */}
              <StreamingInput
                label="核心主题"
                placeholder="你希望故事探讨的母题，例如：自由与宿命、人性与异化、秩序与混乱、记忆与自我认同"
                value={themeConfigData.coreTheme}
                onChange={handleCoreThemeChange}
                description="故事想要探讨的深层主题或哲学思考，这将指导整个故事的发展方向"
                generateFunction={async (callbacks) => {
                  const targetWorkId = workId || localStorage.getItem('currentWorkId');
                  if (!targetWorkId) {
                    callbacks.onError?.('请先保存作品后再生成');
                    return;
                  }
                  
                  const { generateCoreTheme: generateCoreThemeAPI } = await import('@/api/works');
                  await generateCoreThemeAPI(targetWorkId, callbacks);
                }}
                canGenerate={!!basicInfo.selectedGenre && !!basicInfo.selectedStyle && !!(workId || localStorage.getItem('currentWorkId'))}
                generateDisabledMessage="请先选择小说类型和写作风格，并保存作品"
                promptTemplateCallType="core_theme"
                promptTemplateTitle="核心主题"
              />
            </div>
          </div>
        </div>
        
        {/* 底部操作栏 */}
        <UniversalActionBar
          isFormValid={isFormValid}
          saving={saving}
          validText="✓ 主题配置已完成，可以继续"
          invalidText="请填写作品名称"
          showSaveButton={true}
          saveButtonText="保存"
          nextButtonText="下一步"
          onBack={() => navigate('/workspace/works/create/basic')}
          onSave={async () => {
            // 只保存数据，不导航
            if (!themeConfigData.workTitle.trim()) {
              message.warning('请填写作品名称');
              return;
            }
            
            setSaving(true);
            
            try {
              updateGlobalState(themeConfigData);
              
              const themeData = {
                work_name: themeConfigData.workTitle,
                novel_genre: basicInfo.selectedGenre || '',
                writing_style: basicInfo.selectedStyle || '',
                core_selling_point: basicInfo.coreSellingPoint || '',
                target_audience: basicInfo.targetAudience || '',
                protagonist_archetype: themeConfigData.protagonistArchetype,
                core_theme: themeConfigData.coreTheme
              };
              
              let response;
              if (isEditMode && workId) {
                response = await updateWorkStepThemeConfig(workId, themeData);
              } else {
                const tempWorkId = localStorage.getItem('currentWorkId');
                if (tempWorkId) {
                  response = await updateWorkStepThemeConfig(tempWorkId, themeData);
                } else {
                  const apiData: WorkCreateData = {
                    work_name: themeConfigData.workTitle,
                    novel_genre: basicInfo.selectedGenre || '',
                    writing_style: basicInfo.selectedStyle || '',
                    core_selling_point: basicInfo.coreSellingPoint || '',
                    target_audience: basicInfo.targetAudience || '',
                    protagonist_archetype: themeConfigData.protagonistArchetype,
                    core_theme: themeConfigData.coreTheme
                  };
                  response = await createWork(apiData);
                }
              }
              
              if (response.success) {
                if (!isEditMode && response.data?.id) {
                  localStorage.setItem('currentWorkId', response.data.id);
                }
                message.success('主题配置保存成功');
              } else {
                message.error(response.message || '保存失败，请重试');
              }
            } catch (error) {
              console.error('保存失败:', error);
              message.error('保存失败，请重试');
            } finally {
              setSaving(false);
            }
          }}
          onNext={handleSaveAndContinue}
        />
      </div>

      {/* 成功庆祝动画组件 */}
      <SuccessCelebration
        ref={celebrationRef}
        duration={3000}
        confettiOptions={{
          particleCount: 120,
          colors: ['#3b82f6', '#1d4ed8', '#06b6d4', '#10b981', '#f59e0b', '#8b5cf6'],
          duration: 3500,
          gravity: 0.3,
          spread: 70,
          startVelocity: 16,
          shapes: ['rect', 'circle', 'star']
        }}
      />
    </ConfigPageLayout>
  );
};

export default ThemeConfigPage;