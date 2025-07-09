import React, { useState } from 'react';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import { RectangleStackIcon } from '@heroicons/react/24/outline';
import { 
  narrativeStructures, 
  structureCategories, 
  getStructuresByCategory, 
  type NarrativeStructure 
} from '../narrativeStructures';
import { Tooltip } from '@/components/ui/tooltip';

interface NarrativeStructureSelectorProps {
  selectedStructure: string;
  onStructureChange: (structureId: string) => void;
}

const NarrativeStructureSelector: React.FC<NarrativeStructureSelectorProps> = ({
  selectedStructure,
  onStructureChange
}) => {
  const [selectedCategory, setSelectedCategory] = useState<string>('');

  // 过滤后的结构
  const filteredStructures = selectedCategory 
    ? getStructuresByCategory(selectedCategory)
    : narrativeStructures;

  // 创建Tooltip内容
  const createTooltipContent = (structure: NarrativeStructure) => (
    <div className="space-y-2 max-w-md">
      <div className="font-medium text-white">{structure.name}</div>
      <div className="text-gray-200 text-xs leading-relaxed">{structure.description}</div>
      
      <div className="border-t border-gray-600 pt-2 space-y-1">
        <div className="text-xs">
          <span className="text-gray-300 font-medium">组成:</span>
          <p className="text-gray-200 leading-relaxed">{structure.composition}</p>
        </div>
        
        <div className="text-xs">
          <span className="text-blue-300 font-medium">网文应用:</span>
          <p className="text-blue-200 leading-relaxed">{structure.webNovelApplication}</p>
        </div>
        
        {structure.caseSample && (
          <div className="text-xs">
            <span className="text-purple-300 font-medium">案例:</span>
            <p className="text-purple-200 leading-relaxed">{structure.caseSample}</p>
          </div>
        )}
        
        {structure.techniques && (
          <div className="text-xs">
            <span className="text-green-300 font-medium">技巧:</span>
            <p className="text-green-200 leading-relaxed">{structure.techniques}</p>
          </div>
        )}
        
        {structure.riskControl && (
          <div className="text-xs">
            <span className="text-orange-300 font-medium">注意:</span>
            <p className="text-orange-200 leading-relaxed">{structure.riskControl}</p>
          </div>
        )}
      </div>
      
      <div className="flex items-center justify-between pt-1 border-t border-gray-600">
        <span className="text-xs text-gray-300">{structure.category}</span>
        <div className={`w-2 h-2 rounded-full bg-indigo-400`}></div>
      </div>
    </div>
  );

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200 text-gray-900">
      <div className="p-4 border-b border-gray-100">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 bg-indigo-100 rounded-lg flex items-center justify-center">
              <RectangleStackIcon className="w-4 h-4 text-indigo-600" />
            </div>
            <div>
              <h3 className="text-base font-medium text-gray-900">选择叙事结构</h3>
              <p className="text-xs text-gray-500">7种经典叙事结构</p>
            </div>
          </div>
          
          {/* 结构分类过滤器 */}
          <div className="flex items-center space-x-2">
            <span className="text-xs text-gray-500">筛选:</span>
            <div className="flex space-x-1">
              <button
                onClick={() => setSelectedCategory('')}
                className={`px-2 py-1 text-xs rounded-md transition-colors ${
                  selectedCategory === '' 
                    ? 'bg-indigo-100 text-indigo-700' 
                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                }`}
              >
                全部
              </button>
              {structureCategories.map(cat => (
                <button
                  key={cat.id}
                  onClick={() => setSelectedCategory(cat.id)}
                  className={`px-2 py-1 text-xs rounded-md transition-colors ${
                    selectedCategory === cat.id 
                      ? `bg-${cat.color}-100 text-${cat.color}-700` 
                      : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}
                >
                  {cat.emoji}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className="p-4">
        {/* 紧凑型叙事结构选择网格 */}
        <div className="grid grid-cols-3 md:grid-cols-4 lg:grid-cols-7 gap-3">
          {filteredStructures.map(structure => (
            <Tooltip 
              key={structure.id} 
              content={createTooltipContent(structure)}
              maxWidth="max-w-lg"
            >
              <div 
                className={`
                  relative group cursor-pointer rounded-lg p-3 transition-all duration-200 border-2 min-h-[80px]
                  ${selectedStructure === structure.id
                    ? 'border-indigo-500 bg-indigo-50 shadow-md'
                    : 'border-gray-200 hover:border-gray-300 hover:bg-gray-50'
                  }
                `}
                onClick={() => onStructureChange(structure.id)}
              >
                {/* 选中状态指示器 */}
                {selectedStructure === structure.id && (
                  <div className="absolute -top-1 -right-1 z-10">
                    <CheckCircleIconSolid className="w-4 h-4 text-indigo-500" />
                  </div>
                )}
                
                {/* 图标和内容 */}
                <div className="text-center">
                  <div className="text-xl mb-1">{structure.icon}</div>
                  <div className="text-xs font-medium text-gray-700 leading-tight">
                    {structure.name}
                  </div>
                </div>
              </div>
            </Tooltip>
          ))}
        </div>
        
        {/* 筛选结果统计 */}
        <div className="mt-3 flex items-center justify-between text-xs text-gray-500">
          <div className="flex items-center space-x-1">
            {selectedCategory ? (
              <>
                <span>{structureCategories.find(c => c.id === selectedCategory)?.emoji}</span>
                <span>显示 {filteredStructures.length} 种{structureCategories.find(c => c.id === selectedCategory)?.name}</span>
              </>
            ) : (
              <span>显示全部 7 种叙事结构</span>
            )}
          </div>
          {selectedCategory && (
            <button 
              onClick={() => setSelectedCategory('')}
              className="text-indigo-600 hover:text-indigo-700 font-medium"
            >
              显示全部 →
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default NarrativeStructureSelector; 