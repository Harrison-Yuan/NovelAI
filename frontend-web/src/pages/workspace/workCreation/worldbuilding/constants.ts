import { 
  GlobeAltIcon,
  BuildingLibraryIcon,
  ScaleIcon,
  ClockIcon
} from '@heroicons/react/24/outline';
import { WorldElement, WorldTab, MysteryElement } from './types';

// 世界元素类型定义
export const worldElementTypes: WorldElement[] = [
  {
    id: 'medieval',
    name: '中世纪风格',
    description: '骑士、城堡、封建制度、剑与魔法的世界',
    icon: '🏰',
    color: 'amber'
  },
  {
    id: 'future',
    name: '未来世界',
    description: '高科技、太空旅行、人工智能、基因工程等元素',
    icon: '🚀',
    color: 'blue'
  },
  {
    id: 'modern',
    name: '现代世界',
    description: '当代社会背景，可能带有超自然或奇幻元素',
    icon: '🏙️',
    color: 'gray'
  },
  {
    id: 'ancient',
    name: '古代文明',
    description: '古埃及、古希腊、古中国等历史文明为背景',
    icon: '🏛️',
    color: 'yellow'
  },
  {
    id: 'postapocalyptic',
    name: '后启示录',
    description: '文明崩溃后的世界，幸存者在废墟中求生存',
    icon: '🌆',
    color: 'red'
  }
];

// 神秘元素示例数据
export const initialMysteryElements: MysteryElement[] = [
  {
    id: "m1",
    title: "天元石碑",
    category: "开篇谜题",
    description: "主角在遗迹中发现的神秘石碑，上面的文字会随时间变化，似乎在暗示修真界的起源秘密。",
    revealedToReader: 15,
    cluesReleased: 2,
    totalClues: 7,
    chapters: [1, 7],
    isDisabled: false,
    connections: ["m3", "m7"]
  },
  {
    id: "m2",
    title: "师门隐秘",
    category: "中期线索",
    description: "主角的师傅身世成谜，暗中传授主角的功法与宗门正统相悖，背后与上古仙族有关。",
    revealedToReader: 30,
    cluesReleased: 3,
    totalClues: 5,
    chapters: [4, 12, 18],
    isDisabled: false,
    connections: ["m5"]
  },
  {
    id: "m3",
    title: "天外来客",
    category: "终局底牌",
    description: "修真界外实际存在更高级的文明，他们将修真体系作为一种实验，通过石碑监测人类修炼者的发展。",
    revealedToReader: 5,
    cluesReleased: 1,
    totalClues: 10,
    chapters: [24],
    isDisabled: false,
    connections: ["m1", "m4"]
  }
];

// 世界观设定标签页配置
export const worldTabs: WorldTab[] = [
  {
    id: 'environment',
    name: '环境设定',
    icon: GlobeAltIcon,
    color: 'blue',
    description: '描述世界的自然环境、地理特征、气候条件等核心要素',
    placeholder: '例如：这是一个被巨大山脉环绕的大陆，常年被雾气笼罩。由于特殊的地理环境，这里形成了独特的魔法生态系统...',
    tips: '建议包含：地理位置、气候特征、自然资源、特殊地貌等'
  },
  {
    id: 'society',
    name: '社会结构',
    icon: BuildingLibraryIcon,
    color: 'purple',
    description: '描述世界中的社会组织、政治制度、文化习俗、宗教信仰等',
    placeholder: '例如：社会由七大魔法家族统治，每个家族控制不同的魔法元素...',
    tips: '建议包含：政治体制、社会阶层、文化传统、价值观念等'
  },
  {
    id: 'rules',
    name: '规则体系',
    icon: ScaleIcon,
    color: 'green',
    description: '定义世界的运行规则、力量体系、限制条件等',
    placeholder: '例如：魔法需要消耗精神力，过度使用会导致灵魂损伤...',
    tips: '建议包含：力量体系、法律制度、技术限制、禁忌条件等'
  },
  {
    id: 'history',
    name: '历史背景',
    icon: ClockIcon,
    color: 'orange',
    description: '构建世界的历史脉络、重要事件、传奇人物等',
    placeholder: '例如：千年前的神魔大战改变了世界格局，古老的封印开始松动...',
    tips: '建议包含：重要事件、传奇人物、文明发展、历史遗迹等'
  }
];

// AI生成提示词模板
export const getAIPrompts = (selectedWorldType: string) => ({
  environment: `作为一名专业的小说世界观设计师，请为以下类型的世界创建详细的环境设定：${selectedWorldType || '奇幻世界'}。

请包含以下要素：
- 地理环境和地形特征
- 气候条件和季节变化  
- 自然资源分布
- 特殊地貌或奇观
- 生态系统特点

要求：内容丰富具体，有画面感，字数控制在200-300字。`,

  society: `作为一名专业的小说世界观设计师，请为以下类型的世界创建详细的社会结构设定：${selectedWorldType || '奇幻世界'}。

请包含以下要素：
- 政治制度和权力结构
- 社会阶层和等级制度
- 文化传统和价值观念
- 宗教信仰体系
- 经济贸易模式

要求：逻辑清晰合理，有层次感，字数控制在200-300字。`,

  rules: `作为一名专业的小说世界观设计师，请为以下类型的世界创建详细的规则体系：${selectedWorldType || '奇幻世界'}。

请包含以下要素：
- 力量/能力体系设定
- 法律制度和社会规范
- 技术发展水平限制
- 禁忌和限制条件
- 世界运行的基本法则

要求：设定合理有趣，有冲突潜力，字数控制在200-300字。`,

  history: `作为一名专业的小说世界观设计师，请为以下类型的世界创建详细的历史背景：${selectedWorldType || '奇幻世界'}。

请包含以下要素：
- 重要历史事件和转折点
- 传奇人物和英雄事迹
- 文明发展脉络
- 重大战争或冲突
- 历史遗迹和传说

要求：有史诗感和传奇色彩，为故事埋下伏笔，字数控制在200-300字。`
}); 