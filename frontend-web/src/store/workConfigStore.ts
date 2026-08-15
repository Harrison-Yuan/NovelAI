import { atom } from 'jotai';
import { WorldSetting } from '@/pages/workspace/workCreation/worldbuilding/types';

// 作品基本信息类型
export interface WorkBasicInfo {
  workTitle: string;
  selectedGenre: string;
  selectedStyle: string;
  coreSellingPoint?: string;
  targetAudience?: string;
  protagonistArchetype?: string;
  coreTheme?: string;
}

// 世界观配置类型
export interface WorldbuildingConfig {
  worldType: string;
  worldElements: string[];
  completed: boolean;
}

// 大纲配置类型
export interface OutlineConfig {
  selectedStructure: string;
  chapterCount: number;
  targetWordCount: number;
  outlineGenerated: boolean;
}

// 角色配置类型
export interface CharacterConfig {
  mainCharacters: string[];
  completed: boolean;
}

// 完整的作品配置类型
export interface WorkConfiguration {
  basicInfo: WorkBasicInfo;
  worldbuilding: WorldbuildingConfig;
  worldSetting: WorldSetting;
  outline: OutlineConfig;
  characters: CharacterConfig;
  createdAt: string;
  updatedAt: string;
}

// 初始状态
const initialWorkConfig: WorkConfiguration = {
  basicInfo: {
    workTitle: '',
    selectedGenre: '',
    selectedStyle: '',
    coreSellingPoint: '',
    targetAudience: '',
    protagonistArchetype: '',
    coreTheme: ''
  },
  worldbuilding: {
    worldType: '',
    worldElements: [],
    completed: false
  },
  worldSetting: {
    environment: '',
    society: '',
    rules: '',
    history: '',
    uniqueFeatures: [],
    mysteryElements: []
  },
  outline: {
    selectedStructure: '',
    chapterCount: 100,
    targetWordCount: 200000,
    outlineGenerated: false
  },
  characters: {
    mainCharacters: [],
    completed: false
  },
  createdAt: new Date().toISOString(),
  updatedAt: new Date().toISOString()
};

// 全局作品配置状态
export const workConfigAtom = atom<WorkConfiguration>(initialWorkConfig);

// 基本信息原子
export const workBasicInfoAtom = atom(
  (get) => get(workConfigAtom).basicInfo,
  (get, set, newBasicInfo: Partial<WorkBasicInfo>) => {
    const currentConfig = get(workConfigAtom);
    set(workConfigAtom, {
      ...currentConfig,
      basicInfo: { ...currentConfig.basicInfo, ...newBasicInfo },
      updatedAt: new Date().toISOString()
    });
  }
);

// 世界观配置原子
export const worldbuildingConfigAtom = atom(
  (get) => get(workConfigAtom).worldbuilding,
  (get, set, newWorldConfig: Partial<WorldbuildingConfig>) => {
    const currentConfig = get(workConfigAtom);
    set(workConfigAtom, {
      ...currentConfig,
      worldbuilding: { ...currentConfig.worldbuilding, ...newWorldConfig },
      updatedAt: new Date().toISOString()
    });
  }
);

// 世界观设定原子
export const worldSettingAtom = atom(
  (get) => get(workConfigAtom).worldSetting,
  (get, set, newWorldSetting: Partial<WorldSetting>) => {
    const currentConfig = get(workConfigAtom);
    set(workConfigAtom, {
      ...currentConfig,
      worldSetting: { ...currentConfig.worldSetting, ...newWorldSetting },
      updatedAt: new Date().toISOString()
    });
  }
);

// 大纲配置原子
export const outlineConfigAtom = atom(
  (get) => get(workConfigAtom).outline,
  (get, set, newOutlineConfig: Partial<OutlineConfig>) => {
    const currentConfig = get(workConfigAtom);
    set(workConfigAtom, {
      ...currentConfig,
      outline: { ...currentConfig.outline, ...newOutlineConfig },
      updatedAt: new Date().toISOString()
    });
  }
);

// 角色配置原子
export const characterConfigAtom = atom(
  (get) => get(workConfigAtom).characters,
  (get, set, newCharacterConfig: Partial<CharacterConfig>) => {
    const currentConfig = get(workConfigAtom);
    set(workConfigAtom, {
      ...currentConfig,
      characters: { ...currentConfig.characters, ...newCharacterConfig },
      updatedAt: new Date().toISOString()
    });
  }
);

// 派生状态：整体完成度
export const workCompletionAtom = atom((get) => {
  const config = get(workConfigAtom);
  const steps = [
    // 基本信息完成度
    !!(config.basicInfo.workTitle && config.basicInfo.selectedGenre && config.basicInfo.selectedStyle),
    // 世界观完成度
    config.worldbuilding.completed,
    // 大纲完成度
    !!(config.outline.selectedStructure),
    // 角色完成度
    config.characters.completed
  ];
  
  const completedSteps = steps.filter(Boolean).length;
  return {
    completed: completedSteps,
    total: steps.length,
    percentage: (completedSteps / steps.length) * 100,
    isComplete: completedSteps === steps.length
  };
});

// 工具函数：重置配置
export const resetWorkConfigAtom = atom(null, (get, set) => {
  set(workConfigAtom, {
    ...initialWorkConfig,
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString()
  });
});

// 工具函数：将配置转换为API数据格式
export const convertToApiFormat = (config: WorkConfiguration) => {
  return {
    work_name: config.basicInfo.workTitle,
    novel_genre: config.basicInfo.selectedGenre,
    writing_style: config.basicInfo.selectedStyle,
    basic_info_extra: {
      worldType: config.worldbuilding.worldType,
      worldElements: config.worldbuilding.worldElements,
      createdAt: config.createdAt,
      updatedAt: config.updatedAt
    },
    worldbuilding: {
      environment_setting: config.worldSetting.environment,
      social_structure: config.worldSetting.society,
      rule_system: config.worldSetting.rules,
      historical_background: config.worldSetting.history,
      worldbuilding_extra: {
        uniqueFeatures: config.worldSetting.uniqueFeatures,
        mysteryElements: config.worldSetting.mysteryElements
      }
    }
  };
};