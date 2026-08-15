import React from 'react';
import { UserGroupIcon } from '@heroicons/react/24/outline';
import GenericSelector, { GenericSelectorOption, GenericSelectorCategory, CategoryLabels } from '../components/GenericSelector';
import { 
  targetAudiences, 
  audienceCategories,
  audienceCategoryLabels,
  getAudiencesByCategory, 
  getAudienceById, 
  getAudienceByName 
} from '../data/targetAudiences';

interface TargetAudienceSelectorProps {
  value: string; // 目标读者ID（支持名称兼容）
  onChange: (audienceId: string) => void;
  className?: string;
}

const TargetAudienceSelector: React.FC<TargetAudienceSelectorProps> = ({ value, onChange, className }) => {
  return (
    <GenericSelector
      value={value}
      onChange={onChange}
      className={className}
      options={targetAudiences}
      categories={audienceCategories}
      categoryLabels={audienceCategoryLabels}
      placeholder="请选择目标读者群体"
      icon={UserGroupIcon}
      getOptionsByCategory={getAudiencesByCategory}
      getOptionById={getAudienceById}
      getOptionByName={getAudienceByName}
    />
  );
};

export default TargetAudienceSelector;