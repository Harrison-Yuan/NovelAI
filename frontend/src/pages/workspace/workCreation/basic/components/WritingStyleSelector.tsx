import React from 'react';
import { PaintBrushIcon } from '@heroicons/react/24/outline';
import GenericSelector, { GenericSelectorOption, GenericSelectorCategory, CategoryLabels } from './GenericSelector';
import { writingStyles, getStylesByCategory, getAllCategories, styleCategoryLabels, WritingStyle } from '../data/writingStyles';

interface WritingStyleSelectorProps {
  value: string;
  onChange: (styleId: string) => void;
  className?: string;
}

// 转换数据格式适配GenericSelector
const convertStylesToOptions = (styles: WritingStyle[]): GenericSelectorOption[] => {
  return styles.map(style => ({
    id: style.id,
    name: style.name,
    description: style.description,
    category: style.category,
    coreAttraction: style.coreAttraction,
    traits: style.quantParams ? Object.values(style.quantParams) : [],
    quantParams: style.promptFocus,
    promptFocus: style.promptFocus
  }));
};

const convertCategoriesToSelector = (): GenericSelectorCategory[] => {
  return [
    { key: 'all', label: '全部分类' },
    ...getAllCategories().map(categoryKey => ({
      key: categoryKey,
      label: styleCategoryLabels[categoryKey as keyof typeof styleCategoryLabels]
    }))
  ];
};

// 根据名称查找写作风格
const getStyleByName = (name: string): WritingStyle | undefined => {
  return writingStyles.find(style => style.name === name);
};

const WritingStyleSelector: React.FC<WritingStyleSelectorProps> = ({ value, onChange, className }) => {
  const selectorOptions = convertStylesToOptions(writingStyles);
  const selectorCategories = convertCategoriesToSelector();
  
  return (
    <GenericSelector
      value={value}
      onChange={onChange}
      className={className}
      options={selectorOptions}
      categories={selectorCategories}
      categoryLabels={styleCategoryLabels}
      placeholder="请选择写作风格"
      icon={PaintBrushIcon}
      getOptionsByCategory={(category: string) => {
        if (category === 'all') return selectorOptions;
        return convertStylesToOptions(getStylesByCategory(category));
      }}
      getOptionById={(id: string) => {
        const style = writingStyles.find(s => s.id === id);
        return style ? convertStylesToOptions([style])[0] : undefined;
      }}
      getOptionByName={(name: string) => {
        const style = getStyleByName(name);
        return style ? convertStylesToOptions([style])[0] : undefined;
      }}
    />
  );
};

export default WritingStyleSelector;