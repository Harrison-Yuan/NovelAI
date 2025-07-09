import React, { useState } from 'react';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import { genres, genreCategories, getGenresByCategory, type Genre } from '../novelGenres';
import { ModernTooltip } from '@/components/ui/modern-tooltip';

interface GenreSelectorProps {
  selectedGenre: string;
  onGenreChange: (genreId: string) => void;
}

const GenreSelector: React.FC<GenreSelectorProps> = ({
  selectedGenre,
  onGenreChange
}) => {
  const [selectedCategory, setSelectedCategory] = useState<string>('');

  // 过滤后的类型
  const filteredGenres = selectedCategory 
    ? getGenresByCategory(selectedCategory)
    : genres;

  // 创建现代浮窗内容
  const createTooltipContent = (genre: Genre) => (
    <div className="space-y-3">
      <div>
        <div className="font-semibold text-gray-900 text-sm mb-1">{genre.name}</div>
        <div className="text-xs text-gray-600 leading-relaxed">{genre.description}</div>
      </div>
      
      <div className="space-y-1">
        <div className="text-xs font-medium text-gray-700">分类:</div>
        <div className="inline-flex items-center px-2 py-0.5 rounded-full text-xs bg-purple-50 text-purple-700 border border-purple-200">
          {genre.category}
        </div>
      </div>
      
      <div className="flex items-center justify-between pt-2 border-t border-gray-100">
        <span className="text-xs text-gray-500">{genre.category}</span>
        <div className="flex items-center space-x-1">
          <div className="w-2 h-2 rounded-full bg-gradient-to-r from-blue-500 to-purple-500"></div>
          <span className="text-xs text-gray-400">#{genre.id}</span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="bg-white rounded-xl shadow-lg border border-gray-100 text-gray-900 overflow-hidden">
      <div className="p-6 border-b border-gray-50 bg-gradient-to-r from-gray-50/50 to-white">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-4">
            <div className="w-10 h-10 bg-gradient-to-br from-purple-500 to-pink-600 rounded-xl flex items-center justify-center shadow-lg">
              <div className="w-5 h-5 bg-white/20 rounded backdrop-blur-sm"></div>
            </div>
            <div>
              <h3 className="text-lg font-semibold text-gray-900">选择小说类型</h3>
              <p className="text-sm text-gray-600">46种网文类型分类体系</p>
            </div>
          </div>
          
          {/* 分类过滤器 */}
          <div className="flex items-center space-x-3">
            <span className="text-sm font-medium text-gray-700">筛选:</span>
            <div className="flex space-x-2">
              <button
                onClick={() => setSelectedCategory('')}
                className={`px-3 py-1.5 text-sm rounded-lg font-medium transition-all duration-200 ${
                  selectedCategory === '' 
                    ? 'bg-gradient-to-r from-purple-500 to-pink-600 text-white shadow-md transform scale-105' 
                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200 hover:scale-105'
                }`}
              >
                全部
              </button>
              {genreCategories.map(cat => (
                <button
                  key={cat.id}
                  onClick={() => setSelectedCategory(cat.id)}
                  className={`px-3 py-1.5 text-sm rounded-lg font-medium transition-all duration-200 ${
                    selectedCategory === cat.id 
                      ? 'bg-gradient-to-r from-blue-500 to-cyan-600 text-white shadow-md transform scale-105' 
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

      <div className="p-6 bg-gradient-to-br from-gray-50/30 to-white">
        {/* 深色时尚Tag标签网格 */}
        <div className="flex flex-wrap gap-3">
          {filteredGenres.map((genre) => (
            <ModernTooltip 
              key={genre.id} 
              content={createTooltipContent(genre)}
              position="top"
              delay={200}
            >
              <div 
                className={`
                  relative group cursor-pointer transition-all duration-300 transform hover:scale-105
                  ${selectedGenre === genre.id
                    ? 'scale-105 shadow-lg'
                    : ''
                  }
                `}
                onClick={() => onGenreChange(genre.id)}
              >
                {/* 深色Tag标签 */}
                <div className={`
                  relative px-3 py-1.5 rounded-full overflow-hidden max-h-10
                  ${selectedGenre === genre.id
                    ? 'bg-gradient-to-r from-slate-900 via-slate-800 to-slate-900 ring-2 ring-slate-400 shadow-lg shadow-slate-400/25'
                    : 'bg-gradient-to-r from-slate-700 via-slate-600 to-slate-700 hover:from-slate-600 hover:via-slate-500 hover:to-slate-600'
                  }
                  transition-all duration-300 group-hover:shadow-md
                `}>
                  
                  {/* 扫光效果 */}
                  <div className={`
                    absolute inset-0 bg-gradient-to-r from-transparent via-white/20 to-transparent
                    transform -skew-x-12 transition-transform duration-1000
                    ${selectedGenre === genre.id 
                      ? 'translate-x-full animate-pulse' 
                      : 'group-hover:translate-x-full -translate-x-full'
                    }
                  `}></div>
                  
                  {/* 内部光晕 */}
                  <div className="absolute inset-0 bg-gradient-to-br from-white/5 via-transparent to-black/10 rounded-full"></div>
                  
                  {/* 选中状态的额外发光 */}
                  {selectedGenre === genre.id && (
                    <>
                      <div className="absolute inset-0 bg-gradient-to-r from-slate-500/20 via-slate-400/20 to-slate-500/20 rounded-full animate-pulse"></div>
                      <div className="absolute -inset-0.5 bg-gradient-to-r from-slate-400/30 via-slate-300/30 to-slate-400/30 rounded-full blur-sm"></div>
                    </>
                  )}
                  
                  {/* 文字内容 */}
                  <div className="relative z-10 flex items-center">
                    <span className={`
                      text-sm font-medium leading-none
                      ${selectedGenre === genre.id 
                        ? 'text-white' 
                        : 'text-gray-200 group-hover:text-white'
                      }
                      transition-colors duration-300
                    `}>
                      {genre.name}
                    </span>
                    
                    {/* 选中指示器 */}
                    {selectedGenre === genre.id && (
                      <CheckCircleIconSolid className="w-4 h-4 text-slate-300 ml-2" />
                    )}
                  </div>
                  
                  {/* 微光点缀 */}
                  <div className={`
                    absolute top-1 right-2 w-1 h-1 rounded-full
                    ${selectedGenre === genre.id 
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
                <span className="text-lg">{genreCategories.find(c => c.id === selectedCategory)?.emoji}</span>
                <span className="font-medium">显示 {filteredGenres.length} 种{genreCategories.find(c => c.id === selectedCategory)?.name}</span>
              </>
            ) : (
              <span className="font-medium">显示全部 46 种小说类型</span>
            )}
          </div>
          {selectedCategory && (
            <button 
              onClick={() => setSelectedCategory('')}
              className="inline-flex items-center space-x-1 text-purple-600 hover:text-purple-700 font-semibold transition-colors duration-200 hover:scale-105"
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

export default GenreSelector; 