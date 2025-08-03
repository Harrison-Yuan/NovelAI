import React from 'react';
import { cn } from '@/lib/utils';

interface Chapter {
  id: string;
  title: string;
  content: string;
  act: number;
  order: number;
  characters?: string[];
  subplots?: string[];
  foreshadows?: string[];
  conflicts?: string[];
}

interface Character {
  id: string;
  name: string;
  description: string;
  color: string;
  chapters: string[];
}

interface Act {
  id: string;
  title: string;
  chapters: Chapter[];
}

interface LayerConfig {
  id: string;
  name: string;
  color: string;
  visible: boolean;
  type: 'character' | 'subplot' | 'foreshadow' | 'conflict';
}

interface OutlineNodePanelProps {
  acts: Act[];
  characters: Character[];
  layers: LayerConfig[];
  highlightedLayers: string[];
  selectedNodeId?: string;
  onNodeClick: (node: Chapter | Character, type: 'chapter' | 'character') => void;
  className?: string;
}

const OutlineNodePanel: React.FC<OutlineNodePanelProps> = ({
  acts,
  characters,
  layers,
  highlightedLayers,
  selectedNodeId,
  onNodeClick,
  className
}) => {
  // 检查节点是否应该高亮
  const shouldHighlightNode = (node: Chapter | Character, type: 'chapter' | 'character') => {
    if (highlightedLayers.length === 0) return false;
    
    // 检查是否有任何高亮图层匹配此节点
    return highlightedLayers.some(layerId => {
      const layer = layers.find(l => l.id === layerId);
      if (!layer) return false;
      
      if (type === 'chapter') {
        const chapter = node as Chapter;
        switch (layer.type) {
          case 'character':
            return chapter.characters?.includes(layer.name) || false;
          case 'subplot':
            return chapter.subplots?.includes(layer.name) || false;
          case 'foreshadow':
            return chapter.foreshadows?.includes(layer.name) || false;
          case 'conflict':
            return chapter.conflicts?.includes(layer.name) || false;
          default:
            return false;
        }
      } else {
        const character = node as Character;
        return layer.type === 'character' && character.name === layer.name;
      }
    });
  };

  // 获取所有角色（移除可见性过滤）
  const visibleCharacters = characters;

  return (
    <div className={cn("flex-1 bg-gray-50 p-6 overflow-y-auto", className)}>
      <div className="max-w-6xl mx-auto space-y-8">
        {/* 角色弧线 */}
        {visibleCharacters.length > 0 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-gray-900">角色弧线</h2>
            <div className="grid grid-cols-3 lg:grid-cols-4 gap-4">
              {visibleCharacters.map((character) => {
                const isHighlighted = shouldHighlightNode(character, 'character');
                const isSelected = selectedNodeId === character.id;
                
                return (
                  <button
                    key={character.id}
                    onClick={() => onNodeClick(character, 'character')}
                    className={cn(
                      "p-4 rounded-lg border-2 text-left transition-all duration-200 hover:shadow-md",
                      isSelected
                        ? "border-blue-500 bg-blue-50 shadow-lg"
                        : isHighlighted
                        ? "border-yellow-400 bg-yellow-50 shadow-md"
                        : "border-gray-200 bg-white hover:border-gray-300"
                    )}
                  >
                    <div className="flex items-center space-x-3 mb-2">
                      <div
                        className="w-3 h-3 rounded-full"
                        style={{ backgroundColor: character.color }}
                      />
                      <h3 className="font-medium text-gray-900">{character.name}</h3>
                    </div>
                    <p className="text-sm text-gray-600 line-clamp-2">
                      {character.description}
                    </p>
                    <div className="mt-2 text-xs text-gray-500">
                      出现在 {character.chapters.length} 个章节
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}
        
        {/* 章节时间线 */}
        <div className="space-y-6">
          <h2 className="text-lg font-semibold text-gray-900">章节时间线</h2>
          
          {acts.map((act, actIndex) => (
            <div key={act.id} className="space-y-4">
              <div className="flex items-center space-x-4">
                <div className="flex-shrink-0 w-8 h-8 bg-indigo-600 text-white rounded-full flex items-center justify-center text-sm font-semibold">
                  {actIndex + 1}
                </div>
                <h3 className="text-lg font-medium text-gray-900">{act.title}</h3>
              </div>
              
              <div className="ml-4 pl-4 border-l-2 border-gray-200">
                <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                  {act.chapters.map((chapter, chapterIndex) => {
                    const isHighlighted = shouldHighlightNode(chapter, 'chapter');
                    const isSelected = selectedNodeId === chapter.id;
                    
                    return (
                      <button
                        key={chapter.id}
                        data-chapter-id={chapter.id}
                        onClick={() => onNodeClick(chapter, 'chapter')}
                        className={cn(
                          "p-4 rounded-lg border-2 text-left transition-all duration-200 hover:shadow-md",
                          isSelected
                            ? "border-blue-500 bg-blue-50 shadow-lg"
                            : isHighlighted
                            ? "border-yellow-400 bg-yellow-50 shadow-md"
                            : "border-gray-200 bg-white hover:border-gray-300"
                        )}
                      >
                        <div className="flex items-start justify-between mb-2">
                          <h4 className="font-medium text-gray-900">{chapter.title}</h4>
                          <span className="text-xs text-gray-500 bg-gray-100 px-2 py-1 rounded">
                            第 {chapter.order} 章
                          </span>
                        </div>
                        
                        <p className="text-sm text-gray-600 line-clamp-2 mb-3">
                          {chapter.content}
                        </p>
                        
                        {/* 标签 */}
                        <div className="flex flex-wrap gap-1">
                          {chapter.characters?.map((character, index) => (
                            <span
                              key={`char-${index}`}
                              className="px-2 py-1 bg-blue-100 text-blue-800 text-xs rounded"
                            >
                              {character}
                            </span>
                          ))}
                          {chapter.subplots?.map((subplot, index) => (
                            <span
                              key={`subplot-${index}`}
                              className="px-2 py-1 bg-green-100 text-green-800 text-xs rounded"
                            >
                              {subplot}
                            </span>
                          ))}
                          {chapter.foreshadows?.map((foreshadow, index) => (
                            <span
                              key={`foreshadow-${index}`}
                              className="px-2 py-1 bg-purple-100 text-purple-800 text-xs rounded"
                            >
                              {foreshadow}
                            </span>
                          ))}
                          {chapter.conflicts?.map((conflict, index) => (
                            <span
                              key={`conflict-${index}`}
                              className="px-2 py-1 bg-red-100 text-red-800 text-xs rounded"
                            >
                              {conflict}
                            </span>
                          ))}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default OutlineNodePanel;