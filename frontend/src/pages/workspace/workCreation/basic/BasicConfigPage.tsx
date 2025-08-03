import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { useAtom } from 'jotai';
import { 
  BookOpenIcon,
  PencilSquareIcon,
  CheckCircleIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  RectangleStackIcon
} from '@heroicons/react/24/outline';
import { SuccessCelebration, SuccessCelebrationRef, UniversalActionBar, ConfigPageLayout, PromptTemplateEditor, StreamingInput } from '@/components/common';
import { WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';
import { message } from '@/components/ui';
import { workBasicInfoAtom } from '@/store/workConfigStore';
import { createWork, updateWork, getWorkStepBasicConfig, WorkCreateData, updateWorkStepBasicConfig } from '@/api/works';
import { Users, Globe, FileText, UserCheck } from 'lucide-react';
import { useCurrentWork } from '@/hooks/useCurrentWork';
import fetchApi from '@/utils/fetchClient';

// 导入数据和组件
import { Input } from '@/components/ui/input';
import TargetAudienceSelector from './components/TargetAudienceSelector';
import CoreSellingPointSelector from './components/CoreSellingPointSelector';
import WritingStyleSelector from './components/WritingStyleSelector';
import NovelGenreSelector from './components/NovelGenreSelector';

// 页面数据结构
interface BasicConfigData {
  selectedGenre: string;
  selectedStyle: string;
  coreSellingPoint: string;
  targetAudience: string;
}

const BasicConfigPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { currentWork, getCurrentWorkId } = useCurrentWork();
  const [basicConfigData, setBasicConfigData] = useState<BasicConfigData>({
    selectedGenre: '',
    selectedStyle: '',
    coreSellingPoint: '',
    targetAudience: ''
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
          selectedGenre: '',
          selectedStyle: '',
          coreSellingPoint: '',
          targetAudience: ''
        };
        setBasicConfigData(initialData);
        updateGlobalState(initialData);
        setError(null);
      } else if (isEditMode && workId) {
        // 编辑模式：加载作品数据进行回显
        setLoading(true);
        setError(null);
        
        try {
          const response = await getWorkStepBasicConfig(workId);
          
          if (response.success && response.data) {
            const stepTheme = response.data;
            const newBasicConfigData = {
              selectedGenre: stepTheme.novel_genre || '',
              selectedStyle: stepTheme.writing_style || '',
              coreSellingPoint: stepTheme.core_selling_point || '',
              targetAudience: stepTheme.target_audience || ''
            };
            
            setBasicConfigData(newBasicConfigData);
            updateGlobalState(newBasicConfigData);
          } else {
            setError(response.message || '获取作品数据失败');
          }
        } catch (err: any) {
          console.error('获取作品数据失败:', err);
          setError(err.message || '获取作品数据失败');
        } finally {
          setLoading(false);
        }
      } else {
        // 其他情况：从全局状态同步到本地状态
        setBasicConfigData({
          selectedGenre: basicInfo.selectedGenre || '',
          selectedStyle: basicInfo.selectedStyle || '',
          coreSellingPoint: basicInfo.coreSellingPoint || '',
          targetAudience: basicInfo.targetAudience || ''
        });
      }
    };
    
    loadWorkData();
    // 重置初始化标记，确保作品切换时能重新加载
    initializedRef.current = false;
  }, [workId, isEditMode, isCreateMode, currentWork?.id]); // 依赖workId、编辑模式、创建新作品模式和当前作品ID变化

  // 手动更新全局状态的函数
  const updateGlobalState = (newData: BasicConfigData) => {
    setBasicInfo({
      ...basicInfo,
      selectedGenre: newData.selectedGenre,
      selectedStyle: newData.selectedStyle,
      coreSellingPoint: newData.coreSellingPoint,
      targetAudience: newData.targetAudience
    });
  };

  const handleSaveAndContinue = async () => {
    if (!basicConfigData.selectedGenre) {
      message.warning('请选择小说类型');
      return;
    }
    if (!basicConfigData.selectedStyle) {
      message.warning('请选择写作风格');
      return;
    }
    if (!basicConfigData.coreSellingPoint.trim()) {
      message.warning('请填写核心卖点');
      return;
    }
    if (!basicConfigData.targetAudience.trim()) {
      message.warning('请填写目标读者');
      return;
    }
    
    setSaving(true);
    
    try {
      // 保存数据到全局状态
      updateGlobalState(basicConfigData);
      
      // 构建基础配置数据
      const basicData = {
        work_name: '临时作品名称', // 基本配置页面暂时使用临时名称
        novel_genre: basicConfigData.selectedGenre,
        writing_style: basicConfigData.selectedStyle,
        core_selling_point: basicConfigData.coreSellingPoint,
        target_audience: basicConfigData.targetAudience
      };
      
      let response;
      if (isEditMode && workId) {
        // 编辑模式：使用快速更新基础信息接口
        response = await updateWorkStepBasicConfig(workId, basicData);
      } else {
        // 创建模式：创建临时作品
        const apiData: WorkCreateData = {
          work_name: '临时作品名称',
          novel_genre: basicConfigData.selectedGenre,
          writing_style: basicConfigData.selectedStyle,
          core_selling_point: basicConfigData.coreSellingPoint,
          target_audience: basicConfigData.targetAudience
        };
        response = await createWork(apiData);
      }
      
      if (response.success) {
        // 保存作品ID到localStorage供后续页面使用（创建模式下）
        if (!isEditMode && response.data?.id) {
          localStorage.setItem('currentWorkId', response.data.id);
        }
        
        // 触发庆祝动画
        celebrationRef.current?.celebrate(
          `🎉 基本配置${isEditMode ? '更新' : '保存'}成功！`,
          '恭喜您完成了基础配置，即将前往主题设定'
        );
        
        // 延迟导航，让用户看到庆祝动画
        setTimeout(() => {
          // 导航到下一步
          const nextUrl = '/workspace/works/create/theme';
          navigate(nextUrl);
        }, 2000); // 延迟2秒
      } else {
        console.error(`基本配置${isEditMode ? '更新' : '保存'}失败:`, response.message);
        message.error(`${isEditMode ? '更新' : '保存'}失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error(`${isEditMode ? '更新' : '保存'}基本配置时发生错误:`, error);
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

  // 处理类型选择变化
  const handleGenreChange = (genreId: string) => {
    const newData = { ...basicConfigData, selectedGenre: genreId };
    setBasicConfigData(newData);
    updateGlobalState(newData);
  };

  // 处理风格选择变化
  const handleStyleChange = (styleId: string) => {
    const newData = { ...basicConfigData, selectedStyle: styleId };
    setBasicConfigData(newData);
    updateGlobalState(newData);
  };

  // 处理核心卖点变化
  const handleCoreSellingPointChange = (value: string) => {
    const newData = { ...basicConfigData, coreSellingPoint: value };
    setBasicConfigData(newData);
    updateGlobalState(newData);
  };

  // 处理目标读者变化
  const handleTargetAudienceChange = (audienceId: string) => {
    // 直接存储ID而不是名称，保持数据一致性
    const newData = { ...basicConfigData, targetAudience: audienceId };
    setBasicConfigData(newData);
    updateGlobalState(newData);
  };

  const isFormValid: boolean = Boolean(
    basicConfigData.selectedGenre && 
    basicConfigData.selectedStyle && 
    basicConfigData.coreSellingPoint.trim() && 
    basicConfigData.targetAudience.trim()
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
      title={isEditMode ? '编辑基本配置' : '基本配置'}
      description={isEditMode ? '修改作品的基本配置信息' : '设置作品类型、风格和目标读者'}
      icon={BookOpenIcon}
      contentWidth="standard"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      spacing="comfortable"
      background="secondary"
    >
      <div className="space-y-8">
        
        {/* 基本配置信息 - HIG 优化版本 */}
        <div className="bg-white/95 backdrop-blur-sm rounded-2xl shadow-sm border border-gray-200/60 text-gray-900 transition-all duration-300 hover:shadow-md hover:border-gray-300/60">
          <div className="p-8">
            <div className="space-y-6">
              
              {/* 小说类型选择 */}
              <div className="space-y-3">
                <label className="block text-sm font-medium text-gray-700">
                  小说类型 <span className="text-red-500">*</span>
                </label>
                <NovelGenreSelector
                  value={basicConfigData.selectedGenre}
                  onChange={handleGenreChange}
                  className="w-full"
                />
              </div>

              {/* 写作风格选择 */}
              <div className="space-y-3">
                <label className="block text-sm font-medium text-gray-700">
                  写作风格 <span className="text-red-500">*</span>
                </label>
                <WritingStyleSelector
                  value={basicConfigData.selectedStyle}
                  onChange={handleStyleChange}
                  className="w-full"
                />
              </div>

              {/* 核心卖点 */}
              <div className="space-y-2">
                <label className="block text-sm font-medium text-gray-700">
                  核心卖点 <span className="text-red-500">*</span>
                </label>
                <CoreSellingPointSelector
                  value={basicConfigData.coreSellingPoint}
                  onChange={handleCoreSellingPointChange}
                  className="w-full"
                />
                <p className="text-xs text-gray-500">
                  选择最符合您作品特色的核心卖点类型，这将决定作品的主要吸引力和读者期待
                </p>
              </div>

              {/* 目标读者 */}
              <div className="space-y-2">
                <label className="block text-sm font-medium text-gray-700">
                  目标读者 <span className="text-red-500">*</span>
                </label>
                <TargetAudienceSelector
                  value={basicConfigData.targetAudience}
                  onChange={handleTargetAudienceChange}
                  className="w-full"
                />
                <p className="text-xs text-gray-500">
                  选择最符合您作品定位的目标读者群体，这将影响作品的风格和营销策略
                </p>
              </div>
            </div>
          </div>
        </div>
        
        {/* 底部操作栏 */}
        <UniversalActionBar
          isFormValid={isFormValid}
          saving={saving}
          validText="✓ 基本配置已完成，可以继续"
          invalidText="请完成所有必填项配置"
          showSaveButton={true}
          saveButtonText="保存"
          nextButtonText="下一步"
          onBack={() => navigate('/workspace')}
          onSave={async () => {
            // 只保存数据，不导航
            if (!basicConfigData.selectedGenre) {
              message.warning('请选择小说类型');
              return;
            }
            if (!basicConfigData.selectedStyle) {
              message.warning('请选择写作风格');
              return;
            }
            if (!basicConfigData.coreSellingPoint.trim()) {
              message.warning('请填写核心卖点');
              return;
            }
            if (!basicConfigData.targetAudience.trim()) {
              message.warning('请填写目标读者');
              return;
            }
            
            setSaving(true);
            
            try {
              updateGlobalState(basicConfigData);
              
              const basicData = {
                work_name: '临时作品名称', // 基本配置页面暂时使用临时名称
                novel_genre: basicConfigData.selectedGenre,
                writing_style: basicConfigData.selectedStyle,
                core_selling_point: basicConfigData.coreSellingPoint,
                target_audience: basicConfigData.targetAudience
              };
              
              let response;
              if (isEditMode && workId) {
                response = await updateWorkStepBasicConfig(workId, basicData);
              } else {
                const apiData: WorkCreateData = {
                  work_name: '临时作品名称',
                  novel_genre: basicConfigData.selectedGenre,
                  writing_style: basicConfigData.selectedStyle,
                  core_selling_point: basicConfigData.coreSellingPoint,
                  target_audience: basicConfigData.targetAudience
                };
                response = await createWork(apiData);
              }
              
              if (response.success) {
                if (!isEditMode && response.data?.id) {
                  localStorage.setItem('currentWorkId', response.data.id);
                }
                message.success('基本配置保存成功');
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

export default BasicConfigPage;