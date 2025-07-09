import React, { useState } from 'react';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import { writingStyles, styleCategories, getStylesByCategory, type WritingStyle } from '../writingStyles';
import { ModernTooltip } from '@/components/ui/modern-tooltip';

interface WritingStyleSelectorProps {
  selectedStyle: string;
  onStyleChange: (styleId: string) => void;
}

const WritingStyleSelector: React.FC<WritingStyleSelectorProps> = ({
  selectedStyle,
  onStyleChange
}) => {
  const [selectedCategory, setSelectedCategory] = useState<string>('');

  // 过滤后的风格
  const filteredStyles = selectedCategory 
    ? getStylesByCategory(selectedCategory)
    : writingStyles;

  // 创建现代浮窗内容
  const createTooltipContent = (style: WritingStyle) => (
    <div className="space-y-3">
      <div>
        <div className="font-semibold text-gray-900 text-sm mb-1">{style.name}</div>
        <div className="text-xs text-gray-600 leading-relaxed">{style.characteristics}</div>
      </div>
      
      {style.representative && (
        <div className="space-y-1">
          <div className="text-xs font-medium text-gray-700">代表作品:</div>
          <div className="text-xs text-blue-600 bg-blue-50 px-2 py-1 rounded-md border border-blue-200">
            {style.representative}
          </div>
        </div>
      )}
      
      {style.applicableGenres && (
        <div className="space-y-1">
          <div className="text-xs font-medium text-gray-700">适用题材:</div>
          <div className="text-xs text-purple-600 bg-purple-50 px-2 py-1 rounded-md border border-purple-200">
            {style.applicableGenres}
          </div>
        </div>
      )}
      
      <div className="flex items-center justify-between pt-2 border-t border-gray-100">
        <span className="text-xs text-gray-500">{style.category}</span>
        <div className="flex items-center space-x-1">
          <div className="w-2 h-2 rounded-full bg-gradient-to-r from-green-500 to-blue-500"></div>
          <span className="text-xs text-gray-400">#{style.id}</span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="bg-white rounded-xl shadow-lg border border-gray-100 text-gray-900 overflow-hidden">
      <div className="p-6 border-b border-gray-50 bg-gradient-to-r from-emerald-50/50 to-white">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-4">
            <div className="w-10 h-10 bg-gradient-to-br from-emerald-500 to-teal-600 rounded-xl flex items-center justify-center shadow-lg">
              <div className="w-5 h-5 bg-white/20 rounded backdrop-blur-sm"></div>
            </div>
            <div>
              <h3 className="text-lg font-semibold text-gray-900">选择写作风格</h3>
              <p className="text-sm text-gray-600">54种写作风格分类体系</p>
            </div>
          </div>
          
          {/* 风格分类过滤器 */}
          <div className="flex items-center space-x-3">
            <span className="text-sm font-medium text-gray-700">筛选:</span>
            <div className="flex space-x-2">
              <button
                onClick={() => setSelectedCategory('')}
                className={`px-3 py-1.5 text-sm rounded-lg font-medium transition-all duration-200 ${
                  selectedCategory === '' 
                    ? 'bg-gradient-to-r from-emerald-500 to-teal-600 text-white shadow-md transform scale-105' 
                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200 hover:scale-105'
                }`}
              >
                全部
              </button>
              {styleCategories.map(cat => (
                <button
                  key={cat.id}
                  onClick={() => setSelectedCategory(cat.id)}
                  className={`px-3 py-1.5 text-sm rounded-lg font-medium transition-all duration-200 ${
                    selectedCategory === cat.id 
                      ? 'bg-gradient-to-r from-orange-500 to-red-600 text-white shadow-md transform scale-105' 
                      : 'bg-gray-100 text-gray-600 hover:bg-gray-200 hover:scale-105'
                  }`}
                >
                  {cat.emoji}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className="p-6 bg-gradient-to-br from-emerald-50/30 to-white">
        {/* 深色时尚Tag标签网格 */}
        <div className="flex flex-wrap gap-3">
          {filteredStyles.map((style) => (
            <ModernTooltip 
              key={style.id} 
              content={createTooltipContent(style)}
              position="top"
              delay={200}
            >
              <div 
                className={`
                  relative group cursor-pointer transition-all duration-300 transform hover:scale-105
                  ${selectedStyle === style.id
                    ? 'scale-105 shadow-lg'
                    : ''
                  }
                `}
                onClick={() => onStyleChange(style.id)}
              >
                {/* 深色Tag标签 */}
                <div className={`
                  relative px-3 py-1.5 rounded-full overflow-hidden max-h-10
                  ${selectedStyle === style.id
                    ? 'bg-gradient-to-r from-slate-900 via-slate-800 to-slate-900 ring-2 ring-slate-400 shadow-lg shadow-slate-400/25'
                    : 'bg-gradient-to-r from-slate-700 via-slate-600 to-slate-700 hover:from-slate-600 hover:via-slate-500 hover:to-slate-600'
                  }
                  transition-all duration-300 group-hover:shadow-md
                `}>
                  
                  {/* 扫光效果 */}
                  <div className={`
                    absolute inset-0 bg-gradient-to-r from-transparent via-white/20 to-transparent
                    transform -skew-x-12 transition-transform duration-1000
                    ${selectedStyle === style.id 
                      ? 'translate-x-full animate-pulse' 
                      : 'group-hover:translate-x-full -translate-x-full'
                    }
                  `}></div>
                  
                  {/* 内部光晕 */}
                  <div className="absolute inset-0 bg-gradient-to-br from-white/5 via-transparent to-black/10 rounded-full"></div>
                  
                  {/* 选中状态的额外发光 */}
                  {selectedStyle === style.id && (
                    <>
                      <div className="absolute inset-0 bg-gradient-to-r from-slate-500/20 via-slate-400/20 to-slate-500/20 rounded-full animate-pulse"></div>
                      <div className="absolute -inset-0.5 bg-gradient-to-r from-slate-400/30 via-slate-300/30 to-slate-400/30 rounded-full blur-sm"></div>
                    </>
                  )}
                  
                  {/* 文字内容 */}
                  <div className="relative z-10 flex items-center">
                    <span className={`
                      text-sm font-medium leading-none
                      ${selectedStyle === style.id 
                        ? 'text-white' 
                        : 'text-gray-200 group-hover:text-white'
                      }
                      transition-colors duration-300
                    `}>
                      {style.name}
                    </span>
                    
                    {/* 选中指示器 */}
                    {selectedStyle === style.id && (
                      <CheckCircleIconSolid className="w-4 h-4 text-slate-300 ml-2" />
                    )}
                  </div>
                  
                  {/* 微光点缀 */}
                  <div className={`
                    absolute top-1 right-2 w-1 h-1 rounded-full
                    ${selectedStyle === style.id 
                      ? 'bg-slate-300 animate-ping' 
                      : 'bg-white/40 group-hover:bg-white/60'
                    }
                    transition-all duration-300
                  `}></div>
                </div>
              </div>
            </ModernTooltip>
          ))}
        </div>
        
        {/* 筛选结果统计 */}
        <div className="mt-6 flex items-center justify-between text-sm">
          <div className="flex items-center space-x-2 text-gray-600">
            {selectedCategory ? (
              <>
                <span className="text-lg">{styleCategories.find(c => c.id === selectedCategory)?.emoji}</span>
                <span className="font-medium">显示 {filteredStyles.length} 种{styleCategories.find(c => c.id === selectedCategory)?.name}</span>
              </>
            ) : (
              <span className="font-medium">显示全部 54 种写作风格</span>
            )}
          </div>
          {selectedCategory && (
            <button 
              onClick={() => setSelectedCategory('')}
              className="inline-flex items-center space-x-1 text-emerald-600 hover:text-emerald-700 font-semibold transition-colors duration-200 hover:scale-105"
            >
              <span>显示全部</span>
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 8l4 4m0 0l-4 4m4-4H3" />
              </svg>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default WritingStyleSelector; 