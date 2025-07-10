import { useState, useEffect } from 'react';
import { callBackendDeepSeek, callBackendDeepSeekStream, CallType } from '../../../../api/deepseek';
import { useAuth } from '../../../../store/auth';
import { GeneratingStates, GenerationResults } from '../types';

export const useAIGeneration = () => {
  const { token } = useAuth();
  
  // AI生成相关状态 - 扩展为动态状态管理
  const [generatingStates, setGeneratingStates] = useState<{[key: string]: boolean}>({
    environment: false,
    society: false,
    rules: false,
    history: false
  });
  
  const [generationResults, setGenerationResults] = useState<{[key: string]: string}>({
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
  const generateWorldContent = async (type: string, customPrompt: string) => {
    // 检查认证状态
    if (!token) {
      setAuthError('您需要登录才能使用AI生成功能');
      return null;
    }

    setGeneratingStates(prev => ({ ...prev, [type]: true }));
    setGenerationResults(prev => ({ ...prev, [type]: '' }));
    setIsStreamingContent(prev => ({ ...prev, [type]: true }));
    setAuthError(''); // 清除之前的错误

    // 使用用户提供的提示词，直接生成中文内容
    const finalPrompt = customPrompt;

    try {
      // 开始生成内容
      
      let accumulatedContent = '';

      // 流式生成，实时展示中文内容
      return new Promise((resolve, reject) => {
        callBackendDeepSeekStream(
          finalPrompt,
          CallType.WORLDBUILDING,
          undefined, // promptTemplate
          undefined, // sessionId
          undefined, // sessionName
          (chunk) => {
            // 实时更新流式内容
            accumulatedContent += chunk;
            setGenerationResults(prev => ({ ...prev, [type]: accumulatedContent }));
          },
          (streamResult) => {
            // 流式生成完成
            // 直接返回累积的内容，不再进行二次结构化处理
            setIsStreamingContent(prev => ({ ...prev, [type]: false }));
            resolve(accumulatedContent);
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

  const handleGenerationError = (error: any, type: string) => {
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
  const clearGenerationResult = (type: string) => {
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
    setGenerationResults, // 新增：用于手动设置生成结果
    authError,
    generateWorldContent,
    clearGenerationResult,
    clearAllResults,
    isAuthenticated: !!token,
    setAuthError,
    isStreamingContent  // 新增：标记当前内容是否为流式
  };
}; 