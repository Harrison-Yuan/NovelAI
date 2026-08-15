/**
 * 小说类型数据定义
 * 基于labelMapping.ts中的GENRE_MAPPING扩展
 */

export interface NovelGenre {
  id: string;
  name: string;
  description: string;
  category: string;
  coreAttraction: string;
  traits: string[];
  targetAudience?: string[];
}

// 小说类型分类
export const genreCategories = {
  fantasy: '奇幻玄幻',
  romance: '情感言情',
  innovation: '创新融合',
  professional: '专业技能',
  other: '其他类型'
};

// 分类标签映射
export const genreCategoryLabels = {
  fantasy: '奇幻玄幻',
  romance: '情感言情',
  innovation: '创新融合',
  professional: '专业技能',
  other: '其他类型'
};

// 小说类型数据
export const novelGenres: NovelGenre[] = [
  // 奇幻玄幻类
  {
    id: 'eastern_fantasy',
    name: '东方玄幻',
    description: '以东方文化为背景的玄幻小说，包含修仙、武侠、神话等元素，强调个人修炼和境界提升。',
    category: 'fantasy',
    coreAttraction: '修炼升级的成长快感和东方文化的深厚底蕴',
    traits: ['修炼体系', '境界划分', '东方文化'],
    targetAudience: ['年轻男性读者', '幻想代入型读者']
  },
  {
    id: 'high_martial',
    name: '高武世界',
    description: '武力值极高的世界设定，个人武力可以对抗军队甚至改变世界格局，强调武道修炼。',
    category: 'fantasy',
    coreAttraction: '个人武力的极致展现和武道修炼的魅力',
    traits: ['高武力值', '武道修炼', '个人英雄主义'],
    targetAudience: ['年轻男性读者', '解压爽感型读者']
  },
  {
    id: 'alternate_world',
    name: '异世大陆',
    description: '完全架空的异世界背景，通常包含魔法、斗气、魔兽等西式奇幻元素。',
    category: 'fantasy',
    coreAttraction: '异世界的新奇体验和魔法体系的想象力',
    traits: ['异世界', '魔法体系', '西式奇幻'],
    targetAudience: ['幻想代入型读者', '年轻男性读者']
  },
  {
    id: 'classical_xianxia',
    name: '古典仙侠',
    description: '传统仙侠小说，强调仙道修炼、飞升成仙，注重道德品格和侠义精神。',
    category: 'fantasy',
    coreAttraction: '仙道修炼的超脱感和侠义精神的情怀',
    traits: ['仙道修炼', '侠义精神', '飞升成仙'],
    targetAudience: ['成熟读者', '情感共鸣型读者']
  },
  {
    id: 'cultivation',
    name: '修真文明',
    description: '以修真为核心的文明体系，强调通过修炼达到超凡境界，探索宇宙真理。',
    category: 'fantasy',
    coreAttraction: '修真体系的完整性和探索宇宙真理的宏大感',
    traits: ['修真体系', '宇宙真理', '超凡境界'],
    targetAudience: ['智力挑战型读者', '幻想代入型读者']
  },
  {
    id: 'western_fantasy',
    name: '西幻',
    description: '西方奇幻背景，包含魔法师、骑士、龙族等经典元素，注重冒险和探索。',
    category: 'fantasy',
    coreAttraction: '西方奇幻的经典魅力和冒险探索的刺激感',
    traits: ['西方奇幻', '魔法师', '冒险探索'],
    targetAudience: ['幻想代入型读者', '年轻读者']
  },
  {
    id: 'cyberpunk',
    name: '赛博朋克',
    description: '未来科技与人文关怀结合，探讨科技发展对人性的影响，通常带有反乌托邦色彩。',
    category: 'fantasy',
    coreAttraction: '科技与人性的深度思考和未来世界的想象',
    traits: ['未来科技', '人性思考', '反乌托邦'],
    targetAudience: ['智力挑战型读者', '成熟读者']
  },
  {
    id: 'apocalypse',
    name: '末世危机',
    description: '末日背景下的生存故事，强调在极端环境中的人性考验和生存智慧。',
    category: 'fantasy',
    coreAttraction: '极限生存的紧张刺激和人性在危机中的真实展现',
    traits: ['末日生存', '人性考验', '极限环境'],
    targetAudience: ['解压爽感型读者', '智力挑战型读者']
  },

  // 情感言情类
  {
    id: 'ancient_romance',
    name: '古言',
    description: '古代背景的言情小说，通常包含宫廷、江湖、商贾等设定，注重情感发展和人物关系。',
    category: 'romance',
    coreAttraction: '古代背景的浪漫情怀和细腻的情感描写',
    traits: ['古代背景', '情感发展', '人物关系'],
    targetAudience: ['年轻女性读者', '情感共鸣型读者']
  },
  {
    id: 'modern_romance',
    name: '现言',
    description: '现代背景的言情小说，贴近现实生活，关注都市情感和职场生活。',
    category: 'romance',
    coreAttraction: '现实生活的代入感和都市情感的共鸣',
    traits: ['现代背景', '都市情感', '职场生活'],
    targetAudience: ['年轻女性读者', '情感共鸣型读者']
  },
  {
    id: 'bl_pure_love',
    name: '耽美/纯爱',
    description: '男性之间的情感故事，注重情感的纯真和深度，强调精神层面的连接。',
    category: 'romance',
    coreAttraction: '纯真情感的美好和精神层面的深度连接',
    traits: ['男性情感', '纯真美好', '精神连接'],
    targetAudience: ['特定读者群体', '情感共鸣型读者']
  },
  {
    id: 'farming',
    name: '种田文',
    description: '以农业生产、家庭建设为主线的温馨故事，强调生活的美好和劳动的价值。',
    category: 'romance',
    coreAttraction: '生活的温馨美好和劳动创造的成就感',
    traits: ['农业生产', '家庭建设', '温馨生活'],
    targetAudience: ['情感共鸣型读者', '成熟读者']
  },

  // 创新融合类
  {
    id: 'system_flow',
    name: '系统流',
    description: '主角获得系统辅助，通过完成任务、签到等方式获得奖励和成长。',
    category: 'innovation',
    coreAttraction: '系统辅助的便利感和明确的成长路径',
    traits: ['系统辅助', '任务奖励', '成长路径'],
    targetAudience: ['解压爽感型读者', '年轻男性读者']
  },
  {
    id: 'infinite_flow',
    name: '无限流',
    description: '主角在不同的世界或副本中冒险，每个世界都有独特的规则和挑战。',
    category: 'innovation',
    coreAttraction: '多元世界的新奇体验和不断变化的挑战',
    traits: ['多元世界', '副本冒险', '规则挑战'],
    targetAudience: ['幻想代入型读者', '智力挑战型读者']
  },
  {
    id: 'quick_transmigration',
    name: '快穿',
    description: '主角快速穿越不同世界完成任务，通常有明确的任务目标和奖惩机制。',
    category: 'innovation',
    coreAttraction: '快节奏的世界切换和任务完成的成就感',
    traits: ['快速穿越', '任务目标', '世界切换'],
    targetAudience: ['解压爽感型读者', '年轻女性读者']
  },
  {
    id: 'rebirth',
    name: '重生',
    description: '主角重新回到过去，利用未来的记忆改变命运，弥补遗憾。',
    category: 'innovation',
    coreAttraction: '重新来过的机会和改变命运的掌控感',
    traits: ['重新开始', '改变命运', '弥补遗憾'],
    targetAudience: ['情感共鸣型读者', '解压爽感型读者']
  },

  // 专业技能类
  {
    id: 'medical',
    name: '医疗',
    description: '以医疗行业为背景，展现医者仁心和医术精湛，关注生命健康话题。',
    category: 'professional',
    coreAttraction: '医者仁心的崇高感和救死扶伤的成就感',
    traits: ['医疗行业', '医者仁心', '生命健康'],
    targetAudience: ['成熟读者', '专业人士']
  },
  {
    id: 'military',
    name: '军事',
    description: '军事题材小说，展现军人风采和战争智慧，强调爱国主义和英雄主义。',
    category: 'professional',
    coreAttraction: '军人风采的崇高感和战争智慧的震撼力',
    traits: ['军事题材', '军人风采', '爱国主义'],
    targetAudience: ['年轻男性读者', '成熟读者']
  },
  {
    id: 'sports',
    name: '体育竞技',
    description: '体育竞技类小说，展现运动员的拼搏精神和竞技魅力。',
    category: 'professional',
    coreAttraction: '竞技体育的激情和拼搏精神的感染力',
    traits: ['体育竞技', '拼搏精神', '竞技魅力'],
    targetAudience: ['年轻读者', '体育爱好者']
  },
  {
    id: 'gaming',
    name: '电竞游戏',
    description: '电子竞技和游戏题材，展现电竞选手的职业生涯和游戏世界的精彩。',
    category: 'professional',
    coreAttraction: '电竞竞技的刺激感和游戏世界的沉浸感',
    traits: ['电子竞技', '游戏世界', '职业选手'],
    targetAudience: ['年轻读者', '游戏爱好者']
  },

  // 其他类型
  {
    id: 'slice_of_life',
    name: '治愈日常',
    description: '日常生活的温馨故事，没有激烈冲突，注重生活细节和情感治愈。',
    category: 'other',
    coreAttraction: '生活的温馨美好和情感的治愈力量',
    traits: ['日常生活', '温馨治愈', '生活细节'],
    targetAudience: ['情感共鸣型读者', '需要治愈的读者']
  },
  {
    id: 'entertainment',
    name: '娱乐圈',
    description: '娱乐圈背景的故事，展现明星生活和娱乐产业的光鲜与复杂。',
    category: 'other',
    coreAttraction: '明星生活的光鲜感和娱乐圈的复杂人性',
    traits: ['娱乐圈', '明星生活', '复杂人性'],
    targetAudience: ['年轻读者', '娱乐爱好者']
  },
  {
    id: 'office_romance',
    name: '职场',
    description: '职场背景的故事，展现职场生活的酸甜苦辣和职业发展的挑战。',
    category: 'other',
    coreAttraction: '职场生活的真实感和职业成长的成就感',
    traits: ['职场生活', '职业发展', '工作挑战'],
    targetAudience: ['成熟读者', '职场人士']
  }
];

// 根据分类获取小说类型
export const getGenresByCategory = (category: string): NovelGenre[] => {
  return novelGenres.filter(genre => genre.category === category);
};

// 获取所有分类
export const getAllCategories = (): string[] => {
  return Object.keys(genreCategories);
};