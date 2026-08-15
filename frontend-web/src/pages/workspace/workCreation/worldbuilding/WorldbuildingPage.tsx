import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAtom } from 'jotai';
import { useCurrentWork } from '@/hooks/useCurrentWork';
import { initialMysteryElements } from './constants';
import {
  WorldSettingsTabs,
  PageHeaderNav,
  DataStructureInfo
} from './components';
import { ErrorBoundaryWrapper, SuccessCelebration, SuccessCelebrationRef, UniversalActionBar } from '@/components/common';
import { WorkCreationMenu, WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import { message } from '@/components/ui';
import { Globe, Users, FileText, BookOpen, Zap } from 'lucide-react';

import { worldSettingAtom, workBasicInfoAtom } from '@/store/workConfigStore';
import { createWork, updateWork, getWorkStepThemeConfig, getWorkWorldConfig, saveWorldbuilding, getWorldbuilding, WorkCreateData, WorldbuildingSaveData } from '@/api/works';
import { saveSimplifiedWorldbuilding, getSimplifiedWorldbuilding, SimplifiedWorldbuildingResponse, SimplifiedWorldbuildingData } from '@/api/works';

// 定义本地使用的简化数据接口
interface LocalSimplifiedWorldbuildingData {
  env: string[];
  soc: string[];
  rules: string[];
  history: string[];
}
import { WorldbuildingSettingsData } from './types';
import { WorldbuildingDataUtils } from './utils';
import { validateWorkId } from '@/utils/workIdValidator';


const WorldbuildingPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  
  const [worldSetting, setWorldSetting] = useAtom(worldSettingAtom);
  const [basicInfo, setBasicInfo] = useAtom(workBasicInfoAtom);
  const [activeTab, setActiveTab] = useState<string>('environment');
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [workId, setWorkId] = useState<string | null>(null);
  
  // 结构化数据状态
  const [structuredData, setStructuredData] = useState<WorldbuildingSettingsData>(() => {
    return worldSetting.structured_data || {};
  });
  
  // 用户输入关键词状态
  const [userKeywords, setUserKeywords] = useState<{[key: string]: string[]}>({});
  
  // 新增：保存最新的用户关键词项数据（用于简化API保存）
  const [currentUserKeywordItems, setCurrentUserKeywordItems] = useState<{[key: string]: any[]}>({});
  
  // 庆祝动画组件引用
  const celebrationRef = useRef<SuccessCelebrationRef>(null);
  
  // 数据转换工具函数
  const convertKeywordItemsToSimplifiedFormat = (userKeywordItems: {[key: string]: any[]}): LocalSimplifiedWorldbuildingData => {
    const result: LocalSimplifiedWorldbuildingData = {
      env: [],
      soc: [],
      rules: [],
      history: []
    };
    
    // 转换每个分类的关键词
    Object.entries(userKeywordItems).forEach(([category, items]) => {
      if (!Array.isArray(items)) {
        return;
      }
      
      const targetField = getSimplifiedFieldName(category);
      if (targetField && targetField in result) {
        const validItems = items
          .filter(item => {
            // 放宽条件：只要有关键词或内容就保存
            const hasKeyword = item && item.keyword && item.keyword.trim();
            const hasContent = item && item.content && item.content.trim();
            const isValid = hasKeyword || hasContent;
            
            return isValid;
          })
          .map(item => {
            const keyword = (item.keyword || '').trim();
            const content = (item.content || '').trim();
            
            // 根据情况决定格式
            if (keyword && content) {
              return `${keyword}：${content}`;
            } else if (keyword) {
              return keyword; // 只有关键词
            } else {
              return content; // 只有内容
            }
          });
        
        (result[targetField as keyof LocalSimplifiedWorldbuildingData] as string[]) = validItems;
      }
    });
    
    return result;
  };
  
  const convertSimplifiedFormatToKeywordItems = (data: LocalSimplifiedWorldbuildingData): {[key: string]: any[]} => {
    const result: {[key: string]: any[]} = {
      environment: [],
      society: [],
      rules: [],
      history: []
    };
    
    // 转换每个字段
    Object.entries(data).forEach(([field, items]) => {
      if (!Array.isArray(items)) return;
      
      const targetCategory = getKeywordCategoryName(field);
      if (targetCategory && result[targetCategory]) {
        result[targetCategory] = items
          .filter(item => item && item.trim()) // 过滤空内容
          .map(item => {
            // 解析 "关键词：内容" 格式
            const colonIndex = item.indexOf('：');
            if (colonIndex > 0) {
              return {
                keyword: item.substring(0, colonIndex),
                content: item.substring(colonIndex + 1)
              };
            } else {
              // 如果没有冒号，整个作为内容，关键词为空
              return {
                keyword: '',
                content: item
              };
            }
          });
      }
    });
    
    return result;
  };
  
  // 字段名映射函数
  const getSimplifiedFieldName = (category: string): string | null => {
    const mapping: {[key: string]: string} = {
      'environment': 'env',
      'society': 'soc',
      'rules': 'rules',
      'history': 'history'
    };
    return mapping[category] || null;
  };
  
  const getKeywordCategoryName = (field: string): string | null => {
    const mapping: {[key: string]: string} = {
      'env': 'environment',
      'soc': 'society',
      'rules': 'rules',
      'history': 'history'
    };
    return mapping[field] || null;
  };
  
  const { getCurrentWorkId, currentWork } = useCurrentWork();
   
   // 判断模式：有全局作品ID则为编辑模式，否则为创建模式
  const isEditMode = !!currentWork?.id;
  const isCreateMode = !currentWork?.id;
  const currentWorkId = currentWork?.id;
   
   const [currentStep] = useState(1);
   
   // 初始化workId：根据全局状态判断模式
  useEffect(() => {
    if (currentWorkId) {
      setWorkId(currentWorkId);
    } else {
      // 创建模式下清空workId
      setWorkId('');
    }
  }, [currentWorkId]);
  
  // 加载作品数据（有workId时）
  useEffect(() => {
    if (!workId) {
      console.log('workId不存在，跳过加载');
      return;
    }
    
    // 如果workId来自全局状态或URL参数，都应该加载数据
    console.log('准备加载作品数据，workId:', workId, '来源:', currentWork?.id ? '全局状态' : 'URL参数');

    const loadWorkData = async () => {
      setLoading(true);
      setError(null);
      
      try {
        console.log('开始加载作品数据，workId:', workId);
        
        // 并行调用主题配置和世界观配置API
        const [themeResponse, worldResponse] = await Promise.all([
          getWorkStepThemeConfig(workId),
          getWorkWorldConfig(workId)
        ]);
        
        if (themeResponse.success && themeResponse.data) {
          const stepTheme = themeResponse.data;
          
          // 更新基础信息到全局状态
          setBasicInfo({
            workTitle: stepTheme?.work_name || '',
            selectedGenre: stepTheme?.novel_genre || '',
            selectedStyle: stepTheme?.writing_style || ''
          });
        }
        
        if (worldResponse.success && worldResponse.data) {
          const stepWorld = worldResponse.data;
          
          // 更新世界观设定 - 处理新的简化数据格式，添加空值检查
          setWorldSetting({
            environment: stepWorld?.env ? stepWorld.env.join('\n') : '',
            society: stepWorld?.soc ? stepWorld.soc.join('\n') : '',
            rules: stepWorld?.rules ? stepWorld.rules.join('\n') : '',
            history: stepWorld?.history ? stepWorld.history.join('\n') : '',
            uniqueFeatures: [],  // 新接口暂不包含这些额外字段
            mysteryElements: initialMysteryElements
          });
          
          // 同时初始化用户关键词项数据（用于简化API保存），添加空值检查
          const convertedKeywordItems = convertSimplifiedFormatToKeywordItems({
            env: stepWorld?.env || [],
            soc: stepWorld?.soc || [],
            rules: stepWorld?.rules || [],
            history: stepWorld?.history || []
          });
          setCurrentUserKeywordItems(convertedKeywordItems);
          console.log('🔄 已初始化用户关键词项数据:', convertedKeywordItems);
        }
        
        if (!themeResponse.success || !worldResponse.success) {
          setError(themeResponse.message || worldResponse.message || '获取作品数据失败');
        }
      } catch (err: any) {
        console.error('获取作品数据失败:', err);
        setError(err.message || '获取作品数据失败');
      } finally {
        setLoading(false);
      }
    };
    
    loadWorkData();
  }, [workId, setBasicInfo, setWorldSetting]);
  

  
  // 初始化世界观设定的默认值（仅在非编辑模式下）
  useEffect(() => {
    if (!isEditMode && (!worldSetting.mysteryElements || worldSetting.mysteryElements.length === 0)) {
      setWorldSetting({
        ...worldSetting,
        mysteryElements: initialMysteryElements
      });
    }
  }, [isEditMode, worldSetting, setWorldSetting]);

  // 独立保存世界观设定
  const handleSaveWorldbuilding = async () => {
    if (!workId || workId.trim() === '') {
      message.warning('请先创建作品或提供有效的作品ID');
      return;
    }

    setSaving(true);
    
    try {
      // 生成新的简化数据格式（基于用户关键词个数）
      const localData: LocalSimplifiedWorldbuildingData = convertKeywordItemsToSimplifiedFormat(currentUserKeywordItems);
      const simplifiedData = {
        social: localData
      };

      
      // 构建世界观保存数据
      const worldbuildingData: WorldbuildingSaveData = {
        environment_setting: worldSetting.environment || '',
        social_structure: worldSetting.society || '',
        rule_system: worldSetting.rules || '',
        historical_background: worldSetting.history || '',
        structured_settings: structuredData,
        simplified_data: simplifiedData as any, // 新增简化数据格式
        worldbuilding_extra: {
          uniqueFeatures: worldSetting.uniqueFeatures || [],
          mysteryElements: worldSetting.mysteryElements || [],
          metadata: {
            version: '2.0', // 更新版本号
            lastUpdated: new Date().toISOString(),
            totalKeywords: WorldbuildingDataUtils.extractKeywords(structuredData).length
          }
        }
      };
      
      const response = await saveWorldbuilding(workId, worldbuildingData);
      
      if (response.success) {
        // 触发庆祝动画
        celebrationRef.current?.celebrate(
          '🎉 世界观设定保存成功！',
          '您已成功完成世界观构建配置'
        );
      } else {
        console.error('世界观设定保存失败:', response.message);
        message.error(`保存失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error('保存世界观设定时发生错误:', error);
      let errorMessage = '保存失败，请重试';
      
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      message.error(`保存失败: ${errorMessage}`);
    } finally {
      setSaving(false);
    }
  };

  // 新的简化保存世界观设定函数
  const handleSaveSimplifiedWorldbuilding = async (userKeywordItems: {[key: string]: any[]}) => {
    if (!workId || workId.trim() === '') {
      message.warning('请先创建作品或提供有效的作品ID');
      return;
    }

    setSaving(true);
    
    try {
      // 转换用户关键词数据为简化格式
      const simplifiedData = convertKeywordItemsToSimplifiedFormat(userKeywordItems);
      
      // 转换为API所需的格式
      const apiData: LocalSimplifiedWorldbuildingData = {
        env: simplifiedData.env,
        soc: simplifiedData.soc,
        rules: simplifiedData.rules,
        history: simplifiedData.history
      };
      
      const response = await saveSimplifiedWorldbuilding(workId, simplifiedData as any);
      
      if (response.success) {
        // 触发庆祝动画
        celebrationRef.current?.celebrate(
          '🎉 世界观设定保存成功！',
          '您已成功完成世界观构建配置'
        );
      } else {
        console.error('简化世界观设定保存失败:', response.message);
        message.error(`保存失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error('保存简化世界观设定时发生错误:', error);
      let errorMessage = '保存失败，请重试';
      
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      message.error(`保存失败: ${errorMessage}`);
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAndContinue = () => {
    if (!basicInfo.workTitle || !basicInfo.selectedGenre || !basicInfo.selectedStyle) {
      message.warning('请先完成作品基本信息配置');
      const targetUrl = workId ? `/workspace/works/create/genre?workId=${workId}` : '/workspace/works/create/genre';
      navigate(targetUrl);
      return;
    }
    
    // 直接导航到人物塑造配置页面，不进行API调用
    const targetUrl = workId 
      ? `/workspace/works/create/characters?workId=${workId}`
      : '/workspace/works/create/characters';
    navigate(targetUrl);
  };

  const handleBack = () => {
    const targetUrl = workId ? `/workspace/works/create/genre?workId=${workId}` : '/workspace/works/create/genre';
    navigate(targetUrl);
  };

  // 处理结构化数据变更
  const handleStructuredDataChange = (newStructuredData: WorldbuildingSettingsData) => {
    setStructuredData(newStructuredData);
    
    // 同时更新worldSetting中的structured_data字段
    setWorldSetting({
      ...worldSetting,
      structured_data: newStructuredData
    });
  };

  // 处理用户输入关键词变更
  const handleUserKeywordsChange = (newUserKeywords: {[key: string]: string[]}) => {
    setUserKeywords(newUserKeywords);
  };

  // 处理用户关键词项变更（用于简化API保存）
  const handleUserKeywordItemsChange = useCallback((newUserKeywordItems: {[key: string]: any[]}) => {
    // 避免设置相同的空数据，防止无限循环
    const isAllEmpty = Object.values(newUserKeywordItems).every(items => 
      !Array.isArray(items) || items.length === 0 || items.every(item => !item?.keyword && !item?.content)
    );
    
    // 只有在数据不为空，或者当前状态不为空时才更新
    if (!isAllEmpty || Object.values(currentUserKeywordItems).some(items => Array.isArray(items) && items.length > 0)) {
      setCurrentUserKeywordItems(newUserKeywordItems);
    }
  }, [currentUserKeywordItems]);

  // 创建简化保存函数的封装，使用最新的用户关键词项数据
  const handleSaveSimplifiedWorldbuildingWrapper = () => {
    handleSaveSimplifiedWorldbuilding(currentUserKeywordItems);
  };

  // 检查是否至少创建了一条世界观数据（包括用户关键词数据）
  const isFormValid: boolean = Boolean(
    worldSetting.environment || 
    worldSetting.society || 
    worldSetting.rules || 
    worldSetting.history ||
    Object.values(currentUserKeywordItems).some(items => 
      Array.isArray(items) && items.length > 0 && 
      items.some(item => item?.keyword || item?.content)
    )
  );

  const completionProgress = [
    worldSetting.environment,
    worldSetting.society,
    worldSetting.rules,
    worldSetting.history
  ].filter(Boolean).length;

  // 如果在编辑模式下且正在加载，显示加载状态
  if (isEditMode && loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-indigo-500 mx-auto mb-4"></div>
          <p className="text-gray-600">正在加载世界观数据...</p>
        </div>
      </div>
    );
  }

  // 注释掉阻塞性错误处理，改为在页面内显示错误信息
  // if (isEditMode && error) {
  //   return (
  //     <div className="min-h-screen bg-gray-50 flex items-center justify-center">
  //       <div className="text-center">
  //         <p className="text-red-600 mb-4">加载世界观数据失败: {error}</p>
  //         <button 
  //           onClick={() => window.history.back()}
  //           className="px-4 py-2 bg-gray-500 text-white rounded hover:bg-gray-600"
  //         >
  //           返回
  //         </button>
  //       </div>
  //     </div>
  //   );
  // }

  return (
    <ConfigPageLayout
      title={isEditMode ? "编辑世界观构建" : "世界观构建"}
      description={isEditMode ? "编辑和完善您的作品世界观设定，包括环境、社会、规则和历史背景。" : "构建您的作品世界观，设定环境、社会、规则和历史背景，为故事奠定基础。"}
      icon={Globe}
      contentWidth="wide"
      spacing="comfortable"
      background="secondary"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="leading"
    >
      
      {/* 加载状态 */}
      {loading && (
        <div className="flex items-center justify-center h-64">
          <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-blue-500"></div>
          <span className="ml-3 text-gray-600">加载中...</span>
        </div>
      )}
      
      {/* 错误信息 */}
      {error && !loading && (
        <div className="bg-white rounded-lg shadow p-6 my-4">
          <div className="bg-red-50 border-l-4 border-red-500 p-4 mb-4">
            <div className="flex items-start">
              <div className="flex-shrink-0">
                <svg className="h-5 w-5 text-red-500" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                </svg>
              </div>
              <div className="ml-3">
                <h3 className="text-sm font-medium text-red-800">加载失败</h3>
                <p className="text-sm text-red-700 mt-1">{error}</p>
              </div>
            </div>
          </div>
          <div className="flex justify-between">
            <a href="/workspace/works" className="text-blue-500 hover:underline">
              返回作品列表
            </a>
            <button 
              onClick={() => window.location.reload()}
              className="px-4 py-2 bg-blue-500 text-white rounded hover:bg-blue-600"
            >
              重试
            </button>
          </div>
        </div>
      )}
      
      {/* 主要内容 */}
      {!loading && !error && (
        <div className="flex flex-col lg:flex-row gap-8">
          
          {/* 左侧主要内容 */}
          <div className="flex-1 min-w-0 space-y-6">
            
            {/* 世界观详细设定 */}
            <ErrorBoundaryWrapper 
              title="世界观设定组件出错"
              description="世界观设定功能遇到问题，请尝试重新加载。"
              onError={(error, errorInfo) => {
                console.error('WorldSettingsTabs 组件错误:', error, errorInfo);
              }}
            >
              <WorldSettingsTabs
                worldSetting={worldSetting}
                onWorldSettingChange={setWorldSetting}
                activeTab={activeTab}
                onActiveTabChange={setActiveTab}
                onStructuredDataChange={handleStructuredDataChange}
                onUserKeywordsChange={handleUserKeywordsChange}
                onUserKeywordItemsChange={handleUserKeywordItemsChange}
                initialUserKeywordItems={currentUserKeywordItems}
                workBasicInfo={{
                  workTitle: basicInfo.workTitle,
                  selectedGenre: basicInfo.selectedGenre,
                  selectedStyle: basicInfo.selectedStyle
                }}
              />
            </ErrorBoundaryWrapper>
          </div>

          {/* 右侧配置总结 */}
          <div className="w-full lg:w-80 lg:flex-shrink-0">
            <div className="lg:sticky lg:top-24 space-y-6">
              {/* 数据结构信息 */}
              <ErrorBoundaryWrapper 
                title="数据结构信息出错"
                description="数据结构信息显示出现问题，请重试。"
                onError={(error, errorInfo) => {
                  console.error('DataStructureInfo 组件错误:', error, errorInfo);
                }}
              >
                <DataStructureInfo 
                  structuredData={structuredData}
                  userKeywords={userKeywords}
                />
              </ErrorBoundaryWrapper>
              
              {/* 配置提示 */}
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                <div className="flex items-start space-x-3">
                  <div className="w-5 h-5 text-blue-500 mt-0.5 flex-shrink-0">
                    <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" d="m11.25 11.25.041-.02a.75.75 0 0 1 1.063.852l-.708 2.836a.75.75 0 0 0 1.063.853l.041-.021M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-3.75h.008v.008H12V8.25Z" />
                    </svg>
                  </div>
                  <div>
                    <h3 className="text-sm font-medium text-blue-800">世界观构建建议</h3>
                    <div className="mt-2 text-sm text-blue-700 space-y-1">
                      <p>• 逐步完善环境、社会、规则、历史等要素</p>
                      <p>• 保持世界观内部逻辑的一致性</p>
                      <p>• 考虑世界观对角色和情节的影响</p>
                      <p>• 使用AI助手快速生成创意灵感</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 底部操作栏 */}
      <UniversalActionBar
        isFormValid={isFormValid}
        saving={saving}
        showSaveButton={true}
        validText="已创建世界观数据，可以进入下一步"
        invalidText="请至少创建一条世界观数据"
        nextButtonText="下一步"
        saveButtonText="保存世界观"
        onBack={handleBack}
        onNext={handleSaveAndContinue}
        onSave={handleSaveSimplifiedWorldbuildingWrapper}
      />

      {/* 成功庆祝动画组件 */}
      <SuccessCelebration
        ref={celebrationRef}
        duration={3000}
        confettiOptions={{
          particleCount: 150,
          colors: ['#10b981', '#3b82f6', '#8b5cf6', '#f59e0b', '#ef4444', '#06b6d4', '#ec4899'],
          duration: 4000,
          gravity: 0.4,
          spread: 90,
          startVelocity: 20,
          shapes: ['rect', 'circle', 'star', 'heart']
        }}
      />
    </ConfigPageLayout>
  );
};

export { WorldbuildingPage };
export default WorldbuildingPage;