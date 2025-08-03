import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { UniversalActionBar } from '@/components/common';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import { Settings, Palette, FileText, Users, Globe, Zap, BookOpen } from 'lucide-react';

interface OptionalConfigPageProps {
  workId?: string;
  workBasicInfo?: {
    workTitle?: string;
    selectedGenre?: string;
    selectedStyle?: string;
  };
}

interface OptionalConfigData {
  styleEnhancement: boolean;
  characterDepth: boolean;
  sceneDetail: boolean;
  dialogueOptimization: boolean;
  narrativeTechnique: boolean;
  publishingFormat: string;
  targetAudience: string;
  notes: string;
}

const OptionalConfigPage: React.FC<OptionalConfigPageProps> = ({
  workId,
  workBasicInfo
}) => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const currentWorkId = workId || searchParams.get('workId');

  const [configData, setConfigData] = useState<OptionalConfigData>({
    styleEnhancement: false,
    characterDepth: false,
    sceneDetail: false,
    dialogueOptimization: false,
    narrativeTechnique: false,
    publishingFormat: 'web',
    targetAudience: 'general',
    notes: ''
  });
  
  const [isSaving, setIsSaving] = useState(false);
  
  // 可选配置项
  const configItems = [
    {
      key: 'styleEnhancement' as keyof OptionalConfigData,
      title: '文学性增强',
      description: '提升文字表达的艺术性和感染力',
      icon: Palette,
      color: 'purple'
    },
    {
      key: 'characterDepth' as keyof OptionalConfigData,
      title: '角色深度挖掘',
      description: '深化角色内心世界和成长轨迹',
      icon: Users,
      color: 'blue'
    },
    {
      key: 'sceneDetail' as keyof OptionalConfigData,
      title: '场景细节丰富',
      description: '增加环境描写和氛围营造',
      icon: BookOpen,
      color: 'green'
    },
    {
      key: 'dialogueOptimization' as keyof OptionalConfigData,
      title: '对话优化',
      description: '提升对话的自然性和表现力',
      icon: FileText,
      color: 'orange'
    },
    {
      key: 'narrativeTechnique' as keyof OptionalConfigData,
      title: '叙事技巧',
      description: '运用高级叙事手法和结构技巧',
      icon: Zap,
      color: 'red'
    }
  ];
  
  // 发布格式选项
  const publishingFormats = [
    { value: 'web', label: '网络连载', description: '适合在线平台发布的章节式结构' },
    { value: 'book', label: '实体出版', description: '适合传统出版的完整结构' },
    { value: 'ebook', label: '电子书', description: '适合电子阅读器的格式' },
    { value: 'script', label: '剧本改编', description: '便于影视改编的结构' }
  ];
  
  // 目标读者选项
  const targetAudiences = [
    { value: 'general', label: '大众读者', description: '面向广泛的读者群体' },
    { value: 'young', label: '青少年', description: '主要面向青少年读者' },
    { value: 'adult', label: '成年读者', description: '面向成熟的成年读者' },
    { value: 'professional', label: '专业读者', description: '面向特定领域的专业读者' }
  ];
  
  // 计算完成度
  const completeness = Math.round(
    ((Object.values(configData).filter((value, index) => 
      index < 5 && value === true
    ).length + 
    (configData.publishingFormat !== 'web' ? 1 : 0) +
    (configData.targetAudience !== 'general' ? 1 : 0)) / 7) * 100
  );
  
  // 表单验证
  const isFormValid = completeness >= 30; // 至少完成30%的配置
  
  // 保存并完成
  const handleSaveAndFinish = async () => {
    setIsSaving(true);
    try {
      // TODO: 实现保存逻辑
  
      
      // 跳转到作品列表或完成页面
      navigate('/workspace/works');
    } catch (error) {
      console.error('保存失败:', error);
    } finally {
      setIsSaving(false);
    }
  };
  
  // 切换配置项状态
  const toggleConfigItem = (key: keyof OptionalConfigData) => {
    setConfigData(prev => ({
      ...prev,
      [key]: !prev[key]
    }));
  };
  
  return (
    <ConfigPageLayout
      title="可选配置"
      description="根据需要配置额外的创作参数，提升作品质量和个性化程度"
      icon={Settings}
      contentWidth="wide"
      spacing="comfortable"
      background="secondary"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="leading"
    >
      {workBasicInfo?.workTitle && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-6 mb-6">
          <p className="text-sm text-blue-600">
            当前作品：{workBasicInfo.workTitle}
          </p>
        </div>
      )}
        
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* 主要内容区域 */}
          <div className="lg:col-span-2 space-y-6">
            {/* 创作增强选项 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <div className="flex items-center space-x-2 mb-6">
                <Settings className="w-5 h-5 text-blue-500" />
                <h2 className="text-xl font-semibold text-gray-900">创作增强选项</h2>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {configItems.map((item) => {
                  const IconComponent = item.icon;
                  const isEnabled = configData[item.key] as boolean;
                  
                  return (
                    <div
                      key={item.key}
                      className={`p-4 border rounded-lg cursor-pointer transition-all ${
                        isEnabled
                          ? 'border-blue-500 bg-blue-50'
                          : 'border-gray-200 hover:border-gray-300'
                      }`}
                      onClick={() => toggleConfigItem(item.key)}
                    >
                      <div className="flex items-start space-x-3">
                        <div className={`w-6 h-6 rounded border-2 flex items-center justify-center ${
                          isEnabled
                            ? 'border-blue-500 bg-blue-500'
                            : 'border-gray-300'
                        }`}>
                          {isEnabled && (
                            <svg className="w-4 h-4 text-white" fill="currentColor" viewBox="0 0 20 20">
                              <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                            </svg>
                          )}
                        </div>
                        <div className="flex-1">
                          <div className="flex items-center space-x-2 mb-1">
                            <IconComponent className={`w-5 h-5 text-${item.color}-500`} />
                            <h3 className="font-medium text-gray-900">{item.title}</h3>
                          </div>
                          <p className="text-sm text-gray-600">{item.description}</p>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
            
            {/* 发布格式 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h2 className="text-xl font-semibold text-gray-900 mb-4">发布格式</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {publishingFormats.map((format) => (
                  <div
                    key={format.value}
                    className={`p-4 border rounded-lg cursor-pointer transition-all ${
                      configData.publishingFormat === format.value
                        ? 'border-green-500 bg-green-50'
                        : 'border-gray-200 hover:border-gray-300'
                    }`}
                    onClick={() => setConfigData(prev => ({ ...prev, publishingFormat: format.value }))}
                  >
                    <h3 className="font-medium text-gray-900 mb-1">{format.label}</h3>
                    <p className="text-sm text-gray-600">{format.description}</p>
                  </div>
                ))}
              </div>
            </div>
            
            {/* 目标读者 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h2 className="text-xl font-semibold text-gray-900 mb-4">目标读者</h2>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {targetAudiences.map((audience) => (
                  <div
                    key={audience.value}
                    className={`p-4 border rounded-lg cursor-pointer transition-all ${
                      configData.targetAudience === audience.value
                        ? 'border-purple-500 bg-purple-50'
                        : 'border-gray-200 hover:border-gray-300'
                    }`}
                    onClick={() => setConfigData(prev => ({ ...prev, targetAudience: audience.value }))}
                  >
                    <h3 className="font-medium text-gray-900 mb-1">{audience.label}</h3>
                    <p className="text-sm text-gray-600">{audience.description}</p>
                  </div>
                ))}
              </div>
            </div>
            
            {/* 配置备注 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h2 className="text-xl font-semibold text-gray-900 mb-4">配置备注</h2>
              <textarea
                value={configData.notes || ''}
                onChange={(e) => setConfigData(prev => ({ ...prev, notes: e.target.value }))}
                placeholder="记录特殊要求、创作偏好或其他需要注意的事项..."
                className="w-full h-32 p-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
              />
            </div>
          </div>
          
          {/* 右侧信息面板 */}
          <div className="space-y-6">
            {/* 完成度显示 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">配置进度</h3>
              <div className="space-y-3">
                <div className="flex justify-between text-sm">
                  <span>完成度</span>
                  <span className="font-medium">{completeness}%</span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                    style={{ width: `${completeness}%` }}
                  />
                </div>
              </div>
            </div>
            
            {/* 配置提示 */}
            <div className="bg-green-50 border border-green-200 rounded-lg p-4">
              <h4 className="font-medium text-green-900 mb-2">配置提示</h4>
              <ul className="text-sm text-green-800 space-y-1">
                <li>• 这些配置都是可选的</li>
                <li>• 可以根据需要选择性启用</li>
                <li>• 选择合适的发布格式</li>
                <li>• 明确目标读者群体</li>
                <li>• 记录特殊要求和偏好</li>
              </ul>
            </div>
            
            {/* 配置状态 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">配置状态</h3>
              <div className="space-y-2">
                {configItems.map((item) => {
                  const isEnabled = configData[item.key] as boolean;
                  return (
                    <div key={item.key} className="flex items-center justify-between text-sm">
                      <span className="text-gray-600">{item.title}</span>
                      <span className={`font-medium ${
                        isEnabled ? 'text-blue-600' : 'text-gray-400'
                      }`}>
                        {isEnabled ? '已启用' : '未启用'}
                      </span>
                    </div>
                  );
                })}
                <div className="border-t border-gray-200 pt-2 mt-2">
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-gray-600">发布格式</span>
                    <span className="font-medium text-gray-900">
                      {publishingFormats.find(f => f.value === configData.publishingFormat)?.label}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-gray-600">目标读者</span>
                    <span className="font-medium text-gray-900">
                      {targetAudiences.find(a => a.value === configData.targetAudience)?.label}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
        
        {/* 底部操作栏 */}
        <UniversalActionBar
          isFormValid={isFormValid}
          saving={isSaving}
          showProgress={true}
          currentProgress={4}
          totalProgress={4}
          progressLabel="配置进度"
          validText="可选配置已完成，可以结束创作流程"
          invalidText="可以跳过可选配置直接完成"
          nextButtonText="完成创作"
          onBack={() => navigate('/workspace/works/create/logic-check')}
          onSave={async () => {
            setIsSaving(true);
            try {
              // TODO: 实现保存逻辑
              console.log('保存可选配置:', configData);
            } catch (error) {
              console.error('保存失败:', error);
            } finally {
              setIsSaving(false);
            }
          }}
          onNext={() => {
            // 直接导航到作品列表，不保存数据
            navigate('/workspace/works');
          }}
          showSaveButton={true}
        />
    </ConfigPageLayout>
  );
};

export default OptionalConfigPage;