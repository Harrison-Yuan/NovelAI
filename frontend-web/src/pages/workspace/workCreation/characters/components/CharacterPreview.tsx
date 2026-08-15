import React from 'react';
import { UserIcon, HeartIcon, BoltIcon, StarIcon } from '@heroicons/react/24/outline';
import { CharacterProfile } from '../types';

interface CharacterPreviewProps {
  characterProfile: CharacterProfile;
  completeness: number;
}

const CharacterPreview: React.FC<CharacterPreviewProps> = ({
  characterProfile,
  completeness
}) => {
  const {
    identity,
    motivation,
    personality,
    arc,
    pain_and_desire,
    tags_and_abilities,
    dialogue_and_relations
  } = characterProfile;

  // 获取完整性颜色
  const getCompletenessColor = (score: number) => {
    if (score >= 80) return 'text-green-600 bg-green-100';
    if (score >= 50) return 'text-yellow-600 bg-yellow-100';
    return 'text-red-600 bg-red-100';
  };

  // 渲染标签列表
  const renderTags = (tags: string[], limit: number = 3) => {
    if (!tags || tags.length === 0) return <span className="text-gray-400 text-sm">未设置</span>;
    
    const displayTags = tags.slice(0, limit);
    const remaining = tags.length - limit;
    
    return (
      <div className="flex flex-wrap gap-1">
        {displayTags.map((tag, index) => (
          <span
            key={index}
            className="inline-block px-2 py-1 bg-purple-100 text-purple-800 text-xs rounded-full"
          >
            {tag}
          </span>
        ))}
        {remaining > 0 && (
          <span className="inline-block px-2 py-1 bg-gray-100 text-gray-600 text-xs rounded-full">
            +{remaining}
          </span>
        )}
      </div>
    );
  };

  // 渲染信息行
  const renderInfoRow = (label: string, value: string | number | undefined, defaultText: string = '未设置') => (
    <div className="flex justify-between items-center py-2 border-b border-gray-100 last:border-b-0">
      <span className="text-sm font-medium text-gray-600">{label}:</span>
      <span className="text-sm text-gray-900 max-w-[200px] truncate">
        {value || defaultText}
      </span>
    </div>
  );

  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200 sticky top-8">
      {/* 头部 */}
      <div className="p-4 border-b border-gray-200">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg font-semibold text-gray-900 flex items-center space-x-2">
            <UserIcon className="w-5 h-5" />
            <span>人物预览</span>
          </h3>
          <div className={`px-3 py-1 rounded-full text-sm font-medium ${getCompletenessColor(completeness)}`}>
            {completeness}%
          </div>
        </div>
        
        {/* 基本信息 */}
        <div className="text-center">
          <div className="w-16 h-16 bg-gradient-to-br from-purple-400 to-purple-600 rounded-full flex items-center justify-center mx-auto mb-3">
            <span className="text-white text-xl font-bold">
              {identity?.name ? identity.name.charAt(0) : '?'}
            </span>
          </div>
          <h4 className="text-lg font-medium text-gray-900">
            {identity?.name || '未命名角色'}
          </h4>
          <p className="text-sm text-gray-600">
            {identity?.age ? `${identity.age}岁` : ''} {identity?.occupation || ''}
          </p>
        </div>
      </div>

      {/* 三要素核心 */}
      <div className="p-4 border-b border-gray-200">
        <h4 className="text-sm font-semibold text-gray-900 mb-3 flex items-center space-x-1">
          <StarIcon className="w-4 h-4" />
          <span>三要素核心</span>
        </h4>
        
        <div className="space-y-3">
          {/* 动机 */}
          <div className="flex items-start space-x-2">
            <HeartIcon className="w-4 h-4 text-red-500 mt-0.5 flex-shrink-0" />
            <div className="flex-1 min-w-0">
              <div className="text-xs font-medium text-gray-600 mb-1">动机</div>
              <div className="text-sm text-gray-900">
                {motivation?.core_desire ? (
                  <div>
                    <div className="font-medium">渴望: {motivation.core_desire}</div>
                    {motivation.deepest_fear && (
                      <div className="text-gray-600 mt-1">恐惧: {motivation.deepest_fear}</div>
                    )}
                  </div>
                ) : (
                  <span className="text-gray-400">未设置</span>
                )}
              </div>
            </div>
          </div>

          {/* 性格 */}
          <div className="flex items-start space-x-2">
            <UserIcon className="w-4 h-4 text-blue-500 mt-0.5 flex-shrink-0" />
            <div className="flex-1 min-w-0">
              <div className="text-xs font-medium text-gray-600 mb-1">性格</div>
              <div className="text-sm">
                {renderTags([...(personality?.primary_traits || []), ...(personality?.secondary_traits || [])])}
              </div>
            </div>
          </div>

          {/* 弧光 */}
          <div className="flex items-start space-x-2">
            <BoltIcon className="w-4 h-4 text-green-500 mt-0.5 flex-shrink-0" />
            <div className="flex-1 min-w-0">
              <div className="text-xs font-medium text-gray-600 mb-1">成长弧光</div>
              <div className="text-sm text-gray-900">
                {arc?.growth_direction || (
                  <span className="text-gray-400">未设置</span>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 详细信息 */}
      <div className="p-4 border-b border-gray-200">
        <h4 className="text-sm font-semibold text-gray-900 mb-3">基本信息</h4>
        <div className="space-y-1">
          {renderInfoRow('性别', identity?.gender)}
          {renderInfoRow('职业', identity?.occupation)}
          {renderInfoRow('社会地位', identity?.social_status)}
          {renderInfoRow('说话风格', dialogue_and_relations?.speaking_style)}
        </div>
      </div>

      {/* 特色标签 */}
      <div className="p-4 border-b border-gray-200">
        <h4 className="text-sm font-semibold text-gray-900 mb-3">特色标签</h4>
        {renderTags(tags_and_abilities?.unique_tags || [], 5)}
      </div>

      {/* 核心能力 */}
      <div className="p-4 border-b border-gray-200">
        <h4 className="text-sm font-semibold text-gray-900 mb-3">核心能力</h4>
        {renderTags(tags_and_abilities?.core_abilities || [], 4)}
      </div>

      {/* 痛点与渴望 */}
      <div className="p-4 border-b border-gray-200">
        <h4 className="text-sm font-semibold text-gray-900 mb-3">痛点与渴望</h4>
        <div className="space-y-2">
          <div>
            <div className="text-xs font-medium text-red-600 mb-1">痛点</div>
            {renderTags(pain_and_desire?.pain_points || [], 3)}
          </div>
          <div>
            <div className="text-xs font-medium text-green-600 mb-1">渴望</div>
            {renderTags(pain_and_desire?.desires || [], 3)}
          </div>
        </div>
      </div>

      {/* 终极目标 */}
      <div className="p-4">
        <h4 className="text-sm font-semibold text-gray-900 mb-2">终极目标</h4>
        <p className="text-sm text-gray-700 bg-gray-50 p-3 rounded-lg">
          {pain_and_desire?.ultimate_goal || '未设置终极目标'}
        </p>
      </div>

      {/* 快速状态指示 */}
      <div className="px-4 pb-4">
        <div className="grid grid-cols-2 gap-2 text-xs">
          <div className="flex items-center justify-between p-2 bg-gray-50 rounded">
            <span>身份</span>
            <span className={identity?.name && identity?.age && identity?.occupation ? 'text-green-600' : 'text-gray-400'}>
              {identity?.name && identity?.age && identity?.occupation ? '✓' : '○'}
            </span>
          </div>
          <div className="flex items-center justify-between p-2 bg-gray-50 rounded">
            <span>动机</span>
            <span className={motivation?.core_desire && motivation?.deepest_fear ? 'text-green-600' : 'text-gray-400'}>
              {motivation?.core_desire && motivation?.deepest_fear ? '✓' : '○'}
            </span>
          </div>
          <div className="flex items-center justify-between p-2 bg-gray-50 rounded">
            <span>性格</span>
            <span className={(personality?.primary_traits?.length || 0) > 0 ? 'text-green-600' : 'text-gray-400'}>
              {(personality?.primary_traits?.length || 0) > 0 ? '✓' : '○'}
            </span>
          </div>
          <div className="flex items-center justify-between p-2 bg-gray-50 rounded">
            <span>弧光</span>
            <span className={arc?.growth_direction && arc?.starting_point ? 'text-green-600' : 'text-gray-400'}>
              {arc?.growth_direction && arc?.starting_point ? '✓' : '○'}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};

export default CharacterPreview;