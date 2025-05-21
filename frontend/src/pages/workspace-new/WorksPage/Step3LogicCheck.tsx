import { useAtom } from 'jotai';
import { step3ConfigAtom, stepStatusAtom, currentStepAtom } from './createWorkAtoms';
import QuickEntryButton from './QuickEntryButton';
import { languageAtom, useTranslation } from '@/i18n';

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

  return (
    <div>
      <h2 className="text-2xl font-bold mb-2">{step3.title || '执行阶段'}</h2>
      <p className="text-gray-500 dark:text-gray-400 mb-6">{step3.subtitle || '将大纲转化为具体章节与初稿'}</p>
      
      <QuickEntryButton 
        label={step3.chapters || '章节拆解'} 
        done={configStatus.chapters} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('chapters')}
        description={step3.chaptersDesc || '将大纲拆分为具体章节，确定每章重点与场景安排'}
      />
      
      <QuickEntryButton 
        label={step3.draft || '初稿撰写'} 
        done={configStatus.draft} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('draft')}
        description={step3.draftDesc || '创作小说初稿，实现从构思到文本的转化'}
      />

      <div className="mt-8 flex justify-between">
        <button
          className="px-6 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 rounded-full font-medium text-base transition-all"
          onClick={handlePrev}
        >
          {step3.prev || '上一步'}
        </button>
        
        <button
          className="px-8 py-3 bg-gradient-to-r from-indigo-600 to-purple-600 text-white rounded-full disabled:opacity-50 font-bold text-base shadow-lg hover:shadow-xl transform hover:-translate-y-0.5 transition-all"
          disabled={!allDone}
          onClick={handleNext}
        >
          {step3.next || '下一步'}
        </button>
      </div>
    </div>
  );
} 