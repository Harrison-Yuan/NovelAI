import React from 'react';
import StepBar from './StepBar';
import Step1BasicConfig from './Step1BasicConfig';
import Step2OutlineConfig from './Step2OutlineConfig';
import Step3LogicCheck from './Step3LogicCheck';
import Step4OptionalConfig from './Step4OptionalConfig';
import { useAtom } from 'jotai';
import { currentStepAtom } from './createWorkAtoms';

const CreateWorkPage: React.FC = () => {
  const [currentStep] = useAtom(currentStepAtom);

  const renderStepContent = () => {
    switch (currentStep) {
      case 0:
        return <Step1BasicConfig />;
      case 1:
        return <Step2OutlineConfig />;
      case 2:
        return <Step3LogicCheck />;
      case 3:
        return <Step4OptionalConfig />;
      default:
        return null;
    }
  };

  return (
    <div className="relative min-h-screen bg-gradient-to-br from-indigo-100 via-purple-100 to-gray-100 dark:from-gray-900 dark:via-gray-800 dark:to-gray-900 py-12 px-2 md:px-0 flex flex-col items-center">
      <div className="w-full max-w-3xl mx-auto">
        <div className="flex flex-col items-center mb-8">
          <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight text-gray-900 dark:text-white drop-shadow-lg mb-2">创建新作品</h1>
          <p className="text-base md:text-lg text-gray-500 dark:text-gray-300 font-medium mb-2">AI赋能 · 灵感涌现 · 创作无界</p>
          <div className="w-24 h-1 bg-gradient-to-r from-indigo-400 via-purple-400 to-indigo-600 rounded-full mb-2" />
        </div>
        <div className="bg-white/90 dark:bg-gray-800/90 rounded-2xl shadow-2xl p-8 border border-gray-200 dark:border-gray-700 backdrop-blur-md">
          <StepBar />
          <div className="mt-8">
            {renderStepContent()}
          </div>
        </div>
      </div>
    </div>
  );
};

export default CreateWorkPage;