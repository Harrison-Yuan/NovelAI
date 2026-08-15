import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { UniversalActionBar } from '@/components/common';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import { useCurrentWork } from '@/hooks/useCurrentWork';
import { CheckCircle, AlertTriangle, FileText, Users, Globe, Target } from 'lucide-react';

interface LogicCheckPageProps {
  workId?: string;
  workBasicInfo?: {
    workTitle?: string;
    selectedGenre?: string;
    selectedStyle?: string;
  };
}

interface LogicCheckData {
  plotConsistency: boolean;
  characterConsistency: boolean;
  worldConsistency: boolean;
  timelineConsistency: boolean;
  conflictResolution: boolean;
  notes: string;
}

const LogicCheckPage: React.FC<LogicCheckPageProps> = ({
  workId,
  workBasicInfo
}) => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { currentWork } = useCurrentWork();
  const currentWorkId = workId || currentWork?.id;

  const [logicData, setLogicData] = useState<LogicCheckData>({
    plotConsistency: false,
    characterConsistency: false,
    worldConsistency: false,
    timelineConsistency: false,
    conflictResolution: false,
    notes: ''
  });
  
  const [isSaving, setIsSaving] = useState(false);
  
  // 检查项配置
  const checkItems = [
    {
      key: 'plotConsistency' as keyof LogicCheckData,
      title: '情节逻辑一致性',
      description: '检查故事情节发展是否合理，前后是否矛盾',
      icon: FileText,
      color: 'blue'
    },
    {
      key: 'characterConsistency' as keyof LogicCheckData,
      title: '角色行为一致性',
      description: '检查角色性格、动机、行为是否前后一致',
      icon: Users,
      color: 'green'
    },
    {
      key: 'worldConsistency' as keyof LogicCheckData,
      title: '世界观一致性',
      description: '检查世界设定、规则体系是否自洽',
      icon: Globe,
      color: 'purple'
    },
    {
      key: 'timelineConsistency' as keyof LogicCheckData,
      title: '时间线一致性',
      description: '检查时间顺序、事件发生的逻辑关系',
      icon: Target,
      color: 'orange'
    },
    {
      key: 'conflictResolution' as keyof LogicCheckData,
      title: '冲突解决合理性',
      description: '检查冲突的设置和解决方案是否合理',
      icon: AlertTriangle,
      color: 'red'
    }
  ];
  
  // 计算完成度
  const completeness = Math.round(
    (Object.values(logicData).filter((value, index) => 
      index < 5 && value === true
    ).length / 5) * 100
  );
  
  // 表单验证
  const isFormValid = completeness >= 60; // 至少完成60%的检查项
  
  // 保存并继续
  const handleSaveAndContinue = async () => {
    setIsSaving(true);
    try {
      // TODO: 实现保存逻辑
  
      
      // 跳转到下一步
      const nextUrl = currentWorkId 
        ? `/workspace/works/create/optional-config?workId=${currentWorkId}`
        : '/workspace/works/create/optional-config';
      navigate(nextUrl);
    } catch (error) {
      console.error('保存失败:', error);
    } finally {
      setIsSaving(false);
    }
  };
  
  // 切换检查项状态
  const toggleCheckItem = (key: keyof LogicCheckData) => {
    setLogicData(prev => ({
      ...prev,
      [key]: !prev[key]
    }));
  };
  
  return (
    <ConfigPageLayout
      title="逻辑检查"
      description="检查故事的逻辑一致性，确保情节、角色、世界观等要素协调统一"
      icon={CheckCircle}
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
            {/* 逻辑检查项 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <div className="flex items-center space-x-2 mb-6">
                <CheckCircle className="w-5 h-5 text-green-500" />
                <h2 className="text-xl font-semibold text-gray-900">逻辑检查项</h2>
              </div>
              <div className="space-y-4">
                {checkItems.map((item) => {
                  const IconComponent = item.icon;
                  const isChecked = logicData[item.key] as boolean;
                  
                  return (
                    <div
                      key={item.key}
                      className={`p-4 border rounded-lg cursor-pointer transition-all ${
                        isChecked
                          ? 'border-green-500 bg-green-50'
                          : 'border-gray-200 hover:border-gray-300'
                      }`}
                      onClick={() => toggleCheckItem(item.key)}
                    >
                      <div className="flex items-start space-x-3">
                        <div className={`w-6 h-6 rounded-full border-2 flex items-center justify-center ${
                          isChecked
                            ? 'border-green-500 bg-green-500'
                            : 'border-gray-300'
                        }`}>
                          {isChecked && (
                            <CheckCircle className="w-4 h-4 text-white" />
                          )}
                        </div>
                        <div className="flex-1">
                          <div className="flex items-center space-x-2 mb-1">
                            <IconComponent className={`w-5 h-5 ${
                              item.color === 'blue' ? 'text-blue-500' :
                              item.color === 'green' ? 'text-green-500' :
                              item.color === 'purple' ? 'text-purple-500' :
                              item.color === 'orange' ? 'text-orange-500' :
                              item.color === 'red' ? 'text-red-500' :
                              'text-gray-500'
                            }`} />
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
            
            {/* 检查备注 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h2 className="text-xl font-semibold text-gray-900 mb-4">检查备注</h2>
              <textarea
                value={logicData.notes || ''}
                onChange={(e) => setLogicData(prev => ({ ...prev, notes: e.target.value }))}
                placeholder="记录检查过程中发现的问题、需要修改的地方或其他备注..."
                className="w-full h-32 p-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
              />
            </div>
          </div>
          
          {/* 右侧信息面板 */}
          <div className="space-y-6">
            {/* 完成度显示 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">检查进度</h3>
              <div className="space-y-3">
                <div className="flex justify-between text-sm">
                  <span>完成度</span>
                  <span className="font-medium">{completeness}%</span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div
                    className="bg-green-500 h-2 rounded-full transition-all duration-300"
                    style={{ width: `${completeness}%` }}
                  />
                </div>
                <div className="text-xs text-gray-500">
                  已完成 {Object.values(logicData).filter((value, index) => index < 5 && value === true).length} / 5 项检查
                </div>
              </div>
            </div>
            
            {/* 检查提示 */}
            <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
              <h4 className="font-medium text-blue-900 mb-2">检查提示</h4>
              <ul className="text-sm text-blue-800 space-y-1">
                <li>• 仔细检查情节发展的逻辑性</li>
                <li>• 确保角色行为符合其性格设定</li>
                <li>• 验证世界观设定的内在一致性</li>
                <li>• 检查时间线和事件顺序</li>
                <li>• 评估冲突解决的合理性</li>
              </ul>
            </div>
            
            {/* 检查状态 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
              <h3 className="text-lg font-semibold text-gray-900 mb-4">检查状态</h3>
              <div className="space-y-2">
                {checkItems.map((item) => {
                  const isChecked = logicData[item.key] as boolean;
                  return (
                    <div key={item.key} className="flex items-center justify-between text-sm">
                      <span className="text-gray-600">{item.title}</span>
                      <span className={`font-medium ${
                        isChecked ? 'text-green-600' : 'text-gray-400'
                      }`}>
                        {isChecked ? '已检查' : '待检查'}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </div>
        
        {/* 底部操作栏 */}
        <UniversalActionBar
          isFormValid={isFormValid}
          saving={isSaving}
          showProgress={true}
          currentProgress={Math.round(completeness / 100 * 4)}
          totalProgress={4}
          progressLabel="检查进度"
          validText="逻辑检查进行中，可以继续下一步"
          invalidText="请至少完成60%的逻辑检查项"
          showSaveButton={true}
          saveButtonText="保存"
          nextButtonText="下一步"
          onBack={() => navigate('/workspace/works/create/detailed-outline')}
          onSave={async () => {
            // 只保存数据，不导航
            setIsSaving(true);
            try {
              // TODO: 实现保存逻辑
              console.log('保存逻辑检查数据:', logicData);
            } catch (error) {
              console.error('保存失败:', error);
            } finally {
              setIsSaving(false);
            }
          }}
          onNext={() => {
            // 直接导航到下一步，不保存数据
            const nextUrl = currentWorkId 
              ? `/workspace/works/create/optional-config?workId=${currentWorkId}`
              : '/workspace/works/create/optional-config';
            navigate(nextUrl);
          }}
        />
    </ConfigPageLayout>
  );
};

export default LogicCheckPage;