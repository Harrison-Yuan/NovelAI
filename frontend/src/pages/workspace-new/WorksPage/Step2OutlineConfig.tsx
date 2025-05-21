import { useAtom } from 'jotai';
import { step2ConfigAtom, stepStatusAtom, currentStepAtom } from './createWorkAtoms';
import QuickEntryButton from './QuickEntryButton';
import { languageAtom, useTranslation } from '@/i18n';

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

  return (
    <div>
      <h2 className="text-2xl font-bold mb-2">{step2.title || '角色与情节设计'}</h2>
      <p className="text-gray-500 dark:text-gray-400 mb-6">{step2.subtitle || '塑造鲜活人物，构建引人入胜的故事冲突'}</p>
      
      <QuickEntryButton 
        label={step2.characters || '人物塑造'} 
        done={configStatus.characters} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('characters')} 
        description={step2.charactersDesc || '创建丰满、立体的角色，设定其背景、动机、性格特点和成长轨迹'}
      />
      
      <QuickEntryButton 
        label={step2.conflicts || '矛盾体系搭建'} 
        done={configStatus.conflicts} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('conflicts')} 
        description={step2.conflictsDesc || '搭建内外冲突与对立，构造引人入胜的矛盾与悬念体系'}
      />
      
      <QuickEntryButton 
        label={step2.outline || '大纲架构'} 
        done={configStatus.outline} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('outline')} 
        description={step2.outlineDesc || '设计故事架构、情节发展脉络和关键节点转折'}
      />

      <div className="mt-8 flex justify-between">
        <button
          className="px-6 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 rounded-full font-medium text-base transition-all"
          onClick={handlePrev}
        >
          {step2.prev || '上一步'}
        </button>
        
        <button
          className="px-8 py-3 bg-gradient-to-r from-indigo-600 to-purple-600 text-white rounded-full disabled:opacity-50 font-bold text-base shadow-lg hover:shadow-xl transform hover:-translate-y-0.5 transition-all"
          disabled={!allDone}
          onClick={handleNext}
        >
          {step2.next || '下一步'}
        </button>
      </div>
    </div>
  );
} 