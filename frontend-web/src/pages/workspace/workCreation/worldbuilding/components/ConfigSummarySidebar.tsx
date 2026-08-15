import React from 'react';
import { useNavigate } from 'react-router-dom';
import { 
  InformationCircleIcon, 
  CheckCircleIcon 
} from '@heroicons/react/24/outline';
import { WorldSetting } from '../types';
import { worldElementTypes, worldTabs } from '../constants';

interface ConfigSummarySidebarProps {
  selectedWorldType: string;
  worldSetting: WorldSetting;
  isAuthenticated: boolean;
}

const ConfigSummarySidebar: React.FC<ConfigSummarySidebarProps> = ({
  selectedWorldType,
  worldSetting,
  isAuthenticated
}) => {
  const navigate = useNavigate();
  
  const selectedWorld = worldElementTypes.find(t => t.id === selectedWorldType);

  return (
    <div className="sticky top-24 space-y-6">
      
      {/* 配置总结 */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200">
        <div className="p-6 border-b border-gray-100">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 bg-gray-100 rounded-lg flex items-center justify-center">
              <InformationCircleIcon className="w-5 h-5 text-gray-600" />
            </div>
            <div>
              <h3 className="text-lg font-medium text-gray-900">配置总结</h3>
              <p className="text-sm text-gray-500">当前设置的内容</p>
            </div>
          </div>
        </div>

        <div className="p-6 space-y-4">
          {/* 世界类型 */}
          <div className={`p-3 rounded-lg border ${
            selectedWorldType ? 'bg-blue-50 border-blue-200' : 'bg-gray-50 border-gray-200'
          }`}>
            <div className="flex items-center justify-between mb-1">
              <span className="text-sm font-medium text-gray-700">世界类型</span>
              {selectedWorldType && <CheckCircleIcon className="w-4 h-4 text-blue-500" />}
            </div>
            {selectedWorldType && selectedWorld ? (
              <div>
                <div className="flex items-center space-x-2 mb-1">
                  <span className="text-lg">{selectedWorld.icon}</span>
                  <span className="font-medium text-blue-900">
                    {selectedWorld.name}
                  </span>
                </div>
                <p className="text-sm text-blue-700">
                  {selectedWorld.description}
                </p>
              </div>
            ) : (
              <p className="text-sm text-gray-500">请选择世界类型</p>
            )}
          </div>

          {/* 世界设定进度 */}
          <div className="space-y-2">
            {worldTabs.map(tab => (
              <div key={tab.id} className={`p-2 rounded border ${
                worldSetting[tab.id as keyof typeof worldSetting] 
                  ? `bg-${tab.color}-50 border-${tab.color}-200` 
                  : 'bg-gray-50 border-gray-200'
              }`}>
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <tab.icon className={`w-4 h-4 ${
                      worldSetting[tab.id as keyof typeof worldSetting] 
                        ? `text-${tab.color}-600` 
                        : 'text-gray-400'
                    }`} />
                    <span className="text-sm font-medium text-gray-700">{tab.name}</span>
                  </div>
                  {worldSetting[tab.id as keyof typeof worldSetting] && (
                    <CheckCircleIcon className={`w-4 h-4 text-${tab.color}-500`} />
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* AI功能状态 */}
      {!isAuthenticated ? (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-4">
          <div className="flex items-start space-x-3">
            <svg className="w-5 h-5 text-amber-500 mt-0.5 flex-shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
            </svg>
            <div>
              <h3 className="text-sm font-medium text-amber-800">AI功能未激活</h3>
              <p className="text-sm text-amber-700 mt-1">您需要登录才能使用AI生成功能</p>
              <button
                type="button"
                onClick={() => navigate('/auth/login')}
                className="mt-2 inline-flex items-center px-3 py-1 text-xs font-medium rounded-md text-amber-700 bg-amber-100 hover:bg-amber-200 transition-colors"
              >
                立即登录
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div className="bg-green-50 border border-green-200 rounded-lg p-4">
          <div className="flex items-start space-x-3">
            <CheckCircleIcon className="w-5 h-5 text-green-500 mt-0.5 flex-shrink-0" />
            <div>
              <h3 className="text-sm font-medium text-green-800">AI功能已激活</h3>
              <p className="text-sm text-green-700 mt-1">您可以使用AI生成功能来辅助创作</p>
            </div>
          </div>
        </div>
      )}

      {/* 配置建议 */}
      <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
        <div className="flex items-start space-x-3">
          <InformationCircleIcon className="w-5 h-5 text-blue-500 mt-0.5 flex-shrink-0" />
          <div>
            <h3 className="text-sm font-medium text-blue-800">设定建议</h3>
            <div className="mt-2 text-sm text-blue-700 space-y-1">
              <p>• 环境设定影响故事的氛围和可能性</p>
              <p>• 社会结构决定角色的行为动机</p>
              <p>• 规则体系创造冲突和限制</p>
              <p>• 历史背景提供故事深度和伏笔</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ConfigSummarySidebar; 