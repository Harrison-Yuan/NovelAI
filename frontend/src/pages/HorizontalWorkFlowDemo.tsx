import React, { useState } from 'react';
import { 
  UserGroupIcon,
  RectangleStackIcon,
  CheckCircleIcon,
  ClockIcon,
  SparklesIcon
} from '@heroicons/react/24/outline';
import { HorizontalWorkFlowCreator, type WorkFlowStep } from '@/components/works';

const HorizontalWorkFlowDemo: React.FC = () => {
  const [currentStep, setCurrentStep] = useState(0);

  // 演示用的步骤数据
  const demoSteps: WorkFlowStep[] = [
    {
      id: 0,
      title: '基础配置',
      subtitle: '设置作品基本信息、类型与风格',
      icon: UserGroupIcon,
      status: currentStep === 0 ? 'active' : currentStep > 0 ? 'completed' : 'pending'
    },
    {
      id: 1,
      title: '世界构建',
      subtitle: '打造独特的故事世界观设定',
      icon: SparklesIcon,
      status: currentStep === 1 ? 'active' : currentStep > 1 ? 'completed' : 'pending'
    },
    {
      id: 2,
      title: '大纲架构',
      subtitle: '构建完整的故事结构框架',
      icon: RectangleStackIcon,
      status: currentStep === 2 ? 'active' : currentStep > 2 ? 'completed' : 'pending'
    },
    {
      id: 3,
      title: '完成发布',
      subtitle: '最终检查并发布您的作品',
      icon: CheckCircleIcon,
      status: currentStep === 3 ? 'active' : currentStep > 3 ? 'completed' : 'pending'
    }
  ];

  // 渲染不同步骤的内容
  const renderStepContent = () => {
    const stepContents = [
      {
        title: '设置作品基础信息',
        description: '在这里您可以设置作品的基本信息，选择适合的类型和写作风格。',
        features: [
          '📝 输入作品名称和简介',
          '🎭 选择小说类型（奇幻、科幻、言情等）',
          '✍️ 确定写作风格（现实主义、浪漫主义等）',
          '🎯 设定目标读者群体'
        ]
      },
      {
        title: '构建故事世界',
        description: '创造一个引人入胜的故事背景，为您的角色提供丰富的活动舞台。',
        features: [
          '🌍 设计世界环境与地理',
          '🏛️ 建立社会结构与文化',
          '⚖️ 制定世界规则与法则',
          '📜 编写历史背景故事'
        ]
      },
      {
        title: '规划故事大纲',
        description: '构建清晰的故事脉络，确保情节发展合理有序。',
        features: [
          '📚 设计章节结构',
          '🎬 安排关键情节点',
          '👥 规划角色发展弧线',
          '🔄 建立冲突与解决机制'
        ]
      },
      {
        title: '准备发布作品',
        description: '最后的检查和优化，让您的作品以最佳状态与读者见面。',
        features: [
          '🔍 全面质量检查',
          '📊 预览作品效果',
          '🚀 选择发布渠道',
          '📢 制定推广策略'
        ]
      }
    ];

    const content = stepContents[currentStep];

    return (
      <div className="space-y-8">
        {/* 步骤介绍 */}
        <div className="text-center space-y-4">
          <h3 className="text-3xl font-bold text-gray-900">{content.title}</h3>
          <p className="text-lg text-gray-600 max-w-2xl mx-auto leading-relaxed">
            {content.description}
          </p>
        </div>

        {/* 功能特性 */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {content.features.map((feature, index) => (
            <div key={index} className="flex items-start space-x-4 p-6 bg-gradient-to-r from-blue-50 to-indigo-50 rounded-xl border border-blue-100">
              <div className="flex-shrink-0 w-8 h-8 bg-blue-500 rounded-lg flex items-center justify-center text-white font-bold text-sm">
                {index + 1}
              </div>
              <div className="flex-1">
                <p className="text-gray-800 font-medium">{feature}</p>
              </div>
            </div>
          ))}
        </div>

        {/* 操作按钮 */}
        <div className="flex justify-center space-x-4 pt-8">
          <button
            onClick={() => setCurrentStep(Math.max(0, currentStep - 1))}
            disabled={currentStep === 0}
            className={`px-6 py-3 rounded-xl font-medium transition-all duration-200 ${
              currentStep === 0
                ? 'bg-gray-100 text-gray-400 cursor-not-allowed'
                : 'bg-gray-200 text-gray-700 hover:bg-gray-300 hover:shadow-md'
            }`}
          >
            上一步
          </button>
          
          <button
            onClick={() => setCurrentStep(Math.min(demoSteps.length - 1, currentStep + 1))}
            disabled={currentStep === demoSteps.length - 1}
            className={`px-8 py-3 rounded-xl font-medium transition-all duration-200 ${
              currentStep === demoSteps.length - 1
                ? 'bg-green-500 text-white cursor-default'
                : 'bg-blue-500 text-white hover:bg-blue-600 hover:shadow-lg transform hover:-translate-y-0.5'
            }`}
          >
            {currentStep === demoSteps.length - 1 ? '已完成 ✓' : '下一步'}
          </button>
        </div>

        {/* 进度提示 */}
        <div className="text-center">
          <p className="text-sm text-gray-500">
            这是一个演示页面，展示横向工作流组件的设计效果
          </p>
        </div>
      </div>
    );
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-50 via-blue-50/30 to-indigo-50/20">
      {/* 顶部标题区域 */}
      <div className="bg-white/90 backdrop-blur-sm border-b border-gray-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <div className="text-center space-y-4">
            <h1 className="text-4xl font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent">
              横向工作流程演示
            </h1>
            <p className="text-xl text-gray-600 max-w-3xl mx-auto">
              符合中国主流审美的横向工作流设计，提供直观、优雅的用户体验
            </p>
            <div className="flex justify-center space-x-2">
              <span className="inline-flex items-center px-3 py-1 rounded-full text-sm font-medium bg-blue-100 text-blue-800">
                🎨 现代化设计
              </span>
              <span className="inline-flex items-center px-3 py-1 rounded-full text-sm font-medium bg-green-100 text-green-800">
                📱 响应式布局
              </span>
              <span className="inline-flex items-center px-3 py-1 rounded-full text-sm font-medium bg-purple-100 text-purple-800">
                ✨ 流畅动画
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* 主要内容区域 */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <HorizontalWorkFlowCreator
          steps={demoSteps}
          currentStep={currentStep}
          onStepClick={setCurrentStep}
          className="animate-fadeIn"
        >
          {renderStepContent()}
        </HorizontalWorkFlowCreator>
      </div>

      {/* 底部说明 */}
      <div className="bg-white border-t border-gray-200 mt-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <div className="text-center space-y-4">
            <h3 className="text-2xl font-bold text-gray-900">设计特色</h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-8 mt-8">
              <div className="text-center space-y-3">
                <div className="w-16 h-16 bg-gradient-to-br from-blue-500 to-indigo-600 rounded-2xl mx-auto flex items-center justify-center">
                  <SparklesIcon className="w-8 h-8 text-white" />
                </div>
                <h4 className="text-lg font-semibold text-gray-900">直观易懂</h4>
                <p className="text-gray-600">横向流程展示，步骤清晰，进度一目了然</p>
              </div>
              <div className="text-center space-y-3">
                <div className="w-16 h-16 bg-gradient-to-br from-green-500 to-emerald-600 rounded-2xl mx-auto flex items-center justify-center">
                  <CheckCircleIcon className="w-8 h-8 text-white" />
                </div>
                <h4 className="text-lg font-semibold text-gray-900">状态清晰</h4>
                <p className="text-gray-600">完成、进行中、待进行状态通过颜色和图标区分</p>
              </div>
              <div className="text-center space-y-3">
                <div className="w-16 h-16 bg-gradient-to-br from-purple-500 to-pink-600 rounded-2xl mx-auto flex items-center justify-center">
                  <ClockIcon className="w-8 h-8 text-white" />
                </div>
                <h4 className="text-lg font-semibold text-gray-900">交互流畅</h4>
                <p className="text-gray-600">平滑过渡动画，提升用户操作体验</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default HorizontalWorkFlowDemo; 