import { useAtom } from 'jotai';
import { step2ConfigAtom, stepStatusAtom, currentStepAtom } from './createWorkAtoms';
import { languageAtom, useTranslation } from '@/i18n';
import { 
  RectangleStackIcon
} from '@heroicons/react/24/outline';
import { ConfigCard, StepActionBar, StepInfoCard } from '@/components/works';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';

export default function Step2OutlineConfig() {
  const [configStatus, setConfigStatus] = useAtom(step2ConfigAtom);
  const [stepStatus, setStepStatus] = useAtom(stepStatusAtom);
  const [currentStep, setCurrentStep] = useAtom(currentStepAtom);
  const [lang] = useAtom(languageAtom);
  const { t } = useTranslation(lang);

  const allDone = Object.values(configStatus).every(Boolean);

  const handleConfigComplete = (key: keyof typeof configStatus) => {
    setConfigStatus(prev => ({ ...prev, [key]: true }));
  };

  const handlePrev = () => {
    setCurrentStep(0);
  };

  const handleNext = () => {
    if (allDone) {
      const newStatus = [...stepStatus];
      newStatus[1] = true;
      setStepStatus(newStatus);
      setCurrentStep(2);
    }
  };

  const step2 = t('works.createWork.step2');

  // 配置项数据
  const configItems = [
    {
      key: 'outline' as keyof typeof configStatus,
      title: step2.outline || '大纲架构',
      description: step2.outlineDesc || '设计故事架构、情节发展脉络和关键节点转折，构建完整的章节大纲',
      icon: RectangleStackIcon,
      configPath: '/workspace/works/create/outline',
      color: 'indigo' as const,
      features: ['章节规划', '情节线索', '关键节点', '故事结构', '剧情发展']
    }
  ];

  const completedCount = Object.values(configStatus).filter(Boolean).length;
  const totalCount = Object.keys(configStatus).length;

  return (
    <ConfigPageLayout
      title="大纲架构"
      description="构建完整的故事架构，设计情节发展脉络和章节大纲。"
      icon={RectangleStackIcon}
      contentWidth="wide"
      spacing="comfortable"
      background="subtle"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="start"
    >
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
            features={item.features}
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
        canGoPrev={true}
        nextLabel="下一步"
        prevLabel="上一步"
        onNext={handleNext}
        onPrev={handlePrev}
        showProgress={true}
        progressLabel="完成进度"
      />
    </ConfigPageLayout>
  );
}