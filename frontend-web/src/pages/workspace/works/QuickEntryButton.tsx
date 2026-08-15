import React from 'react';
import { CheckCircleIcon, ArrowRightCircleIcon } from '@heroicons/react/24/outline';
import { useAtom } from 'jotai';
import { languageAtom, useTranslation } from '@/i18n';
import { useNavigate } from 'react-router-dom';

interface Props {
  label: string;
  done: boolean;
  onClick: () => void;
  onConfigComplete: () => void;
  description?: string;
  configPath?: string;
}

const QuickEntryButton: React.FC<Props> = ({ label, done, onClick, onConfigComplete, description, configPath }) => {
  const [lang] = useAtom(languageAtom);
  const { t } = useTranslation(lang);
  const navigate = useNavigate();
  
  const handleConfigure = () => {
    if (configPath) {
      navigate(configPath);
    } else {
      onClick();
    }
  };
  
  return (
    <div className="flex items-center justify-between bg-white rounded-2xl shadow-sm border border-gray-100 px-5 py-4 mb-4 transition-all group hover:shadow-lg hover:scale-[1.02]">
      <div className="flex items-center flex-1">
        <div className={`w-9 h-9 flex-shrink-0 flex items-center justify-center rounded-full mr-4 transition-all ${done ? 'bg-green-500' : 'bg-indigo-100'}`}>
          {done ? <CheckCircleIcon className="w-6 h-6 text-white" /> : <ArrowRightCircleIcon className="w-6 h-6 text-indigo-500" />}
        </div>
        <div className="flex-1">
          <span className={`text-base font-semibold block ${done ? 'text-gray-400 line-through' : 'text-gray-800'}`}>{label}</span>
          {description && <p className="text-xs text-gray-500 mt-1">{description}</p>}
        </div>
      </div>
      <div className="flex items-center space-x-2 flex-shrink-0 ml-2">
        {done ? (
          <span className="text-green-500 font-semibold">{t('works.createWork.quickEntry.done')}</span>
        ) : (
          <button className="px-4 py-1.5 rounded-full bg-indigo-500 hover:bg-indigo-600 text-white font-bold text-sm transition-all" onClick={handleConfigure}>
            {t('works.createWork.quickEntry.configure')}
          </button>
        )}
        {!done && (
          <button className="text-xs text-gray-400 hover:text-indigo-400" onClick={onConfigComplete}>
            {t('works.createWork.quickEntry.mock')}
          </button>
        )}
      </div>
    </div>
  );
};

export default QuickEntryButton; 