import { useState, useEffect } from 'react';
import { callBackendDeepSeek, callBackendDeepSeekStream, CallType } from '../../../../api/deepseek';
import { useAuth } from '../../../../store/auth';
import { GeneratingStates, GenerationResults } from '../types';

export const useAIGeneration = () => {
  const { token } = useAuth();
  
  // AI生成相关状态
  const [generatingStates, setGeneratingStates] = useState<GeneratingStates>({
    environment: false,
    society: false,
    rules: false,
    history: false
  });
  
  const [generationResults, setGenerationResults] = useState<GenerationResults>({
    environment: '',
    society: '',
    rules: '',
    history: ''
  });

  // 用于标记当前显示的是流式内容还是最终结构化内容
  const [isStreamingContent, setIsStreamingContent] = useState<{[key: string]: boolean}>({
    environment: false,
    society: false,
    rules: false,
    history: false
  });
  
  // 错误和认证状态
  const [authError, setAuthError] = useState<string>('');
  
  // 检查认证状态
  useEffect(() => {
    if (!token) {
      setAuthError('您需要登录才能使用AI生成功能');
    } else {
      setAuthError('');
    }
  }, [token]);

  // AI生成功能 - 混合模式：流式展示过程，非流式获取最终结果
  const generateWorldContent = async (type: keyof typeof generatingStates, customPrompt: string) => {
    // 检查认证状态
    if (!token) {
      setAuthError('您需要登录才能使用AI生成功能');
      return null;
    }

    setGeneratingStates(prev => ({ ...prev, [type]: true }));
    setGenerationResults(prev => ({ ...prev, [type]: '' }));
    setIsStreamingContent(prev => ({ ...prev, [type]: true }));
    setAuthError(''); // 清除之前的错误

    // 增强提示词，让AI生成JSON格式的结构化内容
    const enhancedPrompt = `作为一名专业的小说世界观设计师，请根据以下要求生成内容：

${customPrompt}

请以JSON格式返回结果，包含以下结构：
{
  "title": "标题",
  "summary": "简要概述",
  "details": {
    "key1": "详细内容1",
    "key2": "详细内容2",
    ...
  },
  "features": ["特色1", "特色2", "特色3"],
  "keywords": ["关键词1", "关键词2", "关键词3"]
}

确保内容丰富具体，有画面感，逻辑清晰合理。字数控制在200-400字。`;

    try {
      console.log(`开始生成${type}，使用混合模式 (流式+结构化)`);
      
      let accumulatedContent = '';

      // 第一阶段：流式生成，实时展示内容
      return new Promise((resolve, reject) => {
        callBackendDeepSeekStream(
          enhancedPrompt,
          CallType.WORLDBUILDING,
          undefined, // promptTemplate
          undefined, // sessionId
          undefined, // sessionName
          (chunk) => {
            // 实时更新流式内容
            accumulatedContent += chunk;
            setGenerationResults(prev => ({ ...prev, [type]: accumulatedContent }));
          },
          async (streamResult) => {
            console.log(`${type}流式生成完成，开始获取结构化结果`);
            
            // 第二阶段：获取结构化结果（使用 detail_only 格式）
            try {
              const structuredResult = await callBackendDeepSeek(
                enhancedPrompt,
                CallType.WORLDBUILDING,
                undefined,
                undefined,
                undefined,
                { response_format: 'detail_only' }  // 只返回 {detail: {...}} 格式
              );

              if (structuredResult.success && structuredResult.data) {
                const parsedContent = structuredResult.data.parsed_content;
                
                console.log(`${type}获取结构化数据成功:`, {
                  tokens_used: structuredResult.data.tokens_used,
                  cost: structuredResult.data.cost,
                  has_parsed_content: !!parsedContent
                });
                
                if (parsedContent) {
                  // 用结构化数据替换流式内容
                  setGenerationResults(prev => ({ ...prev, [type]: parsedContent }));
                  setIsStreamingContent(prev => ({ ...prev, [type]: false }));
                  console.log(`${type}已切换到结构化展示模式`);
                } else {
                  // 如果没有解析成功，保持流式内容但标记为非流式
                  setIsStreamingContent(prev => ({ ...prev, [type]: false }));
                  console.log(`${type}结构化解析失败，保持原始内容`);
                }
              } else {
                // 结构化请求失败，保持流式内容
                setIsStreamingContent(prev => ({ ...prev, [type]: false }));
                console.log(`${type}结构化请求失败，保持流式内容`);
              }
              
              resolve(accumulatedContent);
            } catch (structuredError) {
              console.error(`${type}获取结构化结果失败:`, structuredError);
              // 保持流式内容，但标记为非流式
              setIsStreamingContent(prev => ({ ...prev, [type]: false }));
              resolve(accumulatedContent);
            }
          },
          (error) => {
            console.error(`${type}流式生成失败:`, error);
            setIsStreamingContent(prev => ({ ...prev, [type]: false }));
            handleGenerationError(error, type);
            reject(error);
          }
        );
      });
      
    } catch (error: any) {
      console.error(`生成${type}时出错:`, error);
      handleGenerationError(error, type);
      return null;
    } finally {
      setGeneratingStates(prev => ({ ...prev, [type]: false }));
    }
  };

  const handleGenerationError = (error: any, type: keyof typeof generationResults) => {
    const errorMessage = error.message || error.toString();
    
    if (errorMessage.includes('401') || errorMessage.includes('Unauthorized')) {
      setAuthError('登录已过期，请重新登录');
      setGenerationResults(prev => ({ ...prev, [type]: '认证失败，请重新登录' }));
    } else if (errorMessage.includes('403') || errorMessage.includes('Forbidden')) {
      setAuthError('您没有权限使用此功能');
      setGenerationResults(prev => ({ ...prev, [type]: '权限不足' }));
    } else {
      setGenerationResults(prev => ({ ...prev, [type]: '生成失败，请重试' }));
    }
  };

  // 清除生成结果
  const clearGenerationResult = (type: keyof typeof generationResults) => {
    setGenerationResults(prev => ({ ...prev, [type]: '' }));
  };

  // 清除所有生成结果
  const clearAllResults = () => {
    setGenerationResults({
      environment: '',
      society: '',
      rules: '',
      history: ''
    });
  };

  return {
    generatingStates,
    generationResults,
    authError,
    generateWorldContent,
    clearGenerationResult,
    clearAllResults,
    isAuthenticated: !!token,
    setAuthError,
    isStreamingContent  // 新增：标记当前内容是否为流式
  };
}; 