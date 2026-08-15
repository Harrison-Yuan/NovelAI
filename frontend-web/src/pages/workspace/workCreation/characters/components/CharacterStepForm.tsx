import React from 'react';
import { SparklesIcon } from '@heroicons/react/24/outline';
import { CharacterProfile } from '../types';
import { CHARACTER_BUILDING_STEPS } from '../constants';
import { UnifiedInput } from './CharacterInputComponents';
import { stepConfigsMap, stepSectionMap } from '../inputConfigs';

interface CharacterStepFormProps {
  currentStep: number;
  characterProfile: CharacterProfile;
  onProfileUpdate: (section: string, data: any) => void;
  onGenerateAI: (section: string) => void;
  onSaveSection?: (section: string) => Promise<boolean>;
  isGenerating: boolean;
  isSaving?: boolean;
  workBasicInfo?: {
    workTitle?: string;
    selectedGenre?: string;
    selectedStyle?: string;
  };
}

const CharacterStepForm: React.FC<CharacterStepFormProps> = ({
  currentStep,
  characterProfile,
  onProfileUpdate,
  onGenerateAI,
  onSaveSection,
  isGenerating,
  isSaving = false,
  workBasicInfo
}) => {
  const currentStepInfo = CHARACTER_BUILDING_STEPS.find(step => step.step === currentStep);
  
  // 获取当前步骤的配置
  const currentConfigs = stepConfigsMap[currentStep] || [];
  const currentSection = stepSectionMap[currentStep] || 'identity';
  
  // 获取当前数据段的值
  const getCurrentSectionData = () => {
    return characterProfile[currentSection as keyof CharacterProfile] || {};
  };

  if (!currentStepInfo) {
    return <div>步骤信息不存在</div>;
  }

  return (
    <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200">
      {/* 步骤头部 */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-xl font-semibold text-gray-900">
            {currentStepInfo.title}
          </h2>
          <p className="text-sm text-gray-600 mt-1">
            {currentStepInfo.description}
          </p>
        </div>
        
        {/* 操作按钮组 */}
        <div className="flex items-center space-x-3">
          {/* 保存当前section按钮 */}
          {onSaveSection && (
            <button
              onClick={() => onSaveSection(currentSection)}
              disabled={isSaving}
              className="flex items-center space-x-2 px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
              </svg>
              <span>{isSaving ? '保存中...' : '保存当前标签'}</span>
            </button>
          )}
          
          {/* AI生成按钮 */}
          <button
            onClick={() => onGenerateAI(currentSection)}
            disabled={isGenerating}
            className="flex items-center space-x-2 px-4 py-2 bg-gradient-to-r from-purple-600 to-blue-600 text-white rounded-lg hover:from-purple-700 hover:to-blue-700 transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <SparklesIcon className={`w-5 h-5 ${isGenerating ? 'animate-spin' : ''}`} />
            <span>{isGenerating ? 'AI生成中...' : 'AI智能生成'}</span>
          </button>
        </div>
      </div>

      {/* 步骤内容 */}
      {currentStep === 1 ? (
        // 第1步特殊布局
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {currentConfigs.slice(0, 4).map((config) => {
              const fieldValue = (getCurrentSectionData() as any)?.[config.field];
              
              return (
                <UnifiedInput
                  key={`grid-${config.field}`}
                  config={config}
                  section={currentSection}
                  value={fieldValue}
                  onUpdate={onProfileUpdate}
                />
              );
            })}
          </div>
          
          {/* 其余字段正常布局 */}
          <div className="space-y-4">
            {currentConfigs.slice(4).map((config) => {
              const fieldValue = (getCurrentSectionData() as any)?.[config.field];
              
              return (
                <UnifiedInput
                  key={config.field}
                  config={config}
                  section={currentSection}
                  value={fieldValue}
                  onUpdate={onProfileUpdate}
                />
              );
            })}
          </div>
        </div>
      ) : (
        // 其他步骤正常布局
        <div className="space-y-4">
          {currentConfigs.map((config) => {
            const fieldValue = (getCurrentSectionData() as any)?.[config.field];
            
            return (
              <UnifiedInput
                key={config.field}
                config={config}
                section={currentSection}
                value={fieldValue}
                onUpdate={onProfileUpdate}
              />
            );
          })}
        </div>
      )}

      {/* 作品信息提示 */}
      {workBasicInfo && (workBasicInfo.workTitle || workBasicInfo.selectedGenre || workBasicInfo.selectedStyle) && (
        <div className="mt-6 p-4 bg-blue-50 rounded-lg border border-blue-200">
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
    </div>
  );
};

export default CharacterStepForm;