// 小说类型定义
export interface Genre {
  id: string;
  name: string;
  description: string;
  icon: string;
  color: string;
  category: string;
}

// 46种网文小说类型 - 按新分类体系组织
export const genres: Genre[] = [
  // 一、基础大类（12种）
  { id: 'eastern_fantasy', name: '东方玄幻', description: '以中国传统文化为根基的幻想世界（如《斗破苍穹》）', icon: '🔮', color: 'purple', category: '基础大类' },
  { id: 'high_martial', name: '高武世界', description: '武力体系高度发达的现实或异世背景（如《全球高武》）', icon: '⚔️', color: 'red', category: '基础大类' },
  { id: 'alternate_world', name: '异世大陆', description: '主角穿越/重生至架空大陆（如《完美世界》）', icon: '🌍', color: 'green', category: '基础大类' },
  { id: 'classical_xianxia', name: '古典仙侠', description: '传统道家修炼与侠义精神融合（如《诛仙》）', icon: '⚡', color: 'blue', category: '基础大类' },
  { id: 'cultivation', name: '修真文明', description: '系统化修仙等级与宗门争斗（如《凡人修仙传》）', icon: '🧙', color: 'indigo', category: '基础大类' },
  { id: 'primordial', name: '洪荒流', description: '重构上古神话体系（如《佛本是道》）', icon: '🐉', color: 'amber', category: '基础大类' },
  { id: 'western_fantasy', name: '西幻', description: '西方魔法与种族设定（如《诡秘之主》）', icon: '🏰', color: 'violet', category: '基础大类' },
  { id: 'cyberpunk', name: '赛博朋克', description: '高科技与低生活的反乌托邦（如《夜的命名术》）', icon: '💾', color: 'cyan', category: '基础大类' },
  { id: 'stellar_civilization', name: '星际文明', description: '宇宙殖民与星际战争（如《吞噬星空》）', icon: '🚀', color: 'blue', category: '基础大类' },
  { id: 'apocalypse', name: '末世危机', description: '灾变后生存与人性考验（如《我在末世有套房》）', icon: '💀', color: 'gray', category: '基础大类' },
  { id: 'alternate_history', name: '架空历史', description: '重构历史事件与王朝（如《庆余年》）', icon: '📜', color: 'amber', category: '基础大类' },
  { id: 'qing_rebellion', name: '穿清造反', description: '清朝背景的逆袭叙事（如《铁血残明》）', icon: '⚔️', color: 'red', category: '基础大类' },

  // 二、情感向类型（12种）
  { id: 'ancient_romance', name: '古言', description: '古代背景的爱情与权谋（如《知否？知否？》）', icon: '🌸', color: 'pink', category: '情感向类型' },
  { id: 'modern_romance', name: '现言', description: '现代都市情感纠葛（如《何以笙箫默》）', icon: '💕', color: 'pink', category: '情感向类型' },
  { id: 'masochistic_love', name: '虐恋', description: '情感压抑与悲剧性结局（如《东宫》）', icon: '💔', color: 'gray', category: '情感向类型' },
  { id: 'bl_pure_love', name: '耽美/纯爱', description: '男性同性情感叙事（如《撒野》）', icon: '🌈', color: 'rainbow', category: '情感向类型' },
  { id: 'female_supremacy', name: '女尊', description: '女性主导的社会结构（如《女帝直播攻略》）', icon: '👑', color: 'gold', category: '情感向类型' },
  { id: 'house_fight', name: '宅斗', description: '家族内院权术争斗（如《庶女攻略》）', icon: '🏮', color: 'red', category: '情感向类型' },
  { id: 'palace_intrigue', name: '宫斗', description: '后宫权谋与生存（如《甄嬛传》）', icon: '👸', color: 'purple', category: '情感向类型' },
  { id: 'farming', name: '种田文', description: '田园生活与慢节奏成长（如《重生小地主》）', icon: '🌾', color: 'green', category: '情感向类型' },
  { id: 'no_cp', name: '无CP', description: '淡化爱情线，专注事业或成长（2023年女频TOP3标签）', icon: '💼', color: 'blue', category: '情感向类型' },
  { id: 'all_on_table', name: '全员上桌', description: '群像刻画与配角深度开发（起点热度TOP1标签）', icon: '👥', color: 'teal', category: '情感向类型' },
  { id: 'high_iq', name: '智商在线', description: '逻辑严谨、反派不降智（起点热度TOP3标签）', icon: '🧠', color: 'indigo', category: '情感向类型' },
  { id: 'healing', name: '治愈系', description: '温暖情感与心理疗愈（如《撒野》）', icon: '🌻', color: 'yellow', category: '情感向类型' },

  // 三、创新融合类型（22种）
  // 系统设定类
  { id: 'system_flow', name: '系统流', description: '外挂辅助主角成长（如《深空彼岸》）', icon: '📱', color: 'blue', category: '创新融合类型' },
  { id: 'check_in_flow', name: '签到流', description: '每日打卡获得奖励（如《开局签到荒古圣体》）', icon: '✅', color: 'green', category: '创新融合类型' },
  { id: 'complain_meme', name: '吐槽玩梗', description: '幽默解构与网络梗融合（如《修真聊天群》）', icon: '😂', color: 'yellow', category: '创新融合类型' },
  { id: 'ai_cheat', name: 'AI金手指', description: 'AI技术介入剧情推进（2023年新趋势）', icon: '🤖', color: 'cyan', category: '创新融合类型' },
  
  // 世界观创新类
  { id: 'infinite_flow', name: '无限流', description: '多副本生存挑战（如《无限恐怖》）', icon: '♾️', color: 'purple', category: '创新融合类型' },
  { id: 'multiverse_travel', name: '诸天穿梭', description: '跨位面冒险（如《诸界末日在线》）', icon: '🌌', color: 'indigo', category: '创新融合类型' },
  { id: 'rule_ghost_story', name: '规则怪谈', description: '诡异规则下的生存游戏（如《动物园规则怪谈》）', icon: '👻', color: 'gray', category: '创新融合类型' },
  { id: 'behind_scenes', name: '幕后流', description: '隐藏身份操控世界（如《饲养全人类》）', icon: '🎭', color: 'dark', category: '创新融合类型' },
  { id: 'spiritual_revival', name: '灵气复苏', description: '现代世界觉醒超自然力量（如《神话纪元》）', icon: '✨', color: 'purple', category: '创新融合类型' },
  { id: 'misunderstanding_flow', name: '迪化流', description: '配角脑补主角无敌（如《平平无奇大师兄》）', icon: '🤔', color: 'orange', category: '创新融合类型' },
  
  // 题材杂交类
  { id: 'scifi_cultivation', name: '科幻修仙', description: '科技与修真体系融合（如《泰坦无人声》）', icon: '🛸', color: 'cyan', category: '创新融合类型' },
  { id: 'historical_fantasy', name: '历史玄幻', description: '历史事件叠加超能力（如《大奉打更人》）', icon: '📚', color: 'amber', category: '创新融合类型' },
  { id: 'cthulhu_wuxia', name: '克系武侠', description: '克苏鲁+武侠元素（如《地煞七十二变》）', icon: '🐙', color: 'dark', category: '创新融合类型' },
  { id: 'cyber_cultivation', name: '赛博修仙', description: '未来科技修真（如《从红月开始》）', icon: '💻', color: 'cyan', category: '创新融合类型' },
  { id: 'intangible_heritage', name: '非遗文', description: '传统文化技艺叙事（如《泼刀行》）', icon: '🎨', color: 'red', category: '创新融合类型' },
  { id: 'exam_officialdom', name: '考研/考公文', description: '现实压力投射到异世界（如《基建升仙，从地府考编开始》）', icon: '📖', color: 'blue', category: '创新融合类型' },
  
  // 叙事实验类
  { id: 'zuowang_dao', name: '坐忘道', description: '荒诞解压与反逻辑（源自《道诡异仙》）', icon: '🌀', color: 'purple', category: '创新融合类型' },
  { id: 'fourth_disaster', name: '第四天灾', description: '玩家介入异世界（如《这游戏也太真实了》）', icon: '🎮', color: 'green', category: '创新融合类型' },
  { id: 'anti_routine', name: '反套路', description: '颠覆传统爽文模式（如《万古最强宗》）', icon: '🔄', color: 'orange', category: '创新融合类型' },
  { id: 'light_novel', name: '轻小说', description: '日式风格+轻松叙事（如《刀剑神域》）', icon: '🎌', color: 'pink', category: '创新融合类型' },
  { id: 'short_episodic', name: '短篇单元剧', description: '知乎盐选"故事"、豆瓣"小说"形态', icon: '📺', color: 'teal', category: '创新融合类型' },
  { id: 'ceo_global', name: '霸总全球化', description: '跨国文化输出的言情模式（2023出海关键词）', icon: '🌏', color: 'gold', category: '创新融合类型' }
];

// 按新分类体系分组
export const genreCategories = [
  { id: 'basic', name: '基础大类', color: 'blue', description: '传统网文的基础类型（12种）', emoji: '📚' },
  { id: 'emotional', name: '情感向类型', color: 'pink', description: '以情感为核心的类型（12种）', emoji: '💖' },
  { id: 'innovative', name: '创新融合类型', color: 'purple', description: '新兴与融合的类型（22种）', emoji: '🚀' }
];

// 获取指定分类的类型
export const getGenresByCategory = (categoryId: string): Genre[] => {
  const categoryMap: { [key: string]: string } = {
    basic: '基础大类',
    emotional: '情感向类型',
    innovative: '创新融合类型'
  };
  
  return genres.filter(genre => genre.category === categoryMap[categoryId]);
};

// 根据ID获取类型信息
export const getGenreById = (genreId: string): Genre | undefined => {
  return genres.find(genre => genre.id === genreId);
}; 