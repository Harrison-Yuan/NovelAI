import React from 'react';
import GenericSelector, { GenericSelectorOption } from './GenericSelector';
import { coreSellingPoints, sellingPointCategoryLabels, getAllCategories } from '../data/coreSellingPoints';
import { Search } from 'lucide-react';

interface CoreSellingPointSelectorProps {
  value: string;
  onChange: (sellingPointId: string) => void;
  className?: string;
}

const CoreSellingPointSelector: React.FC<CoreSellingPointSelectorProps> = ({
  value,
  onChange,
  className
}) => {
  const options: GenericSelectorOption[] = coreSellingPoints.map(point => ({
    id: point.id,
    name: point.name,
    description: point.description,
    category: point.category,
    coreAttraction: point.coreAttraction,
    traits: point.examples || [],
    quantParams: ''
  }));

  const categories = getAllCategories().map(key => ({
    key,
    label: sellingPointCategoryLabels[key as keyof typeof sellingPointCategoryLabels] || key
  }));

  const getOptionsByCategory = (category: string) => {
    return options.filter(option => option.category === category);
  };

  const getOptionById = (id: string) => {
    return options.find(option => option.id === id);
  };

  const getOptionByName = (name: string) => {
    return options.find(option => option.name === name);
  };

  return (
    <GenericSelector
      options={options}
      categories={categories}
      value={value}
      onChange={onChange}
      placeholder="选择核心卖点"
      categoryLabels={sellingPointCategoryLabels}
      icon={Search}
      getOptionsByCategory={getOptionsByCategory}
      getOptionById={getOptionById}
      getOptionByName={getOptionByName}
      className={className}
    />
  );
};

export default CoreSellingPointSelector;