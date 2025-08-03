import { InputConfig } from './components/CharacterInputComponents';
import { COMMON_FLAWS, CHARACTER_TAGS, SPEECH_STYLES } from './constants';

// 步骤1：核心身份与背景
export const step1Configs: InputConfig[] = [
  {
    type: 'text',
    label: '姓名',
    field: 'name',
    placeholder: '角色的姓名'
  },
  {
    type: 'text',
    label: '年龄',
    field: 'age',
    inputType: 'number',
    min: 0,
    max: 200
  },
  {
    type: 'text',
    label: '性别',
    field: 'gender',
    placeholder: '男/女/其他'
  },
  {
    type: 'text',
    label: '职业',
    field: 'occupation',
    placeholder: '角色的职业或身份'
  },
  {
    type: 'text',
    label: '社会地位',
    field: 'social_status',
    placeholder: '在社会中的地位和影响力'
  },
  {
    type: 'text',
    label: '家庭背景',
    field: 'family_background',
    placeholder: '家庭出身、经济状况、家族历史等',
    multiline: true,
    rows: 3
  },
  {
    type: 'text',
    label: '成长经历',
    field: 'growth_experience',
    placeholder: '重要的成长阶段和经历',
    multiline: true,
    rows: 3
  },
  {
    type: 'tag',
    label: '特殊遭遇',
    field: 'special_encounters',
    suggestions: ['车祸', '失去亲人', '获得传承', '意外觉醒', '被人背叛', '流落街头', '被收养', '意外穿越', '重病经历', '意外财富', '导师出现', '命运转折'],
    maxTags: 5
  }
];

// 步骤2：痛点与渴望
export const step2Configs: InputConfig[] = [
  {
    type: 'tag',
    label: '痛点/缺陷',
    field: 'pain_points',
    suggestions: COMMON_FLAWS,
    maxTags: 6
  },
  {
    type: 'text',
    label: '核心创伤',
    field: 'core_wound',
    placeholder: '最深层的心理创伤或伤疤',
    multiline: true,
    rows: 4
  },
  {
    type: 'tag',
    label: '未解决问题',
    field: 'unresolved_issues',
    suggestions: ['身世之谜', '仇人在逃', '能力缺失', '情感纠葛', '道德愧疚', '责任重担', '失踪的人', '隐藏的秘密', '未完成的使命', '破碎的关系'],
    maxTags: 4
  },
  {
    type: 'tag',
    label: '渴望列表',
    field: 'desires',
    suggestions: ['变强', '复仇', '保护家人', '寻找真相', '获得认可', '自由自在', '拯救世界', '回到过去', '重获新生', '证明自己', '找到归属'],
    maxTags: 6
  },
  {
    type: 'text',
    label: '终极目标',
    field: 'ultimate_goal',
    placeholder: '人物最终想要达成的目标',
    multiline: true,
    rows: 3
  }
];

// 步骤3：标签与能力
export const step3Configs: InputConfig[] = [
  {
    type: 'tag',
    label: '独特标签',
    field: 'unique_tags',
    suggestions: CHARACTER_TAGS.archetype,
    maxTags: 4
  },
  {
    type: 'tag',
    label: '易记特征',
    field: 'memorable_traits',
    suggestions: ['总是迟到', '爱吃甜食', '怕黑', '路痴', '记忆力超群', '话很少', '爱笑', '容易脸红', '喜欢音乐', '爱读书', '收集癖好', '完美主义'],
    maxTags: 5
  },
  {
    type: 'tag',
    label: '核心能力',
    field: 'core_abilities',
    suggestions: ['剑术', '魔法', '医术', '机械', '领导力', '分析能力', '格斗', '潜行', '射击', '驾驶', '谈判', '治疗', '预知', '心理学'],
    maxTags: 6
  },
  {
    type: 'tag',
    label: '特殊天赋',
    field: 'special_talents',
    suggestions: ['过目不忘', '直觉敏锐', '共情能力', '艺术天赋', '运动神经', '语言天赋', '音乐天赋', '计算能力', '空间感知', '时间感知', '危险感知'],
    maxTags: 4
  },
  {
    type: 'tag',
    label: '金手指/外挂',
    field: 'golden_fingers',
    suggestions: ['系统', '空间', '重生', '预知', '不死', '吸收', '复制', '时停', '读心', '透视', '瞬移', '治愈', '变身', '召唤'],
    maxTags: 3
  }
];

// 步骤4：行动与冲突
export const step4Configs: InputConfig[] = [
  {
    type: 'tag',
    label: '典型行动',
    field: 'typical_actions',
    suggestions: ['先观察再行动', '冲动直接', '团队合作', '独自解决', '寻求帮助', '逃避问题', '正面对抗', '迂回战术', '以智取胜', '以力服人'],
    maxTags: 5
  },
  {
    type: 'tag',
    label: '决策模式',
    field: 'decision_patterns',
    suggestions: ['理性分析', '直觉判断', '征求意见', '拖延犹豫', '快速决断', '权衡利弊', '情感驱动', '经验导向', '风险评估', '完美主义'],
    maxTags: 4
  },
  {
    type: 'tag',
    label: '冲突应对',
    field: 'conflict_responses',
    suggestions: ['正面对抗', '协商谈判', '寻求妥协', '回避逃离', '寻求支援', '以智取胜', '以德服人', '强硬压制', '分化瓦解', '借力打力'],
    maxTags: 5
  },
  {
    type: 'tag',
    label: '道德选择',
    field: 'moral_choices',
    suggestions: ['坚持正义', '为达目的不择手段', '保护无辜', '复仇至上', '宽恕为怀', '以牙还牙', '牺牲小我', '自我优先', '中庸之道', '灵活变通'],
    maxTags: 4
  },
  {
    type: 'tag',
    label: '危机行为',
    field: 'crisis_behaviors',
    suggestions: ['冷静应对', '慌乱失措', '保护他人', '自我保护', '寻求解决', '破釜沉舟', '团结他人', '独自承担', '临机应变', '坚持信念'],
    maxTags: 4
  }
];

// 步骤5：对话与关系
export const step5Configs: InputConfig[] = [
  {
    type: 'select',
    label: '说话风格',
    field: 'speaking_style',
    options: SPEECH_STYLES,
    placeholder: '选择说话风格',
    defaultValue: 'logical'
  },
  {
    type: 'tag',
    label: '口头禅',
    field: 'catchphrases',
    suggestions: ['确实', '没错', '怎么说呢', '总之', '不过', '话说回来', '对吧', '可能吧', '你懂的', '说实话', '老实说', '坦白讲'],
    maxTags: 4
  },
  {
    type: 'text',
    label: '用词风格',
    field: 'vocabulary_style',
    placeholder: '正式/随意/文艺/粗俗/古典/现代等'
  },
  {
    type: 'complex',
    label: '关系模式',
    field: 'relationship_patterns',
    subFields: [
      { key: 'with_allies', label: '与盟友', placeholder: '描述与盟友的相处方式' },
      { key: 'with_enemies', label: '与敌人', placeholder: '描述与敌人的对抗方式' },
      { key: 'with_lovers', label: '与恋人', placeholder: '描述与恋人的情感模式' },
      { key: 'with_family', label: '与家人', placeholder: '描述与家人的关系模式' }
    ]
  }
];

// 步骤6：高光与低谷
export const step6Configs: InputConfig[] = [
  {
    type: 'text',
    label: '情感曲线',
    field: 'emotional_curve',
    placeholder: '描述人物的整体情感变化轨迹',
    multiline: true,
    rows: 4
  },
  {
    type: 'array',
    label: '高光时刻',
    field: 'highlight_moments',
    subFields: [
      { key: 'description', label: '时刻描述', placeholder: '描述这个高光时刻' },
      { key: 'impact', label: '影响', placeholder: '这个时刻的影响和意义' },
      { key: 'reader_emotion', label: '读者情感', placeholder: '期望引发的读者情感' }
    ]
  },
  {
    type: 'array',
    label: '低谷时刻',
    field: 'low_valley_moments',
    subFields: [
      { key: 'description', label: '时刻描述', placeholder: '描述这个低谷时刻' },
      { key: 'growth_trigger', label: '成长触发点', placeholder: '这个时刻如何触发成长' },
      { key: 'recovery_method', label: '恢复方法', placeholder: '如何从低谷中恢复' }
    ]
  }
];

// 步骤7：弧光与蜕变
export const step7Configs: InputConfig[] = [
  {
    type: 'text',
    label: '成长完成度',
    field: 'growth_completion',
    placeholder: '人物成长的完成程度和表现',
    multiline: true,
    rows: 3
  },
  {
    type: 'text',
    label: '痛点解决',
    field: 'pain_resolution',
    placeholder: '如何克服或解决核心痛点',
    multiline: true,
    rows: 3
  },
  {
    type: 'text',
    label: '渴望实现',
    field: 'desire_fulfillment',
    placeholder: '渴望是否实现以及实现方式',
    multiline: true,
    rows: 3
  },
  {
    type: 'text',
    label: '最终觉悟',
    field: 'final_realization',
    placeholder: '人物在故事结尾获得的深刻认知',
    multiline: true,
    rows: 3
  },
  {
    type: 'array',
    label: '性格变化',
    field: 'character_changes',
    subFields: [
      { key: 'before', label: '变化前', placeholder: '描述变化前的状态' },
      { key: 'after', label: '变化后', placeholder: '描述变化后的状态' },
      { key: 'evidence', label: '变化证据', placeholder: '证明这种变化的具体表现' }
    ]
  }
];

// 步骤配置映射
export const stepConfigsMap: { [key: number]: InputConfig[] } = {
  1: step1Configs,
  2: step2Configs,
  3: step3Configs,
  4: step4Configs,
  5: step5Configs,
  6: step6Configs,
  7: step7Configs
};

// 步骤对应的数据段名称映射
export const stepSectionMap: { [key: number]: string } = {
  1: 'identity',
  2: 'pain_and_desire',
  3: 'tags_and_abilities',
  4: 'action_and_conflict',
  5: 'dialogue_and_relations',
  6: 'highs_and_lows',
  7: 'transformation'
};