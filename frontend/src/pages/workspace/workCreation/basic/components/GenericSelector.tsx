import React, { useState } from 'react';
import { ChevronDownIcon, ChevronUpIcon } from '@heroicons/react/24/outline';

// 通用选择器数据接口
export interface GenericSelectorOption {
  id: string;
  name: string;
  description: string;
  category: string;
  icon?: string;
  color?: string;
  traits?: string[];
  preferredGenres?: string[];
  coreAttraction?: string;
  quantParams?: string;
  promptFocus?: string;
}

// 分类接口
export interface GenericSelectorCategory {
  key: string;
  label: string;
}

// 分类标签映射
export interface CategoryLabels {
  [key: string]: string;
}

interface GenericSelectorProps {
  value: string; // 选中项的名称或ID
  onChange: (itemId: string) => void;
  className?: string;
  options: GenericSelectorOption[];
  categories: GenericSelectorCategory[];
  categoryLabels: CategoryLabels;
  placeholder: string;
  icon: React.ComponentType<{ className?: string }>;
  getOptionsByCategory: (category: string) => GenericSelectorOption[];
  getOptionById: (id: string) => GenericSelectorOption | undefined;
  getOptionByName: (name: string) => GenericSelectorOption | undefined;
}

const GenericSelector: React.FC<GenericSelectorProps> = ({
  value,
  onChange,
  className = '',
  options,
  categories,
  categoryLabels,
  placeholder,
  icon: IconComponent,
  getOptionsByCategory,
  getOptionById,
  getOptionByName
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  
  // 通过名称或ID查找对应的选项
  const selectedOption = getOptionByName(value) || getOptionById(value);
  const selectedOptionId = selectedOption?.id || '';
  
  // 根据选择的分类过滤选项
  const filteredOptions = selectedCategory === 'all' 
    ? options 
    : getOptionsByCategory(selectedCategory);
  
  const handleSelect = (optionId: string) => {
    onChange(optionId);
    setIsOpen(false);
  };
  
  return (
    <div className={`relative ${className}`}>
      {/* 选择按钮 */}
      <button
        type="button"
        onClick={() => setIsOpen(!isOpen)}
        className="w-full flex items-center justify-between px-4 py-3 bg-white border border-gray-300 rounded-lg shadow-sm hover:border-blue-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 transition-colors"
      >
        <div className="flex items-center space-x-3">
          <IconComponent className="h-5 w-5 text-gray-400" />
          <div className="text-left">
            {selectedOption ? (
              <>
                <div className="text-sm font-medium text-gray-900">
                  {selectedOption.name}
                </div>
                <div className="text-xs text-gray-500 truncate max-w-xs">
                  {selectedOption.description}
                </div>
              </>
            ) : (
              <div className="text-sm text-gray-500">{placeholder}</div>
            )}
          </div>
        </div>
        {isOpen ? (
          <ChevronUpIcon className="h-5 w-5 text-gray-400" />
        ) : (
          <ChevronDownIcon className="h-5 w-5 text-gray-400" />
        )}
      </button>
      
      {/* 下拉面板 */}
      {isOpen && (
        <div className="absolute z-50 w-full mt-1 bg-white border border-gray-300 rounded-lg shadow-lg max-h-96 overflow-hidden">
          {/* 分类筛选 */}
          <div className="border-b border-gray-200 p-3">
            <div className="flex flex-wrap gap-2">
              {categories.map(category => (
                <button
                  key={category.key}
                  type="button"
                  onClick={() => setSelectedCategory(category.key)}
                  className={`px-3 py-1 text-xs rounded-full transition-colors ${
                    selectedCategory === category.key
                      ? 'bg-blue-100 text-blue-700 border border-blue-300'
                      : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}
                >
                  {category.label}
                </button>
              ))}
            </div>
          </div>
          
          {/* 选项列表 */}
          <div className="max-h-80 overflow-y-auto">
            {filteredOptions.length === 0 ? (
              <div className="p-4 text-center text-gray-500 text-sm">
                该分类下暂无选项
              </div>
            ) : (
              filteredOptions.map(option => (
                <button
                  key={option.id}
                  type="button"
                  onClick={() => handleSelect(option.id)}
                  className={`w-full text-left p-4 hover:bg-gray-50 border-b border-gray-100 last:border-b-0 transition-colors ${
                    selectedOptionId === option.id ? 'bg-blue-50 border-blue-200' : ''
                  }`}
                >
                  <div className="flex items-start justify-between">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center space-x-2 mb-1">
                        <h4 className="text-sm font-medium text-gray-900">
                          {option.name}
                        </h4>
                        <span className={`px-2 py-0.5 text-xs rounded-full ${
                          option.category === '基础大类' ? 'bg-blue-100 text-blue-700' :
                          option.category === '情感向类型' ? 'bg-pink-100 text-pink-700' :
                          option.category === '创新融合类型' ? 'bg-purple-100 text-purple-700' :
                          option.category === '节奏驱动型' ? 'bg-green-100 text-green-700' :
                          option.category === '氛围驱动型' ? 'bg-orange-100 text-orange-700' :
                          option.category === 'motivation' ? 'bg-green-100 text-green-700' :
                          option.category === 'demographics' ? 'bg-blue-100 text-blue-700' :
                          option.category === 'platform' ? 'bg-purple-100 text-purple-700' :
                          'bg-gray-100 text-gray-700'
                        }`}>
                          {categoryLabels[option.category] || option.category}
                        </span>
                      </div>
                      <p className="text-xs text-gray-600 mb-2 line-clamp-2">
                        {option.description}
                      </p>
                      
                      {/* 特征标签 - 适用于目标读者 */}
                      {option.traits && option.traits.length > 0 && (
                        <div className="flex flex-wrap gap-1 mb-2">
                          {option.traits.slice(0, 3).map((trait, index) => (
                            <span
                              key={index}
                              className="px-2 py-0.5 text-xs bg-gray-100 text-gray-600 rounded"
                            >
                              {trait}
                            </span>
                          ))}
                          {option.traits.length > 3 && (
                            <span className="px-2 py-0.5 text-xs bg-gray-100 text-gray-500 rounded">
                              +{option.traits.length - 3}
                            </span>
                          )}
                        </div>
                      )}
                      
                      {/* 核心吸引力 - 适用于写作风格 */}
                      {option.coreAttraction && (
                        <div className="text-xs text-gray-500 mb-1">
                          核心吸引力：{option.coreAttraction}
                        </div>
                      )}
                      
                      {/* 量化参数 - 适用于写作风格 */}
                      {option.quantParams && (
                        <div className="text-xs text-gray-500 mb-1">
                          量化参数：{option.quantParams}
                        </div>
                      )}
                      
                      {/* 偏好类型 - 适用于目标读者 */}
                      {option.preferredGenres && option.preferredGenres.length > 0 && (
                        <div className="text-xs text-gray-500">
                          偏好类型：{option.preferredGenres.join('、')}
                        </div>
                      )}
                    </div>
                    
                    {selectedOptionId === option.id && (
                      <div className="ml-2 flex-shrink-0">
                        <div className="w-2 h-2 bg-blue-500 rounded-full"></div>
                      </div>
                    )}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>
      )}
      
      {/* 点击外部关闭 */}
      {isOpen && (
        <div 
          className="fixed inset-0 z-40" 
          onClick={() => setIsOpen(false)}
        />
      )}
    </div>
  );
};

export default GenericSelector;