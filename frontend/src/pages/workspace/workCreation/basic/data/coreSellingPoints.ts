/**
 * 核心卖点数据定义
 * 基于核心卖点.md文件的枚举定义
 */

export interface CoreSellingPoint {
  id: string;
  name: string;
  description: string;
  category: string;
  coreAttraction: string;
  examples?: string[];
}

// 核心卖点分类
export const sellingPointCategories = {
  system: '系统流',
  external: '外挂流', 
  knowledge: '知识/信息差流',
  innate: '天赋/体质流',
  anti_routine: '反套路/解构流'
};

// 分类标签映射
export const sellingPointCategoryLabels = {
  system: '系统流',
  external: '外挂流',
  knowledge: '知识/信息差流', 
  innate: '天赋/体质流',
  anti_routine: '反套路/解构流'
};

// 核心卖点数据
export const coreSellingPoints: CoreSellingPoint[] = [
  // 系统流
  {
    id: 'attribute_point_system',
    name: '属性加点系统',
    description: '主角可以通过完成任务或打怪获得属性点，自由分配到力量、敏捷、智力等基础属性上，实现简单粗暴的实力增长。',
    category: 'system',
    coreAttraction: '成长路径清晰，选择自由，有很强的RPG游戏代入感',
    examples: ['属性面板', '自由加点', 'RPG成长']
  },
  {
    id: 'check_in_system',
    name: '签到打卡系统',
    description: '主角每天或在特定地点"签到"，就能获得随机或固定的奖励，如神级功法、稀有丹药、强大宠物等。',
    category: 'system',
    coreAttraction: '轻松不肝，每天都有稳定的期待感和"开盲盒"的惊喜',
    examples: ['每日签到', '随机奖励', '开盲盒']
  },
  {
    id: 'quest_system',
    name: '任务发布系统',
    description: '系统会向主角发布各种主线、支线任务，完成任务即可获得丰厚奖励。任务失败通常会有惩罚。',
    category: 'system',
    coreAttraction: '解决了"主角下一步该干嘛"的问题，为主角提供了明确的行动动机和源源不断的冲突',
    examples: ['任务系统', '目标明确', '奖惩机制']
  },
  {
    id: 'simulation_management_system',
    name: '模拟经营/养成系统',
    description: '主角需要经营一个宗门、一个家族、一个国家或一个农场。系统会提供各种经营和养成的辅助功能。',
    category: 'system',
    coreAttraction: '满足"种田"和"养成"的乐趣，看着自己经营的势力从小到大，获得成就感',
    examples: ['经营管理', '势力发展', '养成乐趣']
  },
  {
    id: 'villain_special_role_system',
    name: '反派/特殊身份系统',
    description: '系统强制主角扮演某个特殊角色，如"天命大反派"、"舔狗"等，并要求做出符合身份的行为才能获得奖励。',
    category: 'system',
    coreAttraction: '角色扮演的新奇感，以及主角在"身不由己"的情况下如何"反套路"操作的趣味性',
    examples: ['身份扮演', '反套路', '特殊角色']
  },
  {
    id: 'deduction_simulator_system',
    name: '推演/模拟器系统',
    description: '系统可以消耗点数进行未来模拟或功法推演，让主角能预知危险、获得最优解、或创造出独一无二的功法。',
    category: 'system',
    coreAttraction: '运筹帷幄的掌控感，以及"如果当初我那么做会怎样"的模拟乐趣',
    examples: ['未来模拟', '最优解', '掌控感']
  },
  {
    id: 'entry_affix_system',
    name: '词条/词缀系统',
    description: '主角能看到万事万物的"词条"或"词缀"（如【锋利】、【残破】、【被诅咒的】），并可以对其进行编辑、剥离和添加。',
    category: 'system',
    coreAttraction: '极高的自由度和创造性，万物皆可"附魔"的新奇体验',
    examples: ['词条编辑', '万物附魔', '创造性']
  },

  // 外挂流
  {
    id: 'old_master_ring',
    name: '老爷爷流',
    description: '经典流派。主角会从某个不起眼的物品（如戒指、吊坠）中唤醒一个上古强者的残魂，成为其导师。',
    category: 'external',
    coreAttraction: '导师提供了知识、功法和靠山，满足了读者对"名师指路"的渴望',
    examples: ['上古导师', '名师指路', '传承功法']
  },
  {
    id: 'divine_artifact',
    name: '神器/法宝流',
    description: '主角开局就获得一件拥有逆天功能的法宝，如能够加速时间的宝塔、能够复制万物的镜子、内含一个世界的画卷等。',
    category: 'external',
    coreAttraction: '对强大功能的好奇心，以及看主角如何利用这个功能"不当人"',
    examples: ['逆天法宝', '强大功能', '不当人']
  },
  {
    id: 'pet_summoning_flow',
    name: '宠物/召唤流',
    description: '主角的核心战斗力来自于他培养的宠物或他召唤的生物。宠物自身有独立的成长和进化路线。',
    category: 'external',
    coreAttraction: '养成的乐趣，与宠物并肩作战的伙伴情谊，以及收集各种奇特宠物的满足感',
    examples: ['宠物养成', '伙伴情谊', '收集乐趣']
  },

  // 知识/信息差流
  {
    id: 'rebirth_foreknowledge',
    name: '重生先知',
    description: '主角重生回到过去，知晓未来的所有重大事件、机缘和灾难。',
    category: 'knowledge',
    coreAttraction: '"弥补遗憾"的爽快感，以及看主角如何利用信息差抢占先机、布局天下',
    examples: ['重生回归', '先知预言', '信息差']
  },
  {
    id: 'transmigration_plagiarism',
    name: '穿越文抄公',
    description: '主角穿越到平行世界，利用地球的文化作品（诗词、歌曲、小说、电影）在这个世界大放异彩。',
    category: 'knowledge',
    coreAttraction: '文化碾压的优越感，以及重温经典作品的怀旧感',
    examples: ['文化碾压', '经典重温', '文抄公']
  },
  {
    id: 'player_fourth_scourge',
    name: '玩家/第四天灾流',
    description: '主角知道自己所处的世界是一个游戏，或者他能像玩家一样看到面板、接到任务，甚至可以召唤地球玩家群体降临。',
    category: 'knowledge',
    coreAttraction: '利用游戏BUG和机制的降维打击，以及玩家群体"不讲武德"的行事风格带来的趣味性',
    examples: ['游戏机制', '降维打击', '玩家群体']
  },
  {
    id: 'modern_knowledge_farming',
    name: '现代知识种田流',
    description: '主角利用现代的科学、工程、农业、医学等知识，在一个落后的世界进行"技术爆炸"式的建设和发展。',
    category: 'knowledge',
    coreAttraction: '技术碾压的爽快感，以及建设和改变世界的巨大成就感',
    examples: ['技术碾压', '科学建设', '世界改变']
  },

  // 天赋/体质流
  {
    id: 'special_bloodline_physique',
    name: '特殊血脉/体质',
    description: '主角拥有传说中的神之血脉或万古无一的特殊体质，天生就具备某种强大的能力或修炼优势。',
    category: 'innate',
    coreAttraction: '"天选之子"的宿命感和与生俱来的优越感',
    examples: ['神之血脉', '天选之子', '修炼优势']
  },
  {
    id: 'concept_rule_manipulation',
    name: '概念/规则改写',
    description: '主角的能力非常抽象，能够影响世界的底层规则。例如"言出法随"、"因果律武器"、"无限复活"、"概率修改"等。',
    category: 'innate',
    coreAttraction: '对"不讲道理"的强大能力的向往，以及看主角如何用这种BUG级能力解决问题',
    examples: ['言出法随', '因果律', '规则改写']
  },
  {
    id: 'super_comprehension_learning',
    name: '超强悟性/学习能力',
    description: '主角可能出身平凡，但拥有逆天的学习和领悟能力，任何功法一看就会，一学就精，甚至能举一反三，推陈出新。',
    category: 'innate',
    coreAttraction: '"学神"碾压"学渣"的快感，满足了对终极天赋的想象',
    examples: ['逆天悟性', '一学就会', '举一反三']
  },

  // 反套路/解构流
  {
    id: 'narration_roast_flow',
    name: '旁白/吐槽流',
    description: '主角能听到一个无处不在的旁白或吐槽声音，这个声音会剧透、会吐槽、会提供任务，甚至会与主角互动。',
    category: 'anti_routine',
    coreAttraction: '幽默感和新奇的阅读体验，以及"官方吐槽"带来的乐趣',
    examples: ['官方吐槽', '旁白互动', '幽默体验']
  },
  {
    id: 'setting_edit_fourth_wall',
    name: '设定修改/打破第四墙',
    description: '主角拥有某种能力，可以修改自己或他人的设定，或者能够意识到自己是小说角色，甚至能与作者互动。',
    category: 'anti_routine',
    coreAttraction: '对故事本身进行"元操作"的至高掌控感和新奇感',
    examples: ['设定修改', '第四墙', '元操作']
  }
];

// 根据分类获取核心卖点
export const getSellingPointsByCategory = (category: string): CoreSellingPoint[] => {
  return coreSellingPoints.filter(point => point.category === category);
};

// 获取所有分类
export const getAllCategories = (): string[] => {
  return Object.keys(sellingPointCategories);
};