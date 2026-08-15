import React, { useState } from 'react';
import { SparklesIcon } from '@heroicons/react/24/outline';
import { CharacterProfile } from '../types';
import { CHARACTER_BUILDING_STEPS } from '../constants';
import { UnifiedInput } from './CharacterInputComponents';
import { stepConfigsMap, stepSectionMap } from '../inputConfigs';

interface CharacterSinglePageFormProps {
  characterProfile: CharacterProfile;
  onProfileUpdate: (section: string, data: any) => void;
  onGenerateAI: (section: string) => void;
  workBasicInfo?: {
    workTitle?: string;
    selectedGenre?: string;
    selectedStyle?: string;
  };
}

const CharacterSinglePageForm: React.FC<CharacterSinglePageFormProps> = ({
  characterProfile,
  onProfileUpdate,
  onGenerateAI,
  workBasicInfo
}) => {
  const [generatingSections, setGeneratingSections] = useState<Set<string>>(new Set());

  // 处理AI生成 - 支持并发生成
  const handleGenerateAI = async (section: string) => {
    setGeneratingSections(prev => new Set(prev).add(section));
    try {
      await onGenerateAI(section);
    } finally {
      setGeneratingSections(prev => {
        const newSet = new Set(prev);
        newSet.delete(section);
        return newSet;
      });
    }
  };

  // 获取指定数据段的值
  const getSectionData = (section: string) => {
    return characterProfile[section as keyof CharacterProfile] || {};
  };

  // 检查某个section是否有内容
  const hasSectionContent = (section: string) => {
    const sectionData = getSectionData(section);
    if (!sectionData || typeof sectionData !== 'object') return false;
    
    return Object.values(sectionData).some(value => {
      if (Array.isArray(value)) {
        return value.length > 0;
      }
      return value && String(value).trim() !== '';
    });
  };

  // 渲染单个部分
  const renderSection = (stepNumber: number) => {
    const stepInfo = CHARACTER_BUILDING_STEPS.find(step => step.step === stepNumber);
    const configs = stepConfigsMap[stepNumber] || [];
    const section = stepSectionMap[stepNumber] || 'identity';
    const sectionData = getSectionData(section);
    const hasContent = hasSectionContent(section);
    const isCurrentlyGenerating = generatingSections.has(section);

    if (!stepInfo) return null;

    return (
      <div key={stepNumber} className="bg-white rounded-lg p-6 shadow-sm border border-gray-200 mb-6">
        {/* 部分标题和操作按钮 */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center space-x-3">
            <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-medium ${
              hasContent
                ? 'bg-green-500 text-white'
                : 'bg-gray-200 text-gray-600'
            }`}>
              {hasContent ? '✓' : stepNumber}
            </div>
            <div>
              <h3 className="text-lg font-semibold text-gray-900">
                {stepInfo.title}
              </h3>
              <p className="text-sm text-gray-600">
                {stepInfo.description}
              </p>
            </div>
          </div>
          
          {/* 操作按钮组 */}
          <div className="flex items-center space-x-3">
            {/* AI生成按钮 */}
            <button
              onClick={() => handleGenerateAI(section)}
              disabled={isCurrentlyGenerating}
              className="flex items-center space-x-2 px-3 py-2 bg-gradient-to-r from-purple-600 to-blue-600 text-white rounded-lg hover:from-purple-700 hover:to-blue-700 transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed text-sm"
            >
              <SparklesIcon className={`w-4 h-4 ${isCurrentlyGenerating ? 'animate-spin' : ''}`} />
              <span>{isCurrentlyGenerating ? '生成中...' : '生成'}</span>
            </button>
          </div>
        </div>

        {/* 表单内容 */}
        <div className="space-y-4">
          {stepNumber === 1 ? (
            // 第1步特殊布局：前4个字段分两列
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {configs.slice(0, 4).map((config) => {
                  const fieldValue = (sectionData as any)?.[config.field];
                  return (
                    <UnifiedInput
                      key={`grid-${config.field}`}
                      config={config}
                      section={section}
                      value={fieldValue}
                      onUpdate={onProfileUpdate}
                    />
                  );
                })}
              </div>
              
              {/* 其余字段正常布局 */}
              <div className="space-y-4">
                {configs.slice(4).map((config) => {
                  const fieldValue = (sectionData as any)?.[config.field];
                  return (
                    <UnifiedInput
                      key={config.field}
                      config={config}
                      section={section}
                      value={fieldValue}
                      onUpdate={onProfileUpdate}
                    />
                  );
                })}
              </div>
            </>
          ) : (
            // 其他步骤正常布局
            configs.map((config) => {
              const fieldValue = (sectionData as any)?.[config.field];
              return (
                <UnifiedInput
                  key={config.field}
                  config={config}
                  section={section}
                  value={fieldValue}
                  onUpdate={onProfileUpdate}
                />
              );
            })
          )}
        </div>


      </div>
    );
  };

  return (
    <div className="space-y-0">
      {/* 作品信息提示 */}
      {workBasicInfo && (workBasicInfo.workTitle || workBasicInfo.selectedGenre || workBasicInfo.selectedStyle) && (
        <div className="mb-6 p-4 bg-blue-50 rounded-lg border border-blue-200">
          <div className="flex items-start space-x-3">
            <div className="w-2 h-2 bg-blue-500 rounded-full mt-2 flex-shrink-0"></div>
            <div>
              <h4 className="text-sm font-medium text-blue-900 mb-1">
                作品信息参考
              </h4>
              <div className="text-sm text-blue-700 space-y-1">
                {workBasicInfo.workTitle && (
                  <p>作品：{workBasicInfo.workTitle}</p>
                )}
                {workBasicInfo.selectedGenre && (
                  <p>类型：{workBasicInfo.selectedGenre}</p>
                )}
                {workBasicInfo.selectedStyle && (
                  <p>风格：{workBasicInfo.selectedStyle}</p>
                )}
              </div>
              <p className="text-xs text-blue-600 mt-2">
                AI生成时会参考以上作品信息来生成符合设定的人物特征
              </p>
            </div>
          </div>
        </div>
      )}

      {/* 渲染所有步骤 */}
      {CHARACTER_BUILDING_STEPS.map(step => renderSection(step.step))}
    </div>
  );
};

export default CharacterSinglePageForm;