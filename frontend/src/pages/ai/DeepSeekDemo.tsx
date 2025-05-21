import React, { useState } from 'react';
import DeepSeekProcessor from '@/components/ai/DeepSeekProcessor';
import { DeepSeekRequest, DeepSeekResponse } from '@/api/deepseek';

const DeepSeekDemo: React.FC = () => {
  // 选择的请求类型
  const [requestType, setRequestType] = useState<string>('write');
  // 请求描述
  const [description, setDescription] = useState<string>('');
  // 温度参数
  const [temperature, setTemperature] = useState<number>(0.7);
  // 最大Token数
  const [maxTokens, setMaxTokens] = useState<number>(2000);
  // 提交的请求
  const [submittedRequest, setSubmittedRequest] = useState<DeepSeekRequest | null>(null);
  // 最终结果
  const [finalResult, setFinalResult] = useState<any>(null);

  // 处理请求提交
  const handleSubmit = () => {
    const request: DeepSeekRequest = {
      type: requestType,
      desc: description,
      temperature,
      maxTokens
    };
    
    setSubmittedRequest(request);
  };

  // 处理成功响应
  const handleSuccess = (response: DeepSeekResponse) => {
    setFinalResult(response.parsed);
  };

  // 重置表单
  const handleReset = () => {
    setDescription('');
    setRequestType('write');
    setTemperature(0.7);
    setMaxTokens(2000);
    setSubmittedRequest(null);
    setFinalResult(null);
  };

  // 获取请求类型的提示词
  const getTypePlaceholder = () => {
    switch (requestType) {
      case 'write':
        return '请描述你想要生成的内容，例如："写一篇关于人工智能在医疗领域应用的短文，包括当前进展和未来前景。"';
      case 'analyze':
        return '请提供要分析的内容，例如："分析以下文本：中国移动互联网用户规模已经超过9亿，其中95%通过智能手机访问网络。随着5G技术的普及，用户使用时长和流量消耗均呈上升趋势..."';
      case 'summarize':
        return '请提供要总结的内容，例如："总结以下会议内容：项目进度已经完成75%，但测试阶段发现了3个关键bug，需要额外两周时间修复..."';
      case 'worldbuilding':
        return '请描述你想要构建的世界观，例如："一个后启示录世界，人类在核战争后生存在地下城市，地表被辐射污染，但部分区域已经开始出现新的生态系统..."';
      case 'character':
        return '请描述你想要创建的角色，例如："一位年龄约30岁的女性科学家，专攻人工智能伦理学，性格内向但坚定，有着复杂的家庭背景..."';
      default:
        return '请输入您的请求描述...';
    }
  };

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <h1 className="text-3xl font-bold mb-6 text-gray-800">DeepSeek API 测试工具</h1>
      
      {!submittedRequest ? (
        <div className="bg-white rounded-lg shadow-lg p-6">
          <div className="mb-4">
            <label htmlFor="requestType" className="block text-sm font-medium text-gray-700 mb-1">
              请求类型
            </label>
            <select
              id="requestType"
              className="w-full p-2 border border-gray-300 rounded-md"
              value={requestType}
              onChange={(e) => setRequestType(e.target.value)}
            >
              <option value="write">内容创作</option>
              <option value="analyze">内容分析</option>
              <option value="summarize">内容总结</option>
              <option value="worldbuilding">世界观构建</option>
              <option value="character">角色创建</option>
              <option value="custom">自定义</option>
            </select>
          </div>
          
          <div className="mb-4">
            <label htmlFor="description" className="block text-sm font-medium text-gray-700 mb-1">
              请求描述
            </label>
            <textarea
              id="description"
              className="w-full p-2 border border-gray-300 rounded-md h-32"
              placeholder={getTypePlaceholder()}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            ></textarea>
          </div>
          
          <div className="grid grid-cols-2 gap-4 mb-6">
            <div>
              <label htmlFor="temperature" className="block text-sm font-medium text-gray-700 mb-1">
                温度 ({temperature})
              </label>
              <input
                id="temperature"
                type="range"
                min="0"
                max="1"
                step="0.1"
                className="w-full"
                value={temperature}
                onChange={(e) => setTemperature(parseFloat(e.target.value))}
              />
              <div className="flex justify-between text-xs text-gray-500">
                <span>精确</span>
                <span>创造性</span>
              </div>
            </div>
            
            <div>
              <label htmlFor="maxTokens" className="block text-sm font-medium text-gray-700 mb-1">
                最大Token数 ({maxTokens})
              </label>
              <input
                id="maxTokens"
                type="range"
                min="100"
                max="4000"
                step="100"
                className="w-full"
                value={maxTokens}
                onChange={(e) => setMaxTokens(parseInt(e.target.value))}
              />
              <div className="flex justify-between text-xs text-gray-500">
                <span>简短</span>
                <span>详细</span>
              </div>
            </div>
          </div>
          
          <div className="flex justify-end">
            <button
              className="px-4 py-2 bg-gray-200 text-gray-700 rounded-md mr-2"
              onClick={handleReset}
            >
              重置
            </button>
            <button
              className="px-4 py-2 bg-indigo-600 text-white rounded-md"
              onClick={handleSubmit}
              disabled={!description.trim()}
            >
              提交请求
            </button>
          </div>
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow-lg overflow-hidden">
          <div className="p-4 bg-gray-50 border-b">
            <div className="flex justify-between items-center">
              <h2 className="text-lg font-medium text-gray-800">处理结果</h2>
              <button
                className="text-sm text-gray-500 hover:text-gray-700"
                onClick={handleReset}
              >
                返回编辑
              </button>
            </div>
            <div className="mt-2 text-sm text-gray-500">
              <p>类型: <span className="font-medium">{submittedRequest.type}</span></p>
              <p className="truncate">
                描述: <span className="font-medium">{submittedRequest.desc.substring(0, 100)}{submittedRequest.desc.length > 100 ? '...' : ''}</span>
              </p>
            </div>
          </div>
          
          <div className="p-6">
            <DeepSeekProcessor
              request={submittedRequest}
              autoSubmit={true}
              onSuccess={handleSuccess}
            />
          </div>
          
          {finalResult && (
            <div className="p-6 border-t">
              <h3 className="text-lg font-medium text-gray-800 mb-4">JSON 结果解析</h3>
              <div className="bg-gray-50 p-4 rounded-md">
                {Object.entries(finalResult).map(([key, value]) => (
                  <div key={key} className="mb-4">
                    <h4 className="text-sm font-medium text-gray-700 mb-1 capitalize">{key.replace(/_/g, ' ')}</h4>
                    {typeof value === 'string' ? (
                      <div className="text-gray-800 whitespace-pre-wrap">{value}</div>
                    ) : Array.isArray(value) ? (
                      <ul className="list-disc pl-5">
                        {(value as any[]).map((item, index) => (
                          <li key={index} className="text-gray-800 mb-1">
                            {typeof item === 'string' ? item : JSON.stringify(item)}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <pre className="text-gray-800">{JSON.stringify(value, null, 2)}</pre>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default DeepSeekDemo; 