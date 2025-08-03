// 世界元素类型
export interface WorldElement {
  id: string;
  name: string;
  description: string;
  icon: string;
  color: string;
}

// 关键词内容项
export interface KeywordContent {
  keyword: string;
  content: string;
  generatedAt?: string;
}

// 世界观设定分类数据结构 - 支持扩展性
export interface WorldbuildingSettingsData {
  environment?: KeywordContent[];    // 环境设定：地理、气候等
  society?: KeywordContent[];        // 社会结构：政治、文化等  
  rules?: KeywordContent[];          // 规则体系：魔法、法律等
  history?: KeywordContent[];        // 历史背景：事件、人物等
  // 预留扩展字段
  economics?: KeywordContent[];      // 经济体系：贸易、货币等
  religion?: KeywordContent[];       // 宗教信仰：神话、仪式等
  technology?: KeywordContent[];     // 科技水平：发明、工具等
  [key: string]: KeywordContent[] | undefined; // 支持动态扩展
}

// 兼容现有的世界设定类型（用于向下兼容）
export interface WorldSetting {
  environment: string;
  society: string;
  rules: string;
  history: string;
  uniqueFeatures: string[];
  mysteryElements: MysteryElement[];
  // 新增结构化数据字段
  structured_data?: WorldbuildingSettingsData;
}

// 神秘元素类型
export interface MysteryElement {
  id: string;
  title: string;
  category: string;
  description: string;
  revealedToReader: number;
  cluesReleased: number;
  totalClues: number;
  chapters: number[];
  isDisabled: boolean;
  connections: string[];
}

// 神秘元素线索类型
export interface MysteryClue {
  mysteryId: string;
  chapter: number;
  content: string;
  revealed: boolean;
}

// 世界观标签页配置类型
export interface WorldTab {
  id: string;
  name: string;
  icon: React.ComponentType<{ className?: string }>;
  color: 'blue' | 'purple' | 'green' | 'orange' | 'red' | 'indigo';
  description: string;
  placeholder: string;
  tips: string;
}

// AI生成状态类型
export interface GeneratingStates {
  environment: boolean;
  society: boolean;
  rules: boolean;
  history: boolean;
}

// AI生成结果类型（兼容现有格式）
export interface GenerationResults {
  environment: string;
  society: string;
  rules: string;
  history: string;
}

// 新的结构化生成结果类型
export interface StructuredGenerationResults {
  [settingType: string]: {
    [keyword: string]: string;
  };
}

// 世界观设定完整数据结构（后端交互格式）
export interface WorldbuildingPayload {
  environment_setting?: string;           // 兼容旧格式
  social_structure?: string;              // 兼容旧格式  
  rule_system?: string;                   // 兼容旧格式
  historical_background?: string;         // 兼容旧格式
  structured_settings?: WorldbuildingSettingsData; // 新的结构化数据
  worldbuilding_extra?: {
    uniqueFeatures?: string[];
    mysteryElements?: MysteryElement[];
    metadata?: {
      version: string;
      lastUpdated: string;
      totalKeywords: number;
    };
  };
}

// 数据转换工具类型
export interface DataTransformUtils {
  // 将结构化数据转换为显示用的文本格式
  structuredToText: (data: WorldbuildingSettingsData) => Partial<WorldSetting>;
  // 将文本格式转换为结构化数据
  textToStructured: (setting: WorldSetting) => WorldbuildingSettingsData;
  // 提取所有关键词
  extractKeywords: (data: WorldbuildingSettingsData) => string[];
  // 按设定类型分组
  groupBySettingType: (data: WorldbuildingSettingsData) => { [type: string]: KeywordContent[] };
} 