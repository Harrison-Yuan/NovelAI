// 世界元素类型
export interface WorldElement {
  id: string;
  name: string;
  description: string;
  icon: string;
  color: string;
}

// 世界设定类型
export interface WorldSetting {
  environment: string;
  society: string;
  rules: string;
  history: string;
  uniqueFeatures: string[];
  mysteryElements: MysteryElement[];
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
  color: 'blue' | 'purple' | 'green' | 'orange';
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

// AI生成结果类型
export interface GenerationResults {
  environment: string;
  society: string;
  rules: string;
  history: string;
} 