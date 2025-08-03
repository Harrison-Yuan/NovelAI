import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { SparklesIcon, InformationCircleIcon, Cog6ToothIcon, ChevronDownIcon, ChevronUpIcon } from '@heroicons/react/24/outline';
import { WorldTab } from '../types';
import { type KeywordItem } from './EnhancedKeywordInput';
import EnhancedKeywordInput from './EnhancedKeywordInput';
import StreamingContentBox from './StreamingContentBox';

interface WorldTabContentProps {
  currentTab: WorldTab;
  activeTab: string;
  userKeywordItems: {[key: string]: KeywordItem[]};
  setUserKeywordItems: React.Dispatch<React.SetStateAction<{[key: string]: KeywordItem[]}>>;
  handleSingleKeywordGenerate: (keyword: string, index: number) => Promise<string | null>;
  singleGeneratingStates: {[tabId: string]: {[keywordKey: string]: boolean | number}};
  concurrentGenerationResults: {[key: string]: string};
  clearSingleGenerationResult: (tabId: string, index: number) => void;
  cancelSingleGeneration: (tabId: string, index: number) => void;
  applyGenerationResult: (index: number, content: string) => void;
  deleteGenerationResult: (resultKey: string) => void;
  generateDefaultPrompt: (tabId: string, keywords: string[]) => string;
  handleGenerateContent: () => void;
  generatingStates: {[key: string]: boolean};
  batchGenerationResults: {[key: string]: string};
  authError: string | null;
  isAuthenticated: boolean;
}

const WorldTabContent: React.FC<WorldTabContentProps> = ({
  currentTab,
  activeTab,
  userKeywordItems,
  setUserKeywordItems,
  handleSingleKeywordGenerate,
  singleGeneratingStates,
  concurrentGenerationResults,
  clearSingleGenerationResult,
  cancelSingleGeneration,
  applyGenerationResult,
  deleteGenerationResult,
  generateDefaultPrompt,
  handleGenerateContent,
  generatingStates,
  batchGenerationResults,
  authError,
  isAuthenticated
}) => {
  const navigate = useNavigate();
  const [isPromptViewerVisible, setIsPromptViewerVisible] = useState(false);

  return (
    <div className="p-6">
      <div className="space-y-6">
        <div>
          <h3 className="text-lg font-medium text-gray-900 mb-2">{currentTab.name}</h3>
          <p className="text-sm text-gray-600 mb-4">{currentTab.description}</p>
        </div>
        
        <div className="space-y-6">
          {/* 关键词内容输入区域 */}
          <div className="space-y-3">
            <label className="block text-sm font-medium text-gray-700">
              关键词设定 <span className="text-gray-500">(定义关键词并补充描述，或点击AI生成)</span>
            </label>
            <EnhancedKeywordInput
              keywordItems={userKeywordItems[activeTab] || []}
              onChange={(items) => setUserKeywordItems(prev => ({
                ...prev,
                [activeTab]: items
              }))}
              placeholder={`${currentTab.name}关键词`}
              onSingleGenerate={handleSingleKeywordGenerate}
              isGenerating={singleGeneratingStates[activeTab] || {}}
              generationResults={concurrentGenerationResults}
              activeTab={activeTab}
              onClearResult={clearSingleGenerationResult}
              onCancelGeneration={cancelSingleGeneration}
              onApplyResult={applyGenerationResult}
              onDeleteResult={deleteGenerationResult}
            />
          </div>

          {/* AI提示词查看器 */}
          <div className="border border-gray-200 rounded-lg overflow-hidden">
            <div className="bg-gray-50 px-4 py-3 border-b border-gray-200">
              <button
                type="button"
                onClick={() => setIsPromptViewerVisible(!isPromptViewerVisible)}
                className="flex items-center justify-between w-full text-left"
              >
                <div className="flex items-center space-x-2">
                  <Cog6ToothIcon className="w-4 h-4 text-gray-500" />
                  <span className="text-sm font-medium text-gray-700">AI生成提示词</span>
                  <span className="text-xs text-gray-500">(查看系统默认提示词)</span>
                </div>
                {isPromptViewerVisible ? (
                  <ChevronUpIcon className="w-4 h-4 text-gray-500" />
                ) : (
                  <ChevronDownIcon className="w-4 h-4 text-gray-500" />
                )}
              </button>
            </div>

            {isPromptViewerVisible && (
              <div className="p-4">
                <div className="space-y-2">
                  <label className="block text-sm font-medium text-gray-700">
                    系统提示词
                  </label>
                  <div className="bg-gray-50 border border-gray-200 rounded-md p-3 max-h-48 overflow-y-auto">
                    <pre className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed">
                      {generateDefaultPrompt(activeTab, userKeywordItems[activeTab]?.map(item => item.keyword).filter(k => k.trim()) || [])}
                    </pre>
                  </div>
                </div>
              </div>
            )}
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

          {/* 批量生成流式展示区域 */}
          {generatingStates[activeTab] && batchGenerationResults[activeTab] && (
            <div className="mt-4 pt-3 border-t border-gray-100">
              <div className="flex items-center space-x-2 mb-3">
                <div className="w-3 h-3 border border-gray-400 border-t-transparent rounded-full animate-spin"></div>
                <span className="text-sm text-gray-600">
                  正在生成{currentTab.name}内容...
                </span>
              </div>
              <StreamingContentBox content={batchGenerationResults[activeTab] || ''} className="max-h-48" isBatchGeneration={true} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default WorldTabContent; 