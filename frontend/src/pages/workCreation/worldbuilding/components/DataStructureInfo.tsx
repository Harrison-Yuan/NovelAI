import React from 'react';
import { InformationCircleIcon, CheckCircleIcon, ChartBarIcon } from '@heroicons/react/24/outline';
import { WorldbuildingSettingsData } from '../types';
import { WorldbuildingDataUtils } from '../utils';

interface DataStructureInfoProps {
  structuredData: WorldbuildingSettingsData;
  userKeywords?: {[key: string]: string[]};  // 用户输入的关键词
  className?: string;
}

const DataStructureInfo: React.FC<DataStructureInfoProps> = ({ 
  structuredData, 
  userKeywords = {},
  className = '' 
}) => {
  // 计算基于用户输入关键词的统计信息
  const settingTypes = ['environment', 'society', 'rules', 'history'];
  
  const userKeywordStats = React.useMemo(() => {
    // 计算每个设定类型的关键词数量（基于用户输入）
    const settingTypeCounts: {[key: string]: number} = {};
    let totalUserKeywords = 0;
    let completedTypes = 0;
    
    settingTypes.forEach(settingType => {
      const keywords = userKeywords[settingType] || [];
      const validKeywords = keywords.filter(k => k && k.trim()); // 过滤空关键词
      settingTypeCounts[settingType] = validKeywords.length;
      totalUserKeywords += validKeywords.length;
      
      if (validKeywords.length > 0) {
        completedTypes++;
      }
    });
    
    return {
      totalKeywords: totalUserKeywords,
      completedSettingTypes: completedTypes,
      totalSettingTypes: settingTypes.length,
      completionRate: completedTypes / settingTypes.length,
      settingTypeCounts
    };
  }, [userKeywords]);
  
  // 保留原有结构化数据统计（用于兼容性显示）
  const stats = WorldbuildingDataUtils.getCompletionStats(structuredData);
  
  return (
    <div className={`bg-blue-50 border border-blue-200 rounded-lg p-4 ${className}`}>
      <div className="flex items-start space-x-3">
        <div className="w-5 h-5 text-blue-500 mt-0.5 flex-shrink-0">
          <ChartBarIcon />
        </div>
        <div className="flex-1">
          <h3 className="text-sm font-medium text-blue-800 mb-2">
            世界观设定数据结构概览
          </h3>
          
          {/* 统计信息 */}
          <div className="grid grid-cols-2 gap-3 mb-4">
            <div className="bg-white rounded-md px-3 py-2">
              <div className="text-xs text-gray-500">完成进度</div>
              <div className="text-sm font-bold text-blue-700">
                {userKeywordStats.completedSettingTypes}/{userKeywordStats.totalSettingTypes} 
                <span className="text-xs text-gray-500 ml-1">
                  ({Math.round(userKeywordStats.completionRate * 100)}%)
                </span>
              </div>
            </div>
            <div className="bg-white rounded-md px-3 py-2">
              <div className="text-xs text-gray-500">关键词总数</div>
              <div className="text-sm font-bold text-green-700">
                {userKeywordStats.totalKeywords} 个
              </div>
            </div>
          </div>
          
          {/* 各设定类型详情 */}
          <div className="space-y-2">
            {settingTypes.map(settingType => {
              const userKeywordCount = userKeywordStats.settingTypeCounts[settingType] || 0;
              const isCompleted = userKeywordCount > 0;
              
              const settingTypeNames: { [key: string]: string } = {
                environment: '环境设定',
                society: '社会结构',
                rules: '规则体系',
                history: '历史背景'
              };
              
              return (
                <div key={settingType} className="flex items-center justify-between py-1">
                  <div className="flex items-center space-x-2">
                    {isCompleted ? (
                      <CheckCircleIcon className="w-4 h-4 text-green-500" />
                    ) : (
                      <div className="w-4 h-4 border-2 border-gray-300 rounded-full" />
                    )}
                    <span className="text-sm text-blue-700">
                      {settingTypeNames[settingType]}
                    </span>
                  </div>
                  <span className="text-xs text-gray-500">
                    {userKeywordCount} 个关键词
                  </span>
                </div>
              );
            })}
          </div>
          
          {/* 数据结构说明 */}
          <div className="mt-4 pt-3 border-t border-blue-200">
            <div className="text-xs text-blue-600 space-y-1">
              <p>• <strong>结构化存储</strong>：每个关键词独立保存，便于管理和展示</p>
              <p>• <strong>扩展性设计</strong>：支持未来添加新的世界观设定类型</p>
              <p>• <strong>兼容性保证</strong>：同时支持文本格式，确保系统稳定</p>
            </div>
          </div>
          
          {/* 新增：简化数据格式演示 */}
          {userKeywordStats.totalKeywords > 0 && (
            <div className="mt-4 pt-3 border-t border-blue-200">
              <div className="flex items-center justify-between mb-2">
                <h4 className="text-xs font-medium text-blue-700">🔄 新数据格式</h4>
                <button
                  onClick={() => {
                    const simplifiedFormat = WorldbuildingDataUtils.toSimplifiedFormat(
                      structuredData || {},
                      userKeywords
                    );
                    // 数据格式转换完成
                    
                    // 构建格式化的显示文本
                    const formatDisplay = `social: {
  env: [${simplifiedFormat.social.env.map((item, index) => 
    `"${(userKeywords.environment || [])[index] || '未填写'}${item ? ': ' + item.slice(0, 30) + (item.length > 30 ? '...' : '') : ''}"`
  ).join(', ')}], // ${(userKeywords.environment || []).filter(k => k.trim()).length}个关键词
  soc: [${simplifiedFormat.social.soc.map((item, index) => 
    `"${(userKeywords.society || [])[index] || '未填写'}${item ? ': ' + item.slice(0, 30) + (item.length > 30 ? '...' : '') : ''}"`
  ).join(', ')}], // ${(userKeywords.society || []).filter(k => k.trim()).length}个关键词
  rules: [${simplifiedFormat.social.rules.map((item, index) => 
    `"${(userKeywords.rules || [])[index] || '未填写'}${item ? ': ' + item.slice(0, 30) + (item.length > 30 ? '...' : '') : ''}"`
  ).join(', ')}], // ${(userKeywords.rules || []).filter(k => k.trim()).length}个关键词
  history: [${simplifiedFormat.social.history.map((item, index) => 
    `"${(userKeywords.history || [])[index] || '未填写'}${item ? ': ' + item.slice(0, 30) + (item.length > 30 ? '...' : '') : ''}"`
  ).join(', ')}] // ${(userKeywords.history || []).filter(k => k.trim()).length}个关键词
}`;
                    
                    alert(`✨ 新的简化数据格式预览：

${formatDisplay}

🎯 关键特点：
• 数组长度严格对应用户关键词个数
• 简化了数据结构，便于API传输
• 保持了数据的完整性和顺序
• 支持前后端高效处理`);
                  }}
                  className="px-2 py-1 text-xs bg-green-50 text-green-600 rounded border border-green-200 hover:bg-green-100 transition-colors"
                >
                  预览格式
                </button>
              </div>
              <div className="text-xs text-gray-600 bg-gray-50 p-2 rounded">
                <strong>新格式优势：</strong> 数据数组长度 = 用户关键词个数，确保完全对应
              </div>
            </div>
          )}

          {/* 当前数据预览 */}
          {userKeywordStats.totalKeywords > 0 && (
            <details className="mt-3">
              <summary className="text-xs text-blue-600 cursor-pointer hover:text-blue-700">
                查看当前数据结构 📋
              </summary>
              <div className="mt-2 p-2 bg-white rounded border text-xs">
                <pre className="overflow-x-auto text-gray-600">
                  {JSON.stringify(
                    WorldbuildingDataUtils.groupBySettingType(structuredData),
                    null,
                    2
                  )}
                </pre>
              </div>
            </details>
          )}
        </div>
      </div>
    </div>
  );
};

export default DataStructureInfo; 