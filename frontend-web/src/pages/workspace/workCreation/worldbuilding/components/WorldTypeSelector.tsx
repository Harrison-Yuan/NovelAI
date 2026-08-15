import React from 'react';
import { GlobeAltIcon } from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import { worldElementTypes } from '../constants';
import { WorldElement } from '../types';

interface WorldTypeSelectorProps {
  selectedWorldType: string;
  onSelectWorldType: (typeId: string) => void;
}

const WorldTypeSelector: React.FC<WorldTypeSelectorProps> = ({
  selectedWorldType,
  onSelectWorldType
}) => {
  const getWorldTypeStyle = (selected: boolean) => {
    if (selected) {
      return 'border-blue-200 bg-blue-50 ring-2 ring-blue-100';
    }
    return 'border-gray-200 hover:border-gray-300 hover:bg-gray-50';
  };

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200">
      <div className="p-6 border-b border-gray-100">
        <div className="flex items-center space-x-3">
          <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center">
            <GlobeAltIcon className="w-5 h-5 text-blue-600" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-gray-900">选择基础世界类型</h2>
            <p className="text-sm text-gray-500">选择最适合您故事背景的世界类型</p>
          </div>
        </div>
      </div>

      <div className="p-6">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {worldElementTypes.map((type: WorldElement) => (
            <div
              key={type.id}
              className={`relative p-4 border rounded-lg cursor-pointer transition-all duration-200 ${
                getWorldTypeStyle(selectedWorldType === type.id)
              }`}
              onClick={() => onSelectWorldType(type.id)}
            >
              {selectedWorldType === type.id && (
                <div className="absolute top-3 right-3">
                  <CheckCircleIconSolid className="w-5 h-5 text-blue-500" />
                </div>
              )}
              <div className="text-center">
                <div className="text-3xl mb-3">{type.icon}</div>
                <h3 className="font-medium text-gray-900 mb-2">{type.name}</h3>
                <p className="text-sm text-gray-600 leading-relaxed">{type.description}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default WorldTypeSelector; 