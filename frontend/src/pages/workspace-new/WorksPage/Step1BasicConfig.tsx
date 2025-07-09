import { useAtom } from 'jotai';
import { step1ConfigAtom, stepStatusAtom, currentStepAtom } from './createWorkAtoms';
import { languageAtom, useTranslation } from '@/i18n';
import { BookOpenIcon, GlobeAltIcon, UserGroupIcon, ExclamationTriangleIcon } from '@heroicons/react/24/outline';
import { ConfigCard, StepActionBar, StepInfoCard } from '@/components/works';

export default function Step1BasicConfig() {
  const [configStatus, setConfigStatus] = useAtom(step1ConfigAtom);
  const [stepStatus, setStepStatus] = useAtom(stepStatusAtom);
  const [currentStep, setCurrentStep] = useAtom(currentStepAtom);
  const [lang] = useAtom(languageAtom);
  const { t } = useTranslation(lang);

  const allDone = Object.values(configStatus).every(Boolean);

  const handleConfigComplete = (key: keyof typeof configStatus) => {
    setConfigStatus(prev => ({ ...prev, [key]: true }));
  };

  const handleNext = () => {
    if (allDone) {
      const newStatus = [...stepStatus];
      newStatus[0] = true;
      setStepStatus(newStatus);
      setCurrentStep(1);
    }
  };

  const step1 = t('works.createWork.step1');

  // 配置项数据
  const configItems = [
    {
      key: 'genre' as keyof typeof configStatus,
      title: step1.genre || '确定类型与主题',
      description: step1.genreDesc || '填写作品名称，选择适合故事的类型与形式，确定主题与情感基调',
      icon: BookOpenIcon,
      configPath: '/workspace/works/create/genre',
      color: 'blue' as const
    },
    {
      key: 'worldbuilding' as keyof typeof configStatus,
      title: step1.worldbuilding || '世界观构建',
      description: step1.worldbuildingDesc || '基于创作概念，构建故事发生的世界背景、设定与规则体系',
      icon: GlobeAltIcon,
      configPath: '/workspace/works/create/worldbuilding',
      color: 'green' as const
    },
    {
      key: 'characters' as keyof typeof configStatus,
      title: '人物塑造',
      description: '设计主要角色的性格特征、背景故事、成长轨迹和人物关系',
      icon: UserGroupIcon,
      configPath: '/workspace/works/create/characters',
      color: 'purple' as const
    },
    {
      key: 'conflicts' as keyof typeof configStatus,
      title: '矛盾体系搭建',
      description: '构建故事的核心冲突、次要矛盾、情感线索和戏剧张力',
      icon: ExclamationTriangleIcon,
      configPath: '/workspace/works/create/conflicts',
      color: 'orange' as const
    }
  ];

  const completedCount = Object.values(configStatus).filter(Boolean).length;
  const totalCount = Object.keys(configStatus).length;

  return (
    <div className="space-y-6">
      {/* 步骤说明 */}
      <StepInfoCard
        title="基础配置"
        description="完成作品的基础设定：确定类型主题、构建世界观、塑造角色、设计冲突体系。这些配置将为后续的创作流程奠定基础。"
        type="info"
      />

      {/* 配置项列表 */}
      <div className="space-y-4">
        {configItems.map((item) => (
          <ConfigCard
            key={item.key}
            title={item.title}
            description={item.description}
            icon={item.icon}
            color={item.color}
            completed={configStatus[item.key]}
            configPath={item.configPath}
            onConfigure={() => {
              // 如果没有配置路径，则标记为完成
              if (!item.configPath) {
                handleConfigComplete(item.key);
              }
            }}
            onSkip={() => handleConfigComplete(item.key)}
          />
        ))}
      </div>

      {/* 底部操作栏 */}
      <StepActionBar
        currentProgress={completedCount}
        totalProgress={totalCount}
        canGoNext={allDone}
        canGoPrev={false}
        nextLabel="下一步"
        onNext={handleNext}
        showProgress={true}
        progressLabel="完成进度"
      />
    </div>
  );
} 