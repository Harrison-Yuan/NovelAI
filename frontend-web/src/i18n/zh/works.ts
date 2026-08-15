// 作品管理相关翻译

// 作品创建流程翻译
export const createWork = {
  stepBar: [
    { label: '核心创作', sub: '灵感与世界观' },
    { label: '角色与情节', sub: '人物与矛盾' },
    { label: '执行阶段', sub: '章节与初稿' },
    { label: '优化阶段', sub: '逻辑与文学' },
  ],
  
  step1: {
    title: '核心创作',
    subtitle: '确立作品基础构想，打造独特世界观',
    inspiration: '灵感获取与核心确立',
    genre: '确定类型与主题',
    worldbuilding: '世界观构建',
    next: '下一步',
    inspirationDesc: '确立作品核心创意，捕捉灵感，定义作品的核心概念和价值观',
    genreDesc: '选择适合故事的类型与形式，确定主题与情感基调',
    worldbuildingDesc: '构建故事发生的世界背景、设定与规则体系',
  },
  
  step2: {
    title: '角色与情节设计',
    subtitle: '塑造鲜活人物，构建引人入胜的故事冲突',
    characters: '人物塑造',
    conflicts: '矛盾体系搭建',
    outline: '大纲架构',
    prev: '上一步',
    next: '下一步',
    charactersDesc: '创建丰满、立体的角色，设定其背景、动机、性格特点和成长轨迹',
    conflictsDesc: '搭建内外冲突与对立，构造引人入胜的矛盾与悬念体系',
    outlineDesc: '设计故事架构、情节发展脉络和关键节点转折',
  },
  
  step3: {
    title: '执行阶段',
    subtitle: '将大纲转化为具体章节与初稿',
    chapters: '章节拆解',
    draft: '初稿撰写',
    prev: '上一步',
    next: '下一步',
    chaptersDesc: '将大纲拆分为具体章节，确定每章重点与场景安排',
    draftDesc: '创作小说初稿，实现从构思到文本的转化',
  },
  
  step4: {
    title: '优化阶段',
    subtitle: '完善细节，提升文学品质',
    logic: '逻辑校验',
    style: '文学性打磨',
    prev: '上一步',
    finish: '完成创建',
    logicDesc: '检查故事内部逻辑，确保情节、人物行为连贯一致',
    styleDesc: '提升文本表达质量，增强文学性和艺术感染力',
  },
  
  quickEntry: {
    done: '已完成',
    configure: '去配置',
    mock: '模拟完成',
  },
  
  completion: {
    success: '作品创建完成！',
  },
};

// 作品列表页面翻译
export const worksList = {
  title: '我的作品',
  emptyText: '暂无作品，开始创作吧',
  createButton: '创建新作品',
  searchPlaceholder: '搜索作品标题',
  filter: {
    all: '全部',
    recent: '最近编辑',
    completed: '已完成',
    ongoing: '创作中',
  },
  sort: {
    newest: '最新创建',
    oldest: '最早创建',
    nameAsc: '名称升序',
    nameDesc: '名称降序',
  },
  card: {
    words: '字数',
    chapters: '章节',
    lastEdit: '最后编辑',
  },
};

export default {
  createWork,
  worksList,
}; 