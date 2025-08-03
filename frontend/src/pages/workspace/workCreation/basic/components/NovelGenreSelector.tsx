import React from 'react';
import { BookOpenIcon } from '@heroicons/react/24/outline';
import GenericSelector, { GenericSelectorOption, GenericSelectorCategory } from './GenericSelector';
import { novelGenres, getGenresByCategory, getAllCategories, genreCategoryLabels, NovelGenre } from '../data/novelGenres';

interface NovelGenreSelectorProps {
  value: string;
  onChange: (genreId: string) => void;
  className?: string;
}

// 将小说类型数据转换为GenericSelector所需的格式
const convertGenresToOptions = (genres: NovelGenre[]): GenericSelectorOption[] => {
  return genres.map(genre => ({
    id: genre.id,
    name: genre.name,
    description: genre.description,
    category: genre.category,
    coreAttraction: genre.coreAttraction,
    traits: genre.traits,
    preferredGenres: genre.targetAudience
  }));
};

// 将分类数据转换为GenericSelector所需的格式
const convertCategoriesToSelector = (): GenericSelectorCategory[] => {
  return [
    { key: 'all', label: '全部分类' },
    ...getAllCategories().map(categoryKey => ({
      key: categoryKey,
      label: genreCategoryLabels[categoryKey as keyof typeof genreCategoryLabels]
    }))
  ];
};

// 根据名称查找小说类型
const getGenreByName = (name: string): NovelGenre | undefined => {
  return novelGenres.find(genre => genre.name === name);
};

const NovelGenreSelector: React.FC<NovelGenreSelectorProps> = ({ value, onChange, className }) => {
  const selectorOptions = convertGenresToOptions(novelGenres);
  const selectorCategories = convertCategoriesToSelector();
  
  return (
    <GenericSelector
      value={value}
      onChange={onChange}
      className={className}
      options={selectorOptions}
      categories={selectorCategories}
      categoryLabels={genreCategoryLabels}
      placeholder="选择小说类型"
      icon={BookOpenIcon}
      getOptionsByCategory={(category: string) => {
        if (category === 'all') return selectorOptions;
        return convertGenresToOptions(getGenresByCategory(category));
      }}
      getOptionById={(id: string) => {
        const genre = novelGenres.find(g => g.id === id);
        return genre ? convertGenresToOptions([genre])[0] : undefined;
      }}
      getOptionByName={(name: string) => {
        const genre = getGenreByName(name);
        return genre ? convertGenresToOptions([genre])[0] : undefined;
      }}
    />
  );
};

export default NovelGenreSelector;