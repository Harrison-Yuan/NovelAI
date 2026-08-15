/**
 * 人物塑造模块配置常量
 * 包含预设的人物类型、特质、动机等数据
 */

import { CharacterType, CharacterRelationType } from './types';

// 常见动机驱动力类型
export const DRIVING_FORCES = [
  { id: 'fame', name: '名声', description: '渴望被认可、被记住、被敬仰' },
  { id: 'wealth', name: '财富', description: '追求金钱、资源、物质享受' },
  { id: 'power', name: '力量', description: '渴望权力、影响力、控制能力' },
  { id: 'love', name: '爱情', description: '寻找真爱、守护爱人、获得情感满足' },
  { id: 'revenge', name: '复仇', description: '为过去的伤害寻求报复和正义' },
  { id: 'protection', name: '守护', description: '保护重要的人或事物' },
  { id: 'knowledge', name: '求知', description: '追求真理、智慧、技能的提升' },
  { id: 'survival', name: '生存', description: '在困境中活下去、获得安全' },
  { id: 'home', name: '回家', description: '回到归属地、寻找身份认同' },
  { id: 'redemption', name: '救赎', description: '弥补过错、获得原谅、重新开始' },
  { id: 'freedom', name: '自由', description: '摆脱束缚、获得选择权' },
  { id: 'justice', name: '正义', description: '维护公平、惩恶扬善' }
];

// 性格特质分类
export const PERSONALITY_TRAITS = {
  positive: [
    '勇敢', '善良', '智慧', '坚强', '乐观', '诚实', '忠诚', '慷慨',
    '耐心', '幽默', '谦逊', '责任感', '同理心', '创造力', '决断力', '毅力'
  ],
  negative: [
    '胆怯', '狡诈', '愚蠢', '脆弱', '悲观', '虚伪', '背叛', '自私',
    '急躁', '严肃', '傲慢', '逃避', '冷漠', '守旧', '优柔寡断', '放弃'
  ],
  neutral: [
    '冷静', '热情', '内向', '外向', '理性', '感性', '传统', '前卫',
    '独立', '依赖', '现实', '理想', '细心', '粗心', '严格', '宽松'
  ]
};

// 说话风格类型
export const SPEECH_STYLES = [
  { id: 'verbose', name: '话痨型', description: '喜欢长篇大论，表达详细' },
  { id: 'concise', name: '简洁型', description: '言简意赅，惜字如金' },
  { id: 'humorous', name: '幽默型', description: '爱开玩笑，语言轻松' },
  { id: 'serious', name: '严肃型', description: '正式庄重，不苟言笑' },
  { id: 'poetic', name: '诗意型', description: '用词优美，富有文采' },
  { id: 'crude', name: '粗俗型', description: '说话直接，不拘小节' },
  { id: 'formal', name: '文绉绉型', description: '用词正式，语法规范' },
  { id: 'quirky', name: '古怪型', description: '用词奇特，表达独特' },
  { id: 'emotional', name: '情绪化型', description: '情感丰富，语调变化大' },
  { id: 'logical', name: '逻辑型', description: '条理清晰，论证严密' }
];

// 人物类型预设
export const CHARACTER_TYPES: CharacterType[] = [
  {
    id: 'protagonist_hero',
    name: '主角英雄型',
    description: '正统的英雄主角，具有高尚品德和强大能力',
    typical_motivations: ['正义', '守护', '成长'],
    common_traits: ['勇敢', '善良', '坚强', '责任感'],
    growth_patterns: ['从弱小到强大', '从迷茫到觉悟', '从自我到大爱'],
    examples: ['路飞（海贼王）', '鸣人（火影忍者）', '哈利波特']
  },
  {
    id: 'anti_hero',
    name: '反英雄型',
    description: '有缺陷的主角，通过非传统方式达成目标',
    typical_motivations: ['复仇', '生存', '救赎'],
    common_traits: ['复杂', '矛盾', '现实主义', '道德模糊'],
    growth_patterns: ['从黑暗到光明', '从自私到奉献', '从复仇到宽恕'],
    examples: ['韦小宝（鹿鼎记）', '光明神叛（某玄幻小说）']
  },
  {
    id: 'genius_prodigy',
    name: '天才型',
    description: '智力或某方面能力超群的角色',
    typical_motivations: ['求知', '证明自己', '超越极限'],
    common_traits: ['聪明', '傲慢', '好奇', '追求完美'],
    growth_patterns: ['从孤傲到合作', '从理论到实践', '从个人到团队'],
    examples: ['诸葛亮', '福尔摩斯', '奇才流主角']
  },
  {
    id: 'ordinary_person',
    name: '普通人型',
    description: '平凡的角色通过努力和机遇成长',
    typical_motivations: ['改变命运', '保护家人', '证明自己'],
    common_traits: ['平凡', '努力', '善良', '坚持'],
    growth_patterns: ['从普通到非凡', '从被动到主动', '从依赖到独立'],
    examples: ['废材流主角', '底层逆袭主角']
  },
  {
    id: 'mysterious_character',
    name: '神秘型',
    description: '身份、过去或能力存在谜团的角色',
    typical_motivations: ['隐藏秘密', '寻找真相', '完成使命'],
    common_traits: ['神秘', '深沉', '强大', '孤独'],
    growth_patterns: ['从隐藏到坦诚', '从孤独到信任', '从过去到现在'],
    examples: ['失忆主角', '隐世高手', '转世重生主角']
  },
  {
    id: 'comic_relief',
    name: '搞笑型',
    description: '以幽默和搞笑为主要特色的角色',
    typical_motivations: ['娱乐他人', '逃避现实', '获得认可'],
    common_traits: ['幽默', '乐观', '不拘小节', '善于调节气氛'],
    growth_patterns: ['从逃避到面对', '从表面到深入', '从搞笑到感动'],
    examples: ['唐僧（搞笑版）', '搞笑配角升主角']
  },
  {
    id: 'villain_antagonist',
    name: '反派型',
    description: '与主角对立的角色，有自己的信念和目标',
    typical_motivations: ['征服', '毁灭', '证明理念'],
    common_traits: ['强大', '执着', '冷酷', '有魅力'],
    growth_patterns: ['从敌对到理解', '从极端到平衡', '从孤独到救赎'],
    examples: ['萨诺斯', '魔头', '黑化角色']
  },
  {
    id: 'mentor_sage',
    name: '导师型',
    description: '指导和帮助主角成长的智者角色',
    typical_motivations: ['传承', '指导', '弥补遗憾'],
    common_traits: ['智慧', '耐心', '慈祥', '神秘'],
    growth_patterns: ['从传授到学习', '从指导到放手', '从过去到未来'],
    examples: ['邓布利多', '师父角色', '老爷爷外挂']
  }
];

// 人物关系类型
export const RELATION_TYPES: CharacterRelationType[] = [
  {
    id: 'mentor_student',
    name: '师生关系',
    description: '传授知识和技能的关系',
    dynamics: ['指导与学习', '传承与发展', '信任与尊重'],
    conflict_sources: ['理念分歧', '成长速度', '独立需求'],
    growth_opportunities: ['技能提升', '智慧传承', '精神成长']
  },
  {
    id: 'romantic_love',
    name: '恋爱关系',
    description: '浪漫的情感关系',
    dynamics: ['吸引与追求', '甜蜜与冲突', '承诺与信任'],
    conflict_sources: ['误会分歧', '外界阻力', '价值观冲突'],
    growth_opportunities: ['情感成熟', '包容理解', '共同成长']
  },
  {
    id: 'friendship_brotherhood',
    name: '友情兄弟',
    description: '深厚的友谊和兄弟情',
    dynamics: ['互助支持', '共同奋斗', '生死与共'],
    conflict_sources: ['利益冲突', '理念分歧', '误会猜疑'],
    growth_opportunities: ['忠诚考验', '信任建立', '共同目标']
  },
  {
    id: 'family_blood',
    name: '血缘亲情',
    description: '家庭成员之间的关系',
    dynamics: ['无条件爱护', '传统期望', '代际传承'],
    conflict_sources: ['期望压力', '代沟问题', '家族责任'],
    growth_opportunities: ['责任承担', '理解包容', '家族荣誉']
  },
  {
    id: 'rivalry_competition',
    name: '竞争对手',
    description: '良性竞争的对手关系',
    dynamics: ['相互促进', '技艺切磋', '惺惺相惜'],
    conflict_sources: ['胜负欲', '资源争夺', '地位竞争'],
    growth_opportunities: ['能力提升', '品格考验', '相互认可']
  },
  {
    id: 'enemy_hatred',
    name: '仇敌关系',
    description: '深仇大恨的敌对关系',
    dynamics: ['生死对立', '复仇循环', '理念冲突'],
    conflict_sources: ['历史恩怨', '利益冲突', '价值观对立'],
    growth_opportunities: ['复仇考验', '宽恕成长', '理解化解']
  }
];

// 人物成长阶段
export const GROWTH_STAGES = [
  {
    id: 'origin',
    name: '起源阶段',
    description: '人物的初始状态和背景设定',
    key_elements: ['身份确立', '初始能力', '核心动机', '基础关系']
  },
  {
    id: 'call_to_adventure',
    name: '冒险召唤',
    description: '人物被卷入主要情节的契机',
    key_elements: ['触发事件', '选择时刻', '离开舒适圈', '目标确立']
  },
  {
    id: 'trials_growth',
    name: '试炼成长',
    description: '通过挑战和困难实现成长',
    key_elements: ['能力提升', '性格考验', '关系发展', '信念动摇']
  },
  {
    id: 'crisis_transformation',
    name: '危机转化',
    description: '面临最大危机和关键选择',
    key_elements: ['生死考验', '道德选择', '信念坚持', '牺牲奉献']
  },
  {
    id: 'revelation_growth',
    name: '觉悟成长',
    description: '获得重要觉悟和内在成长',
    key_elements: ['真相揭示', '内心和解', '智慧获得', '格局提升']
  },
  {
    id: 'return_integration',
    name: '回归整合',
    description: '将成长成果整合应用',
    key_elements: ['能力圆满', '关系和谐', '目标实现', '新的开始']
  }
];

// 常见人物缺陷/痛点
export const COMMON_FLAWS = [
  // 能力缺陷
  '无法修炼', '天赋平庸', '身体残疾', '记忆缺失', '力量不足',
  // 性格缺陷  
  '过度自负', '极度自卑', '容易冲动', '优柔寡断', '过于信任',
  // 情感缺陷
  '无法爱人', '害怕背叛', '童年创伤', '失去亲人', '被人抛弃',
  // 社会缺陷
  '身份低微', '被家族嫌弃', '背负骂名', '无家可归', '被世界遗弃',
  // 道德缺陷
  '内心黑暗', '复仇心重', '手段残忍', '为达目的不择手段'
];

// 人物标签模板
export const CHARACTER_TAGS = {
  archetype: [
    '扮猪吃老虎', '腹黑流', '毒舌傲娇', '咸鱼划水', '表面光鲜实际很惨',
    '外冷内热', '天然呆', '中二病', '完美主义', '工作狂', '话痨', '吃货'
  ],
  background: [
    '富二代', '孤儿', '农村出身', '书香门第', '武者世家', '商人家庭',
    '王室血脉', '异族混血', '转世重生', '穿越者', '时空旅行者'
  ],
  ability: [
    '天才', '废材逆袭', '大器晚成', '全能型', '专精型', '天赋异禀',
    '后天努力', '机缘巧合', '系统加持', '血脉觉醒', '传承获得'
  ],
  social: [
    '领袖型', '跟随者', '独行侠', '团队核心', '局外人', '调停者',
    '挑战者', '守护者', '智囊', '执行者', '探索者', '创新者'
  ]
};

// AI生成提示词模板
export const AI_PROMPTS = {
  motivation: [
    '请为这个人物设计深层动机：他最渴望什么？最害怕什么？',
    '分析人物的驱动力：什么让他不断前进？什么是他的底线？',
    '探索人物的内心冲突：理想与现实、欲望与道德的矛盾'
  ],
  personality: [
    '描述人物的性格特质：在不同情况下他会如何反应？',
    '展现人物的行为模式：他的习惯、偏好、决策方式',
    '刻画人物的情感表达：喜怒哀乐如何体现？'
  ],
  arc: [
    '设计人物的成长弧线：从起点到终点的变化过程',
    '规划人物的转折点：哪些事件会改变他？',
    '描述人物的蜕变：内在和外在的变化表现'
  ],
  conflict: [
    '创造人物冲突：内在矛盾和外在阻力',
    '设计选择时刻：道德、利益、情感的两难选择',
    '安排成长催化剂：什么会促使人物改变？'
  ]
};

// 人物配置步骤指南
export const CHARACTER_BUILDING_STEPS = [
  {
    step: 1,
    title: '核心身份与背景',
    description: '确定人物的基本信息和成长背景',
    key_questions: [
      '他是谁？叫什么名字？',
      '多大年龄？什么职业？',
      '家庭背景如何？',
      '有什么特殊经历？'
    ]
  },
  {
    step: 2,
    title: '痛点与渴望',
    description: '挖掘人物的核心痛点和深层渴望',
    key_questions: [
      '他最大的缺陷是什么？',
      '内心最深的伤疤是什么？',
      '他最想要获得什么？',
      '什么是他的终极目标？'
    ]
  },
  {
    step: 3,
    title: '标签与能力',
    description: '设定人物的特色标签和核心能力',
    key_questions: [
      '他有什么独特的标签？',
      '最容易被记住的特征？',
      '核心能力是什么？',
      '有什么特殊天赋？'
    ]
  },
  {
    step: 4,
    title: '行动与冲突',
    description: '展现人物的行动模式和冲突应对',
    key_questions: [
      '他会做什么典型行动？',
      '如何应对冲突？',
      '道德选择时的表现？',
      '危机时刻的行为？'
    ]
  },
  {
    step: 5,
    title: '对话与关系',
    description: '塑造人物的说话风格和关系模式',
    key_questions: [
      '他的说话风格如何？',
      '有什么口头禅？',
      '与不同人的关系模式？',
      '如何表达情感？'
    ]
  },
  {
    step: 6,
    title: '高光与低谷',
    description: '设计人物的情感起伏和关键时刻',
    key_questions: [
      '他的高光时刻是什么？',
      '最低谷的时候如何？',
      '情感曲线如何变化？',
      '读者什么时候会感动？'
    ]
  },
  {
    step: 7,
    title: '弧光与蜕变',
    description: '完成人物的成长闭环和最终蜕变',
    key_questions: [
      '他如何克服痛点？',
      '渴望是否实现？',
      '性格有什么变化？',
      '最终的觉悟是什么？'
    ]
  }
]; 