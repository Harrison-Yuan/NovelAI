import React, { useState } from 'react';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import { RectangleStackIcon, SparklesIcon } from '@heroicons/react/24/outline';
import { 
  narrativeStructures, 
  structureCategories, 
  getStructuresByCategory, 
  type NarrativeStructure 
} from '../narrativeStructures';

interface NarrativeStructureSelectorProps {
  selectedStructure: string;
  onStructureChange: (structureId: string) => void;
}

const NarrativeStructureSelector: React.FC<NarrativeStructureSelectorProps> = ({
  selectedStructure,
  onStructureChange
}) => {
  const [selectedCategory, setSelectedCategory] = useState<string>('');
  const [hoveredStructure, setHoveredStructure] = useState<string | null>(null);

  // 过滤后的结构
  const filteredStructures = selectedCategory 
    ? getStructuresByCategory(selectedCategory)
    : narrativeStructures;



  return (
    <div className="bg-white rounded-2xl border border-gray-100 text-gray-900">
      {/* 字节风格的简洁头部 */}
      <div className="px-6 py-5 border-b border-gray-50">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 bg-blue-500 rounded-lg flex items-center justify-center">
              <RectangleStackIcon className="w-4 h-4 text-white" />
            </div>
            <div>
              <h3 className="text-lg font-medium text-gray-900">叙事结构</h3>
              <p className="text-sm text-gray-500 mt-0.5">选择适合的故事架构</p>
            </div>
          </div>
          
          {/* 字节风格的标签过滤器 */}
          <div className="flex items-center space-x-2">
            <button
              onClick={() => setSelectedCategory('')}
              className={`px-3 py-1.5 text-sm rounded-full font-medium transition-all duration-200 ${
                selectedCategory === '' 
                  ? 'bg-blue-50 text-blue-600 border border-blue-200' 
                  : 'text-gray-600 hover:bg-gray-50 border border-transparent'
              }`}
            >
              全部
            </button>
            {structureCategories.map(cat => (
              <button
                key={cat.id}
                onClick={() => setSelectedCategory(cat.id)}
                className={`px-3 py-1.5 text-sm rounded-full font-medium transition-all duration-200 flex items-center space-x-1.5 ${
                  selectedCategory === cat.id 
                    ? 'bg-blue-50 text-blue-600 border border-blue-200' 
                    : 'text-gray-600 hover:bg-gray-50 border border-transparent'
                }`}
              >
                <span className="text-sm">{cat.emoji}</span>
                <span className="hidden sm:inline">{cat.name.replace('情节结构', '基础').replace('复合结构', '复合').replace('叙事形态', '创新')}</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* 字节风格的内容区域 */}
      <div className="p-6">
        {/* 简洁的叙事结构选择网格 */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {filteredStructures.map(structure => {
            const isSelected = selectedStructure === structure.id;
            const isHovered = hoveredStructure === structure.id;
            
            return (
              <div key={structure.id} className="relative">
                <div 
                  className={`
                    relative cursor-pointer rounded-xl p-4 transition-all duration-200 
                    border min-h-[120px] hover:shadow-md
                    ${isSelected
                      ? 'border-blue-200 bg-blue-50 shadow-sm'
                      : 'border-gray-200 bg-white hover:border-gray-300'
                    }
                  `}
                  onClick={() => onStructureChange(structure.id)}
                  onMouseEnter={() => setHoveredStructure(structure.id)}
                  onMouseLeave={() => setHoveredStructure(null)}
                >
                  {/* 字节风格的选中指示器 */}
                  {isSelected && (
                    <div className="absolute top-3 right-3">
                      <div className="w-5 h-5 bg-blue-500 rounded-full flex items-center justify-center">
                        <CheckCircleIconSolid className="w-3 h-3 text-white" />
                      </div>
                    </div>
                  )}
                  
                  {/* 简洁的内容布局 */}
                  <div className="flex flex-col h-full">
                    <div className="flex items-center space-x-3 mb-3">
                      <div className="text-2xl">{structure.icon}</div>
                      <div className="flex-1">
                        <div className={`text-sm font-medium leading-tight ${
                          isSelected ? 'text-blue-700' : 'text-gray-900'
                        }`}>
                          {structure.name}
                        </div>
                        <div className={`text-xs mt-0.5 ${
                          isSelected ? 'text-blue-600' : 'text-gray-500'
                        }`}>
                          {structure.category.replace('基础情节结构', '基础结构').replace('多线复合结构', '复合结构').replace('创新叙事形态', '创新结构')}
                        </div>
                      </div>
                    </div>
                    
                    <div className={`text-xs leading-relaxed flex-1 ${
                      isSelected ? 'text-blue-600' : 'text-gray-600'
                    }`}>
                      {structure.description}
                    </div>
                  </div>
                </div>
                
                {/* 悬浮时显示的详细信息卡片 */}
                {isHovered && (
                  <div className="fixed z-50 w-80 bg-white rounded-xl shadow-2xl border border-gray-200 p-0 animate-in fade-in-0 zoom-in-95 duration-200 max-w-sm"
                       style={{
                         top: '50%',
                         left: '50%',
                         transform: 'translate(-50%, -50%)',
                         maxHeight: '80vh',
                         overflowY: 'auto'
                       }}
                       onMouseEnter={() => setHoveredStructure(structure.id)}
                       onMouseLeave={() => setHoveredStructure(null)}>
                    {/* 简洁的标题区域 */}
                    <div className="bg-gray-900 text-white p-4 rounded-t-xl">
                      <div className="flex items-center space-x-3">
                        <div className="text-xl">{structure.icon}</div>
                        <div>
                          <h3 className="font-semibold text-base">{structure.name}</h3>
                          <p className="text-gray-300 text-sm">{structure.category}</p>
                        </div>
                      </div>
                    </div>
                    
                    {/* 清晰的描述区域 */}
                    <div className="p-4">
                      <p className="text-gray-700 text-sm leading-relaxed mb-4">
                        {structure.description}
                      </p>
                      
                      {/* 简洁的详细信息展示 */}
                      <div className="space-y-3">
                        <div className="border-l-3 border-blue-500 pl-3">
                          <div className="text-gray-900 font-medium text-xs mb-1">结构组成</div>
                          <p className="text-gray-600 text-xs leading-relaxed">{structure.composition}</p>
                        </div>
                        
                        <div className="border-l-3 border-green-500 pl-3">
                          <div className="text-gray-900 font-medium text-xs mb-1">网文应用</div>
                          <p className="text-gray-600 text-xs leading-relaxed">{structure.webNovelApplication}</p>
                        </div>
                        
                        {structure.caseSample && (
                          <div className="border-l-3 border-orange-500 pl-3">
                            <div className="text-gray-900 font-medium text-xs mb-1">经典案例</div>
                            <p className="text-gray-600 text-xs leading-relaxed">{structure.caseSample}</p>
                          </div>
                        )}
                        
                        {structure.techniques && (
                          <div className="border-l-3 border-purple-500 pl-3">
                            <div className="text-gray-900 font-medium text-xs mb-1">创作技巧</div>
                            <p className="text-gray-600 text-xs leading-relaxed">{structure.techniques}</p>
                          </div>
                        )}
                        
                        {structure.riskControl && (
                          <div className="border-l-3 border-red-500 pl-3">
                            <div className="text-gray-900 font-medium text-xs mb-1">注意事项</div>
                            <p className="text-gray-600 text-xs leading-relaxed">{structure.riskControl}</p>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
        
        {/* 优雅的筛选结果统计 */}
        <div className="mt-6 pt-4 border-t border-gray-100/80">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2 text-sm text-gray-600">
              {selectedCategory ? (
                <>
                  <div className="flex items-center space-x-2 bg-gray-50 px-3 py-1.5 rounded-lg">
                    <span className="text-base">{structureCategories.find(c => c.id === selectedCategory)?.emoji}</span>
                    <span className="font-medium">显示 {filteredStructures.length} 种{structureCategories.find(c => c.id === selectedCategory)?.name}</span>
                  </div>
                </>
              ) : (
                <div className="flex items-center space-x-2 bg-gradient-to-r from-indigo-50 to-purple-50 px-3 py-1.5 rounded-lg">
                  <span className="text-base">✨</span>
                  <span className="font-medium text-indigo-700">显示全部 7 种叙事结构</span>
                </div>
              )}
            </div>
            {selectedCategory && (
              <button 
                onClick={() => setSelectedCategory('')}
                className="flex items-center space-x-1 text-indigo-600 hover:text-indigo-700 font-medium text-sm transition-colors duration-200 bg-white px-3 py-1.5 rounded-lg border border-indigo-200 hover:border-indigo-300 hover:shadow-sm"
              >
                <span>显示全部</span>
                <span>→</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default NarrativeStructureSelector;