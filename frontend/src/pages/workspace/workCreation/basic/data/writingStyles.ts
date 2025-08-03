/**
 * 作品风格数据定义
 * 基于作品风格.md文件的枚举定义
 */

export interface WritingStyle {
  id: string;
  name: string;
  description: string;
  category: string;
  coreAttraction: string;
  quantParams?: {
    conflictCycle?: string;
    coolPointDensity?: string;
    dialogueRatio?: string;
    hookType?: string;
  };
  promptFocus?: string;
}

// 作品风格分类
export const styleCategories = {
  pacing: '节奏驱动型',
  tone: '氛围驱动型'
};

// 分类标签映射
export const styleCategoryLabels = {
  pacing: '节奏驱动型',
  tone: '氛围驱动型'
};

// 作品风格数据
export const writingStyles: WritingStyle[] = [
  // 节奏驱动型风格
  {
    id: 'extreme_fast_paced',
    name: '极速爽文',
    description: '节奏达到极致，冲突和爽点极度密集。几乎每一章都有明确的进展和回报，剧情像过山车一样连续不断，旨在提供最强的即时满足感。',
    category: 'pacing',
    coreAttraction: '不断升级、持续打脸的纯粹快感',
    quantParams: {
      conflictCycle: '1章。冲突在本章内提出并解决',
      coolPointDensity: '极高（平均每1-2章一次）',
      dialogueRatio: '极高（>70%），用以快速推进剧情',
      hookType: '强烈的"行动钩子"'
    }
  },
  {
    id: 'standard_fast_paced',
    name: '快节奏爽文',
    description: '主流网文的标杆风格。剧情推进快，冲突解决周期短，爽点明确，是经过市场验证的最受欢迎的模式。',
    category: 'pacing',
    coreAttraction: '持续的期待与满足，阅读体验流畅无阻',
    quantParams: {
      conflictCycle: '1-3章',
      coolPointDensity: '高（平均每3-5章一次）',
      dialogueRatio: '高（60-70%）',
      hookType: '以"行动钩子"和"悬念钩子"为主'
    }
  },
  {
    id: 'strategic_steady',
    name: '稳健智斗',
    description: '节奏相对沉稳，更注重布局、计谋和逻辑推理。冲突的解决并非依靠绝对的武力，而是精妙的计划。',
    category: 'pacing',
    coreAttraction: '看到主角通过智慧碾压对手的成就感，以及解开复杂谜题的快感',
    quantParams: {
      conflictCycle: '3-5章，需要篇幅来铺垫计谋',
      coolPointDensity: '中等（平均每5-8章一次大的计谋成功）',
      dialogueRatio: '中等，叙事部分会增加用于布局和心理分析',
      hookType: '以"悬念钩子"为主'
    }
  },
  {
    id: 'farming_slice_of_life',
    name: '种田日常',
    description: '节奏舒缓，冲突被极度弱化。重点在于建设、养成、人物间的温馨互动和生活细节的描绘。',
    category: 'pacing',
    coreAttraction: '治愈感、安全感，以及看着事物从无到有、慢慢变好的养成乐趣',
    quantParams: {
      conflictCycle: '极长（>10章），且冲突烈度低',
      coolPointDensity: '低，爽点多为情感进展或建设成就',
      dialogueRatio: '极高（>70%），以生活化的有趣对话为主',
      hookType: '以"情感钩子"为主'
    }
  },

  // 氛围驱动型风格
  {
    id: 'heroic_passionate',
    name: '热血王道',
    description: '强调友情、努力、胜利。语言富有感染力和冲击力，战斗描写宏大，情绪渲染饱满。',
    category: 'tone',
    coreAttraction: '强烈的情感共鸣，点燃读者的热血与激情',
    promptFocus: '强制要求AI在关键情节使用排比、短句等增强气势的修辞；战斗描写必须包含信念和意志的对抗'
  },
  {
    id: 'light_humorous',
    name: '轻松幽默',
    description: '以风趣的语言、机智的对话、吐槽和玩梗为核心。人物性格通常比较跳脱，气氛愉快。',
    category: 'tone',
    coreAttraction: '解压、放松，从有趣的互动和吐槽中获得快乐',
    promptFocus: '要求AI的对话必须包含幽默元素；叙事口吻可以不正经，带有调侃语气'
  },
  {
    id: 'dark_gritty',
    name: '黑暗深沉',
    description: '世界观更残酷、现实，道德界限模糊。语言冷静克制，注重营造压抑、绝望的氛围，深入挖掘人性阴暗面。',
    category: 'tone',
    coreAttraction: '思想的深度、人性的拷问，以及在绝望中寻找微光的挣扎',
    promptFocus: '要求AI侧重环境描写和主角的内心独白；爽点常常伴随着代价和牺牲，并非纯粹的胜利'
  },
  {
    id: 'suspenseful_mysterious',
    name: '悬疑诡秘',
    description: '核心在于制造谜团和紧张感。通过控制信息释放的节奏，引导读者猜测，并在最后揭示真相时带来冲击。',
    category: 'tone',
    coreAttraction: '智力上的挑战和解开谜题后的恍然大悟',
    promptFocus: '严格控制每一章的信息披露量；多使用侧面描写和不可靠叙事；钩子必须是强力的"悬念钩子"'
  }
];

// 根据分类获取作品风格
export const getStylesByCategory = (category: string): WritingStyle[] => {
  return writingStyles.filter(style => style.category === category);
};

// 获取所有分类
export const getAllCategories = (): string[] => {
  return Object.keys(styleCategories);
};

// 获取风格的量化参数描述
export const getQuantParamsDescription = (style: WritingStyle): string[] => {
  if (!style.quantParams) return [];
  
  const params = [];
  if (style.quantParams.conflictCycle) params.push(`冲突周期：${style.quantParams.conflictCycle}`);
  if (style.quantParams.coolPointDensity) params.push(`爽点密度：${style.quantParams.coolPointDensity}`);
  if (style.quantParams.dialogueRatio) params.push(`对话比例：${style.quantParams.dialogueRatio}`);
  if (style.quantParams.hookType) params.push(`钩子类型：${style.quantParams.hookType}`);
  
  return params;
};