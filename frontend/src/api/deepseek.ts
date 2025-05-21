import axios from 'axios';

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