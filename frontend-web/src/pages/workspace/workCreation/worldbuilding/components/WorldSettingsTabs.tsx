import React, { useEffect, useState, useRef, useCallback } from 'react';

import { SparklesIcon } from '@heroicons/react/24/outline';
import { WorldSetting, WorldbuildingSettingsData, KeywordContent } from '../types';
import { worldTabs } from '../constants';
import { useAIGeneration } from '../hooks/useAIGeneration';
import { useAuth } from '@/store/auth';
import { WorldbuildingDataUtils } from '../utils';
import { type KeywordItem } from './EnhancedKeywordInput';
import WorldTabNavigation from './WorldTabNavigation';
import WorldTabContent from './WorldTabContent';
import { message } from '@/components/ui';
import { getGenreDisplayName, getStyleDisplayName } from '@/utils/labelMapping';


interface WorldSettingsTabsProps {
  worldSetting: WorldSetting;
  onWorldSettingChange: (setting: WorldSetting) => void;
  activeTab: string;
  onActiveTabChange: (tabId: string) => void;
  // 可选的结构化数据处理回调
  onStructuredDataChange?: (data: WorldbuildingSettingsData) => void;
  // 用户输入关键词变化回调
  onUserKeywordsChange?: (keywords: {[key: string]: string[]}) => void;
  // 用户输入关键词项变化回调（用于简化API保存）
  onUserKeywordItemsChange?: (keywordItems: {[key: string]: any[]}) => void;
  // 从外部传入的初始关键词项数据（用于编辑模式）
  initialUserKeywordItems?: {[key: string]: any[]};
  // 作品基本信息
  workBasicInfo?: {
    workTitle?: string;
    selectedGenre?: string;
    selectedStyle?: string;
  };
}

// 默认关键词
const defaultKeywords = {
  environment: ['地理环境', '自然风光'],
  society: ['政治制度', '社会阶层'],
  rules: ['魔法体系', '法律制度'],
  history: ['重要事件', '传奇人物']
};

// KeywordItem接口已移至EnhancedKeywordInput组件

// StreamingContentBox组件已提取到独立文件

// EnhancedKeywordInput组件已提取到独立文件



const WorldSettingsTabs: React.FC<WorldSettingsTabsProps> = ({
  worldSetting,
  onWorldSettingChange,
  activeTab,
  onActiveTabChange,
  onStructuredDataChange,
  onUserKeywordsChange,
  onUserKeywordItemsChange,
  initialUserKeywordItems,
  workBasicInfo
}) => {
  const {
    generateWorldContent
  } = useAIGeneration();

  // 获取用户token用于独立的API调用
  const { token } = useAuth();


  
  // 存储用户输入的关键词和内容
  const [userKeywordItems, setUserKeywordItems] = useState<{[key: string]: KeywordItem[]}>(() => {
    // 优先使用传入的初始数据，否则使用默认关键词
    if (initialUserKeywordItems) {
  
      return {
        environment: initialUserKeywordItems.environment || defaultKeywords.environment.map(keyword => ({ keyword, content: '' })),
        society: initialUserKeywordItems.society || defaultKeywords.society.map(keyword => ({ keyword, content: '' })),
        rules: initialUserKeywordItems.rules || defaultKeywords.rules.map(keyword => ({ keyword, content: '' })),
        history: initialUserKeywordItems.history || defaultKeywords.history.map(keyword => ({ keyword, content: '' }))
      };
    }
    
    // 默认使用空关键词
    return {
      environment: defaultKeywords.environment.map(keyword => ({ keyword, content: '' })),
      society: defaultKeywords.society.map(keyword => ({ keyword, content: '' })),
      rules: defaultKeywords.rules.map(keyword => ({ keyword, content: '' })),
      history: defaultKeywords.history.map(keyword => ({ keyword, content: '' }))
    };
  });

  // 存储单个关键词生成状态（使用关键词内容作为唯一标识符）
  const [singleGeneratingStates, setSingleGeneratingStates] = useState<{[tabId: string]: {[keywordKey: string]: boolean | number}}>({});
  
  // 使用useRef管理AbortController，避免重新渲染影响
  const abortControllersRef = useRef<{[key: string]: AbortController}>({});
  
  // 使用useRef管理并发生成结果，避免频繁重新渲染
  const concurrentGenerationResultsRef = useRef<{[key: string]: string}>({});
  
  // 用于强制更新UI的状态，使用计数器确保每次都能触发重新渲染
  const [updateTrigger, setUpdateTrigger] = useState(0);
  
  // 强制更新UI的函数，每次调用都会递增计数器触发重新渲染
  const triggerUIUpdate = useCallback(() => {
    setUpdateTrigger(prev => prev + 1);
  }, []);

  // 移除节流限制，让流式内容能够实时展示
  // 原本的节流更新函数已移除，现在直接使用 triggerUIUpdate 实现实时更新
  
  // 基于 updateTrigger 状态创建当前生成结果的快照，确保每次更新都能传递到子组件
  const currentGenerationResults = React.useMemo(() => {
    // 依赖 updateTrigger 状态，确保每次 triggerUIUpdate 都会创建新的对象
    return { ...concurrentGenerationResultsRef.current };
  }, [updateTrigger]);

  // 调试函数：打印当前状态
  const debugCurrentState = useCallback(() => {
    // 移除调试日志内容，保留函数结构用于开发环境
    if (process.env.NODE_ENV === 'development') {
      // 保留基本的调试信息用于故障排查
      console.debug('WorldSettings调试信息', {
        hasStreamingContent: Object.keys(concurrentGenerationResultsRef.current).length > 0,
        hasGeneratingState: Object.values(singleGeneratingStates).some(tabState => 
          Object.values(tabState || {}).some(state => state === true)
        ),
        updateTrigger,
        activeTab
      });
    }
  }, [singleGeneratingStates, activeTab, updateTrigger]);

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
    // 从现有worldSetting初始化结构化数据
    return worldSetting.structured_data || WorldbuildingDataUtils.textToStructured(worldSetting);
  });

  // 提示词查看状态已移至WorldTabContent组件

  // 组件卸载时清理所有未完成的任务和状态
  useEffect(() => {
    return () => {
      // 清理所有未完成的任务（使用ref）
      Object.values(abortControllersRef.current).forEach(controller => {
        if (controller) {
          controller.abort();
        }
      });
      // 清理并发生成结果（使用ref）
      concurrentGenerationResultsRef.current = {};
    };
  }, []); // 空依赖数组，只在组件卸载时执行

  // 生成默认提示词模板
  const generateDefaultPrompt = (tabId: string, keywords: string[]) => {
    const tab = worldTabs.find(t => t.id === tabId);
    if (!tab) return '';
    
    // 构建作品基本信息文本
    let workInfoText = '';
    if (workBasicInfo && (workBasicInfo.workTitle || workBasicInfo.selectedGenre || workBasicInfo.selectedStyle)) {
      const infoLines = [];
      if (workBasicInfo.workTitle) infoLines.push(`作品名称：${workBasicInfo.workTitle}`);
      if (workBasicInfo.selectedGenre) {
        const genreDisplayName = getGenreDisplayName(workBasicInfo.selectedGenre);
        infoLines.push(`小说类型：${genreDisplayName}`);
      }
      if (workBasicInfo.selectedStyle) {
        const styleDisplayName = getStyleDisplayName(workBasicInfo.selectedStyle);
        infoLines.push(`写作风格：${styleDisplayName}`);
      }
      
      workInfoText = `\n作品背景信息：
${infoLines.join('\n')}
`;
    }
    
    return `作为一名专业的小说世界观设计师，请为${tab.name}生成详细内容。
${workInfoText}
关键词：${keywords.join('、')}

要求：
1. 为每个关键词生成150-300字的详细描述
2. 内容要富有想象力和创意，有画面感
3. 符合${tab.name}的设定特点${workBasicInfo?.selectedGenre ? `，与${getGenreDisplayName(workBasicInfo.selectedGenre)}类型相匹配` : ''}${workBasicInfo?.selectedStyle ? `，体现${getStyleDisplayName(workBasicInfo.selectedStyle)}的写作风格` : ''}
4. 直接返回中文描述内容，无需特殊格式
5. 内容要具体生动，便于读者理解和想象
6. 生成的世界观要与作品整体设定保持一致和谐`;
  };

  const currentTab = worldTabs.find(tab => tab.id === activeTab);

  // 注释：移除自动更新提示词逻辑，改为只生成和展示默认提示词
  // 默认提示词由系统生成，用户只能添加补充提示

  // 监听用户输入关键词变化，向上传递
  useEffect(() => {
    if (onUserKeywordsChange) {
      onUserKeywordsChange(userKeywords);
    }
  }, [userKeywords, onUserKeywordsChange]);

  // 监听用户输入关键词项变化，向上传递（用于简化API保存）
  useEffect(() => {
    if (onUserKeywordItemsChange) {
      onUserKeywordItemsChange(userKeywordItems);
    }
  }, [userKeywordItems, onUserKeywordItemsChange]);

  // 使用ref来追踪是否已经初始化，避免循环更新
  const isInitializedRef = useRef(false);
  
  // 深度比较函数，避免对象引用变化导致的无限循环
  const isKeywordItemsEqual = (a: any, b: any): boolean => {
    if (!a || !b) return a === b;
    
    const keysA = Object.keys(a);
    const keysB = Object.keys(b);
    
    if (keysA.length !== keysB.length) return false;
    
    return keysA.every(key => {
      const itemsA = a[key] || [];
      const itemsB = b[key] || [];
      
      if (itemsA.length !== itemsB.length) return false;
      
      return itemsA.every((item: any, index: number) => {
        const compareItem = itemsB[index];
        return item?.keyword === compareItem?.keyword && item?.content === compareItem?.content;
      });
    });
  };

  // 监听外部传入的初始关键词项数据变化（用于编辑模式异步加载）
  useEffect(() => {
    // 检查传入的数据是否有效且有内容
    const hasValidData = initialUserKeywordItems && 
      Object.keys(initialUserKeywordItems).length > 0 &&
      Object.values(initialUserKeywordItems).some(items => Array.isArray(items) && items.length > 0);
    
    if (hasValidData && !isInitializedRef.current) {

      
      const newUserKeywordItems = {
        environment: initialUserKeywordItems.environment || defaultKeywords.environment.map(keyword => ({ keyword, content: '' })),
        society: initialUserKeywordItems.society || defaultKeywords.society.map(keyword => ({ keyword, content: '' })),
        rules: initialUserKeywordItems.rules || defaultKeywords.rules.map(keyword => ({ keyword, content: '' })),
        history: initialUserKeywordItems.history || defaultKeywords.history.map(keyword => ({ keyword, content: '' }))
      };
      
      // 只有在数据真正不同时才更新
      if (!isKeywordItemsEqual(userKeywordItems, newUserKeywordItems)) {
        setUserKeywordItems(newUserKeywordItems);
      }
      
      isInitializedRef.current = true;
    }
  }, [initialUserKeywordItems]);

  // 开发环境下暴露调试函数到全局
  useEffect(() => {
    if (process.env.NODE_ENV === 'development') {
      (window as any).debugWorldSettings = debugCurrentState;
      (window as any).triggerUIUpdate = triggerUIUpdate;
    }
  }, [debugCurrentState, triggerUIUpdate]);

  // 独立的单个关键词AI生成功能（支持并发生成）- 使用useCallback稳定引用
  const handleSingleKeywordGenerate = useCallback(async (keyword: string, index: number): Promise<string | null> => {
    if (!currentTab || !token) return null;
    
    // 检查是否有太多并发任务（防止系统过载）
    const keywordKey = `${index}_${keyword}`;
    const currentCount = (singleGeneratingStates[activeTab]?.[`${keywordKey}_count`] as number) || 0;
    if (currentCount >= 3) {

      return null;
    }
    
    const tabId = activeTab;
    // 使用唯一ID确保每个任务都是独立的
    // 生成更强的唯一ID，避免并发冲突
    const timestamp = Date.now();
    const randomPart = Math.random().toString(36).substr(2, 9);
    const performanceNow = performance.now().toString().replace('.', '');
    const uniqueTaskId = `single_${tabId}_${index}_${timestamp}_${randomPart}_${performanceNow}`;
    
    // 创建新的取消控制器（使用ref避免重新渲染影响）
    const abortController = new AbortController();
    abortControllersRef.current[uniqueTaskId] = abortController;
    
    // 设置单个生成状态（使用前面声明的keywordKey）
    setSingleGeneratingStates(prev => ({
      ...prev,
      [tabId]: { 
        ...prev[tabId], 
        [keywordKey]: true,
        [`${keywordKey}_count`]: ((prev[tabId]?.[`${keywordKey}_count`] as number) || 0) + 1 // 记录并发任务数量
      }
    }));

    try {
      // 构建作品基本信息文本
      let workInfoText = '';
      if (workBasicInfo && (workBasicInfo.workTitle || workBasicInfo.selectedGenre || workBasicInfo.selectedStyle)) {
        const infoLines = [];
        if (workBasicInfo.workTitle) infoLines.push(`作品名称：${workBasicInfo.workTitle}`);
        if (workBasicInfo.selectedGenre) {
          const genreDisplayName = getGenreDisplayName(workBasicInfo.selectedGenre);
          infoLines.push(`小说类型：${genreDisplayName}`);
        }
        if (workBasicInfo.selectedStyle) {
          const styleDisplayName = getStyleDisplayName(workBasicInfo.selectedStyle);
          infoLines.push(`写作风格：${styleDisplayName}`);
        }
        
        workInfoText = `\n作品背景信息：
${infoLines.join('\n')}
`;
      }

      // 生成单个关键词的提示词
      const singlePrompt = `作为一名专业的小说世界观设计师，请为以下关键词生成详细的描述内容：
${workInfoText}
关键词：${keyword}
设定类型：${currentTab?.name}

要求：
1. 内容详细具体，富有画面感和想象力
2. 字数控制在150-300字
3. 符合该设定类型的特点和风格${workBasicInfo?.selectedGenre ? `，与${getGenreDisplayName(workBasicInfo.selectedGenre)}类型相匹配` : ''}${workBasicInfo?.selectedStyle ? `，体现${getStyleDisplayName(workBasicInfo.selectedStyle)}的写作风格` : ''}
4. 直接返回中文描述内容，无需特殊格式
5. 内容要具体生动，便于读者理解和想象
6. 生成的世界观要与作品整体设定保持一致和谐`;

      // 使用独立的流式生成逻辑，添加唯一请求ID
      let accumulatedContent = '';
      const requestId = uniqueTaskId; // 使用唯一任务ID作为请求ID
      
      const result = await new Promise<string>((resolve, reject) => {
        // 检查是否已被取消
        if (abortController.signal.aborted) {
          reject(new Error('Generation cancelled'));
          return;
        }

        import('@/api/deepseek').then(({ callBackendDeepSeekStreamWithId, CallType }) => {
          callBackendDeepSeekStreamWithId(
            singlePrompt,
            CallType.WORLDBUILDING,
            requestId, // 唯一请求ID
            abortController.signal, // 传递取消信号
            undefined, // promptTemplate
            undefined, // sessionId
            undefined, // sessionName
            (chunk) => {
              // 检查是否已被取消
              if (abortController.signal.aborted) {
                return;
              }
              
              // 实时更新流式内容（使用ref避免频繁重新渲染）
              accumulatedContent += chunk;
              concurrentGenerationResultsRef.current[uniqueTaskId] = accumulatedContent;
              
              // 触发UI更新以显示流式内容
              triggerUIUpdate();
            },
            (streamResult) => {
              // 检查是否已被取消
              if (abortController.signal.aborted) {
                return;
              }
              
              resolve(accumulatedContent);
            },
            (error) => {
              console.error(`❌ 生成失败 [${uniqueTaskId}]:`, error);
              reject(new Error(`生成失败: ${error}`));
            }
          );
        });
        
        // 监听取消信号
        abortController.signal.addEventListener('abort', () => {
          reject(new Error('Generation cancelled'));
        });
      });
      
      if (result) {
        // 清理生成的内容（移除可能的前缀）
        let cleanedContent = result.trim();
        
        // 移除常见的前缀词
        const prefixPatterns = [
          /^描述内容：/,
          /^内容：/,
          /^详细描述：/,
          /^生成内容：/
        ];
        
        prefixPatterns.forEach(pattern => {
          cleanedContent = cleanedContent.replace(pattern, '').trim();
        });
        
        // 生成完成后不再自动填入，而是保持显示让用户选择是否采用
        // 内容将保留在 concurrentGenerationResultsRef.current[uniqueTaskId] 中
        // 用户可以通过"采用"按钮手动应用到描述框
        
        return cleanedContent;
      }
      
      return null;
    } catch (error: any) {
      console.error(`单个关键词生成失败 [${uniqueTaskId}]:`, error);
      
      // 如果是取消操作，不显示错误
      if (error.message === 'Generation cancelled') {
        // 静默处理取消操作
      } else {
        // 显示错误信息（使用ref）
        const errorMessage = error.message || '生成失败，请重试';
        concurrentGenerationResultsRef.current[uniqueTaskId] = `❌ 错误: ${errorMessage}`;
        triggerUIUpdate();
        
        console.error(`向用户显示错误: ${errorMessage}`);
        
        // 5秒后清除错误显示
        setTimeout(() => {
          if (concurrentGenerationResultsRef.current[uniqueTaskId]) {
            delete concurrentGenerationResultsRef.current[uniqueTaskId];
            triggerUIUpdate();
          }
        }, 5000);
      }
      
      return null;
    } finally {
      // 减少并发任务计数并清理状态（使用关键词唯一标识符）
      setSingleGeneratingStates(prev => {
        const currentCount = (prev[tabId]?.[`${keywordKey}_count`] as number) || 1;
        const newCount = Math.max(0, currentCount - 1);
        return {
          ...prev,
          [tabId]: { 
            ...prev[tabId], 
            [keywordKey]: newCount > 0, // 只有当没有任务时才设为false
            [`${keywordKey}_count`]: newCount
          }
        };
      });
      
      // 清理控制器（使用ref）
      delete abortControllersRef.current[uniqueTaskId];
    }
  }, [currentTab, token, activeTab, userKeywordItems, triggerUIUpdate]);

  // 注释：移除了影响页面整体滚动的代码
  // GenerationProcessCard组件内部已经有自动滚动功能
  // 这里不再影响页面整体滚动，避免干扰用户的浏览体验

  // 切换tab时的处理函数
  const handleTabChange = useCallback((tabId: string) => {
    // 取消当前tab的所有正在进行的生成任务（使用ref）
    Object.keys(abortControllersRef.current).forEach(taskKey => {
      if (taskKey.startsWith(`single_${activeTab}_`)) {
        const controller = abortControllersRef.current[taskKey];
        if (controller) {
          controller.abort();
        }
      }
    });
    
    // 清除当前tab的单个生成结果（使用ref）
    Object.keys(concurrentGenerationResultsRef.current).forEach(key => {
      if (key.startsWith(`single_${activeTab}_`)) {
        delete concurrentGenerationResultsRef.current[key];
      }
    });
    triggerUIUpdate();
    
    onActiveTabChange(tabId);
  }, [activeTab, onActiveTabChange, triggerUIUpdate]);

  // 清除单个生成结果的函数（支持并发任务）
  const clearSingleGenerationResult = useCallback((tabId: string, index: number) => {
    // 清除该关键字的所有生成结果（使用ref）
    Object.keys(concurrentGenerationResultsRef.current).forEach(key => {
      if (key.includes(`single_${tabId}_${index}_`)) {
        delete concurrentGenerationResultsRef.current[key];
      }
    });
    triggerUIUpdate();
  }, [triggerUIUpdate]);

  // 取消单个生成任务的函数（支持并发任务）
  const cancelSingleGeneration = useCallback((tabId: string, index: number) => {
    // 取消该关键字的所有活跃生成任务（使用ref）
    Object.keys(abortControllersRef.current).forEach(taskKey => {
      if (taskKey.includes(`single_${tabId}_${index}_`)) {
        const controller = abortControllersRef.current[taskKey];
        if (controller) {
          controller.abort();
        }
      }
    });
  }, []);

  // 应用生成结果到描述框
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

  // 删除生成结果
  const deleteGenerationResult = useCallback((resultKey: string) => {
    delete concurrentGenerationResultsRef.current[resultKey];
    triggerUIUpdate();
  }, [triggerUIUpdate]);

  const handleGenerateContent = async () => {
    if (!currentTab) return;
    
    // 从关键词项中提取关键词
    const keywordItems = userKeywordItems[activeTab] || [];
    const keywords = keywordItems.map(item => item.keyword).filter(k => k.trim());
    
    if (keywords.length === 0) {
      message.warning('请至少输入一个关键词');
      return;
    }

    // 使用默认提示词
    const finalPrompt = generateDefaultPrompt(activeTab, keywords);

    const generatedContent = await generateWorldContent(activeTab, finalPrompt);
    
    if (generatedContent) {
      // 直接处理AI生成的中文内容
      const contentText = typeof generatedContent === 'string' ? generatedContent.trim() : String(generatedContent);
      
      // 为每个关键词生成对应的内容项
      let keywordContents: KeywordContent[] = [];
      
      // 尝试按段落分割内容，匹配到各个关键词
      const paragraphs = contentText.split(/\n\s*\n/).filter(p => p.trim());
      
      keywords.forEach((userKeyword, index) => {
        // 寻找包含该关键词的段落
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
          // 如果没有明确匹配，按顺序分配段落
          keywordContents.push({
            keyword: userKeyword.trim(),
            content: paragraphs[index].trim(),
            generatedAt: new Date().toISOString()
          });
        } else {
          // 如果段落不够，使用完整内容
          keywordContents.push({
            keyword: userKeyword.trim(),
            content: contentText,
            generatedAt: new Date().toISOString()
          });
        }
      });

      // 更新结构化数据，替换而不是合并（确保与用户关键词个数一致）
      const updatedStructuredData = {
        ...structuredData,
        [activeTab]: keywordContents
      };
      
      setStructuredData(updatedStructuredData);
      
      // 通知父组件结构化数据变更
      if (onStructuredDataChange) {
        onStructuredDataChange(updatedStructuredData);
      }

      // 同时更新用户关键词内容输入框
      const updatedKeywordItems = keywordItems.map((item, _index) => {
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

      // 生成完成后延迟1秒自动填入到文本字段（保持兼容性）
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
  };

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200">
      
      {/* 标签导航 */}
      <WorldTabNavigation 
        worldTabs={worldTabs}
        activeTab={activeTab}
        onTabChange={handleTabChange}
        worldSetting={worldSetting}
      />
      
      {/* 当前标签内容 */}
      {currentTab && (
        <WorldTabContent
          currentTab={currentTab}
          activeTab={activeTab}
          userKeywordItems={userKeywordItems}
          setUserKeywordItems={setUserKeywordItems}
          handleSingleKeywordGenerate={handleSingleKeywordGenerate}
          singleGeneratingStates={singleGeneratingStates}
          concurrentGenerationResults={currentGenerationResults}
          clearSingleGenerationResult={clearSingleGenerationResult}
          cancelSingleGeneration={cancelSingleGeneration}
          applyGenerationResult={applyGenerationResult}
          deleteGenerationResult={deleteGenerationResult}
          generateDefaultPrompt={generateDefaultPrompt}
          handleGenerateContent={handleGenerateContent}
          generatingStates={{}}
          batchGenerationResults={{}}
          authError=""
          isAuthenticated={true}
        />
      )}
    </div>
  );
};

export default WorldSettingsTabs;