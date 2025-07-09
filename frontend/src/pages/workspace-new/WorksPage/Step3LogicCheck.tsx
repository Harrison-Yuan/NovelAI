import { useAtom } from 'jotai';
import { step3ConfigAtom, stepStatusAtom, currentStepAtom } from './createWorkAtoms';
import { languageAtom, useTranslation } from '@/i18n';
import { 
  DocumentTextIcon, 
  PencilSquareIcon,
  CheckCircleIcon,
  ArrowRightIcon,
  ArrowLeftIcon,
  ShieldCheckIcon
} from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';

export default function Step3LogicCheck() {
  const [configStatus, setConfigStatus] = useAtom(step3ConfigAtom);
  const [stepStatus, setStepStatus] = useAtom(stepStatusAtom);
  const [currentStep, setCurrentStep] = useAtom(currentStepAtom);
  const [lang] = useAtom(languageAtom);
  const { t } = useTranslation(lang);

  const allDone = Object.values(configStatus).every(Boolean);

  const handleConfigComplete = (key: keyof typeof configStatus) => {
    setConfigStatus(prev => ({ ...prev, [key]: true }));
  };

  const handlePrev = () => {
    setCurrentStep(1);
  };

  const handleNext = () => {
    if (allDone) {
      const newStatus = [...stepStatus];
      newStatus[2] = true;
      setStepStatus(newStatus);
      setCurrentStep(3);
    }
  };

  const step3 = t('works.createWork.step3');

  // 飞书风格的配置项
  const configItems = [
    {
      key: 'chapters' as keyof typeof configStatus,
      title: step3.chapters || '章节拆解',
      description: step3.chaptersDesc || '将大纲拆分为具体章节，确定每章重点与场景安排',
      icon: DocumentTextIcon,
      color: 'blue',
      features: ['章节规划', '场景安排', '情节节点'],
      riskLevel: 'low'
    },
    {
      key: 'draft' as keyof typeof configStatus,
      title: step3.draft || '初稿撰写',
      description: step3.draftDesc || '创作小说初稿，实现从构思到文本的转化',
      icon: PencilSquareIcon,
      color: 'green',
      features: ['文本创作', '语言表达', '风格统一'],
      riskLevel: 'medium'
    }
  ];

  const getColorClasses = (color: string, completed: boolean) => {
    if (completed) return 'bg-green-100 text-green-600 border-green-200';
    
    switch (color) {
      case 'blue':
        return 'bg-blue-100 text-blue-600 border-blue-200';
      case 'green':
        return 'bg-green-100 text-green-600 border-green-200';
      default:
        return 'bg-gray-100 text-gray-600 border-gray-200';
    }
  };

  const getRiskBadge = (level: string) => {
    switch (level) {
      case 'low':
        return 'bg-green-100 text-green-700 border-green-200';
      case 'medium':
        return 'bg-yellow-100 text-yellow-700 border-yellow-200';
      case 'high':
        return 'bg-red-100 text-red-700 border-red-200';
      default:
        return 'bg-gray-100 text-gray-700 border-gray-200';
    }
  };

  const getRiskText = (level: string) => {
    switch (level) {
      case 'low':
        return '低风险';
      case 'medium':
        return '中等风险';
      case 'high':
        return '高风险';
      default:
        return '未知';
    }
  };

  return (
    <div className="space-y-6">
      {/* 步骤说明 */}
      <div className="bg-green-50 rounded-lg p-4 border border-green-100">
        <div className="flex items-start space-x-3">
          <ShieldCheckIcon className="w-5 h-5 text-green-500 mt-0.5 flex-shrink-0" />
          <div>
            <h3 className="text-sm font-medium text-green-900">逻辑检查阶段</h3>
            <p className="text-sm text-green-700 mt-1">
              对前面步骤的设定进行逻辑性验证，确保故事结构完整、角色行为合理、情节发展自然。
            </p>
          </div>
        </div>
      </div>

      {/* 配置项列表 */}
      <div className="space-y-4">
        {configItems.map((item, index) => (
          <div 
            key={item.key}
            className={`relative bg-white border rounded-lg overflow-hidden transition-all duration-200 hover:shadow-md ${
              configStatus[item.key] 
                ? 'border-green-200 bg-green-50/30' 
                : 'border-gray-200 hover:border-green-200'
            }`}
          >
            <div className="p-6">
              <div className="flex items-start space-x-4">
                {/* 图标和状态 */}
                <div className="flex-shrink-0">
                  <div className={`relative w-12 h-12 rounded-lg flex items-center justify-center border ${
                    getColorClasses(item.color, configStatus[item.key])
                  }`}>
                    <item.icon className="w-6 h-6" />
                    
                    {/* 完成状态标识 */}
                    {configStatus[item.key] && (
                      <div className="absolute -top-1 -right-1 w-5 h-5 bg-green-500 rounded-full flex items-center justify-center">
                        <CheckCircleIconSolid className="w-3 h-3 text-white" />
                      </div>
                    )}
                  </div>
                </div>
                
                {/* 内容区域 */}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center space-x-3">
                      <h3 className={`text-lg font-semibold ${
                        configStatus[item.key] ? 'text-green-900' : 'text-gray-900'
                      }`}>
                        {item.title}
                      </h3>
                      
                      {/* 风险级别标签 */}
                      <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${getRiskBadge(item.riskLevel)}`}>
                        {getRiskText(item.riskLevel)}
                      </span>
                    </div>
                    
                    {/* 状态标签 */}
                    {configStatus[item.key] ? (
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
                        <CheckCircleIcon className="w-3 h-3 mr-1" />
                        检查完成
                      </span>
                    ) : (
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-orange-100 text-orange-800">
                        待检查
                      </span>
                    )}
                  </div>
                  
                  <p className="text-sm text-gray-500 mb-3 leading-relaxed">
                    {item.description}
                  </p>
                  
                  {/* 功能特性 */}
                  <div className="flex flex-wrap gap-2 mb-4">
                    {item.features.map((feature, idx) => (
                      <span 
                        key={idx}
                        className="inline-flex items-center px-2 py-1 rounded-md text-xs font-medium bg-gray-100 text-gray-600"
                      >
                        {feature}
                      </span>
                    ))}
                  </div>
                  
                  {/* 操作按钮 */}
                  <div className="flex items-center space-x-3">
                    <button
                      className={`inline-flex items-center px-4 py-2 rounded-md text-sm font-medium transition-colors ${
                        configStatus[item.key]
                          ? 'bg-green-100 text-green-700 hover:bg-green-200'
                          : 'bg-green-600 text-white hover:bg-green-700'
                      }`}
                      onClick={() => {/* 导航到检查页面 */}}
                    >
                      {configStatus[item.key] ? '重新检查' : '开始检查'}
                      <ArrowRightIcon className="w-4 h-4 ml-2" />
                    </button>
                    
                    {!configStatus[item.key] && (
                      <button
                        className="text-sm text-gray-500 hover:text-gray-700 underline"
                        onClick={() => handleConfigComplete(item.key)}
                      >
                        跳过检查
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
            
            {/* 进度指示器 */}
            <div className="h-1 bg-gray-100">
              {configStatus[item.key] && (
                <div className="h-full bg-green-500 transition-all duration-300" />
              )}
            </div>
          </div>
        ))}
      </div>

      {/* 底部进度和操作 */}
      <div className="bg-gray-50 rounded-lg p-6 border border-gray-200">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-4">
            <button
              className="inline-flex items-center px-4 py-2 rounded-md text-sm font-medium bg-white border border-gray-300 text-gray-700 hover:bg-gray-50 transition-colors"
              onClick={handlePrev}
            >
              <ArrowLeftIcon className="w-4 h-4 mr-2" />
              {step3.prev || '上一步'}
            </button>
            
            <div className="flex items-center space-x-2">
              <div className="text-sm text-gray-500">检查进度:</div>
              <div className="flex items-center space-x-2">
                <div className="w-24 bg-gray-200 rounded-full h-2">
                  <div 
                    className="bg-green-500 h-2 rounded-full transition-all duration-300"
                    style={{ width: `${(Object.values(configStatus).filter(Boolean).length / Object.keys(configStatus).length) * 100}%` }}
                  />
                </div>
                <span className="text-sm font-medium text-gray-700">
                  {Object.values(configStatus).filter(Boolean).length} / {Object.keys(configStatus).length}
                </span>
              </div>
            </div>
          </div>
          
          <button
            className={`inline-flex items-center px-6 py-2 rounded-md text-sm font-medium transition-all ${
              allDone
                ? 'bg-green-600 text-white hover:bg-green-700 shadow-sm'
                : 'bg-gray-300 text-gray-500 cursor-not-allowed'
            }`}
            disabled={!allDone}
            onClick={handleNext}
          >
            {step3.next || '下一步'}
            <ArrowRightIcon className="w-4 h-4 ml-2" />
          </button>
        </div>
        
        {!allDone && (
          <div className="mt-3 text-xs text-gray-500">
            请完成所有逻辑检查项目后再进入下一步
          </div>
        )}
      </div>
    </div>
  );
} 