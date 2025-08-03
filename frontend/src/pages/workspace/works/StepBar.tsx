import { useAtom } from 'jotai';
import { currentStepAtom, stepStatusAtom } from './createWorkAtoms';
import { CheckCircleIcon } from '@heroicons/react/24/solid';
import { languageAtom, useTranslation } from '@/i18n';

const StepBar: React.FC = () => {
  const [currentStep] = useAtom(currentStepAtom);
  const [stepStatus] = useAtom(stepStatusAtom);
  const [lang] = useAtom(languageAtom);
  const { t } = useTranslation(lang);
  
  // 获取步骤栏翻译
  const steps = t('works.createWork.stepBar');

  return (
    <div className="flex items-center justify-center w-full mb-2">
      {steps.map((step, idx) => (
        <div key={step.label} className="flex items-center group">
          <div
            className={`relative w-11 h-11 flex items-center justify-center rounded-full border-2 transition-all duration-200
              ${idx === currentStep
                ? 'bg-gradient-to-br from-indigo-500 to-blue-500 border-indigo-500 shadow-lg scale-105'
                : stepStatus[idx]
                ? 'bg-gradient-to-br from-green-400 to-green-600 border-green-500 text-white shadow'
                : 'bg-gray-100 border-gray-200 text-gray-400'}
            `}
          >
            {stepStatus[idx] ? (
              <CheckCircleIcon className="w-7 h-7 text-white" />
            ) : (
              <span className={`font-bold text-lg ${idx === currentStep ? 'text-white' : 'text-gray-500'}`}>{idx + 1}</span>
            )}
          </div>
          <div className="flex flex-col items-start ml-3 mr-6">
            <span className={`text-base font-semibold ${idx === currentStep ? 'text-indigo-700' : 'text-gray-700'}`}>{step.label}</span>
            <span className="text-xs text-gray-400">{step.sub}</span>
          </div>
          {idx < steps.length - 1 && (
            <div className="w-8 h-0.5 bg-gray-200 rounded-full mx-1 group-hover:scale-x-105 transition-transform" />
          )}
        </div>
      ))}
    </div>
  );
};

export default StepBar; 