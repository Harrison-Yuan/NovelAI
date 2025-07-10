import axios from 'axios';
import request from '../utils/request';

// 调用类型枚举
export enum CallType {
  WORLDBUILDING_INSPIRATION = 'worldbuilding_inspiration',
  OUTLINE_MAIN = 'outline_main',
  OUTLINE_CHAPTER = 'outline_chapter',
  CHARACTER_CREATE = 'character_create',
  CHARACTER_DEVELOP = 'character_develop',
  WORLDBUILDING = 'worldbuilding',
  WRITING_ASSIST = 'writing_assist',
  PLOT_DEVELOP = 'plot_develop',
  DIALOGUE = 'dialogue',
  OTHER = 'other'
}

// DeepSeek API调用请求接口
export interface DeepSeekCallRequest {
  call_type: CallType;
  user_input: string;
  max_tokens?: number;
  temperature?: number;
  session_id?: string;
  session_name?: string;
  context_data?: Record<string, any>;
  response_format?: 'full' | 'detail_only' | 'custom';
  custom_format_config?: {
    field_mapping?: Record<string, string>;
    nested_structure?: Record<string, string[]>;
    include_fields?: string[];
    exclude_fields?: string[];
  };
}

// DeepSeek API响应接口
export interface DeepSeekCallResult {
  session_id: string;
  call_id: string;
  content: string;
  parsed_content?: Record<string, any>;  // 添加解析后的JSON内容字段
  tokens_used: number;
  cost: number;
  success: boolean;
}

export interface DeepSeekApiResponse {
  success: boolean;
  message: string;
  code?: number;
  data?: DeepSeekCallResult;
  originalError?: any;
}

// DeepSeek API 请求参数接口
export interface DeepSeekRequest {
  type: string;        // 请求类型，例如 'write', 'analyze', 'summarize' 等
  desc: string;        // 请求描述，用于提供具体的任务内容
  callback?: string;   // 可选的回调函数名称
  // 可以根据需要添加其他参数
  maxTokens?: number;  // 生成内容的最大token数
  temperature?: number; // 生成内容的创造性程度
}

// DeepSeek API 响应接口
export interface DeepSeekResponse {
  success: boolean;
  data: any;          // API返回的原始数据
  parsed: any;        // 解析后的数据
  error?: string;     // 错误信息
}

// DeepSeek API 客户端
class DeepSeekClient {
  private apiKey: string;
  private baseUrl: string;
  
  constructor() {
    // 从环境变量或配置中获取API密钥
    this.apiKey = import.meta.env.VITE_DEEPSEEK_API_KEY || '';
    this.baseUrl = import.meta.env.VITE_DEEPSEEK_API_URL || 'https://api.deepseek.com';
  }

  // 调用DeepSeek API
  async callDeepSeek(request: DeepSeekRequest): Promise<DeepSeekResponse> {
    try {
      // 根据请求类型构造不同的请求体
      const payload = this.buildPayload(request);
      
      // 发送请求到DeepSeek API
      const response = await axios.post(`${this.baseUrl}/v1/chat/completions`, payload, {
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${this.apiKey}`
        }
      });
      
      // 解析响应
      const parsedData = this.parseResponse(response.data, request.type);
      
      return {
        success: true,
        data: response.data,
        parsed: parsedData
      };
    } catch (error: any) {
      console.error('DeepSeek API调用失败:', error);
      return {
        success: false,
        data: null,
        parsed: null,
        error: error.message || '调用DeepSeek API失败'
      };
    }
  }

  // 根据请求类型构建请求体
  private buildPayload(request: DeepSeekRequest) {
    // 基本请求体
    const basePayload = {
      model: "deepseek-chat",
      messages: [
        {
          role: "system",
          content: "你是一个智能助手，专注于帮助用户处理各种任务并生成高质量的JSON格式输出。"
        },
        {
          role: "user",
          content: this.generatePrompt(request)
        }
      ],
      temperature: request.temperature || 0.7,
      max_tokens: request.maxTokens || 2000,
      response_format: { type: "json_object" }
    };

    return basePayload;
  }

  // 根据请求类型生成不同的提示词
  private generatePrompt(request: DeepSeekRequest): string {
    let promptTemplate = '';
    
    switch (request.type) {
      case 'write':
        promptTemplate = `请根据以下描述生成内容，并以JSON格式返回：\n\n${request.desc}\n\n返回的JSON应包含title和content字段。`;
        break;
      case 'analyze':
        promptTemplate = `请分析以下内容，并以JSON格式返回分析结果：\n\n${request.desc}\n\n返回的JSON应包含analysis和key_points字段。`;
        break;
      case 'summarize':
        promptTemplate = `请总结以下内容，并以JSON格式返回：\n\n${request.desc}\n\n返回的JSON应包含summary和main_points字段。`;
        break;
      case 'worldbuilding':
        promptTemplate = `请基于以下描述生成一个详细的世界观设定，并以JSON格式返回：\n\n${request.desc}\n\n返回的JSON应包含world_name, environment, society, magic_system和history字段。`;
        break;
      case 'character':
        promptTemplate = `请基于以下描述创建一个角色，并以JSON格式返回：\n\n${request.desc}\n\n返回的JSON应包含name, age, background, personality和abilities字段。`;
        break;
      default:
        promptTemplate = `请处理以下请求，并以JSON格式返回结果：\n\n${request.desc}`;
        break;
    }
    
    return promptTemplate;
  }

  // 解析API响应
  private parseResponse(responseData: any, type: string): any {
    try {
      // 提取DeepSeek返回的内容
      const content = responseData.choices && responseData.choices[0] && responseData.choices[0].message
        ? responseData.choices[0].message.content
        : '';
      
      // 尝试解析JSON
      let jsonData;
      
      // 有时API返回的JSON可能被包在代码块中，需要提取
      const jsonMatch = content.match(/```json\n([\s\S]*?)\n```/) || content.match(/```\n([\s\S]*?)\n```/);
      if (jsonMatch && jsonMatch[1]) {
        jsonData = JSON.parse(jsonMatch[1]);
      } else {
        // 直接尝试解析整个内容
        jsonData = JSON.parse(content);
      }
      
      // 根据不同类型进行特定处理
      switch (type) {
        case 'write':
          return {
            title: jsonData.title || '未命名',
            content: jsonData.content || '',
            word_count: jsonData.content ? jsonData.content.length : 0
          };
        case 'analyze':
          return {
            analysis: jsonData.analysis || '',
            key_points: jsonData.key_points || [],
            summary: jsonData.summary || ''
          };
        case 'summarize':
          return {
            summary: jsonData.summary || '',
            main_points: jsonData.main_points || []
          };
        default:
          return jsonData;
      }
    } catch (error) {
      console.error('解析DeepSeek响应失败:', error);
      return { error: '无法解析响应数据' };
    }
  }
}

// 导出DeepSeek客户端实例
export const deepSeekClient = new DeepSeekClient();

// 后端DeepSeek服务接口类型定义
export interface BackendDeepSeekRequest {
  call_type: 'inspiration' | 'outline_main' | 'outline_chapter' | 'character_create' | 'character_develop' | 'worldbuilding' | 'writing_assist' | 'plot_develop' | 'dialogue' | 'other';
  user_input: string;
  session_id?: string;
  context_data?: Record<string, any>;
}

export interface BackendDeepSeekResponse {
  success: boolean;
  message: string;
  data: {
    call_id: string;
    session_id: string;
    response: string;
    input_tokens: number;
    output_tokens: number;
    cost_usd: number;
    created_at: string;
  };
}

// 添加响应格式选项的接口定义
export interface ResponseFormatConfig {
  response_format?: 'full' | 'detail_only' | 'custom';
  custom_format_config?: {
    field_mapping?: Record<string, string>;
    nested_structure?: Record<string, string[]>;
    include_fields?: string[];
    exclude_fields?: string[];
  };
}

// 调用后端DeepSeek服务
export const callBackendDeepSeek = async (
  userInput: string,
  callType: CallType = CallType.WORLDBUILDING_INSPIRATION,
  promptTemplate?: string,
  sessionId?: string,
  sessionName?: string,
  formatConfig?: ResponseFormatConfig
): Promise<DeepSeekApiResponse> => {
  try {
    const requestData: DeepSeekCallRequest = {
      call_type: callType,
      user_input: userInput,
      max_tokens: 4096,
      temperature: 0.7,
      ...(sessionId && { session_id: sessionId }),
      ...(sessionName && { session_name: sessionName }),
      ...(promptTemplate && { context_data: { prompt_template: promptTemplate } }),
      response_format: formatConfig?.response_format || 'full',
      custom_format_config: formatConfig?.custom_format_config
    };

    // console.log('调用后端DeepSeek服务:', requestData);

    // 为DeepSeek API设置更长的超时时间（120秒）
    const response = await request.post('/deepseek/call', requestData, {
      timeout: 120000 // 120秒超时，适应AI生成任务的长时间处理
    });
    
    // console.log('后端DeepSeek服务响应:', response);

    if (response.success) {
      return response;
    } else {
      console.error('后端DeepSeek服务调用失败:', response);
      throw new Error(response.message || '调用失败');
    }
  } catch (error: any) {
    console.error('API请求失败: /deepseek/call');
    console.error('请求错误:', error);

    return {
      success: false,
      message: error.message?.includes('timeout') ? '请求超时，请检查网络连接' : error.message || '请求失败',
      code: error.code || -1,
      originalError: error
    };
  }
};

// 便捷函数：只返回 detail 部分
export const callBackendDeepSeekDetailOnly = async (
  userInput: string,
  callType: CallType,
  promptTemplate?: string,
  sessionId?: string,
  sessionName?: string
): Promise<DeepSeekApiResponse> => {
  return callBackendDeepSeek(userInput, callType, promptTemplate, sessionId, sessionName, {
    response_format: 'detail_only'
  });
};

/**
 * 流式调用后端DeepSeek服务
 */
// 带请求ID和取消支持的流式调用函数
export const callBackendDeepSeekStreamWithId = async (
  userInput: string,
  callType: CallType = CallType.WORLDBUILDING_INSPIRATION,
  requestId: string,
  abortSignal: AbortSignal,
  promptTemplate?: string,
  sessionId?: string,
  sessionName?: string,
  onChunk?: (content: string) => void,
  onComplete?: (result: any) => void,
  onError?: (error: string) => void
): Promise<void> => {
  try {
    // 获取认证token
    const token = localStorage.getItem('token');
    if (!token) {
      onError?.('用户未登录，请先登录');
      return;
    }

    const requestData: DeepSeekCallRequest = {
      call_type: callType,
      user_input: userInput,
      max_tokens: 2048,
      temperature: 0.7,
      ...(sessionId && { session_id: sessionId }),
      ...(sessionName && { session_name: sessionName }),
      ...(promptTemplate && { context_data: { prompt_template: promptTemplate } }),
    };

    console.log(`调用后端DeepSeek流式服务 [${requestId}]:`, requestData);

    // 发起流式请求
    const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
    const url = new URL('/api/deepseek/call/stream', baseUrl);
    
    // 由于EventSource不支持POST，我们需要使用fetch的stream模式
    const response = await fetch(url.toString(), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
        'X-Request-ID': requestId, // 添加请求ID头
      },
      body: JSON.stringify(requestData),
      signal: abortSignal, // 传递取消信号
    });

    console.log(`响应状态 [${requestId}]:`, response.status, response.statusText);

    if (!response.ok) {
      const errorText = await response.text();
      console.error(`响应错误详情 [${requestId}]:`, errorText);
      throw new Error(`HTTP ${response.status}: ${response.statusText} - ${errorText}`);
    }

    if (!response.body) {
      throw new Error('响应体为空');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    try {
      while (true) {
        // 检查是否已被取消
        if (abortSignal.aborted) {
          console.log(`请求已被取消 [${requestId}]`);
          reader.cancel();
          break;
        }

        const { done, value } = await reader.read();
        
        if (done) {
          break;
        }

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        
        // 保留最后一行（可能不完整）
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.trim() === '') continue;
          
          if (line.startsWith('data: ')) {
            try {
              const jsonStr = line.slice(6); // 移除 'data: ' 前缀
              const data = JSON.parse(jsonStr);
              
              if (data.type === 'chunk') {
                onChunk?.(data.content);
              } else if (data.type === 'complete') {
                onComplete?.(data);
                return;
              } else if (data.type === 'error') {
                onError?.(data.message);
                return;
              }
            } catch (parseError) {
              console.warn(`解析SSE数据失败 [${requestId}]:`, parseError, line);
            }
          }
        }
      }
    } finally {
      reader.releaseLock();
    }

  } catch (error: any) {
    if (error.name === 'AbortError') {
      console.log(`流式请求被取消 [${requestId}]`);
      return;
    }
    console.error(`流式API请求失败 [${requestId}]:`, error);
    onError?.(error.message || '流式请求失败');
  }
};

export const callBackendDeepSeekStream = async (
  userInput: string,
  callType: CallType = CallType.WORLDBUILDING_INSPIRATION,
  promptTemplate?: string,
  sessionId?: string,
  sessionName?: string,
  onChunk?: (content: string) => void,
  onComplete?: (result: any) => void,
  onError?: (error: string) => void
): Promise<void> => {
  try {
    // 获取认证token
    const token = localStorage.getItem('token');
    if (!token) {
      onError?.('用户未登录，请先登录');
      return;
    }

    const requestData: DeepSeekCallRequest = {
      call_type: callType,
      user_input: userInput,
      max_tokens: 2048,
      temperature: 0.7,
      ...(sessionId && { session_id: sessionId }),
      ...(sessionName && { session_name: sessionName }),
      ...(promptTemplate && { context_data: { prompt_template: promptTemplate } }),
    };

    console.log('调用后端DeepSeek流式服务:', requestData);

    // 发起流式请求
    const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
    const url = new URL('/api/deepseek/call/stream', baseUrl);
    
    console.log('请求URL:', url.toString());
    console.log('请求头:', {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    });
    
    // 由于EventSource不支持POST，我们需要使用fetch的stream模式
    const response = await fetch(url.toString(), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(requestData),
    });

    console.log('响应状态:', response.status, response.statusText);
    console.log('响应头:', Object.fromEntries(response.headers.entries()));

    if (!response.ok) {
      const errorText = await response.text();
      console.error('响应错误详情:', errorText);
      throw new Error(`HTTP ${response.status}: ${response.statusText} - ${errorText}`);
    }

    if (!response.body) {
      throw new Error('响应体为空');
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
        
        // 保留最后一行（可能不完整）
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.trim() === '') continue;
          
          // console.log('收到原始行数据:', line);
          
          if (line.startsWith('data: ')) {
            try {
              const jsonStr = line.slice(6); // 移除 'data: ' 前缀
              // console.log('解析JSON字符串:', jsonStr);
              const data = JSON.parse(jsonStr);
              // console.log('解析后的数据:', data);
              
              if (data.type === 'chunk') {
                // console.log('处理chunk数据:', data.content);
                onChunk?.(data.content);
              } else if (data.type === 'complete') {
                // console.log('处理complete数据:', data);
                onComplete?.(data);
                return;
              } else if (data.type === 'error') {
                // console.log('处理error数据:', data.message);
                onError?.(data.message);
                return;
              } else {
                // console.log('未知数据类型:', data);
              }
            } catch (parseError) {
              console.warn('解析SSE数据失败:', parseError, line);
            }
          } else {
            console.log('非data行:', line);
          }
        }
      }
    } finally {
      reader.releaseLock();
    }

  } catch (error: any) {
    console.error('流式API请求失败:', error);
    onError?.(error.message || '流式请求失败');
  }
};

// 获取提示词模板
export interface PromptTemplate {
  id: number;
  call_type: string;
  name: string;
  description?: string;
  system_prompt: string;
  user_prompt_template: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface PromptTemplateResponse {
  success: boolean;
  message: string;
  data: PromptTemplate[];
}

export const getPromptTemplates = async (): Promise<PromptTemplateResponse> => {
  try {
    const response = await request.get<PromptTemplateResponse>('/deepseek/templates');
    return response.data;
  } catch (error: any) {
    console.error('获取提示词模板失败:', error);
    throw new Error(error.message || '获取提示词模板失败');
  }
}; 

/**
 * 使用说明：
 * 
 * 1. 普通API调用：
 * ```typescript
 * const response = await callBackendDeepSeek(
 *   '用户输入内容',
 *   CallType.WORLDBUILDING_INSPIRATION,
 *   '自定义提示词模板（可选）',
 *   '会话ID（可选）',
 *   '会话名称（可选）'
 * );
 * ```
 * 
 * 2. 流式API调用（推荐用于长文本生成）：
 * ```typescript
 * await callBackendDeepSeekStream(
 *   '用户输入内容',
 *   CallType.WORLDBUILDING_INSPIRATION,
 *   '自定义提示词模板（可选）',
 *   '会话ID（可选）',
 *   '会话名称（可选）',
 *   // onChunk - 处理每个内容片段
 *   (content: string) => {
 *     console.log('接收到内容片段:', content);
 *     // 实时更新UI
 *   },
 *   // onComplete - 处理完成
 *   (result: any) => {
 *     console.log('生成完成:', result);
 *     // 处理完成逻辑
 *   },
 *   // onError - 处理错误
 *   (error: string) => {
 *     console.error('生成失败:', error);
 *     // 处理错误
 *   }
 * );
 * ```
 * 
 * 流式API的优势：
 * - 实时显示生成内容，提升用户体验
 * - 避免长时间等待的超时问题
 * - 用户可以立即看到AI的输出
 * - 支持更长的文本生成
 */ 