import React, { useRef, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { SparklesIcon, InformationCircleIcon, CheckCircleIcon, PlusIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { WorldSetting, WorldTab } from '../types';
import { worldTabs } from '../constants';
import { useAIGeneration } from '../hooks/useAIGeneration';
import GenerationProcessCard from './GenerationProcessCard';
import GenerationResultCard from './GenerationResultCard';

interface WorldSettingsTabsProps {
  worldSetting: WorldSetting;
  onWorldSettingChange: (setting: WorldSetting) => void;
  activeTab: string;
  onActiveTabChange: (tabId: string) => void;
}

// 默认关键词
const defaultKeywords = {
  environment: ['地理环境', '自然风光'],
  society: ['政治制度', '社会阶层'],
  rules: ['魔法体系', '法律制度'],
  history: ['重要事件', '传奇人物']
};

// 可扩展关键词输入组件
const ExpandableKeywordInput: React.FC<{
  keywords: string[];
  onChange: (keywords: string[]) => void;
  placeholder?: string;
}> = ({ keywords, onChange, placeholder = "输入关键词..." }) => {
  const addKeyword = () => {
    onChange([...keywords, '']);
  };

  const updateKeyword = (index: number, value: string) => {
    const newKeywords = [...keywords];
    newKeywords[index] = value;
    onChange(newKeywords);
  };

  const removeKeyword = (index: number) => {
    if (keywords.length > 1) {
      const newKeywords = keywords.filter((_, i) => i !== index);
      onChange(newKeywords);
    }
  };

  return (
    <div className="space-y-3">
      {keywords.map((keyword, index) => (
        <div key={index} className="flex items-center space-x-2">
          <div className="flex-1">
            <input
              type="text"
              className="block w-full px-3 py-2 bg-white border border-gray-300 rounded-lg text-sm text-gray-900 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all duration-200"
              placeholder={`${placeholder} ${index + 1}`}
              value={keyword}
              onChange={(e) => updateKeyword(index, e.target.value)}
            />
          </div>
          {keywords.length > 1 && (
            <button
              type="button"
              onClick={() => removeKeyword(index)}
              className="flex items-center justify-center w-8 h-8 text-red-500 hover:text-red-700 hover:bg-red-50 rounded-lg transition-colors duration-200"
            >
              <XMarkIcon className="w-4 h-4" />
            </button>
          )}
        </div>
      ))}
      
      <button
        type="button"
        onClick={addKeyword}
        className="flex items-center space-x-2 px-3 py-2 text-sm text-blue-600 hover:text-blue-700 hover:bg-blue-50 border border-dashed border-blue-300 hover:border-blue-400 rounded-lg transition-all duration-200 w-full justify-center"
      >
        <PlusIcon className="w-4 h-4" />
        <span>添加关键词</span>
      </button>
    </div>
  );
};



const WorldSettingsTabs: React.FC<WorldSettingsTabsProps> = ({
  worldSetting,
  onWorldSettingChange,
  activeTab,
  onActiveTabChange
}) => {
  const navigate = useNavigate();
  
  const {
    generatingStates,
    generationResults,
    authError,
    generateWorldContent,
    clearGenerationResult,
    clearAllResults,
    isAuthenticated,
    setAuthError,
    isStreamingContent
  } = useAIGeneration();

  // 用于自动滚动到底部的 ref
  const resultContainerRef = useRef<HTMLDivElement>(null);
  
  // 存储用户输入的关键词
  const [userKeywords, setUserKeywords] = useState<{[key: string]: string[]}>({
    environment: [...defaultKeywords.environment],
    society: [...defaultKeywords.society],
    rules: [...defaultKeywords.rules],
    history: [...defaultKeywords.history]
  });

  const currentTab = worldTabs.find(tab => tab.id === activeTab);

  // 监听生成结果变化，自动滚动到底部
  useEffect(() => {
    if (resultContainerRef.current && generationResults[activeTab as keyof typeof generationResults]) {
      const container = resultContainerRef.current;
      // 延迟滚动，确保内容已经渲染
      setTimeout(() => {
        container.scrollTop = container.scrollHeight;
      }, 50);
    }
  }, [generationResults, activeTab]);

  // 切换tab时的处理函数
  const handleTabChange = (tabId: string) => {
    // 如果当前tab有生成结果且不在生成中，可以选择性清除
    // 这里我们保持结果，让用户手动清除
    onActiveTabChange(tabId);
  };

  const handleGenerateContent = async () => {
    if (!currentTab) return;
    
    // 使用用户自定义的关键词生成提示词
    const keywords = userKeywords[activeTab]?.filter(k => k.trim()) || [];
    if (keywords.length === 0) {
      alert('请至少输入一个关键词');
      return;
    }

    const customPrompt = `作为一名专业的小说世界观设计师，请根据以下关键词为${currentTab.name}生成详细内容：

关键词：${keywords.join('、')}

请严格按照JSON格式返回结果，结构如下：
{
  ${keywords.map(keyword => `"${keyword}": "关于${keyword}的详细描述，包含具体细节和特色"`).join(',\n  ')}
}

要求：
1. 必须严格按照上述JSON格式返回
2. 每个关键词对应的内容要详细具体，有画面感
3. 内容要富有想象力和创意
4. 字数控制在每个关键词100-200字
5. 确保返回的是有效的JSON格式`;

    const generatedContent = await generateWorldContent(activeTab as keyof typeof generatingStates, customPrompt);
    
    if (generatedContent) {
      // 生成完成后延迟1秒自动填入
      setTimeout(() => {
        onWorldSettingChange({
          ...worldSetting,
          [activeTab]: generatedContent
        });
      }, 1000);
    }
  };

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200">
      <div className="p-6 border-b border-gray-100">
        <div className="flex items-center space-x-3">
          <div className="w-10 h-10 bg-purple-100 rounded-lg flex items-center justify-center">
            <SparklesIcon className="w-5 h-5 text-purple-600" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-gray-900">世界观详细设定</h2>
            <p className="text-sm text-gray-500">通过关键词快速生成结构化的世界背景内容</p>
          </div>
        </div>
      </div>
      
      {/* 标签导航 */}
      <div className="border-b border-gray-100">
        <nav className="flex overflow-x-auto">
          {worldTabs.map((tab: WorldTab) => {
            const IconComponent = tab.icon;
            return (
              <button
                key={tab.id}
                className={`px-6 py-4 text-sm font-medium transition-colors whitespace-nowrap border-b-2 flex items-center space-x-2 ${
                  activeTab === tab.id 
                    ? 'text-blue-600 border-blue-500 bg-blue-50' 
                    : 'text-gray-500 border-transparent hover:text-gray-700 hover:border-gray-300'
                }`}
                onClick={() => handleTabChange(tab.id)}
              >
                <IconComponent className="w-4 h-4" />
                <span>{tab.name}</span>
                {worldSetting[tab.id as keyof typeof worldSetting] && (
                  <CheckCircleIcon className="w-4 h-4 text-green-500" />
                )}
              </button>
            );
          })}
        </nav>
      </div>
      
      {/* 当前标签内容 */}
      <div className="p-6">
        {currentTab && (
          <div className="space-y-6">
            <div>
              <h3 className="text-lg font-medium text-gray-900 mb-2">{currentTab.name}</h3>
              <p className="text-sm text-gray-600 mb-4">{currentTab.description}</p>
            </div>
            
            <div className="space-y-6">
              {/* 关键词输入区域 */}
              <div className="space-y-3">
                <label className="block text-sm font-medium text-gray-700">
                  关键词设定 <span className="text-gray-500">(定义您希望AI生成的具体要素)</span>
                </label>
                <ExpandableKeywordInput
                  keywords={userKeywords[activeTab] || []}
                  onChange={(keywords) => setUserKeywords(prev => ({
                    ...prev,
                    [activeTab]: keywords
                  }))}
                  placeholder={`${currentTab.name}关键词`}
                />
              </div>
              
              {/* AI生成按钮和提示 */}
              <div className="flex items-center justify-between">
                <div className="text-xs text-gray-500 flex items-center space-x-1">
                  <InformationCircleIcon className="w-4 h-4" />
                  <span>AI将根据您的关键词生成对应的详细内容 (约需1-2分钟)</span>
                </div>
                <div className="flex items-center space-x-2">
                  {!isAuthenticated && (
                    <button
                      type="button"
                      onClick={() => navigate('/auth/login')}
                      className="inline-flex items-center px-4 py-2 text-sm font-medium rounded-md text-blue-600 bg-blue-50 hover:bg-blue-100 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 transition-colors border border-blue-200"
                    >
                      <span className="mr-2">🔐</span>
                      立即登录
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={handleGenerateContent}
                    disabled={generatingStates[activeTab as keyof typeof generatingStates] || !isAuthenticated}
                    className={`inline-flex items-center px-6 py-2.5 text-sm font-medium rounded-lg transition-all duration-200 ${
                      generatingStates[activeTab as keyof typeof generatingStates] || !isAuthenticated
                        ? 'bg-gray-400 text-white cursor-not-allowed'
                        : `bg-gradient-to-r from-${currentTab.color}-500 to-${currentTab.color}-600 text-white hover:from-${currentTab.color}-600 hover:to-${currentTab.color}-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-${currentTab.color}-500 shadow-md hover:shadow-lg transform hover:scale-105`
                    }`}
                  >
                    {generatingStates[activeTab as keyof typeof generatingStates] ? (
                      <>
                        <svg className="animate-spin -ml-1 mr-2 h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                        </svg>
                        生成中 (约需1-2分钟)
                      </>
                    ) : (
                      <>
                        <SparklesIcon className="w-4 h-4 mr-2" />
                        AI生成内容
                      </>
                    )}
                  </button>
                  {!isAuthenticated && (
                    <div className="text-xs text-gray-500 mt-1">
                      需要登录
                    </div>
                  )}
                </div>
              </div>

              {/* 认证错误提示 */}
              {authError && (
                <div className="bg-red-50 border border-red-200 rounded-lg p-4">
                  <div className="flex items-center">
                    <svg className="w-5 h-5 text-red-500 mr-2" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L3.732 16.5c-.77.833.192 2.5 1.732 2.5z" />
                    </svg>
                    <div>
                      <h4 className="text-sm font-medium text-red-800">认证错误</h4>
                      <p className="text-sm text-red-700 mt-1">{authError}</p>
                      {!isAuthenticated && (
                        <button
                          type="button"
                          onClick={() => navigate('/auth/login')}
                          className="mt-2 inline-flex items-center text-sm text-red-600 hover:text-red-500 transition-colors"
                        >
                          前往登录页面 →
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* 生成过程和结果展示区域 */}
              {generationResults[activeTab as keyof typeof generationResults] && (
                <div ref={resultContainerRef} className="space-y-4">
                  {/* 生成过程组件 - 只在流式生成时显示 */}
                  {isStreamingContent[activeTab] && (
                    <GenerationProcessCard
                      text={generationResults[activeTab as keyof typeof generationResults]}
                      color={currentTab.color}
                      isGenerating={generatingStates[activeTab as keyof typeof generatingStates]}
                    />
                  )}
                  
                  {/* 生成结果组件 - 只在非流式时显示 */}
                  {!isStreamingContent[activeTab] && (
                    <GenerationResultCard 
                      data={generationResults[activeTab as keyof typeof generationResults]}
                      color={currentTab.color}
                      title={`${currentTab.name} - AI生成结果`}
                      subtitle="基于关键词的结构化内容展示"
                      onCopy={(content) => {
                        navigator.clipboard.writeText(content);
                        // 可以添加一个toast提示
                      }}
                      onClear={() => clearGenerationResult(activeTab as keyof typeof generationResults)}
                    />
                  )}
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default WorldSettingsTabs; 