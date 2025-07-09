import React, { useState } from 'react';
import { SparklesIcon, ClipboardDocumentIcon, EyeIcon, EyeSlashIcon } from '@heroicons/react/24/outline';

interface GenerationResultCardProps {
  data: any;
  color: string;
  title?: string;
  subtitle?: string;
  onCopy?: (content: string) => void;
  onClear?: () => void;
}

const GenerationResultCard: React.FC<GenerationResultCardProps> = ({ 
  data, 
  color, 
  title = "AI生成结果",
  subtitle = "基于关键词的结构化内容",
  onCopy,
  onClear
}) => {
  const [expandedCards, setExpandedCards] = useState<Set<string>>(new Set());

  if (!data) return null;

  // 切换卡片展开/收起状态
  const toggleCardExpansion = (key: string) => {
    const newExpanded = new Set(expandedCards);
    if (newExpanded.has(key)) {
      newExpanded.delete(key);
    } else {
      newExpanded.add(key);
    }
    setExpandedCards(newExpanded);
  };

  // 复制内容到剪贴板
  const handleCopy = () => {
    if (onCopy) {
      const content = typeof data === 'string' ? data : JSON.stringify(data, null, 2);
      onCopy(content);
    }
  };

  // 如果是字符串，尝试解析为JSON
  let parsedData = data;
  if (typeof data === 'string') {
    try {
      parsedData = JSON.parse(data);
    } catch {
      // 如果不是有效JSON，按普通文本处理
      return (
        <div className="space-y-4">
          {/* 操作栏 */}
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-3">
              <div className={`w-8 h-8 bg-gradient-to-br from-${color}-500 to-${color}-600 rounded-lg flex items-center justify-center`}>
                <SparklesIcon className="w-4 h-4 text-white" />
              </div>
              <div>
                <h4 className={`text-lg font-bold text-${color}-900`}>{title}</h4>
                <p className={`text-sm text-${color}-600`}>{subtitle}</p>
              </div>
            </div>
            
            <div className="flex items-center space-x-2">
              {onCopy && (
                <button
                  onClick={handleCopy}
                  className={`p-2 bg-${color}-50 hover:bg-${color}-100 rounded-lg transition-colors border border-${color}-200`}
                  title="复制内容"
                >
                  <ClipboardDocumentIcon className={`w-4 h-4 text-${color}-600`} />
                </button>
              )}
              {onClear && (
                <button
                  onClick={onClear}
                  className={`px-3 py-1.5 bg-${color}-50 hover:bg-${color}-100 rounded-lg text-xs font-medium text-${color}-600 transition-colors border border-${color}-200`}
                >
                  清除
                </button>
              )}
            </div>
          </div>

          {/* 文本内容卡片 */}
          <div className="bg-white rounded-xl p-6 shadow-lg border border-gray-200">
            <div className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed">{data}</div>
          </div>
          
          {/* 底部信息提示 */}
          <div className="text-center">
            <span className={`text-xs text-${color}-600`}>
              ✨ 文本格式内容
            </span>
          </div>
        </div>
      );
    }
  }

  // 渲染以关键字为单位的独立卡片
  const renderKeywordCards = (data: any) => {
    if (Array.isArray(data)) {
      return (
        <div className="space-y-4">
          {data.map((item, index) => (
            <div key={index} className="bg-white rounded-xl p-6 shadow-lg border border-gray-200 hover:shadow-xl transition-all duration-300">
              <div className="flex items-start space-x-4">
                <div className={`w-12 h-12 rounded-xl bg-gradient-to-br from-${color}-400 to-${color}-600 flex items-center justify-center flex-shrink-0 shadow-sm`}>
                  <span className="text-white font-bold text-lg">{index + 1}</span>
                </div>
                <div className="flex-1">
                  {typeof item === 'object' ? renderObjectContent(item) : (
                    <div className="text-sm text-gray-700 leading-relaxed">{String(item)}</div>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      );
    }
    
    if (typeof data === 'object' && data !== null) {
      return (
        <div className="space-y-6">
          {Object.entries(data).map(([key, value], index) => {
            const isExpanded = expandedCards.has(key);
            const shouldTruncate = typeof value === 'string' && value.length > 150;
            
            return (
              <div key={key} className="group relative">
                <div className="bg-white rounded-xl p-6 shadow-lg border border-gray-200 hover:shadow-xl transition-all duration-300">
                  {/* 卡片头部 */}
                  <div className="flex items-center justify-between mb-6">
                    <div className="flex items-center space-x-4">
                      <div className={`w-12 h-12 rounded-xl bg-gradient-to-br from-${color}-400 to-${color}-600 flex items-center justify-center flex-shrink-0 shadow-sm`}>
                        <span className="text-white font-bold text-lg">{index + 1}</span>
                      </div>
                      <div className="flex-1">
                        <h5 className={`text-xl font-bold text-${color}-900 mb-2`}>
                          {key.replace(/([A-Z])/g, ' $1').replace(/^./, str => str.toUpperCase())}
                        </h5>
                        <div className={`w-16 h-1 bg-gradient-to-r from-${color}-400 to-${color}-600 rounded-full`}></div>
                      </div>
                    </div>

                    {/* 展开/收起按钮 */}
                    {shouldTruncate && (
                      <button
                        onClick={() => toggleCardExpansion(key)}
                        className={`p-2 hover:bg-${color}-50 rounded-lg transition-colors`}
                        title={isExpanded ? "收起" : "展开全部"}
                      >
                        {isExpanded ? (
                          <EyeSlashIcon className="w-5 h-5 text-gray-500" />
                        ) : (
                          <EyeIcon className="w-5 h-5 text-gray-500" />
                        )}
                      </button>
                    )}
                  </div>
                  
                  {/* 卡片内容 */}
                  <div className="space-y-4">
                    {Array.isArray(value) ? (
                      <div className="space-y-3">
                        {value.map((item, idx) => (
                          <div key={idx} className={`p-4 bg-${color}-50/70 rounded-xl border border-${color}-100/50`}>
                            <div className="flex items-start space-x-3">
                              <div className={`w-2 h-2 rounded-full bg-${color}-400 mt-2 flex-shrink-0`}></div>
                              <span className="text-sm text-gray-700 leading-relaxed font-medium">{String(item)}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : typeof value === 'object' && value !== null ? (
                      <div className="space-y-4">
                        {Object.entries(value).map(([subKey, subValue]) => (
                          <div key={subKey} className="space-y-2">
                            <div className={`text-sm font-bold text-${color}-700 uppercase tracking-wider px-3 py-1 bg-${color}-100 rounded-md inline-block`}>
                              {subKey.replace(/([A-Z])/g, ' $1').replace(/^./, str => str.toUpperCase())}
                            </div>
                            <div className="text-sm text-gray-700 leading-relaxed pl-4 border-l-4 border-gray-200 py-2">
                              {Array.isArray(subValue) ? subValue.join(' • ') : String(subValue)}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className={`p-4 bg-gray-50 rounded-xl border border-gray-100`}>
                        <div className="text-sm text-gray-700 leading-relaxed">
                          {shouldTruncate && !isExpanded ? (
                            <>
                              {String(value).substring(0, 150)}...
                              <button
                                onClick={() => toggleCardExpansion(key)}
                                className={`ml-2 text-${color}-600 hover:text-${color}-700 font-medium underline`}
                              >
                                展开阅读
                              </button>
                            </>
                          ) : (
                            String(value)
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                  
                  {/* 卡片装饰 */}
                  <div className="absolute top-4 right-4 opacity-0 group-hover:opacity-100 transition-opacity duration-300">
                    <div className={`w-3 h-3 rounded-full bg-${color}-400 animate-pulse shadow-sm`}></div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      );
    }
    
    return (
      <div className="bg-white rounded-xl p-6 shadow-lg border border-gray-200">
        <span className="text-gray-700 text-sm leading-relaxed">{String(data)}</span>
      </div>
    );
  };

  // 渲染对象内容（用于数组中的对象项）
  const renderObjectContent = (obj: any) => {
    return (
      <div className="space-y-2">
        {Object.entries(obj).map(([key, value]) => (
          <div key={key} className="space-y-1">
            <div className={`text-xs font-semibold text-${color}-700`}>
              {key.replace(/([A-Z])/g, ' $1').replace(/^./, str => str.toUpperCase())}:
            </div>
            <div className="text-sm text-gray-700 font-medium">
              {Array.isArray(value) ? value.join(' • ') : String(value)}
            </div>
          </div>
        ))}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      {/* 操作栏 */}
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <div className={`w-8 h-8 bg-gradient-to-br from-${color}-500 to-${color}-600 rounded-lg flex items-center justify-center`}>
            <SparklesIcon className="w-4 h-4 text-white" />
          </div>
          <div>
            <h4 className={`text-lg font-bold text-${color}-900`}>{title}</h4>
            <p className={`text-sm text-${color}-600`}>{subtitle}</p>
          </div>
        </div>
        
        <div className="flex items-center space-x-2">
          {onCopy && (
            <button
              onClick={handleCopy}
              className={`p-2 bg-${color}-50 hover:bg-${color}-100 rounded-lg transition-colors border border-${color}-200`}
              title="复制内容"
            >
              <ClipboardDocumentIcon className={`w-4 h-4 text-${color}-600`} />
            </button>
          )}
          {onClear && (
            <button
              onClick={onClear}
              className={`px-3 py-1.5 bg-${color}-50 hover:bg-${color}-100 rounded-lg text-xs font-medium text-${color}-600 transition-colors border border-${color}-200`}
            >
              清除
            </button>
          )}
        </div>
      </div>
      
      {/* 卡片内容区域 */}
      <div className="max-h-96 overflow-y-auto">
        {renderKeywordCards(parsedData)}
      </div>

      {/* 底部信息提示 */}
      <div className="text-center">
        <span className={`text-xs text-${color}-600`}>
          ✨ 共生成 {typeof parsedData === 'object' && parsedData !== null 
            ? Object.keys(parsedData).length 
            : 1} 个关键词内容
        </span>
      </div>
    </div>
  );
};

export default GenerationResultCard; 