// 移除axios依赖，使用原生fetch
import fetchApi from '../utils/fetchClient';
// 移除对本地配置文件的依赖，改为从后端API获取提示词模板

// 调用类型枚举
export enum CallType {
  INSPIRATION = 'inspiration',
  WORLDBUILDING_INSPIRATION = 'worldbuilding_inspiration',
  OUTLINE_MAIN = 'outline_main',
  OUTLINE_CHAPTER = 'outline_chapter',
  OUTLINE_STREAM = 'outline_stream',
  OUTLINE_GENERATION = 'outline_generation',
  CHARACTER_CREATE = 'character_create',
  CHARACTER_DEVELOP = 'character_develop',
  WORLDBUILDING = 'worldbuilding',
  WRITING_ASSIST = 'writing_assist',
  WORK_TITLE = 'work_title',
  PROTAGONIST_ARCHETYPE = 'protagonist_archetype',
  CORE_THEME = 'core_theme',
  PLOT_DEVELOP = 'plot_develop',
  DIALOGUE = 'dialogue',
  MAIN_PLOT_CONFLICT = 'main_plot_conflict',
  EPISODIC_CONFLICT = 'episodic_conflict',
  INTERNAL_CONFLICT = 'internal_conflict',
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
      const response = await fetch(`${this.baseUrl}/v1/chat/completions`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${this.apiKey}`
        },
        body: JSON.stringify(payload)
      });
      
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      
      const responseData = await response.json();
      
      // 解析响应
      const parsedData = this.parseResponse(responseData, request.type);
      
      return {
        success: true,
        data: responseData,
        parsed: parsedData
      };
    } catch (error: any) {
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
    // 如果没有提供自定义提示词模板，从后端获取
    let finalPromptTemplate = promptTemplate;
    let maxTokens = 4096;
    let temperature = 0.7;
    
    if (!promptTemplate) {
      const template = await getPromptTemplateByCallType(callType);
      if (template) {
        // 构建完整的提示词模板
        const { systemPrompt, userPrompt } = buildFinalPrompt(template, userInput);
        finalPromptTemplate = systemPrompt;
        // 使用构建后的用户提示词替换原始输入
        userInput = userPrompt;
        // 使用模板中的配置
        maxTokens = template.max_tokens;
        temperature = template.temperature;
      }
    }

    const requestData: DeepSeekCallRequest = {
      call_type: callType,
      user_input: userInput,
      max_tokens: maxTokens,
      temperature: temperature,
      ...(sessionId && { session_id: sessionId }),
      ...(sessionName && { session_name: sessionName }),
      ...(finalPromptTemplate && { context_data: { prompt_template: finalPromptTemplate } }),
      response_format: formatConfig?.response_format || 'full',
      custom_format_config: formatConfig?.custom_format_config
    };


    // 为DeepSeek API设置更长的超时时间（120秒）
    const response = await fetchApi.post('/deepseek/call', requestData, {
      timeout: 120000 // 120秒超时，适应AI生成任务的长时间处理
    });
    

    if (response.success) {
      return response;
    } else {
      console.error('后端DeepSeek服务调用失败:', response);
      throw new Error(response.message || '调用失败');
    }
  } catch (error: any) {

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

    // 如果没有提供自定义提示词模板，从后端获取
    let maxTokens = 2048;
    let temperature = 0.7;
    let contextData: Record<string, any> = {};
    
    if (!promptTemplate) {
      const template = await getPromptTemplateByCallType(callType);
      if (template) {
        const finalPrompt = buildFinalPrompt(template, userInput);
        contextData.prompt_template = finalPrompt;
        maxTokens = template.max_tokens || 2048;
        temperature = template.temperature || 0.7;
      }
    } else {
      contextData.prompt_template = promptTemplate;
    }

    const requestData: DeepSeekCallRequest = {
      call_type: callType,
      user_input: userInput,
      max_tokens: maxTokens,
      temperature: temperature,
      ...(sessionId && { session_id: sessionId }),
      ...(sessionName && { session_name: sessionName }),
      ...(Object.keys(contextData).length > 0 && { context_data: contextData }),
    };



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
          
            }
          }
        }
      }
    } finally {
      reader.releaseLock();
    }

  } catch (error: any) {
    if (error.name === 'AbortError') {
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

    // 如果没有提供自定义提示词模板，从本地配置获取
    let maxTokens = 2048;
    let temperature = 0.7;
    let contextData: Record<string, any> = {};
    
    if (!promptTemplate) {
      const template = await getPromptTemplateByCallType(callType);
      if (template) {
        const finalPrompt = buildFinalPrompt(template, userInput);
        contextData.prompt_template = finalPrompt;
        maxTokens = template.max_tokens || 2048;
        temperature = template.temperature || 0.7;
      }
    } else {
      contextData.prompt_template = promptTemplate;
    }

    const requestData: DeepSeekCallRequest = {
      call_type: callType,
      user_input: userInput,
      max_tokens: maxTokens,
      temperature: temperature,
      ...(sessionId && { session_id: sessionId }),
      ...(sessionName && { session_name: sessionName }),
      ...(Object.keys(contextData).length > 0 && { context_data: contextData }),
    };



    // 发起流式请求
    const baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
    const url = new URL('/api/deepseek/call/stream', baseUrl);
    
    // 由于EventSource不支持POST，我们需要使用fetch的stream模式
    const response = await fetch(url.toString(), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(requestData)
    });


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
  
            }
          } else {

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
  call_type: string;
  name: string;
  description?: string;
  system_prompt: string;
  user_prompt_template: string;
  max_tokens: number;
  temperature: number;
  is_active: boolean;
}

export interface PromptTemplateResponse {
  success: boolean;
  message: string;
  data: PromptTemplate[];
}

export const getPromptTemplates = async (): Promise<PromptTemplateResponse> => {
  try {
    // 从后端API获取提示词模板
    const response = await fetchApi.get('/deepseek/templates');
    
    if (response.success) {
      return {
        success: true,
        message: '获取提示词模板成功',
        data: response.data || []
      };
    } else {
      throw new Error(response.message || '获取提示词模板失败');
    }
  } catch (error: any) {
    console.error('获取提示词模板失败:', error);
    return {
      success: false,
      message: error.message || '获取提示词模板失败',
      data: []
    };
  }
};

// 根据调用类型获取提示词模板
export const getPromptTemplateByCallType = async (callType: string): Promise<PromptTemplate | undefined> => {
  try {
    const response = await getPromptTemplates();
  
    if (response.success) {
      return response.data.find(template => template.call_type === callType);
    }
    return undefined;
  } catch (error) {
    console.error('获取提示词模板失败:', error);
    return undefined;
  }
};

// 构建最终的提示词
export const buildFinalPrompt = (template: PromptTemplate, userInput: string): { systemPrompt: string; userPrompt: string } => {
  const userPrompt = template.user_prompt_template.replace('{user_input}', userInput);
  return {
    systemPrompt: template.system_prompt,
    userPrompt: userPrompt
  };
}; 

// ===================== 提示词模板管理 API =====================

// 创建提示词模板的请求接口
export interface PromptTemplateCreateRequest {
  call_type: string;
  name: string;
  description?: string;
  system_prompt: string;
  user_prompt_template: string;
  max_tokens?: number;
  temperature?: number;
  is_active?: boolean;
}

// 更新提示词模板的请求接口
export interface PromptTemplateUpdateRequest {
  name?: string;
  description?: string;
  system_prompt?: string;
  user_prompt_template?: string;
  max_tokens?: number;
  temperature?: number;
  is_active?: boolean;
}

// 提示词模板操作响应接口
export interface PromptTemplateOperationResponse {
  success: boolean;
  message: string;
  data?: PromptTemplate;
}

// 创建提示词模板
export const createPromptTemplate = async (templateData: PromptTemplateCreateRequest): Promise<PromptTemplateOperationResponse> => {
  try {
    const response = await fetchApi.post('/deepseek/templates', templateData);
    
    if (response.success) {
      return {
        success: true,
        message: '创建提示词模板成功',
        data: response.data
      };
    } else {
      throw new Error(response.message || '创建提示词模板失败');
    }
  } catch (error: any) {
    console.error('创建提示词模板失败:', error);
    return {
      success: false,
      message: error.message || '创建提示词模板失败'
    };
  }
};

// 更新提示词模板
export const updatePromptTemplate = async (callType: string, templateData: PromptTemplateUpdateRequest): Promise<PromptTemplateOperationResponse> => {
  try {
    const response = await fetchApi.put(`/deepseek/templates/${callType}`, templateData);
    
    if (response.success) {
      return {
        success: true,
        message: '更新提示词模板成功',
        data: response.data
      };
    } else {
      throw new Error(response.message || '更新提示词模板失败');
    }
  } catch (error: any) {
    console.error('更新提示词模板失败:', error);
    return {
      success: false,
      message: error.message || '更新提示词模板失败'
    };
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
 * 
 * 3. 提示词模板管理：
 * ```typescript
 * // 创建模板
 * const createResult = await createPromptTemplate({
 *   call_type: 'protagonist_archetype',
 *   name: '主角原型模板',
 *   system_prompt: '系统提示词',
 *   user_prompt_template: '用户提示词模板 {user_input}'
 * });
 * 
 * // 更新模板
 * const updateResult = await updatePromptTemplate('protagonist_archetype', {
 *   name: '更新后的主角原型模板',
 *   system_prompt: '更新后的系统提示词'
 * });
 * ```
 */