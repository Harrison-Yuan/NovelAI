import React, { useState } from 'react';
import { ArrowLeftIcon } from '@heroicons/react/24/outline';
import { Link } from 'react-router-dom';
import CharacterBuildingPage from '../workspace/workCreation/characters/CharacterBuildingPage';

const CharacterBuildingDemo: React.FC = () => {
  // 模拟作品基本信息
  const [mockWorkInfo] = useState({
    workTitle: '星际修仙传',
    selectedGenre: 'science_fantasy', // 科幻修仙
    selectedStyle: 'blockchain_narrative' // 区块链叙事
  });

  return (
    <div className="min-h-screen bg-gray-50">
      {/* 导航栏 */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center space-x-4">
              <Link 
                to="/workspace"
                className="flex items-center space-x-2 text-gray-600 hover:text-gray-900 transition-colors"
              >
                <ArrowLeftIcon className="w-5 h-5" />
                <span>返回工作区</span>
              </Link>
              
              <div className="border-l border-gray-300 pl-4">
                <h1 className="text-xl font-semibold text-gray-900">人物塑造模块演示</h1>
                <p className="text-sm text-gray-600">体验基于"三要素"核心和"七步"框架的人物创建流程</p>
              </div>
            </div>
            
            <div className="flex items-center space-x-4">
              <div className="text-sm text-gray-600">
                <span className="font-medium">演示版本</span>
                <span className="ml-2 px-2 py-1 bg-blue-100 text-blue-800 rounded-full text-xs">v1.0</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 功能介绍 */}
      <div className="bg-gradient-to-r from-purple-50 to-blue-50 border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            <div className="text-center">
              <div className="w-12 h-12 bg-red-100 rounded-lg flex items-center justify-center mx-auto mb-4">
                <span className="text-2xl">❤️</span>
              </div>
              <h3 className="text-lg font-semibold text-gray-900 mb-2">三要素核心</h3>
              <p className="text-sm text-gray-600">
                动机、性格、弧光是人物塑造的基础，确保角色有驱动力、有个性、有成长。
              </p>
            </div>
            
            <div className="text-center">
              <div className="w-12 h-12 bg-blue-100 rounded-lg flex items-center justify-center mx-auto mb-4">
                <span className="text-2xl">📝</span>
              </div>
              <h3 className="text-lg font-semibold text-gray-900 mb-2">七步框架</h3>
              <p className="text-sm text-gray-600">
                系统化的步骤指导，从身份背景到最终蜕变，避免遗漏重要人物元素。
              </p>
            </div>
            
            <div className="text-center">
              <div className="w-12 h-12 bg-green-100 rounded-lg flex items-center justify-center mx-auto mb-4">
                <span className="text-2xl">🤖</span>
              </div>
              <h3 className="text-lg font-semibold text-gray-900 mb-2">AI智能助手</h3>
              <p className="text-sm text-gray-600">
                结合作品信息，AI为每个步骤提供个性化的建议和灵感。
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* 使用说明 */}
      <div className="bg-white border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
            <h3 className="text-sm font-semibold text-blue-900 mb-2">💡 使用指南</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 text-sm text-blue-800">
              <div>
                <span className="font-medium">1. 选择类型：</span>
                先选择人物类型获得预设特质
              </div>
              <div>
                <span className="font-medium">2. 按步填写：</span>
                按照七步框架逐步完善人物
              </div>
              <div>
                <span className="font-medium">3. AI辅助：</span>
                点击AI生成获得个性化建议
              </div>
              <div>
                <span className="font-medium">4. 实时分析：</span>
                使用预览和分析功能优化角色
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 人物塑造主体 */}
      <CharacterBuildingPage workBasicInfo={mockWorkInfo} />

      {/* 底部信息 */}
      <div className="bg-gray-100 border-t border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            <div>
              <h3 className="text-sm font-semibold text-gray-900 mb-3">理论依据</h3>
              <div className="space-y-2 text-sm text-gray-600">
                <p><strong>三要素理论：</strong>无论多复杂的人物，都可以从动机、性格、弧光三个核心点构建。</p>
                <p><strong>七步框架：</strong>系统化的人物塑造流程，确保角色立体饱满，避免脸谱化。</p>
                <p><strong>一致性原则：</strong>确保人物的动机、性格、行动、成长在逻辑上保持一致。</p>
              </div>
            </div>
            
            <div>
              <h3 className="text-sm font-semibold text-gray-900 mb-3">避免误区</h3>
              <div className="space-y-2 text-sm text-gray-600">
                <p>❌ <strong>只堆砌形容词：</strong>通过情节展现，不要直接告诉读者</p>
                <p>❌ <strong>人物性格不一致：</strong>在不同情节中保持性格逻辑</p>
                <p>❌ <strong>人物无欲无求：</strong>明确的动机是人物行动的驱动力</p>
                <p>❌ <strong>人物不成长：</strong>完整的弧光让读者产生代入感</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default CharacterBuildingDemo; 