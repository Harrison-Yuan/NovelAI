// 叙事结构数据定义
export interface NarrativeStructure {
  id: string;
  name: string;
  category: string;
  description: string;
  composition: string;
  webNovelApplication: string;
  caseSample?: string;
  techniques?: string;
  riskControl?: string;
  icon: string;
  color: string;
}

// 叙事结构分类
export interface StructureCategory {
  id: string;
  name: string;
  description: string;
  emoji: string;
  color: string;
  count: number;
}

// 叙事结构分类定义
export const structureCategories: StructureCategory[] = [
  {
    id: 'basic',
    name: '基础情节结构',
    description: '经典的线性叙事模式，适合新手作者',
    emoji: '📚',
    color: 'blue',
    count: 2
  },
  {
    id: 'multiline',
    name: '多线复合结构',
    description: '多条线索交织，增加故事复杂度',
    emoji: '🕸️',
    color: 'purple',
    count: 2
  },
  {
    id: 'innovative',
    name: '创新叙事形态',
    description: '突破传统模式，展现独特创意',
    emoji: '🌀',
    color: 'green',
    count: 3
  }
];

// 叙事结构数据
export const narrativeStructures: NarrativeStructure[] = [
  // 基础情节结构
  {
    id: 'three-act',
    name: '三幕式结构',
    category: '基础情节结构',
    description: '经典的戏剧结构，适合大部分故事类型',
    composition: '开端（设悬+建世界）、中段（冲突升级+支线）、结局（高潮+收梗）',
    webNovelApplication: '开头：快速立主角+金手指（如《斗破苍穹》开篇"斗之力三段"羞辱）；中段：副本串联（如《轮回乐园》衍生世界任务链）；结尾：高潮战+阶段收束（如宗门大比后地图切换）',
    icon: '🎭',
    color: 'blue'
  },
  {
    id: 'linear-progression',
    name: '单线进阶型',
    category: '基础情节结构',
    description: '线性推进"打怪→升级→换地图"模式',
    composition: '清晰呈现战力成长轨迹，节奏统一稳定',
    webNovelApplication: '《武炼巅峰》全程保持节奏统一，靠"阶段性BOSS战"（每30章越阶战斗）维持张力',
    icon: '📈',
    color: 'blue'
  },

  // 多线复合结构
  {
    id: 'dual-line',
    name: '复线型结构',
    category: '多线复合结构',
    description: '明暗双线交织，深化主题内涵',
    composition: '主线明确推进，暗线隐含深意，两线在关键节点汇合',
    webNovelApplication: '主剧情线+系统任务线（如《我有一座恐怖屋》的恐怖屋经营与AI任务）',
    caseSample: '如《药》中华家求药（明线）与夏瑜就义（暗线），深化主题',
    icon: '🔀',
    color: 'purple'
  },
  {
    id: 'web-structure',
    name: '蛛网型结构',
    category: '多线复合结构',
    description: '多势力交织，≥3条线索并行发展',
    composition: '多条线索同时展开，在关键节点产生交集',
    webNovelApplication: '《诡秘之主》22条神之途径的权谋博弈',
    riskControl: '需"时代锚点"防散乱（如《庆余年》以"神庙秘密"收束权谋线）',
    icon: '🕸️',
    color: 'purple'
  },

  // 创新叙事形态
  {
    id: 'modular',
    name: '单元模块化',
    category: '创新叙事形态',
    description: '副本式结构，独立小世界闭环叙事',
    composition: '每个单元相对独立，可切换不同叙事风格',
    webNovelApplication: '《无限恐怖》电影副本模式',
    techniques: '每个副本切换叙事风格（科幻→古风→悬疑）防疲劳',
    icon: '🎯',
    color: 'green'
  },
  {
    id: 'stream-consciousness',
    name: '辐射型（意识流）',
    category: '创新叙事形态',
    description: '以核心意象触发联想展开',
    composition: '从中心意象向外辐射，形成多重联想层次',
    webNovelApplication: '心理创伤回溯（如《道诡异仙》用"坐忘道"符号串联精神困境）',
    caseSample: '如《墙上的斑点》由斑点发散哲学思考',
    icon: '🌀',
    color: 'green'
  },
  {
    id: 'twist-ending',
    name: '突转式（欧·亨利式）',
    category: '创新叙事形态',
    description: '结尾颠覆预期但伏笔早埋',
    composition: '前期铺垫→读者预期→反转揭示→重新理解',
    webNovelApplication: '系统背叛反转（如《穿进赛博游戏》主角发现自身是AI实验体）',
    caseSample: '如《麦琪的礼物》双向牺牲礼物失效',
    icon: '🔄',
    color: 'green'
  }
];

// 工具函数
export const getStructureById = (id: string): NarrativeStructure | undefined => {
  return narrativeStructures.find(structure => structure.id === id);
};

export const getStructuresByCategory = (categoryId: string): NarrativeStructure[] => {
  const category = structureCategories.find(cat => cat.id === categoryId);
  if (!category) return [];
  
  return narrativeStructures.filter(structure => structure.category === category.name);
};

export const getCategoryById = (id: string): StructureCategory | undefined => {
  return structureCategories.find(cat => cat.id === id);
}; 