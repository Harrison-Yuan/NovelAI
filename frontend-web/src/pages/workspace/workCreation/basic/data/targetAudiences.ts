import { GenericSelectorOption, GenericSelectorCategory, CategoryLabels } from '../components/GenericSelector';

// 目标读者分类
export const audienceCategories: GenericSelectorCategory[] = [
  { key: 'all', label: '全部' },
  { key: 'motivation', label: '阅读动机' },
  { key: 'demographics', label: '人群特征' },
  { key: 'platform', label: '平台偏好' }
];

// 分类标签映射
export const audienceCategoryLabels: CategoryLabels = {
  'motivation': '阅读动机',
  'demographics': '人群特征',
  'platform': '平台偏好'
};

// 目标读者数据
export const targetAudiences: GenericSelectorOption[] = [
  // 按阅读动机划分
  {
    id: 'pleasure_seeker',
    name: '解压爽感型读者',
    description: '追求快速的情绪释放、即时的满足感、看主角"大杀四方"。他们阅读是为了放松大脑，逃离现实压力。',
    category: 'motivation',
    traits: ['快速释放', '即时满足', '压力逃离'],
    preferredGenres: ['极速爽文', '快节奏爽文'],
    coreAttraction: '占比最大的读者群体，生活节奏快，阅读时间碎片化'
  },
  {
    id: 'escapist',
    name: '幻想代入型读者',
    description: '沉浸在一个新奇、宏大的世界中，体验一种完全不同的人生。他们渴望代入主角，体验主角的成长、冒险和情感。',
    category: 'motivation',
    traits: ['世界沉浸', '角色代入', '成长体验'],
    preferredGenres: ['热血王道', '黑暗深沉', '宏大世界观'],
    coreAttraction: '对世界观设定、力量体系和人物成长有较高要求'
  },
  {
    id: 'strategist',
    name: '智力挑战型读者',
    description: '追求逻辑的快感、精妙的布局、反转的惊喜。他们享受和主角一起"破局"的过程。',
    category: 'motivation',
    traits: ['逻辑思维', '策略布局', '反转惊喜'],
    preferredGenres: ['稳健智斗', '悬疑诡秘'],
    coreAttraction: '对情节的合理性和逻辑性要求极高，讨厌"降智"情节'
  },
  {
    id: 'empath',
    name: '情感共鸣型读者',
    description: '追求细腻的情感体验、人物间的深刻羁绊、温馨治愈的氛围。他们阅读是为了感受爱、温暖和人性的光辉。',
    category: 'motivation',
    traits: ['情感细腻', '人物羁绊', '温馨治愈'],
    preferredGenres: ['种田日常', '轻松幽默', '感情线核心'],
    coreAttraction: '更注重人物塑造和情感互动，对打打杀杀不感兴趣'
  },

  // 按人口特征划分
  {
    id: 'young_male',
    name: '年轻男性读者',
    description: '普遍偏好热血、战斗、升级、争霸、探索宏大世界观。通常是"解压爽感型"和"幻想代入型"的重合。',
    category: 'demographics',
    traits: ['热血战斗', '升级争霸', '世界探索'],
    preferredGenres: ['玄幻', '仙侠', '都市异能', '科幻'],
    coreAttraction: '追求力量成长和世界征服的快感'
  },
  {
    id: 'young_female',
    name: '年轻女性读者',
    description: '普遍偏好情感、恋爱、人物关系、自我成长、细腻的心理描写。通常是"情感共鸣型"的集中体现。',
    category: 'demographics',
    traits: ['情感恋爱', '人物关系', '心理描写'],
    preferredGenres: ['现代言情', '古代言情', '耽美'],
    coreAttraction: '关注情感发展和人物内心世界'
  },
  {
    id: 'mature_audience',
    name: '成熟读者',
    description: '普遍偏好更强的逻辑性、更深刻的主题、更现实的冲突、更复杂的角色。他们可能是任何一种动机的读者，但对作品的"质感"要求更高。',
    category: 'demographics',
    traits: ['逻辑严密', '主题深刻', '现实冲突'],
    preferredGenres: ['稳健智斗', '黑暗深沉', '历史现实'],
    coreAttraction: '对作品质量和深度有更高要求'
  },

  // 按平台特点划分
  {
    id: 'zhihu_readers',
    name: '知乎读者',
    description: '知乎平台的读者群体，偏好有深度、有逻辑的内容，注重知识性和思辨性。',
    category: 'platform',
    traits: ['知识导向', '逻辑思辨', '深度阅读'],
    preferredGenres: ['知识科普', '逻辑推理', '深度分析'],
    coreAttraction: '追求知识获取和思维启发'
  },
  {
    id: 'xiaohongshu_readers',
    name: '小红书读者',
    description: '小红书平台的读者群体，偏好生活化、实用性的内容，注重美学和分享价值。',
    category: 'platform',
    traits: ['生活美学', '实用分享', '视觉导向'],
    preferredGenres: ['生活日常', '美学治愈', '实用指南'],
    coreAttraction: '追求生活品质和美学体验'
  },
  {
    id: 'douyin_readers',
    name: '抖音读者',
    description: '抖音平台的读者群体，偏好短小精悍、节奏明快的内容，注重娱乐性和即时性。',
    category: 'platform',
    traits: ['短小精悍', '节奏明快', '娱乐即时'],
    preferredGenres: ['短篇爽文', '快节奏剧情', '娱乐向'],
    coreAttraction: '追求快速娱乐和即时满足'
  },
  {
    id: 'qidian_readers',
    name: '起点读者',
    description: '起点中文网的读者群体，偏好长篇连载、升级打怪的传统网文模式。',
    category: 'platform',
    traits: ['长篇连载', '升级体系', '传统网文'],
    preferredGenres: ['玄幻修仙', '都市异能', '历史军事'],
    coreAttraction: '追求传统网文的爽感和成长体验'
  },
  {
    id: 'jjwxc_readers',
    name: '晋江文学读者',
    description: '晋江文学城的读者群体，偏好言情、耽美等情感向作品，注重人物关系和情感发展。',
    category: 'platform',
    traits: ['情感向', '人物关系', '细腻描写'],
    preferredGenres: ['言情小说', '耽美作品', '情感治愈'],
    coreAttraction: '追求情感共鸣和人物魅力'
  }
];

// 根据分类获取目标读者
export const getAudiencesByCategory = (category: string): GenericSelectorOption[] => {
  if (category === 'all') {
    return targetAudiences;
  }
  return targetAudiences.filter(audience => audience.category === category);
};

// 根据ID获取目标读者
export const getAudienceById = (id: string): GenericSelectorOption | undefined => {
  return targetAudiences.find(audience => audience.id === id);
};

// 根据名称获取目标读者
export const getAudienceByName = (name: string): GenericSelectorOption | undefined => {
  return targetAudiences.find(audience => audience.name === name);
};

export default {
  targetAudiences,
  audienceCategories,
  audienceCategoryLabels,
  getAudiencesByCategory,
  getAudienceById,
  getAudienceByName
};