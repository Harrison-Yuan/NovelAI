import React, { useState, useEffect, useCallback } from 'react';
import { deepSeekClient, DeepSeekRequest, DeepSeekResponse } from '@/api/deepseek';
import './DeepSeekProcessor.css';

// 组件接口
interface DeepSeekProcessorProps {
  // 请求参数
  request: DeepSeekRequest;
  // 是否自动提交请求
  autoSubmit?: boolean;
  // 请求成功后的回调函数
  onSuccess?: (response: DeepSeekResponse) => void;
  // 请求失败后的回调函数
  onError?: (error: string) => void;
  // 请求开始时的回调函数
  onStart?: () => void;
  // 自定义渲染函数
  children?: (state: DeepSeekProcessorState, actions: DeepSeekProcessorActions) => React.ReactNode;
}

// 组件状态接口
interface DeepSeekProcessorState {
  loading: boolean;
  error: string | null;
  response: DeepSeekResponse | null;
}

// 组件动作接口
interface DeepSeekProcessorActions {
  submit: () => Promise<void>;
  reset: () => void;
}

const DeepSeekProcessor: React.FC<DeepSeekProcessorProps> = ({
  request,
  autoSubmit = false,
  onSuccess,
  onError,
  onStart,
  children
}) => {
  // 组件状态
  const [state, setState] = useState<DeepSeekProcessorState>({
    loading: false,
    error: null,
    response: null
  });

  // 重置状态
  const reset = useCallback(() => {
    setState({
      loading: false,
      error: null,
      response: null
    });
  }, []);

  // 提交请求
  const submit = useCallback(async () => {
    try {
      // 设置加载状态
      setState(prev => ({ ...prev, loading: true, error: null }));
      
      // 调用开始回调
      if (onStart) onStart();
      
      // 调用DeepSeek API
      const response = await deepSeekClient.callDeepSeek(request);
      
      // 更新状态
      setState(prev => ({ ...prev, loading: false, response }));
      
      // 处理结果
      if (response.success) {
        if (onSuccess) onSuccess(response);
        
        // 如果提供了callback参数并且是字符串，尝试执行全局回调函数
        if (request.callback && typeof request.callback === 'string') {
          try {
            const globalCallback = (window as any)[request.callback];
            if (typeof globalCallback === 'function') {
              globalCallback(response);
            }
          } catch (callbackError) {
            console.error('执行回调函数失败:', callbackError);
          }
        }
      } else {
        if (onError) onError(response.error || '请求失败');
        setState(prev => ({ ...prev, error: response.error || '请求失败' }));
      }
      
      return response;
    } catch (error: any) {
      const errorMessage = error.message || '处理请求时发生错误';
      
      // 更新状态
      setState(prev => ({ ...prev, loading: false, error: errorMessage }));
      
      // 调用错误回调
      if (onError) onError(errorMessage);
      
      return {
        success: false,
        data: null,
        parsed: null,
        error: errorMessage
      } as DeepSeekResponse;
    }
  }, [request, onSuccess, onError, onStart]);

  // 自动提交
  useEffect(() => {
    if (autoSubmit) {
      submit();
    }
  }, [autoSubmit, submit]);

  // 准备动作对象
  const actions: DeepSeekProcessorActions = {
    submit,
    reset
  };

  // 如果提供了children函数，使用它进行渲染
  if (children) {
    return <>{children(state, actions)}</>;
  }

  // 默认渲染
  return (
    <div className="deepseek-processor">
      {state.loading && (
        <div className="loading-indicator">
          <div className="spinner"></div>
          <p>处理中，请稍候...</p>
        </div>
      )}
      
      {state.error && (
        <div className="error-message">
          <h3>处理失败</h3>
          <p>{state.error}</p>
          <button onClick={submit}>重试</button>
        </div>
      )}
      
      {state.response && state.response.success && (
        <div className="result-container">
          <h3>处理完成</h3>
          <div className="parsed-result">
            <pre>{JSON.stringify(state.response.parsed, null, 2)}</pre>
          </div>
        </div>
      )}
      
      {!state.loading && !state.response && !state.error && (
        <div className="start-container">
          <button onClick={submit}>开始处理</button>
        </div>
      )}
    </div>
  );
};

export default DeepSeekProcessor; 