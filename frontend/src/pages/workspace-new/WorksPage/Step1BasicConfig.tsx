import { useAtom } from 'jotai';
import { step1ConfigAtom, stepStatusAtom, currentStepAtom } from './createWorkAtoms';
import QuickEntryButton from './QuickEntryButton';
import { languageAtom, useTranslation } from '@/i18n';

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

  return (
    <div>
      <h2 className="text-2xl font-bold mb-2">{step1.title || '核心创作'}</h2>
      <p className="text-gray-500 dark:text-gray-400 mb-6">{step1.subtitle || '确立作品基础构想，打造独特世界观'}</p>
      
      <QuickEntryButton 
        label={step1.inspiration || '灵感获取与核心确立'} 
        done={configStatus.inspiration} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('inspiration')}
        description={step1.inspirationDesc || '确立作品核心创意，捕捉灵感，定义作品的核心概念和价值观'} 
        configPath="/workspace/works/create/inspiration"
      />
      
      <QuickEntryButton 
        label={step1.genre || '确定类型与主题'} 
        done={configStatus.genre} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('genre')}
        description={step1.genreDesc || '选择适合故事的类型与形式，确定主题与情感基调'} 
        configPath="/workspace/works/create/genre"
      />
      
      <QuickEntryButton 
        label={step1.worldbuilding || '世界观构建'} 
        done={configStatus.worldbuilding} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('worldbuilding')}
        description={step1.worldbuildingDesc || '构建故事发生的世界背景、设定与规则体系'} 
        configPath="/workspace/works/create/worldbuilding"
      />
      
      <div className="mt-8 flex justify-end">
        <button
          className="px-8 py-3 bg-gradient-to-r from-indigo-600 to-purple-600 text-white rounded-full disabled:opacity-50 font-bold text-base shadow-lg hover:shadow-xl transform hover:-translate-y-0.5 transition-all"
          disabled={!allDone}
          onClick={handleNext}
        >
          {step1.next || '下一步'}
        </button>
      </div>
    </div>
  );
} 