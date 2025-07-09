// 写作风格定义
export interface WritingStyle {
  id: string;
  name: string;
  description: string;
  icon: string;
  color: string;
  category: string;
  characteristics?: string;
  representative?: string;
  applicableGenres?: string;
}

// 54种写作风格 - 按新分类体系组织
export const writingStyles: WritingStyle[] = [
  // 一、语言特质类（16种）
  {
    id: 'concise_sharp',
    name: '凝练锋锐',
    description: '短句为主，动词精准，冷感留白',
    characteristics: '短句为主，动词精准，冷感留白',
    representative: '海明威《老人与海》',
    applicableGenres: '硬汉文学/战争叙事',
    icon: '⚔️',
    color: 'blue',
    category: '语言特质类'
  },
  {
    id: 'complex_gorgeous',
    name: '繁复绮丽',
    description: '长句嵌套，大量修饰，意象密集',
    characteristics: '长句嵌套，大量修饰，意象密集',
    representative: '张爱玲《金锁记》',
    applicableGenres: '贵族衰亡/心理剖析',
    icon: '🎭',
    color: 'purple',
    category: '语言特质类'
  },
  {
    id: 'classical_elegant',
    name: '古雅蕴藉',
    description: '文言词汇，典故层叠，韵律工整',
    characteristics: '文言词汇，典故层叠，韵律工整',
    representative: '鲁迅《故事新编》',
    applicableGenres: '历史演义/仙侠小说',
    icon: '📜',
    color: 'amber',
    category: '语言特质类'
  },
  {
    id: 'dialect_rustic',
    name: '方言土韵',
    description: '地域口语，俚语俗谚，腔调鲜活',
    characteristics: '地域口语，俚语俗谚，腔调鲜活',
    representative: '莫言《红高粱》',
    applicableGenres: '乡土文学/市井传奇',
    icon: '🏮',
    color: 'red',
    category: '语言特质类'
  },
  {
    id: 'tech_rational',
    name: '科技理性',
    description: '术语密集，逻辑严谨，数据可视化',
    characteristics: '术语密集，逻辑严谨，数据可视化',
    representative: '刘慈欣《三体》',
    applicableGenres: '硬科幻/刑侦推理',
    icon: '🔬',
    color: 'cyan',
    category: '语言特质类'
  },
  {
    id: 'poetic_metaphor',
    name: '诗化隐喻',
    description: '通感修辞，意象象征，打破语法',
    characteristics: '通感修辞，意象象征，打破语法',
    representative: '沈从文《边城》',
    applicableGenres: '抒情小说/意识流',
    icon: '🌸',
    color: 'pink',
    category: '语言特质类'
  },
  {
    id: 'black_humor',
    name: '黑色幽默',
    description: '荒诞对比，解构严肃，反讽犀利',
    characteristics: '荒诞对比，解构严肃，反讽犀利',
    representative: '王小波《黄金时代》',
    applicableGenres: '社会批判/反乌托邦',
    icon: '🃏',
    color: 'dark',
    category: '语言特质类'
  },
  {
    id: 'childlike_naive',
    name: '稚拙童趣',
    description: '孩童视角，拟声词，未完成句式',
    characteristics: '孩童视角，拟声词，未完成句式',
    representative: '萧红《呼兰河传》',
    applicableGenres: '成长小说/童话新编',
    icon: '🎈',
    color: 'yellow',
    category: '语言特质类'
  },
  {
    id: 'academic_rigorous',
    name: '学院严谨',
    description: '规范语法，引经据典，论证逻辑',
    characteristics: '规范语法，引经据典，论证逻辑',
    representative: '钱钟书《围城》',
    applicableGenres: '知识分子小说/历史小说',
    icon: '🎓',
    color: 'indigo',
    category: '语言特质类'
  },
  {
    id: 'vernacular_direct',
    name: '白话直给',
    description: '简洁明了，口语化表达，贴近生活',
    characteristics: '简洁明了，口语化表达，贴近生活',
    representative: '老舍《骆驼祥子》',
    applicableGenres: '都市现实/网文小说',
    icon: '💬',
    color: 'green',
    category: '语言特质类'
  },
  {
    id: 'lyrical_soft',
    name: '抒情柔美',
    description: '情感细腻，韵律优美，意境深远',
    characteristics: '情感细腻，韵律优美，意境深远',
    representative: '琼瑶《梅花烙》',
    applicableGenres: '言情小说/抒情散文',
    icon: '🌺',
    color: 'rose',
    category: '语言特质类'
  },
  {
    id: 'stream_consciousness',
    name: '意识流动',
    description: '内心独白，时空跳跃，思维碎片',
    characteristics: '内心独白，时空跳跃，思维碎片',
    representative: '王安忆《长恨歌》',
    applicableGenres: '心理小说/现代派文学',
    icon: '🌊',
    color: 'teal',
    category: '语言特质类'
  },
  {
    id: 'gothic_dark',
    name: '哥特阴郁',
    description: '压抑氛围，死亡美学，神秘色彩',
    characteristics: '压抑氛围，死亡美学，神秘色彩',
    representative: '爱伦·坡《乌鸦》',
    applicableGenres: '恐怖小说/暗黑奇幻',
    icon: '🦇',
    color: 'gray',
    category: '语言特质类'
  },
  {
    id: 'minimalist_zen',
    name: '极简禅意',
    description: '删繁就简，留白艺术，一语传神',
    characteristics: '删繁就简，留白艺术，一语传神',
    representative: '川端康成《雪国》',
    applicableGenres: '文艺小说/禅宗文学',
    icon: '⭕',
    color: 'gray',
    category: '语言特质类'
  },
  {
    id: 'magical_mysterious',
    name: '魔幻神秘',
    description: '超现实描写，梦境逻辑，神话色彩',
    characteristics: '超现实描写，梦境逻辑，神话色彩',
    representative: '马尔克斯《百年孤独》',
    applicableGenres: '魔幻现实/奇幻小说',
    icon: '🔮',
    color: 'purple',
    category: '语言特质类'
  },
  {
    id: 'satirical_sharp',
    name: '讽刺犀利',
    description: '尖锐批判，夸张对比，社会讽刺',
    characteristics: '尖锐批判，夸张对比，社会讽刺',
    representative: '吴敬梓《儒林外史》',
    applicableGenres: '讽刺小说/社会批判',
    icon: '🗡️',
    color: 'red',
    category: '语言特质类'
  },

  // 二、叙事节奏类（12种）
  {
    id: 'torrential_rain',
    name: '暴雨倾盆',
    description: '高频冲突，三章一转折',
    characteristics: '高频冲突，三章一转折',
    representative: '《十日终焉》死亡游戏',
    applicableGenres: '无限流/悬疑求生',
    icon: '⛈️',
    color: 'blue',
    category: '叙事节奏类'
  },
  {
    id: 'stream_meandering',
    name: '溪流漫淌',
    description: '弱化情节，日常切片堆叠',
    characteristics: '弱化情节，日常切片堆叠',
    representative: '《额尔古纳河右岸》驯鹿迁徙',
    applicableGenres: '散文化/家族史诗',
    icon: '🏞️',
    color: 'green',
    category: '叙事节奏类'
  },
  {
    id: 'gear_meshing',
    name: '齿轮咬合',
    description: '多线并行，精密事件联动',
    characteristics: '多线并行，精密事件联动',
    representative: '《诡秘之主》22条神之途径',
    applicableGenres: '群像文/宏大叙事',
    icon: '⚙️',
    color: 'gray',
    category: '叙事节奏类'
  },
  {
    id: 'ecg_rhythm',
    name: '心电图式',
    description: '静默铺垫→爆发宣泄循环',
    characteristics: '静默铺垫→爆发宣泄循环',
    representative: '《活着》福贵人生起伏',
    applicableGenres: '虐文/现实主义',
    icon: '📈',
    color: 'red',
    category: '叙事节奏类'
  },
  {
    id: 'jazz_improv',
    name: '爵士即兴',
    description: '主线模糊，碎片化场景拼贴',
    characteristics: '主线模糊，碎片化场景拼贴',
    representative: '《重庆森林》王家卫小说化文本',
    applicableGenres: '都市迷惘/后现代',
    icon: '🎷',
    color: 'purple',
    category: '叙事节奏类'
  },
  {
    id: 'archaeological_layers',
    name: '考古分层',
    description: '现在-过去双线掘进',
    characteristics: '现在-过去双线掘进',
    representative: '《穆斯林的葬礼》玉器世家秘史',
    applicableGenres: '家族秘辛/时空穿越',
    icon: '🏺',
    color: 'amber',
    category: '叙事节奏类'
  },
  {
    id: 'avalanche_building',
    name: '雪崩积累',
    description: '缓慢铺垫后的集中爆发',
    characteristics: '缓慢铺垫后的集中爆发',
    representative: '《沉默的羔羊》心理惊悚',
    applicableGenres: '悬疑推理/心理惊悚',
    icon: '🏔️',
    color: 'blue',
    category: '叙事节奏类'
  },
  {
    id: 'pendulum_swing',
    name: '钟摆摆动',
    description: '正反观点交替展现',
    characteristics: '正反观点交替展现',
    representative: '《罗生门》多重视角',
    applicableGenres: '哲理小说/多角度叙事',
    icon: '⏰',
    color: 'gold',
    category: '叙事节奏类'
  },
  {
    id: 'spiral_ascent',
    name: '螺旋上升',
    description: '主题逐层深入，回环往复',
    characteristics: '主题逐层深入，回环往复',
    representative: '《百年孤独》家族循环',
    applicableGenres: '史诗叙事/魔幻现实',
    icon: '🌀',
    color: 'teal',
    category: '叙事节奏类'
  },
  {
    id: 'domino_effect',
    name: '多米诺效应',
    description: '小事件引发连锁反应',
    characteristics: '小事件引发连锁反应',
    representative: '《蝴蝶效应》因果链条',
    applicableGenres: '科幻悬疑/命运主题',
    icon: '🎯',
    color: 'orange',
    category: '叙事节奏类'
  },
  {
    id: 'mosaic_fragmented',
    name: '马赛克拼贴',
    description: '碎片化叙事，非线性结构',
    characteristics: '碎片化叙事，非线性结构',
    representative: '《云图》六重奏',
    applicableGenres: '后现代小说/实验文学',
    icon: '🧩',
    color: 'rainbow',
    category: '叙事节奏类'
  },
  {
    id: 'mirror_reflection',
    name: '镜像反射',
    description: '对称结构，互为映照',
    characteristics: '对称结构，互为映照',
    representative: '《红楼梦》正副册对应',
    applicableGenres: '古典文学/对比叙事',
    icon: '🪞',
    color: 'silver',
    category: '叙事节奏类'
  },

  // 三、美学取向类（20种）
  {
    id: 'bronze_taotie',
    name: '青铜饕餮',
    description: '狞厉崇高，暴力美学，仪式感',
    characteristics: '狞厉崇高，暴力美学，仪式感',
    representative: '《荆轲守》巫祭文化',
    applicableGenres: '洪荒流/黑暗奇幻',
    icon: '🗿',
    color: 'bronze',
    category: '美学取向类'
  },
  {
    id: 'blue_white_porcelain',
    name: '青花淡彩',
    description: '含蓄留白，文人意趣，哀而不伤',
    characteristics: '含蓄留白，文人意趣，哀而不伤',
    representative: '汪曾祺《受戒》',
    applicableGenres: '治愈系/田园叙事',
    icon: '🏺',
    color: 'blue',
    category: '美学取向类'
  },
  {
    id: 'cyber_neon',
    name: '赛博霓虹',
    description: '荧光冷色，机械器官，精神异化',
    characteristics: '荧光冷色，机械器官，精神异化',
    representative: '《赛博朋克2077》衍生小说',
    applicableGenres: '义体人/AI觉醒',
    icon: '💾',
    color: 'cyan',
    category: '美学取向类'
  },
  {
    id: 'dunhuang_ceiling',
    name: '敦煌藻井',
    description: '瑰丽繁复，宗教神秘，色彩浓烈',
    characteristics: '瑰丽繁复，宗教神秘，色彩浓烈',
    representative: '《敦煌》井上靖',
    applicableGenres: '丝路传奇/非遗文',
    icon: '🎨',
    color: 'gold',
    category: '美学取向类'
  },
  {
    id: 'dry_landscape',
    name: '枯山水',
    description: '极简物象，禅意哲思，空寂感',
    characteristics: '极简物象，禅意哲思，空寂感',
    representative: '川端康成《雪国》',
    applicableGenres: '物哀文学/存在主义',
    icon: '🏔️',
    color: 'gray',
    category: '美学取向类'
  },
  {
    id: 'steam_rivets',
    name: '蒸汽铆钉',
    description: '黄铜齿轮，维多利亚细节，复古科技',
    characteristics: '黄铜齿轮，维多利亚细节，复古科技',
    representative: '《诡秘之主》罗塞尔工业革命',
    applicableGenres: '克苏鲁/蒸汽朋克',
    icon: '⚙️',
    color: 'bronze',
    category: '美学取向类'
  },
  {
    id: 'blood_rust',
    name: '血锈斑驳',
    description: '战场残甲，钝器伤痕，粗粝质感',
    characteristics: '战场残甲，钝器伤痕，粗粝质感',
    representative: '《佣兵天下》战争描写',
    applicableGenres: '军事小说/末世挣扎',
    icon: '⚔️',
    color: 'red',
    category: '美学取向类'
  },
  {
    id: 'sugar_frost_fairy',
    name: '糖霜童话',
    description: '马卡龙色调，柔软比喻，治愈细节',
    characteristics: '马卡龙色调，柔软比喻，治愈细节',
    representative: '《龙猫》官方小说',
    applicableGenres: '儿童文学/萌宠日常',
    icon: '🧁',
    color: 'pink',
    category: '美学取向类'
  },
  {
    id: 'ink_wash_landscape',
    name: '水墨山水',
    description: '意境悠远，虚实相生，诗画合一',
    characteristics: '意境悠远，虚实相生，诗画合一',
    representative: '《笑傲江湖》武侠意境',
    applicableGenres: '武侠仙侠/山水游记',
    icon: '🖋️',
    color: 'gray',
    category: '美学取向类'
  },
  {
    id: 'gothic_cathedral',
    name: '哥特教堂',
    description: '尖塔穹顶，光影对比，庄严神秘',
    characteristics: '尖塔穹顶，光影对比，庄严神秘',
    representative: '《巴黎圣母院》建筑描写',
    applicableGenres: '哥特小说/宗教题材',
    icon: '⛪',
    color: 'purple',
    category: '美学取向类'
  },
  {
    id: 'art_nouveau',
    name: '新艺术运动',
    description: '流线装饰，自然纹样，优雅曲线',
    characteristics: '流线装饰，自然纹样，优雅曲线',
    representative: '《了不起的盖茨比》爵士时代',
    applicableGenres: '年代小说/艺术主题',
    icon: '🌿',
    color: 'green',
    category: '美学取向类'
  },
  {
    id: 'pop_art_bright',
    name: '波普艺术',
    description: '鲜艳色块，重复图案，商业美学',
    characteristics: '鲜艳色块，重复图案，商业美学',
    representative: '《美国众神》现代神话',
    applicableGenres: '都市奇幻/消费主义',
    icon: '🎨',
    color: 'rainbow',
    category: '美学取向类'
  },
  {
    id: 'brutalist_concrete',
    name: '野兽派混凝土',
    description: '粗糙质感，几何块面，冷峻工业',
    characteristics: '粗糙质感，几何块面，冷峻工业',
    representative: '《1984》反乌托邦建筑',
    applicableGenres: '反乌托邦/科幻废土',
    icon: '🏢',
    color: 'gray',
    category: '美学取向类'
  },
  {
    id: 'rococo_delicate',
    name: '洛可可精致',
    description: '繁饰细腻，贵族情趣，华丽装饰',
    characteristics: '繁饰细腻，贵族情趣，华丽装饰',
    representative: '《茶花女》巴黎沙龙',
    applicableGenres: '宫廷小说/贵族生活',
    icon: '👑',
    color: 'gold',
    category: '美学取向类'
  },
  {
    id: 'minimalist_nordic',
    name: '极简北欧',
    description: '简约线条，功能优先，克制美学',
    characteristics: '简约线条，功能优先，克制美学',
    representative: '《挪威的森林》生活美学',
    applicableGenres: '现代都市/生活哲学',
    icon: '⬜',
    color: 'blue',
    category: '美学取向类'
  },
  {
    id: 'surrealist_dream',
    name: '超现实主义',
    description: '梦境逻辑，潜意识流动，荒诞拼贴',
    characteristics: '梦境逻辑，潜意识流动，荒诞拼贴',
    representative: '《变形记》卡夫卡',
    applicableGenres: '荒诞文学/心理探索',
    icon: '👁️',
    color: 'purple',
    category: '美学取向类'
  },
  {
    id: 'retro_vintage',
    name: '复古怀旧',
    description: '时代质感，怀旧情怀，岁月痕迹',
    characteristics: '时代质感，怀旧情怀，岁月痕迹',
    representative: '《花样年华》王家卫美学',
    applicableGenres: '年代回忆/怀旧题材',
    icon: '📻',
    color: 'sepia',
    category: '美学取向类'
  },
  {
    id: 'neon_future',
    name: '霓虹未来',
    description: '科技光效，未来感设计，数字美学',
    characteristics: '科技光效，未来感设计，数字美学',
    representative: '《银翼杀手》视觉风格',
    applicableGenres: '科幻未来/赛博朋克',
    icon: '🌃',
    color: 'neon',
    category: '美学取向类'
  },
  {
    id: 'organic_biomorphic',
    name: '有机生物形态',
    description: '生物曲线，自然纹理，生命质感',
    characteristics: '生物曲线，自然纹理，生命质感',
    representative: '《阿凡达》潘多拉生态',
    applicableGenres: '生态科幻/自然主义',
    icon: '🧬',
    color: 'green',
    category: '美学取向类'
  },
  {
    id: 'classical_symmetry',
    name: '古典对称',
    description: '黄金比例，对称平衡，和谐美学',
    characteristics: '黄金比例，对称平衡，和谐美学',
    representative: '《红楼梦》园林建筑',
    applicableGenres: '古典文学/建筑描写',
    icon: '🏛️',
    color: 'marble',
    category: '美学取向类'
  },

  // 四、跨媒介衍生风格（6种）
  {
    id: 'bullet_screen_interactive',
    name: '弹幕交互',
    description: '插入虚拟观众吐槽',
    characteristics: '插入虚拟观众吐槽',
    representative: '《我直播写网文》',
    applicableGenres: '系统流/直播文',
    icon: '💬',
    color: 'blue',
    category: '跨媒介衍生风格'
  },
  {
    id: 'hyperlink_annotation',
    name: '超链接注释',
    description: '关键词跳转词条解释',
    characteristics: '关键词跳转词条解释',
    representative: '《道诡异仙》坐忘道术语库',
    applicableGenres: '设定复杂世界观',
    icon: '🔗',
    color: 'cyan',
    category: '跨媒介衍生风格'
  },
  {
    id: 'storyboard_script',
    name: '分镜脚本',
    description: '镜头语言（推拉摇移）+音效标注',
    characteristics: '镜头语言（推拉摇移）+音效标注',
    representative: '《全职高手》比赛场景',
    applicableGenres: '电竞文/影视化改编',
    icon: '🎬',
    color: 'purple',
    category: '跨媒介衍生风格'
  },
  {
    id: 'asmr_text',
    name: 'ASMR文本',
    description: '通感描写触发感官联想',
    characteristics: '通感描写触发感官联想',
    representative: '《美食供应商》烹饪过程',
    applicableGenres: '美食文/治愈系',
    icon: '🎧',
    color: 'pink',
    category: '跨媒介衍生风格'
  },
  {
    id: 'blockchain_narrative',
    name: '区块链叙事',
    description: 'NFT道具影响剧情分支',
    characteristics: 'NFT道具影响剧情分支',
    representative: '《元宇宙：我的角色可交易》',
    applicableGenres: '元宇宙小说',
    icon: '⛓️',
    color: 'gold',
    category: '跨媒介衍生风格'
  },
  {
    id: 'ai_collage',
    name: 'AI拼贴',
    description: 'GPT生成+人工修订的混合文本',
    characteristics: 'GPT生成+人工修订的混合文本',
    representative: '《和AI合著克苏鲁》',
    applicableGenres: '实验文学',
    icon: '🤖',
    color: 'rainbow',
    category: '跨媒介衍生风格'
  }
];

// 风格分类
export const styleCategories = [
  { 
    id: 'language', 
    name: '语言特质类', 
    color: 'blue', 
    description: '基于语言表达特色的风格分类（16种）', 
    emoji: '✍️',
    count: 16
  },
  { 
    id: 'narrative', 
    name: '叙事节奏类', 
    color: 'green', 
    description: '基于情节推进节奏的风格分类（12种）', 
    emoji: '⏱️',
    count: 12
  },
  { 
    id: 'aesthetic', 
    name: '美学取向类', 
    color: 'purple', 
    description: '基于视觉美学风格的分类（20种）', 
    emoji: '🎨',
    count: 20
  },
  { 
    id: 'crossmedia', 
    name: '跨媒介衍生风格', 
    color: 'orange', 
    description: '结合新媒体技术的创新风格（6种）', 
    emoji: '🌐',
    count: 6
  }
];

// 获取指定分类的风格
export const getStylesByCategory = (categoryId: string): WritingStyle[] => {
  const categoryMap: { [key: string]: string } = {
    language: '语言特质类',
    narrative: '叙事节奏类',
    aesthetic: '美学取向类',
    crossmedia: '跨媒介衍生风格'
  };
  
  return writingStyles.filter(style => style.category === categoryMap[categoryId]);
};

// 根据ID获取风格信息
export const getStyleById = (styleId: string): WritingStyle | undefined => {
  return writingStyles.find(style => style.id === styleId);
}; 