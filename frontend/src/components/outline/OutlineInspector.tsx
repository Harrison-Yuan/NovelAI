import React from 'react';
import { cn } from '@/lib/utils';
import { XMarkIcon } from '@heroicons/react/24/outline';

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

interface OutlineInspectorProps {
  isOpen: boolean;
  selectedNode: Chapter | Character | null;
  nodeType: 'chapter' | 'character' | null;
  onClose: () => void;
  className?: string;
}

const OutlineInspector: React.FC<OutlineInspectorProps> = ({
  isOpen,
  selectedNode,
  nodeType,
  onClose,
  className
}) => {
  if (!isOpen || !selectedNode) {
    return null;
  }

  const renderChapterContent = (chapter: Chapter) => (
    <div className="space-y-6">
      <div>
        <h3 className="text-lg font-semibold text-gray-900 mb-2">{chapter.title}</h3>
        <div className="text-sm text-gray-600 space-y-1">
          <p>第 {chapter.act} 幕 · 第 {chapter.order} 章</p>
        </div>
      </div>
      
      <div>
        <h4 className="text-sm font-medium text-gray-700 mb-2">章节内容</h4>
        <div className="bg-gray-50 rounded-lg p-4">
          <p className="text-sm text-gray-800 leading-relaxed">{chapter.content}</p>
        </div>
      </div>
      
      {chapter.characters && chapter.characters.length > 0 && (
        <div>
          <h4 className="text-sm font-medium text-gray-700 mb-2">相关角色</h4>
          <div className="flex flex-wrap gap-2">
            {chapter.characters.map((character, index) => (
              <span
                key={index}
                className="px-2 py-1 bg-blue-100 text-blue-800 text-xs rounded-md"
              >
                {character}
              </span>
            ))}
          </div>
        </div>
      )}
      
      {chapter.subplots && chapter.subplots.length > 0 && (
        <div>
          <h4 className="text-sm font-medium text-gray-700 mb-2">支线情节</h4>
          <div className="flex flex-wrap gap-2">
            {chapter.subplots.map((subplot, index) => (
              <span
                key={index}
                className="px-2 py-1 bg-green-100 text-green-800 text-xs rounded-md"
              >
                {subplot}
              </span>
            ))}
          </div>
        </div>
      )}
      
      {chapter.foreshadows && chapter.foreshadows.length > 0 && (
        <div>
          <h4 className="text-sm font-medium text-gray-700 mb-2">伏笔照应</h4>
          <div className="flex flex-wrap gap-2">
            {chapter.foreshadows.map((foreshadow, index) => (
              <span
                key={index}
                className="px-2 py-1 bg-purple-100 text-purple-800 text-xs rounded-md"
              >
                {foreshadow}
              </span>
            ))}
          </div>
        </div>
      )}
      
      {chapter.conflicts && chapter.conflicts.length > 0 && (
        <div>
          <h4 className="text-sm font-medium text-gray-700 mb-2">冲突线</h4>
          <div className="flex flex-wrap gap-2">
            {chapter.conflicts.map((conflict, index) => (
              <span
                key={index}
                className="px-2 py-1 bg-red-100 text-red-800 text-xs rounded-md"
              >
                {conflict}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );

  const renderCharacterContent = (character: Character) => (
    <div className="space-y-6">
      <div>
        <div className="flex items-center space-x-3 mb-2">
          <div
            className="w-4 h-4 rounded-full"
            style={{ backgroundColor: character.color }}
          />
          <h3 className="text-lg font-semibold text-gray-900">{character.name}</h3>
        </div>
      </div>
      
      <div>
        <h4 className="text-sm font-medium text-gray-700 mb-2">角色描述</h4>
        <div className="bg-gray-50 rounded-lg p-4">
          <p className="text-sm text-gray-800 leading-relaxed">{character.description}</p>
        </div>
      </div>
      
      {character.chapters && character.chapters.length > 0 && (
        <div>
          <h4 className="text-sm font-medium text-gray-700 mb-2">出现章节</h4>
          <div className="grid grid-cols-2 gap-2">
            {character.chapters.map((chapterId, index) => (
              <div
                key={index}
                className="px-3 py-2 bg-blue-50 border border-blue-200 rounded-md text-sm text-blue-800"
              >
                章节 {index + 1}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );

  return (
    <div
      className={cn(
        "fixed right-0 top-0 h-full bg-white shadow-2xl border-l border-gray-200 z-50 transition-transform duration-300 ease-in-out",
        isOpen ? "translate-x-0" : "translate-x-full",
        "w-96",
        className
      )}
    >
      <div className="flex flex-col h-full">
        {/* 头部 */}
        <div className="flex items-center justify-between p-6 border-b border-gray-200">
          <h2 className="text-xl font-semibold text-gray-900">
            {nodeType === 'chapter' ? '章节详情' : '角色详情'}
          </h2>
          <button
            onClick={onClose}
            className="p-2 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <XMarkIcon className="w-5 h-5 text-gray-500" />
          </button>
        </div>
        
        {/* 内容区域 */}
        <div className="flex-1 overflow-y-auto p-6">
          {nodeType === 'chapter' && renderChapterContent(selectedNode as Chapter)}
          {nodeType === 'character' && renderCharacterContent(selectedNode as Character)}
        </div>
      </div>
    </div>
  );
};

export default OutlineInspector;