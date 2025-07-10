// 获取小说类型显示名称的工具函数
export const getGenreDisplayName = (genreId: string): string => {
  const genreMap: { [key: string]: string } = {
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
    'slice_of_life': '治愈日常',
    'office_romance': '职场',
    'entertainment': '娱乐圈',
    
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
    
    // 新兴流派
    'infinite_flow': '无限流',
    'quick_transmigration': '快穿',
    'system_flow': '系统流',
    'rebirth': '重生',
    'transmigration': '穿越',
    'interstellar': '星际',
    'mecha': '机甲',
    'beast_world': '兽世',
    'abo': 'ABO',
    'apocalypse_survival': '末世求生',
    'base_building': '种田基建',
    
    // 通用/其他
    '其他': '其他类型'
  };
  
  return genreMap[genreId] || genreId;
};

// 获取写作风格显示名称的工具函数
export const getStyleDisplayName = (styleId: string): string => {
  const styleMap: { [key: string]: string } = {
    // 语言特质类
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
    'lyrical_soft': '抒情柔美',  // ✅ 新增：补充缺失的映射
    
    // 叙事视角类
    'first_person_singular': '第一人称(单一)',
    'first_person_multiple': '第一人称(多重)',
    'second_person_interactive': '第二人称(互动)',
    'third_person_limited': '第三人称(限制)',
    'third_person_omniscient': '第三人称(全知)',
    'third_person_objective': '第三人称(客观)',
    'epistolary_diary': '书信体/日记',
    'stream_consciousness': '意识流',
    'interior_monologue': '内心独白',
    'alternating_perspective': '多视角轮换',
    
    // 时空结构类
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
    
    // 美学取向类
    'gothic_dark': '哥特式阴郁',
    'baroque_ornate': '巴洛克华丽',
    'minimalist_zen': '极简禅意',
    'steampunk_retro': '蒸汽朋克',
    'cyberpunk_neon': '赛博朋克',
    'romantic_pastoral': '浪漫田园',
    'brutalist_concrete': '野兽派混凝土',
    'rococo_delicate': '洛可可精致',
    'minimalist_nordic': '极简北欧',
    'surrealist_dream': '超现实主义',
    'retro_vintage': '复古怀旧',
    'neon_future': '霓虹未来',
    'organic_biomorphic': '有机生物形态',
    'classical_symmetry': '古典对称',
    
    // 跨媒介衍生风格
    'bullet_screen_interactive': '弹幕交互',
    'hyperlink_annotation': '超链接注释',
    'storyboard_script': '分镜脚本',
    'asmr_text': 'ASMR文本',
    'blockchain_narrative': '区块链叙事',
    'ai_collage': 'AI拼贴',
    
    // 通用/其他
    '其他': '其他风格'
  };
  
  return styleMap[styleId] || styleId;
};

// 标签颜色现在统一由 AnimatedTag 组件处理
// genre: 蓝紫渐变
// style: 绿青渐变 