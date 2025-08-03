import React from 'react';
import { CheckCircleIcon } from '@heroicons/react/24/outline';
import { WorldTab, WorldSetting } from '../types';

interface WorldTabNavigationProps {
  worldTabs: WorldTab[];
  activeTab: string;
  onTabChange: (tabId: string) => void;
  worldSetting: WorldSetting;
}

const WorldTabNavigation: React.FC<WorldTabNavigationProps> = ({
  worldTabs,
  activeTab,
  onTabChange,
  worldSetting
}) => {
  return (
    <div className="border-b border-gray-100">
      <nav className="flex overflow-x-auto">
        {worldTabs.map((tab: WorldTab) => {
          const IconComponent = tab.icon;
          return (
            <button
              key={tab.id}
              className={`px-6 py-4 text-sm font-medium transition-colors whitespace-nowrap border-b-2 flex items-center space-x-2 ${
                activeTab === tab.id 
                  ? 'text-blue-600 border-blue-500 bg-blue-50' 
                  : 'text-gray-500 border-transparent hover:text-gray-700 hover:border-gray-300'
              }`}
              onClick={() => onTabChange(tab.id)}
            >
              <IconComponent className="w-4 h-4" />
              <span>{tab.name}</span>
              {worldSetting[tab.id as keyof typeof worldSetting] && (
                <CheckCircleIcon className="w-4 h-4 text-green-500" />
              )}
            </button>
          );
        })}
      </nav>
    </div>
  );
};

export default WorldTabNavigation; 