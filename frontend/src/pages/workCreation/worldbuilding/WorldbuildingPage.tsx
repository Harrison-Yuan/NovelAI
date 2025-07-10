import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAtom } from 'jotai';
import { initialMysteryElements } from './constants';
import {
  WorldSettingsTabs,
  PageHeaderNav,
  BottomActionBar,
  DataStructureInfo
} from './components';
import { ErrorBoundaryWrapper } from '@/components/common';

import { worldSettingAtom, workBasicInfoAtom } from '@/store/workConfigStore';
import { createWork, updateWork, getWorkBasicConfig, saveWorldbuilding, getWorldbuilding, WorkCreateData, WorldbuildingSaveData, SimplifiedWorldbuildingData } from '@/api/works';
import { saveSimplifiedWorldbuilding, getSimplifiedWorldbuilding, SimplifiedWorldbuildingData as ApiSimplifiedWorldbuildingData, SimplifiedWorldbuildingResponse } from '@/api/works';
import { WorldbuildingSettingsData } from './types';
import { WorldbuildingDataUtils } from './utils';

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
  
  // 数据转换工具函数
  const convertKeywordItemsToSimplifiedFormat = (userKeywordItems: {[key: string]: any[]}): ApiSimplifiedWorldbuildingData => {
    console.log('🔄 转换用户关键词数据为简化格式:', userKeywordItems);
    
    const result = {
      env: [],
      soc: [],
      rules: [],
      history: []
    };
    
    // 转换每个分类的关键词
    Object.entries(userKeywordItems).forEach(([category, items]) => {
      console.log(`📂 处理分类 "${category}":`, items);
      
      if (!Array.isArray(items)) {
        console.log(`⚠️  分类 "${category}" 不是数组，跳过`);
        return;
      }
      
      const targetField = getSimplifiedFieldName(category);
      if (targetField && result[targetField]) {
        const validItems = items
          .filter(item => {
            // 放宽条件：只要有关键词或内容就保存
            const hasKeyword = item && item.keyword && item.keyword.trim();
            const hasContent = item && item.content && item.content.trim();
            const isValid = hasKeyword || hasContent;
            
            if (!isValid) {
              console.log(`🚫 跳过空项:`, item);
            }
            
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
        
        result[targetField] = validItems;
        console.log(`✅ 分类 "${category}" -> 字段 "${targetField}":`, validItems);
      } else {
        console.log(`⚠️  分类 "${category}" 无对应的简化字段`);
      }
    });
    
    console.log('🎯 最终简化数据结果:', result);
    return result;
  };
  
  const convertSimplifiedFormatToKeywordItems = (data: ApiSimplifiedWorldbuildingData): {[key: string]: any[]} => {
    
    const result = {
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
  const getSimplifiedFieldName = (category: string): keyof ApiSimplifiedWorldbuildingData | null => {
    const mapping = {
      'environment': 'env',
      'society': 'soc',
      'rules': 'rules',
      'history': 'history'
    };
    return mapping[category] || null;
  };
  
  const getKeywordCategoryName = (field: string): string | null => {
    const mapping = {
      'env': 'environment',
      'soc': 'society',
      'rules': 'rules',
      'history': 'history'
    };
    return mapping[field] || null;
  };
  
  // 检测是否为编辑模式
  const urlWorkId = searchParams.get('workId');
  const isEditMode = !!urlWorkId;
  
  // 初始化workId：优先使用URL参数，其次使用localStorage
  useEffect(() => {
    if (urlWorkId) {
      setWorkId(urlWorkId);
    } else {
      const savedWorkId = localStorage.getItem('currentWorkId');
      if (savedWorkId) {
        setWorkId(savedWorkId);
      }
    }
  }, [urlWorkId]);
  
  // 加载作品数据（编辑模式下）
  useEffect(() => {
    if (isEditMode && urlWorkId) {
      const loadWorkData = async () => {
        setLoading(true);
        setError(null);
        
        try {
          const response = await getWorkBasicConfig(urlWorkId);
          if (response.success && response.data) {
            const stepTheme = response.data.stepTheme;
            const stepWorld = response.data.stepWorld;
            
            // 更新基础信息到全局状态
            setBasicInfo({
              workTitle: stepTheme.work_name || '',
              selectedGenre: stepTheme.novel_genre || '',
              selectedStyle: stepTheme.writing_style || ''
            });
            
            // 更新世界观设定 - 处理新的简化数据格式
            setWorldSetting({
              environment: stepWorld.env ? stepWorld.env.join('\n') : '',
              society: stepWorld.soc ? stepWorld.soc.join('\n') : '',
              rules: stepWorld.rules ? stepWorld.rules.join('\n') : '',
              history: stepWorld.history ? stepWorld.history.join('\n') : '',
              uniqueFeatures: [],  // 新接口暂不包含这些额外字段
              mysteryElements: initialMysteryElements
            });
            
            // 同时初始化用户关键词项数据（用于简化API保存）
            const convertedKeywordItems = convertSimplifiedFormatToKeywordItems({
              env: stepWorld.env || [],
              soc: stepWorld.soc || [],
              rules: stepWorld.rules || [],
              history: stepWorld.history || []
            });
            setCurrentUserKeywordItems(convertedKeywordItems);
            console.log('🔄 已初始化用户关键词项数据:', convertedKeywordItems);
            
          } else {
            setError(response.message || '获取作品数据失败');
          }
        } catch (err: any) {
          console.error('获取作品数据失败:', err);
          setError(err.message || '获取作品数据失败');
        } finally {
          setLoading(false);
        }
      };
      
      loadWorkData();
    }
  }, [isEditMode, urlWorkId, setBasicInfo, setWorldSetting]);
  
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
    if (!workId) {
      alert('请先创建作品或提供作品ID');
      return;
    }

    setSaving(true);
    
    try {
      // 生成新的简化数据格式（基于用户关键词个数）
      const simplifiedData: SimplifiedWorldbuildingData = WorldbuildingDataUtils.toSimplifiedFormat(
        structuredData,
        userKeywords
      );

      
      // 构建世界观保存数据
      const worldbuildingData: WorldbuildingSaveData = {
        environment_setting: worldSetting.environment || '',
        social_structure: worldSetting.society || '',
        rule_system: worldSetting.rules || '',
        historical_background: worldSetting.history || '',
        structured_settings: structuredData,
        simplified_data: simplifiedData, // 新增简化数据格式
        worldbuilding_extra: {
          uniqueFeatures: worldSetting.uniqueFeatures || [],
          mysteryElements: worldSetting.mysteryElements || [],
          metadata: {
            version: '2.0', // 更新版本号
            lastUpdated: new Date().toISOString(),
            totalKeywords: WorldbuildingDataUtils.extractKeywords(structuredData).length,
            userKeywordCounts: {
              environment: (userKeywords.environment || []).filter(k => k.trim()).length,
              society: (userKeywords.society || []).filter(k => k.trim()).length,
              rules: (userKeywords.rules || []).filter(k => k.trim()).length,
              history: (userKeywords.history || []).filter(k => k.trim()).length
            }
          }
        }
      };
      
      const response = await saveWorldbuilding(workId, worldbuildingData);
      
      if (response.success) {
        alert('世界观设定保存成功！');
      } else {
        console.error('世界观设定保存失败:', response.message);
        alert(`保存失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error('保存世界观设定时发生错误:', error);
      let errorMessage = '保存失败，请重试';
      
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      alert(`保存失败: ${errorMessage}`);
    } finally {
      setSaving(false);
    }
  };

  // 新的简化保存世界观设定函数
  const handleSaveSimplifiedWorldbuilding = async (userKeywordItems: {[key: string]: any[]}) => {
    if (!workId) {
      alert('请先创建作品或提供作品ID');
      return;
    }

    setSaving(true);
    
    try {
      // 转换用户关键词数据为简化格式
      const simplifiedData = convertKeywordItemsToSimplifiedFormat(userKeywordItems);
      
      const response = await saveSimplifiedWorldbuilding(workId, simplifiedData);
      
      if (response.success) {
        alert('世界观设定保存成功！');
      } else {
        console.error('简化世界观设定保存失败:', response.message);
        alert(`保存失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error('保存简化世界观设定时发生错误:', error);
      let errorMessage = '保存失败，请重试';
      
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      alert(`保存失败: ${errorMessage}`);
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAndContinue = async () => {
    if (!basicInfo.workTitle || !basicInfo.selectedGenre || !basicInfo.selectedStyle) {
      alert('请先完成作品基本信息配置');
      const targetUrl = workId ? `/workspace/works/create/genre?workId=${workId}` : '/workspace/works/create/genre';
      navigate(targetUrl);
      return;
    }
    
    setSaving(true);
    
    try {
      // 构建API数据，包含结构化数据
      const worldbuildingPayload = WorldbuildingDataUtils.buildBackendPayload(
        worldSetting,
        structuredData
      );
      
      const apiData: WorkCreateData = {
        work_name: basicInfo.workTitle,
        novel_genre: basicInfo.selectedGenre,
        writing_style: basicInfo.selectedStyle,
        worldbuilding: worldbuildingPayload
      };
      
      let response;
      if (isEditMode && workId) {
        // 编辑模式：更新现有作品
        response = await updateWork(workId, apiData);
      } else if (workId) {
        // 有workId但不是编辑模式：更新作品
        response = await updateWork(workId, apiData);
      } else {
        // 创建模式：创建新作品
        response = await createWork(apiData);
      }
      
      if (response.success) {
        alert(`作品信息${isEditMode ? '更新' : '保存'}成功！`);
        
        // 记录作品ID供后续更新使用（创建模式下）
        if (!isEditMode && response.data?.id) {
          setWorkId(response.data.id);
          localStorage.setItem('currentWorkId', response.data.id);
        }
        
        // 导航到创建流程主页面，传递workId参数
        const targetWorkId = workId || response.data?.id;
        const targetUrl = targetWorkId 
          ? `/workspace/works/create?workId=${targetWorkId}`
          : '/workspace/works/create';
        navigate(targetUrl);
      } else {
        console.error(`作品${isEditMode ? '更新' : '保存'}失败:`, response.message);
        alert(`${isEditMode ? '更新' : '保存'}失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error(`${isEditMode ? '更新' : '保存'}作品时发生错误:`, error);
      let errorMessage = `${isEditMode ? '更新' : '保存'}失败，请重试`;
      
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      alert(`${isEditMode ? '更新' : '保存'}失败: ${errorMessage}`);
    } finally {
      setSaving(false);
    }
  };

  const handleBack = () => {
    const targetUrl = workId ? `/workspace/works/create/genre?workId=${workId}` : '/workspace/works/create/genre';
    navigate(targetUrl);
  };

  // 处理结构化数据变更
  const handleStructuredDataChange = (newStructuredData: WorldbuildingSettingsData) => {
    setStructuredData(newStructuredData);
    
    // 同时更新worldSetting中的structured_data字段
    setWorldSetting(prev => ({
      ...prev,
      structured_data: newStructuredData
    }));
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

  const isFormValid = (
    worldSetting.environment || 
    worldSetting.society || 
    worldSetting.rules || 
    worldSetting.history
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

  // 如果加载失败，显示错误信息
  if (isEditMode && error) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-600 mb-4">加载世界观数据失败: {error}</p>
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
    <div className="min-h-screen bg-gray-50">
      {/* 飞书风格的顶部导航栏 */}
      <PageHeaderNav 
        completionProgress={completionProgress}
        totalSteps={4}
        isEditMode={isEditMode}
        workTitle={basicInfo.workTitle}
      />

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-12 gap-8">
          
          {/* 左侧主要内容 */}
          <div className="col-span-8 space-y-6">
            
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
              />
            </ErrorBoundaryWrapper>
          </div>

          {/* 右侧配置总结 */}
          <div className="col-span-4">
            <div className="sticky top-24 space-y-6">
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

                    {/* 底部操作栏 */}
            <BottomActionBar
              isFormValid={isFormValid}
              saving={saving}
              onBack={handleBack}
              onSaveAndContinue={handleSaveAndContinue}
              onSaveOnly={handleSaveSimplifiedWorldbuildingWrapper}
            />

           
      </div>
    </div>
  );
};

export default WorldbuildingPage; 