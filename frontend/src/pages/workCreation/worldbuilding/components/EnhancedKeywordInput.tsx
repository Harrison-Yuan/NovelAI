import React, { useEffect } from 'react';
import { SparklesIcon, PlusIcon, XMarkIcon } from '@heroicons/react/24/outline';
import StreamingContentBox from './StreamingContentBox';

// 关键词内容项接口
export interface KeywordItem {
  keyword: string;
  content: string;
}

interface EnhancedKeywordInputProps {
  keywordItems: KeywordItem[];
  onChange: (items: KeywordItem[]) => void;
  placeholder?: string;
  onSingleGenerate?: (keyword: string, index: number) => Promise<string | null>;
  isGenerating?: {[key: string]: boolean | number};
  generationResults?: {[key: string]: string};
  activeTab?: string;
  onClearResult?: (tabId: string, index: number) => void;
  onCancelGeneration?: (tabId: string, index: number) => void;
  onApplyResult?: (index: number, content: string) => void;
  onDeleteResult?: (resultKey: string) => void;
}

const EnhancedKeywordInput: React.FC<EnhancedKeywordInputProps> = ({ 
  keywordItems, 
  onChange, 
  placeholder = "输入关键词...", 
  onSingleGenerate, 
  isGenerating = {}, 
  generationResults = {}, 
  activeTab = '', 
  onClearResult, 
  onCancelGeneration, 
  onApplyResult, 
  onDeleteResult 
}) => {
  
  const addKeywordItem = () => {
    onChange([...keywordItems, { keyword: '', content: '' }]);
  };

  const updateKeywordItem = (index: number, field: 'keyword' | 'content', value: string) => {
    const newItems = [...keywordItems];
    newItems[index] = { ...newItems[index], [field]: value };
    onChange(newItems);
  };

  const removeKeywordItem = (index: number) => {
    if (keywordItems.length > 1) {
      const newItems = keywordItems.filter((_, i) => i !== index);
      onChange(newItems);
    }
  };

  const handleSingleGenerate = async (index: number) => {
    const item = keywordItems[index];
    if (!item.keyword.trim()) {
      alert('请先输入关键词');
      return;
    }

    if (onSingleGenerate) {
      // 只触发生成，不自动填入内容
      // 生成结果会显示在下方，用户可以选择是否采用
      await onSingleGenerate(item.keyword, index);
    }
  };

  // 监听生成结果变化，更新本地状态
  useEffect(() => {
    const resultsCount = Object.keys(generationResults).length;
    const activeResults = Object.keys(generationResults).filter(key => 
      key.includes(`single_${activeTab}_`)
    );
    
    // 移除调试日志，保留核心逻辑
    // 这里仅在开发环境下进行基本的调试输出
    if (process.env.NODE_ENV === 'development' && resultsCount > 0) {
      console.debug('生成结果更新', { resultsCount, activeResultsCount: activeResults.length });
    }
  }, [generationResults, activeTab]);

  // 处理关键词变更
  const handleKeywordChange = (index: number, value: string) => {
    const newItems = [...keywordItems];
    newItems[index] = { ...newItems[index], keyword: value };
    onChange(newItems);
  };

  return (
    <div className="space-y-6">
      {keywordItems.map((item, index) => (
        <div key={index} className="group">
          {/* 关键词行 */}
          <div className="flex items-end gap-3 mb-4">
            <div className="flex-1">
              <label className="block text-sm text-gray-700 mb-2 font-medium">
                关键词 {index + 1}
              </label>
              <input
                type="text"
                className="block w-full px-4 py-3 border border-gray-200 rounded-xl text-gray-900 placeholder-gray-400 focus:outline-none focus:border-gray-400 transition-all duration-200 bg-white hover:border-gray-300"
                placeholder={`${placeholder} ${index + 1}`}
                value={item.keyword}
                onChange={(e) => updateKeywordItem(index, 'keyword', e.target.value)}
              />
            </div>
            
            {/* 操作按钮组 */}
            <div className="flex items-center gap-2">
              {/* 只在未生成时显示生成按钮，生成时通过下方状态区域显示取消选项 */}
              {!isGenerating[`${index}_${item.keyword}`] && (
                <button
                  type="button"
                  onClick={() => handleSingleGenerate(index)}
                  disabled={!item.keyword.trim()}
                  className="flex items-center justify-center w-11 h-11 text-gray-600 hover:text-gray-900 hover:bg-gray-50 rounded-xl transition-all duration-200 disabled:opacity-40 disabled:cursor-not-allowed"
                  title="AI生成内容"
                >
                  <SparklesIcon className="w-5 h-5" />
                </button>
              )}
              
              {keywordItems.length > 1 && (
                <button
                  type="button"
                  onClick={() => removeKeywordItem(index)}
                  className="flex items-center justify-center w-11 h-11 text-gray-400 hover:text-gray-600 hover:bg-gray-50 rounded-xl transition-all duration-200 opacity-0 group-hover:opacity-100"
                  title="删除关键词"
                >
                  <XMarkIcon className="w-5 h-5" />
                </button>
              )}
            </div>
          </div>
          
          {/* 描述内容输入区 */}
          <div className="mb-4">
            <label className="block text-sm text-gray-700 mb-2 font-medium">
              描述内容
            </label>
            <textarea
              className="block w-full px-4 py-3 border border-gray-200 rounded-xl text-gray-900 placeholder-gray-400 focus:outline-none focus:border-gray-400 transition-all duration-200 resize-none bg-white hover:border-gray-300"
              placeholder={`描述${item.keyword || '关键词'}的具体内容...`}
              rows={3}
              value={item.content}
              onChange={(e) => updateKeywordItem(index, 'content', e.target.value)}
            />
          </div>
          
          {/* 生成状态和流式内容展示 - 支持并发任务显示 */}
          {((() => {
            // 使用关键词内容作为唯一标识符检查生成状态
            const keywordKey = `${index}_${item.keyword}`;
            const isCurrentlyGenerating = isGenerating[keywordKey];
            
            // 查找该关键字的所有活跃生成结果
            const activeResults = Object.keys(generationResults).filter(key => 
              key.includes(`single_${activeTab}_${index}_`) && generationResults[key]
            );
            const hasResults = activeResults.length > 0;
            
            // 移除调试信息，保留核心逻辑
            
            return isCurrentlyGenerating || hasResults;
          })()) && (
            <div className="ml-4 pl-4 border-l border-gray-200">
              {(() => {
                const keywordKey = `${index}_${item.keyword}`;
                const isCurrentlyGenerating = isGenerating[keywordKey];
                
                // 查找该关键字的所有活跃生成结果
                const activeResults = Object.keys(generationResults).filter(key => 
                  key.includes(`single_${activeTab}_${index}_`) && generationResults[key]
                );
                
                // 移除详细调试信息
                
                return (
                  <div className="space-y-3">
                    {/* 统一的生成状态显示 - 合并重复的取消按钮 */}
                    {isCurrentlyGenerating && (
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-2 text-sm text-gray-600">
                          <div className="w-3 h-3 border-2 border-gray-400 border-t-transparent rounded-full animate-spin" />
                          <span>正在生成内容... {(() => {
                            const keywordKey = `${index}_${item.keyword}`;
                            const count = isGenerating[`${keywordKey}_count`] || 1;
                            return (typeof count === 'number' && count > 1) ? `(${count}个任务)` : '';
                          })()}</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => onCancelGeneration && onCancelGeneration(activeTab, index)}
                          className="text-red-500 hover:text-red-700 text-sm"
                        >
                          取消
                        </button>
                      </div>
                    )}
                    
                    {/* 显示生成结果和流式内容 */}
                    {(activeResults.length > 0 || isCurrentlyGenerating) && (
                      <>
                        <div className="text-sm text-gray-600">
                          AI生成结果 {activeResults.length > 1 ? `(${activeResults.length}个)` : ''}
                        </div>
                        
                        {/* 如果正在生成但还没有结果，显示当前生成中的内容 */}
                        {isCurrentlyGenerating && activeResults.length === 0 && (
                          <div className="space-y-2">
                            <StreamingContentBox
                              content={(() => {
                                // 尝试找到正在生成的内容，即使它还没有被过滤到activeResults中
                                const allKeys = Object.keys(generationResults);
                                const generatingKey = allKeys.find(key => 
                                  key.includes(`single_${activeTab}_${index}_`) && generationResults[key]
                                );
                                if (generatingKey && generationResults[generatingKey]) {
                                  return generationResults[generatingKey];
                                }
                                return "等待AI开始生成...";
                              })()}
                              className="max-h-20"
                            />
                          </div>
                        )}
                        
                        {/* 显示所有已有结果 */}
                        {activeResults.map((resultKey, resultIndex) => (
                          <div key={resultKey} className="space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="text-xs text-gray-500">
                                结果 {resultIndex + 1} {isCurrentlyGenerating ? '(生成中...)' : ''}
                              </span>
                              <div className="flex items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() => onApplyResult && onApplyResult(index, generationResults[resultKey])}
                                  className="text-xs text-green-600 hover:text-green-700"
                                  disabled={isCurrentlyGenerating}
                                >
                                  应用
                                </button>
                                <button
                                  type="button"
                                  onClick={() => onDeleteResult && onDeleteResult(resultKey)}
                                  className="text-xs text-red-500 hover:text-red-700"
                                  disabled={isCurrentlyGenerating}
                                >
                                  删除
                                </button>
                              </div>
                            </div>
                            <StreamingContentBox
                              content={generationResults[resultKey]}
                              className="max-h-20"
                            />
                          </div>
                        ))}
                        
                        {activeResults.length > 0 && (
                          <div className="flex justify-end">
                            <button
                              type="button"
                              onClick={() => onClearResult && onClearResult(activeTab, index)}
                              className="text-xs text-gray-500 hover:text-gray-700"
                              disabled={isCurrentlyGenerating}
                            >
                              清除所有结果
                            </button>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                );
              })()}
            </div>
          )}
        </div>
      ))}
      
      {/* 添加关键词按钮 */}
      <div className="flex justify-center">
        <button
          type="button"
          onClick={addKeywordItem}
          className="flex items-center gap-2 px-4 py-2 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-50 rounded-xl transition-all duration-200 border border-gray-200 hover:border-gray-300"
        >
          <PlusIcon className="w-4 h-4" />
          添加关键词
        </button>
      </div>
    </div>
  );
};

export default EnhancedKeywordInput; 