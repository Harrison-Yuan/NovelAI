/**
 * 通用标签映射工具
 * 将配置文件中的ID映射为对应的中文显示名称
 * 用于提示词生成、界面显示等场景
 */

// 小说类型映射表
const GENRE_MAPPING: { [key: string]: string } = {
  // 基础大类
  'eastern_fantasy': '东方玄幻',
  'high_martial': '高武世界',
  'alternate_world': '异世大陆',
  'classical_xianxia': '古典仙侠',
  'cultivation': '修真文明',
  'primordial': '洪荒流',
  'western_fantasy': '西幻',
  'cyberpunk': '赛博朋克',
  'stellar_civilization': '星际文明',
  'apocalypse': '末世危机',
  'alternate_history': '架空历史',
  'qing_rebellion': '穿清造反',
  
  // 情感向类型
  'ancient_romance': '古言',
  'modern_romance': '现言',
  'masochistic_love': '虐恋',
  'bl_pure_love': '耽美/纯爱',
  'female_supremacy': '女尊',
  'house_fight': '宅斗',
  'palace_intrigue': '宫斗',
  'farming': '种田文',
  'no_cp': '无CP',
  'all_on_table': '全员上桌',
  'high_iq': '智商在线',
  'healing': '治愈系',
  
  // 创新融合类型 - 系统设定类
  'system_flow': '系统流',
  'check_in_flow': '签到流',
  'complain_meme': '吐槽玩梗',
  'ai_cheat': 'AI金手指',
  
  // 创新融合类型 - 世界观创新类
  'infinite_flow': '无限流',
  'multiverse_travel': '诸天穿梭',
  'rule_ghost_story': '规则怪谈',
  'behind_scenes': '幕后流',
  'spiritual_revival': '灵气复苏',
  'misunderstanding_flow': '迪化流',
  
  // 创新融合类型 - 题材杂交类
  'scifi_cultivation': '科幻修仙',
  'historical_fantasy': '历史玄幻',
  'cthulhu_wuxia': '克系武侠',
  'cyber_cultivation': '赛博修仙',
  'intangible_heritage': '非遗文',
  'exam_officialdom': '考研/考公文',
  
  // 创新融合类型 - 叙事实验类
  'zuowang_dao': '坐忘道',
  'fourth_disaster': '第四天灾',
  'anti_routine': '反套路',
  'light_novel': '轻小说',
  'short_episodic': '短篇单元剧',
  'ceo_global': '霸总全球化',
  
  // 专业技能类型
  'medical': '医疗',
  'military': '军事',
  'sports': '体育竞技',
  'gaming': '电竞游戏',
  'finance': '商战金融',
  'archaeology': '考古探险',
  'legal': '律政悬疑',
  'education': '校园教育',
  'technology': '科技创新',
  'cooking': '美食烹饪',
  'design': '设计艺术',
  'music': '音乐艺术',
  
  // 其他常见类型
  'slice_of_life': '治愈日常',
  'office_romance': '职场',
  'entertainment': '娱乐圈',
  'quick_transmigration': '快穿',
  'rebirth': '重生',
  'transmigration': '穿越',
  'interstellar': '星际',
  'mecha': '机甲',
  'beast_world': '兽世',
  'abo': 'ABO',
  'apocalypse_survival': '末世求生',
  'base_building': '种田基建',
  '其他': '其他类型'
};

// 写作风格映射表
const STYLE_MAPPING: { [key: string]: string } = {
  // 基本配置页面实际使用的写作风格ID
  // 节奏驱动型风格
  'extreme_fast_paced': '极速爽文',
  'standard_fast_paced': '快节奏爽文',
  'strategic_steady': '稳健智斗',
  'farming_slice_of_life': '种田日常',
  
  // 氛围驱动型风格
  'heroic_passionate': '热血王道',
  'light_humorous': '轻松幽默',
  'dark_gritty': '黑暗深沉',
  'suspenseful_mysterious': '悬疑诡秘',
  
  // 旧版兼容性映射
  'fast_paced_enjoyable': '快节奏爽文',
  'steady_strategic': '稳健智斗',
  'slice_of_life': '种田日常',
  'hot_blooded_royal': '热血王道',
  'dark_deep': '黑暗深沉',
  'suspense_mysterious': '悬疑诡秘',
  
  // 旧版风格映射（保持兼容性）
  // 语言特质类（16种）
  'concise_sharp': '凝练锋锐',
  'complex_gorgeous': '繁复绮丽',
  'classical_elegant': '古雅蕴藉',
  'dialect_rustic': '方言土韵',
  'tech_rational': '科技理性',
  'poetic_metaphor': '诗化隐喻',
  'black_humor': '黑色幽默',
  'childlike_naive': '稚拙童趣',
  'academic_rigorous': '学院严谨',
  'vernacular_direct': '白话直给',
  'lyrical_soft': '抒情柔美',
  'stream_consciousness': '意识流动',
  'gothic_dark': '哥特阴郁',
  'minimalist_zen': '极简禅意',
  'magical_mysterious': '魔幻神秘',
  'satirical_sharp': '讽刺犀利',
  
  // 叙事节奏类（12种）
  'torrential_rain': '暴雨倾盆',
  'stream_meandering': '溪流漫淌',
  'gear_meshing': '齿轮咬合',
  'ecg_rhythm': '心电图式',
  'jazz_improv': '爵士即兴',
  'archaeological_layers': '考古分层',
  'avalanche_building': '雪崩积累',
  'pendulum_swing': '钟摆摆动',
  'spiral_ascent': '螺旋上升',
  'domino_effect': '多米诺效应',
  'mosaic_fragmented': '马赛克拼贴',
  'mirror_reflection': '镜像反射',
  
  // 美学取向类（20种）
  'bronze_taotie': '青铜饕餮',
  'blue_white_porcelain': '青花淡彩',
  'cyber_neon': '赛博霓虹',
  'dunhuang_ceiling': '敦煌藻井',
  'dry_landscape': '枯山水',
  'steam_rivets': '蒸汽铆钉',
  'blood_rust': '血锈斑驳',
  'sugar_frost_fairy': '糖霜童话',
  'ink_wash_landscape': '水墨山水',
  'gothic_cathedral': '哥特教堂',
  'art_nouveau': '新艺术运动',
  'pop_art_bright': '波普艺术',
  'brutalist_concrete': '野兽派混凝土',
  'rococo_delicate': '洛可可精致',
  'minimalist_nordic': '极简北欧',
  'surrealist_dream': '超现实主义',
  'retro_vintage': '复古怀旧',
  'neon_future': '霓虹未来',
  'organic_biomorphic': '有机生物形态',
  'classical_symmetry': '古典对称',
  
  // 跨媒介衍生风格（6种）
  'bullet_screen_interactive': '弹幕交互',
  'hyperlink_annotation': '超链接注释',
  'storyboard_script': '分镜脚本',
  'asmr_text': 'ASMR文本',
  'blockchain_narrative': '区块链叙事',
  'ai_collage': 'AI拼贴',
  
  // 其他常见风格
  'first_person_singular': '第一人称(单一)',
  'first_person_multiple': '第一人称(多重)',
  'second_person_interactive': '第二人称(互动)',
  'third_person_limited': '第三人称(限制)',
  'third_person_omniscient': '第三人称(全知)',
  'third_person_objective': '第三人称(客观)',
  'epistolary_diary': '书信体/日记',
  'interior_monologue': '内心独白',
  'alternating_perspective': '多视角轮换',
  'linear_chronological': '线性时间',
  'nonlinear_flashback': '非线性回溯',
  'parallel_timeline': '平行时空',
  'nested_story': '套层结构',
  'circular_narrative': '环形叙事',
  'fragmented_montage': '碎片蒙太奇',
  'real_time_live': '实时直播',
  'reverse_chronology': '倒叙逆转',
  'episodic_chapters': '章回体',
  'snapshot_moments': '快照瞬间',
  'baroque_ornate': '巴洛克华丽',
  'steampunk_retro': '蒸汽朋克',
  'cyberpunk_neon': '赛博朋克',
  'romantic_pastoral': '浪漫田园',
  '其他': '其他风格'
};

/**
 * 获取小说类型的中文显示名称
 * @param genreId 小说类型ID
 * @returns 对应的中文显示名称，如果没有找到则返回原ID
 */
export const getGenreDisplayName = (genreId: string): string => {
  if (!genreId) return '';
  return GENRE_MAPPING[genreId] || genreId;
};

/**
 * 获取写作风格的中文显示名称
 * @param styleId 写作风格ID
 * @returns 对应的中文显示名称，如果没有找到则返回原ID
 */
export const getStyleDisplayName = (styleId: string): string => {
  if (!styleId) return '';
  return STYLE_MAPPING[styleId] || styleId;
};



// 核心卖点映射表
const CORE_SELLING_POINT_MAPPING: { [key: string]: string } = {
  // 系统流 (System-based)
  'attribute_point_system': '属性加点系统',
  'check_in_system': '签到打卡系统',
  'quest_system': '任务发布系统',
  'simulation_management_system': '模拟经营/养成系统',
  'villain_special_role_system': '反派/特殊身份系统',
  'deduction_simulator_system': '推演/模拟器系统',
  'entry_affix_system': '词条/词缀系统',
  
  // 外挂流 (External Power-up)
  'old_master_ring': '老爷爷流',
  'divine_artifact': '神器/法宝流',
  'pet_summoning_flow': '宠物/召唤流',
  
  // 知识/信息差流 (Knowledge-based)
  'rebirth_foreknowledge': '重生先知',
  'transmigration_plagiarism': '穿越文抄公',
  'player_fourth_scourge': '玩家/第四天灾流',
  'modern_knowledge_farming': '现代知识种田流',
  
  // 天赋/体质流 (Innate Abilities)
  'special_bloodline_physique': '特殊血脉/体质',
  'concept_rule_manipulation': '概念/规则改写',
  'super_comprehension_learning': '超强悟性/学习能力',
  
  // 反套路/解构流 (Anti-Plot/Deconstruction)
  'narration_roast_flow': '旁白/吐槽流',
  'setting_edit_fourth_wall': '设定修改/打破第四墙'
};

// 目标读者映射表
const TARGET_AUDIENCE_MAPPING: { [key: string]: string } = {
  // 按阅读动机划分
  'pleasure_seeker': '解压爽感型读者',
  'escapist': '幻想代入型读者',
  'strategist': '智力挑战型读者',
  'empath': '情感共鸣型读者',
  
  // 按人口特征划分
  'young_male': '年轻男性读者',
  'young_female': '年轻女性读者',
  'mature_audience': '成熟读者',
  
  // 按平台特点划分
  'zhihu_readers': '知乎读者',
  'xiaohongshu_readers': '小红书读者',
  'douyin_readers': '抖音读者',
  'qidian_readers': '起点读者',
  'jjwxc_readers': '晋江文学读者'
};

/**
 * 获取核心卖点的中文显示名称
 * @param sellingPointId 核心卖点ID
 * @returns 对应的中文显示名称，如果没有找到则返回原ID
 */
export const getCoreSellingPointDisplayName = (sellingPointId: string): string => {
  if (!sellingPointId) return '';
  return CORE_SELLING_POINT_MAPPING[sellingPointId] || sellingPointId;
};

/**
 * 获取目标读者的中文显示名称
 * @param audienceId 目标读者ID
 * @returns 对应的中文显示名称，如果没有找到则返回原ID
 */
export const getTargetAudienceDisplayName = (audienceId: string): string => {
  if (!audienceId) return '';
  return TARGET_AUDIENCE_MAPPING[audienceId] || audienceId;
};

/**
 * 通用标签映射函数（扩展版）
 * @param type 标签类型 ('genre' | 'style' | 'core_selling_point' | 'target_audience')
 * @param id 标签ID
 * @returns 对应的中文显示名称
 */
export const mapLabel = (type: 'genre' | 'style' | 'core_selling_point' | 'target_audience', id: string): string => {
  if (!id) return '';
  
  switch (type) {
    case 'genre':
      return getGenreDisplayName(id);
    case 'style':
      return getStyleDisplayName(id);
    case 'core_selling_point':
      return getCoreSellingPointDisplayName(id);
    case 'target_audience':
      return getTargetAudienceDisplayName(id);
    default:
      return id;
  }
};

/**
 * 批量映射标签（扩展版）
 * @param type 标签类型
 * @param ids 标签ID数组
 * @returns 映射后的中文显示名称数组
 */
export const mapLabels = (type: 'genre' | 'style' | 'core_selling_point' | 'target_audience', ids: string[]): string[] => {
  return ids.map(id => mapLabel(type, id));
};

/**
 * 检查标签ID是否有对应的映射（扩展版）
 * @param type 标签类型
 * @param id 标签ID
 * @returns 是否存在映射
 */
export const hasMapping = (type: 'genre' | 'style' | 'core_selling_point' | 'target_audience', id: string): boolean => {
  if (!id) return false;
  
  switch (type) {
    case 'genre':
      return id in GENRE_MAPPING;
    case 'style':
      return id in STYLE_MAPPING;
    case 'core_selling_point':
      return id in CORE_SELLING_POINT_MAPPING;
    case 'target_audience':
      return id in TARGET_AUDIENCE_MAPPING;
    default:
      return false;
  }
};

/**
 * 获取所有映射的键值对（扩展版）
 * @param type 标签类型
 * @returns 所有映射的键值对对象
 */
export const getAllMappings = (type: 'genre' | 'style' | 'core_selling_point' | 'target_audience'): { [key: string]: string } => {
  switch (type) {
    case 'genre':
      return { ...GENRE_MAPPING };
    case 'style':
      return { ...STYLE_MAPPING };
    case 'core_selling_point':
      return { ...CORE_SELLING_POINT_MAPPING };
    case 'target_audience':
      return { ...TARGET_AUDIENCE_MAPPING };
    default:
      return {};
  }
};

// 导出映射表供其他地方使用
export { GENRE_MAPPING, STYLE_MAPPING, CORE_SELLING_POINT_MAPPING, TARGET_AUDIENCE_MAPPING };