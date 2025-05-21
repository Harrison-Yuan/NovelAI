import { useAtom } from 'jotai';
import { step4ConfigAtom, stepStatusAtom, currentStepAtom } from './createWorkAtoms';
import QuickEntryButton from './QuickEntryButton';
import { languageAtom, useTranslation } from '@/i18n';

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

  return (
    <div>
      <h2 className="text-2xl font-bold mb-2">{step4.title || '优化阶段'}</h2>
      <p className="text-gray-500 dark:text-gray-400 mb-6">{step4.subtitle || '完善细节，提升文学品质'}</p>
      
      <QuickEntryButton 
        label={step4.logic || '逻辑校验'} 
        done={configStatus.logic} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('logic')}
        description={step4.logicDesc || '检查故事内部逻辑，确保情节、人物行为连贯一致'}
        configPath="/workspace/works/create/inspiration"
      />
      
      <QuickEntryButton 
        label={step4.style || '文学性打磨'} 
        done={configStatus.style} 
        onClick={() => {}} 
        onConfigComplete={() => handleConfigComplete('style')}
        description={step4.styleDesc || '提升文本表达质量，增强文学性和艺术感染力'}
        configPath="/workspace/works/create/genre"
      />

      <div className="mt-8 flex justify-between">
        <button
          className="px-6 py-2 bg-gray-200 hover:bg-gray-300 text-gray-700 rounded-full font-medium text-base transition-all"
          onClick={handlePrev}
        >
          {step4.prev || '上一步'}
        </button>
        
        <button
          className="px-8 py-3 bg-gradient-to-r from-emerald-500 to-teal-600 text-white rounded-full disabled:opacity-50 font-bold text-base shadow-lg hover:shadow-xl transform hover:-translate-y-0.5 transition-all"
          disabled={!allDone}
          onClick={handleFinish}
        >
          {step4.finish || '完成创建'}
        </button>
      </div>
    </div>
  );
} 