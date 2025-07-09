import { useAtom } from 'jotai';
import { step4ConfigAtom, stepStatusAtom, currentStepAtom } from './createWorkAtoms';
import { languageAtom, useTranslation } from '@/i18n';
import { 
  ShieldCheckIcon, 
  SparklesIcon,
  CheckCircleIcon,
  ArrowLeftIcon,
  CheckIcon,
  StarIcon
} from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';

export default function Step4OptionalConfig() {
  const [configStatus, setConfigStatus] = useAtom(step4ConfigAtom);
  const [stepStatus, setStepStatus] = useAtom(stepStatusAtom);
  const [currentStep, setCurrentStep] = useAtom(currentStepAtom);
  const [lang] = useAtom(languageAtom);
  const { t } = useTranslation(lang);

  const allDone = Object.values(configStatus).every(Boolean);

  const handleConfigComplete = (key: keyof typeof configStatus) => {
    setConfigStatus(prev => ({ ...prev, [key]: true }));
  };

  const handlePrev = () => {
    setCurrentStep(2);
  };

  const handleFinish = () => {
    if (allDone) {
      const newStatus = [...stepStatus];
      newStatus[3] = true;
      setStepStatus(newStatus);
      // TODO: 跳转到作品详情页面
      alert(t('works.createWork.completion.success') || '作品创建完成！');
    }
  };

  const step4 = t('works.createWork.step4');

  // 飞书风格的配置项
  const configItems = [
    {
      key: 'logic' as keyof typeof configStatus,
      title: step4.logic || '逻辑校验',
      description: step4.logicDesc || '检查故事内部逻辑，确保情节、人物行为连贯一致',
      icon: ShieldCheckIcon,
      color: 'blue',
      features: ['情节一致性', '角色行为逻辑', '世界观设定'],
      configPath: '/workspace/works/create/worldbuilding',
      isOptional: false
    },
    {
      key: 'style' as keyof typeof configStatus,
      title: step4.style || '文学性打磨',
      description: step4.styleDesc || '提升文本表达质量，增强文学性和艺术感染力',
      icon: SparklesIcon,
      color: 'purple',
      features: ['语言表达', '文学技巧', '艺术效果'],
      configPath: '/workspace/works/create/genre',
      isOptional: true
    }
  ];

  const getColorClasses = (color: string, completed: boolean) => {
    if (completed) return 'bg-green-100 text-green-600 border-green-200';
    
    switch (color) {
      case 'blue':
        return 'bg-blue-100 text-blue-600 border-blue-200';
      case 'purple':
        return 'bg-purple-100 text-purple-600 border-purple-200';
      default:
        return 'bg-gray-100 text-gray-600 border-gray-200';
    }
  };

  return (
    <div className="space-y-6">
      {/* 步骤说明 */}
      <div className="bg-purple-50 rounded-lg p-4 border border-purple-100">
        <div className="flex items-start space-x-3">
          <StarIcon className="w-5 h-5 text-purple-500 mt-0.5 flex-shrink-0" />
          <div>
            <h3 className="text-sm font-medium text-purple-900">可选配置阶段</h3>
            <p className="text-sm text-purple-700 mt-1">
              这是最后一步可选配置，您可以进一步完善和优化您的作品设定，也可以直接完成创建。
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
                : 'border-gray-200 hover:border-purple-200'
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
                      
                      {/* 可选标签 */}
                      {item.isOptional && (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-600">
                          可选
                        </span>
                      )}
                    </div>
                    
                    {/* 状态标签 */}
                    {configStatus[item.key] ? (
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-green-100 text-green-800">
                        <CheckCircleIcon className="w-3 h-3 mr-1" />
                        已完成
                      </span>
                    ) : (
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-600">
                        待配置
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
                          : 'bg-purple-600 text-white hover:bg-purple-700'
                      }`}
                      onClick={() => window.location.href = item.configPath}
                    >
                      {configStatus[item.key] ? '重新配置' : '开始配置'}
                    </button>
                    
                    {!configStatus[item.key] && (
                      <button
                        className="text-sm text-gray-500 hover:text-gray-700 underline"
                        onClick={() => handleConfigComplete(item.key)}
                      >
                        跳过此项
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

      {/* 完成创建区域 */}
      <div className="bg-gradient-to-r from-purple-50 to-blue-50 rounded-lg p-6 border border-purple-100">
        <div className="text-center">
          <div className="w-16 h-16 bg-purple-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <CheckIcon className="w-8 h-8 text-purple-600" />
          </div>
          <h3 className="text-lg font-semibold text-gray-900 mb-2">
            准备完成创作设置
          </h3>
          <p className="text-sm text-gray-600 mb-6">
            您已经完成了所有必要的配置，现在可以创建您的新作品了！上述可选配置可以稍后在作品管理中继续完善。
          </p>
          
          <div className="flex items-center justify-center space-x-4">
            <button
              className="inline-flex items-center px-4 py-2 rounded-md text-sm font-medium bg-white border border-gray-300 text-gray-700 hover:bg-gray-50 transition-colors"
              onClick={handlePrev}
            >
              <ArrowLeftIcon className="w-4 h-4 mr-2" />
              {step4.prev || '上一步'}
            </button>
            
            <button
              className="inline-flex items-center px-8 py-3 rounded-md text-base font-medium bg-gradient-to-r from-purple-600 to-blue-600 text-white hover:from-purple-700 hover:to-blue-700 shadow-lg transition-all transform hover:scale-105"
              onClick={handleFinish}
            >
              <CheckIcon className="w-5 h-5 mr-2" />
              {step4.finish || '完成创建'}
            </button>
          </div>
          
          <div className="mt-4 text-xs text-gray-500">
            创建后您可以随时回来修改这些设置
          </div>
        </div>
      </div>
    </div>
  );
} 