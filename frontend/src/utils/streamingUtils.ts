/**
 * 流式数据处理工具
 * 统一处理各种流式API的数据格式差异，避免类型不匹配问题
 */

export interface StreamingCallbacks {
  onChunk?: (chunk: string) => void;
  onComplete?: (finalContent: string, tokensUsed?: number) => void;
  onError?: (error: string) => void;
}

export interface StreamingDataChunk {
  type: 'chunk' | 'content' | 'complete' | 'error';
  content?: string;
  message?: string;
  tokens_used?: number;
  cost?: number;
  success?: boolean;
  [key: string]: any;
}

/**
 * 统一的流式数据处理器
 * 自动识别和处理不同格式的流式数据
 */
export class StreamingDataProcessor {
  private accumulatedContent = '';
  private callbacks: StreamingCallbacks;

  constructor(callbacks: StreamingCallbacks) {
    this.callbacks = callbacks;
  }

  /**
   * 处理单个数据块
   * @param data 流式数据块
   */
  processChunk(data: StreamingDataChunk): void {
    try {
      // 处理内容块 - 兼容多种类型标识
      if ((data.type === 'chunk' || data.type === 'content') && data.content) {
        this.accumulatedContent += data.content;
        this.callbacks.onChunk?.(data.content);
      }
      // 处理完成事件
      else if (data.type === 'complete') {
        this.callbacks.onComplete?.(this.accumulatedContent, data.tokens_used);
      }
      // 处理错误事件
      else if (data.type === 'error') {
        this.callbacks.onError?.(data.message || '生成过程中发生错误');
      }
    } catch (error) {
      console.warn('处理流式数据块失败:', error, '原始数据:', data);
    }
  }

  /**
   * 重置累积内容
   */
  reset(): void {
    this.accumulatedContent = '';
  }

  /**
   * 获取当前累积的内容
   */
  getAccumulatedContent(): string {
    return this.accumulatedContent;
  }
}

/**
 * 通用的流式API调用包装器
 * @param apiCall 原始API调用函数
 * @param callbacks 回调函数
 */
export async function callStreamingAPI(
  apiCall: () => Promise<Response>,
  callbacks: StreamingCallbacks
): Promise<{ success: boolean; content?: string; error?: string }> {
  const processor = new StreamingDataProcessor(callbacks);
  
  try {
    const response = await apiCall();
    
    if (!response.ok) {
      const errorMessage = `请求失败: ${response.status} ${response.statusText}`;
      callbacks.onError?.(errorMessage);
      return { success: false, error: errorMessage };
    }

    if (!response.body) {
      const errorMessage = '响应体为空';
      callbacks.onError?.(errorMessage);
      return { success: false, error: errorMessage };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    try {
      while (true) {
        const { done, value } = await reader.read();
        
        if (done) {
          break;
        }

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const dataStr = line.slice(6);
            if (dataStr.trim() === '') continue;
            
            try {
              const data = JSON.parse(dataStr) as StreamingDataChunk;
              processor.processChunk(data);
              
              // 如果收到完成或错误事件，提前结束
              if (data.type === 'complete' || data.type === 'error') {
                return {
                  success: data.type === 'complete',
                  content: processor.getAccumulatedContent(),
                  error: data.type === 'error' ? data.message : undefined
                };
              }
            } catch (parseError) {
              console.warn('解析流式数据失败:', parseError, '原始数据:', dataStr);
            }
          }
        }
      }
      
      // 如果循环结束但没有收到complete事件，仍然返回已收集的内容
      const finalContent = processor.getAccumulatedContent();
      if (finalContent) {
        callbacks.onComplete?.(finalContent);
        return { success: true, content: finalContent };
      }
      
      return { success: false, error: '未收到有效的生成内容' };
      
    } finally {
      reader.releaseLock();
    }
    
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : '未知错误';
    callbacks.onError?.(errorMessage);
    return { success: false, error: errorMessage };
  }
}

/**
 * 创建标准化的流式API调用函数
 * @param url API端点URL
 * @param options 请求选项
 */
export function createStreamingAPICall(
  url: string,
  options: RequestInit = {}
) {
  return () => {
    const defaultHeaders = {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${localStorage.getItem('token')}`,
    };

    return fetch(url, {
      method: 'POST',
      headers: { ...defaultHeaders, ...options.headers },
      ...options,
    });
  };
}

/**
 * 生成请求ID的工具函数
 * @param prefix 前缀
 */
export function generateRequestId(prefix: string): string {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
}