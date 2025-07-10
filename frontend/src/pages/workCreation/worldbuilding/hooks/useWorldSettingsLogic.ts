import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { WorldSetting, WorldbuildingSettingsData, KeywordContent } from '../types';
import { KeywordItem } from '../components/EnhancedKeywordInput';
import { useAIGeneration } from './useAIGeneration';
import { WorldbuildingDataUtils } from '../utils';
import { useAuth } from '../../../../store/auth';

// 默认关键词
const defaultKeywords = {
  environment: ['地理环境', '自然风光'],
  society: ['政治制度', '社会阶层'],
  rules: ['魔法体系', '法律制度'],
  history: ['重要事件', '传奇人物']
};

interface UseWorldSettingsLogicProps {
  worldSetting: WorldSetting;
  activeTab: string;
  onWorldSettingChange: (setting: WorldSetting) => void;
  onStructuredDataChange?: (data: WorldbuildingSettingsData) => void;
  onUserKeywordsChange?: (keywords: {[key: string]: string[]}) => void;
}

export const useWorldSettingsLogic = ({
  worldSetting,
  activeTab,
  onWorldSettingChange,
  onStructuredDataChange,
  onUserKeywordsChange
}: UseWorldSettingsLogicProps) => {
  const navigate = useNavigate();
  const { token } = useAuth();
  
  const {
    generatingStates,
    generationResults: batchGenerationResults,
    authError,
    generateWorldContent,
    clearGenerationResult,
    clearAllResults,
    isAuthenticated,
    setAuthError,
    isStreamingContent
  } = useAIGeneration();

  // 存储用户输入的关键词和内容
  const [userKeywordItems, setUserKeywordItems] = useState<{[key: string]: KeywordItem[]}>({
    environment: defaultKeywords.environment.map(keyword => ({ keyword, content: '' })),
    society: defaultKeywords.society.map(keyword => ({ keyword, content: '' })),
    rules: defaultKeywords.rules.map(keyword => ({ keyword, content: '' })),
    history: defaultKeywords.history.map(keyword => ({ keyword, content: '' }))
  });

  // 存储单个关键词生成状态
  const [singleGeneratingStates, setSingleGeneratingStates] = useState<{[tabId: string]: {[keywordKey: string]: boolean}}>({});
  
  // 使用useRef管理AbortController和并发生成结果
  const abortControllersRef = useRef<{[key: string]: AbortController}>({});
  const concurrentGenerationResultsRef = useRef<{[key: string]: string}>({});
  
  // 用于强制更新UI的状态
  const [, forceUpdate] = useState({});
  
  // 强制更新UI的函数
  const triggerUIUpdate = useCallback(() => {
    forceUpdate({});
  }, []);

  // 节流版本的UI更新函数
  const lastUpdateTimeRef = useRef<number>(0);
  const throttledUIUpdate = useCallback(() => {
    const now = Date.now();
    if (now - lastUpdateTimeRef.current < 100) {
      return;
    }
    lastUpdateTimeRef.current = now;
    triggerUIUpdate();
  }, [triggerUIUpdate]);

  // 向上兼容：从keywordItems提取关键词数组
  const userKeywords = React.useMemo(() => {
    const result: {[key: string]: string[]} = {};
    Object.keys(userKeywordItems).forEach(tabId => {
      result[tabId] = userKeywordItems[tabId].map(item => item.keyword);
    });
    return result;
  }, [userKeywordItems]);

  // 结构化数据状态
  const [structuredData, setStructuredData] = useState<WorldbuildingSettingsData>(() => {
    return worldSetting.structured_data || WorldbuildingDataUtils.textToStructured(worldSetting);
  });

  // 组件卸载时清理所有未完成的任务和状态
  useEffect(() => {
    return () => {
      Object.values(abortControllersRef.current).forEach(controller => {
        if (controller) {
          controller.abort();
        }
      });
      concurrentGenerationResultsRef.current = {};
    };
  }, []);

  // 监听用户输入关键词变化，向上传递
  useEffect(() => {
    if (onUserKeywordsChange) {
      onUserKeywordsChange(userKeywords);
    }
  }, [userKeywords, onUserKeywordsChange]);

  // 生成默认提示词模板
  const generateDefaultPrompt = useCallback((tabId: string, keywords: string[]) => {
    const worldTabs = [
      { id: 'environment', name: '环境设定' },
      { id: 'society', name: '社会设定' },
      { id: 'rules', name: '规则设定' },
      { id: 'history', name: '历史设定' }
    ];
    
    const tab = worldTabs.find(t => t.id === tabId);
    if (!tab) return '';
    
    return `作为一名专业的小说世界观设计师，请为${tab.name}生成详细内容。

关键词：${keywords.join('、')}

要求：
1. 为每个关键词生成150-300字的详细描述
2. 内容要富有想象力和创意，有画面感
3. 符合${tab.name}的设定特点
4. 直接返回中文描述内容，无需特殊格式
5. 内容要具体生动，便于读者理解和想象`;
  }, []);

  // 独立的单个关键词AI生成功能
  const handleSingleKeywordGenerate = useCallback(async (keyword: string, index: number): Promise<string | null> => {
    if (!token) return null;
    
    const tabId = activeTab;
    const uniqueTaskId = `single_${tabId}_${index}_${Date.now()}_${Math.random().toString(36).substr(2, 6)}`;
    
    const abortController = new AbortController();
    abortControllersRef.current[uniqueTaskId] = abortController;
    
    const keywordKey = `${index}_${keyword}`;
    setSingleGeneratingStates(prev => ({
      ...prev,
      [tabId]: { 
        ...prev[tabId], 
        [keywordKey]: true,
        [`${keywordKey}_count`]: (prev[tabId]?.[`${keywordKey}_count`] || 0) + 1
      }
    }));

    try {
      const singlePrompt = `作为一名专业的小说世界观设计师，请为以下关键词生成详细的描述内容：

关键词：${keyword}
设定类型：${tabId}

要求：
1. 内容详细具体，富有画面感和想象力
2. 字数控制在150-300字
3. 符合该设定类型的特点和风格
4. 直接返回中文描述内容，无需特殊格式
5. 内容要具体生动，便于读者理解和想象`;

      let accumulatedContent = '';
      const requestId = uniqueTaskId;
      
      const result = await new Promise<string>((resolve, reject) => {
        if (abortController.signal.aborted) {
          reject(new Error('Generation cancelled'));
          return;
        }

        import('../../../../api/deepseek').then(({ callBackendDeepSeekStreamWithId, CallType }) => {
          callBackendDeepSeekStreamWithId(
            singlePrompt,
            CallType.WORLDBUILDING,
            requestId,
            abortController.signal,
            undefined,
            undefined,
            undefined,
            (chunk) => {
              if (abortController.signal.aborted) {
                return;
              }
              
              accumulatedContent += chunk;
              concurrentGenerationResultsRef.current[uniqueTaskId] = accumulatedContent;
              if (!abortController.signal.aborted) {
                throttledUIUpdate();
              }
            },
            (streamResult) => {
              if (abortController.signal.aborted) {
                reject(new Error('Generation cancelled'));
                return;
              }
              
              // 生成完成
              resolve(accumulatedContent);
            },
            (error) => {
              console.error(`${uniqueTaskId}生成失败:`, error);
              reject(error);
            }
          );
        });
        
        abortController.signal.addEventListener('abort', () => {
          reject(new Error('Generation cancelled'));
        });
      });
      
      if (result) {
        let cleanedContent = result.trim();
        
        const prefixPatterns = [
          /^描述内容：/,
          /^内容：/,
          /^详细描述：/,
          /^生成内容：/
        ];
        
        prefixPatterns.forEach(pattern => {
          cleanedContent = cleanedContent.replace(pattern, '').trim();
        });
        
        setTimeout(() => {
          if (abortController.signal.aborted) return;
          
          const updatedItems = [...userKeywordItems[tabId]];
          if (updatedItems[index]) {
            updatedItems[index] = {
              ...updatedItems[index],
              content: cleanedContent
            };
            setUserKeywordItems(prev => ({
              ...prev,
              [tabId]: updatedItems
            }));
          }
          
          setTimeout(() => {
            if (abortController.signal.aborted) return;
            
            delete concurrentGenerationResultsRef.current[uniqueTaskId];
            triggerUIUpdate();
          }, 2000);
        }, 1000);
        
        return cleanedContent;
      }
      
      return null;
    } catch (error: any) {
      console.error(`单个关键词生成失败:`, error);
      
      if (error.name === 'AbortError' || error.message.includes('cancelled')) {
        console.log(`${uniqueTaskId}已被取消`);
      } else {
        concurrentGenerationResultsRef.current[uniqueTaskId] = '生成失败，请重试';
        triggerUIUpdate();
        
        setTimeout(() => {
          delete concurrentGenerationResultsRef.current[uniqueTaskId];
          triggerUIUpdate();
        }, 3000);
      }
      
      return null;
    } finally {
      const keywordKey = `${index}_${keyword}`;
      setSingleGeneratingStates(prev => ({
        ...prev,
        [tabId]: { 
          ...prev[tabId], 
          [keywordKey]: false,
          [`${keywordKey}_count`]: Math.max(0, (prev[tabId]?.[`${keywordKey}_count`] || 1) - 1)
        }
      }));
      
      delete abortControllersRef.current[uniqueTaskId];
    }
  }, [activeTab, token, userKeywordItems, triggerUIUpdate, throttledUIUpdate]);

  // 其他辅助函数
  const handleTabChange = useCallback((tabId: string) => {
    Object.keys(abortControllersRef.current).forEach(taskKey => {
      if (taskKey.startsWith(`single_${activeTab}_`)) {
        const controller = abortControllersRef.current[taskKey];
        if (controller) {
          controller.abort();
          console.log(`切换tab时取消任务: ${taskKey}`);
        }
      }
    });
    
    Object.keys(concurrentGenerationResultsRef.current).forEach(key => {
      if (key.startsWith(`single_${activeTab}_`)) {
        delete concurrentGenerationResultsRef.current[key];
      }
    });
    triggerUIUpdate();
  }, [activeTab, triggerUIUpdate]);

  const clearSingleGenerationResult = useCallback((tabId: string, index: number) => {
    Object.keys(concurrentGenerationResultsRef.current).forEach(key => {
      if (key.includes(`single_${tabId}_${index}_`)) {
        delete concurrentGenerationResultsRef.current[key];
      }
    });
    triggerUIUpdate();
  }, [triggerUIUpdate]);

  const cancelSingleGeneration = useCallback((tabId: string, index: number) => {
    Object.keys(abortControllersRef.current).forEach(taskKey => {
      if (taskKey.includes(`single_${tabId}_${index}_`)) {
        const controller = abortControllersRef.current[taskKey];
        if (controller) {
          controller.abort();
          console.log(`已取消生成任务: ${taskKey}`);
        }
      }
    });
  }, []);

  const applyGenerationResult = useCallback((index: number, content: string) => {
    const updatedItems = [...userKeywordItems[activeTab]];
    if (updatedItems[index]) {
      updatedItems[index] = {
        ...updatedItems[index],
        content: content
      };
      setUserKeywordItems(prev => ({
        ...prev,
        [activeTab]: updatedItems
      }));
    }
  }, [activeTab, userKeywordItems]);

  const deleteGenerationResult = useCallback((resultKey: string) => {
    delete concurrentGenerationResultsRef.current[resultKey];
    triggerUIUpdate();
  }, [triggerUIUpdate]);

  const handleGenerateContent = useCallback(async () => {
    const keywordItems = userKeywordItems[activeTab] || [];
    const keywords = keywordItems.map(item => item.keyword).filter(k => k.trim());
    
    if (keywords.length === 0) {
      alert('请至少输入一个关键词');
      return;
    }

    const finalPrompt = generateDefaultPrompt(activeTab, keywords);
    const generatedContent = await generateWorldContent(activeTab, finalPrompt);
    
    if (generatedContent) {
      const contentText = typeof generatedContent === 'string' ? generatedContent.trim() : String(generatedContent);
      const paragraphs = contentText.split(/\n\s*\n/).filter(p => p.trim());
      
      let keywordContents: KeywordContent[] = [];
      
      keywords.forEach((userKeyword, index) => {
        const matchedParagraph = paragraphs.find(p => 
          p.includes(userKeyword) || 
          p.includes(userKeyword.replace(/[^\u4e00-\u9fa5a-zA-Z0-9]/g, ''))
        );
        
        if (matchedParagraph) {
          keywordContents.push({
            keyword: userKeyword.trim(),
            content: matchedParagraph.trim(),
            generatedAt: new Date().toISOString()
          });
        } else if (paragraphs[index]) {
          keywordContents.push({
            keyword: userKeyword.trim(),
            content: paragraphs[index].trim(),
            generatedAt: new Date().toISOString()
          });
        } else {
          keywordContents.push({
            keyword: userKeyword.trim(),
            content: contentText,
            generatedAt: new Date().toISOString()
          });
        }
      });

      const updatedStructuredData = {
        ...structuredData,
        [activeTab]: keywordContents
      };
      
      setStructuredData(updatedStructuredData);
      
      if (onStructuredDataChange) {
        onStructuredDataChange(updatedStructuredData);
      }

      const updatedKeywordItems = keywordItems.map((item, index) => {
        const matchedKeywordContent = keywordContents.find(kc => kc.keyword === item.keyword);
        return {
          keyword: item.keyword,
          content: matchedKeywordContent ? matchedKeywordContent.content : item.content
        };
      });
      
      setUserKeywordItems(prev => ({
        ...prev,
        [activeTab]: updatedKeywordItems
      }));

      setTimeout(() => {
        const textContent = keywordContents
          .map(item => `${item.keyword}：${item.content}`)
          .join('\n\n');
          
        onWorldSettingChange({
          ...worldSetting,
          [activeTab]: textContent,
          structured_data: updatedStructuredData
        });
      }, 1000);
    }
  }, [activeTab, userKeywordItems, generateDefaultPrompt, generateWorldContent, structuredData, onStructuredDataChange, worldSetting, onWorldSettingChange]);

  return {
    // 状态
    userKeywordItems,
    setUserKeywordItems,
    singleGeneratingStates,
    structuredData,
    generatingStates,
    batchGenerationResults,
    authError,
    isAuthenticated,
    concurrentGenerationResults: concurrentGenerationResultsRef.current,
    
    // 函数
    generateDefaultPrompt,
    handleSingleKeywordGenerate,
    handleTabChange,
    clearSingleGenerationResult,
    cancelSingleGeneration,
    applyGenerationResult,
    deleteGenerationResult,
    handleGenerateContent
  };
}; 