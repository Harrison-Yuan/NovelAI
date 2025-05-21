import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import WorkStepNavigation from '../components/WorkStepNavigation';

// 世界元素类型
interface WorldElement {
  id: string;
  name: string;
  description: string;
}

// 世界设定类型
interface WorldSetting {
  environment: string;
  society: string;
  rules: string;
  history: string;
  uniqueFeatures: string[];
  mysteryElements: MysteryElement[]; // 添加神秘元素
}

// 神秘元素类型
interface MysteryElement {
  id: string;
  title: string;
  category: string;
  description: string;
  revealedToReader: number;
  cluesReleased: number;
  totalClues: number;
  chapters: number[];
  isDisabled: boolean;
  connections: string[];
}

// 神秘元素线索类型
interface MysteryClue {
  mysteryId: string;
  chapter: number;
  content: string;
  revealed: boolean;
}

// 神秘元素示例数据
const initialMysteryElements: MysteryElement[] = [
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

// 神秘元素线索示例数据
const initialMysteryClues: MysteryClue[] = [
  {
    mysteryId: "m1",
    chapter: 1,
    content: "石碑表面有流转的纹路，像是某种未知文字，主角靠近时感到精神共鸣。",
    revealed: true
  },
  {
    mysteryId: "m1",
    chapter: 7,
    content: "月圆之夜，石碑表面浮现出星空图案，与夜空中的星座排列一致。",
    revealed: true
  },
  {
    mysteryId: "m1",
    chapter: 12,
    content: "主角在古籍中发现关于'天元石'的记载，是上古仙人用来记录天道法则的媒介。",
    revealed: false
  },
  {
    mysteryId: "m3",
    chapter: 24,
    content: "石碑背面的符文与主角在秘境中见到的星门图案一致，暗示石碑可能是某种通讯装置。",
    revealed: true
  }
];

const worldElementTypes: WorldElement[] = [
  {
    id: 'medieval',
    name: '中世纪风格',
    description: '骑士、城堡、封建制度、剑与魔法的世界'
  },
  {
    id: 'future',
    name: '未来世界',
    description: '高科技、太空旅行、人工智能、基因工程等元素'
  },
  {
    id: 'modern',
    name: '现代世界',
    description: '当代社会背景，可能带有超自然或奇幻元素'
  },
  {
    id: 'ancient',
    name: '古代文明',
    description: '古埃及、古希腊、古中国等历史文明为背景'
  },
  {
    id: 'postapocalyptic',
    name: '后启示录',
    description: '文明崩溃后的世界，幸存者在废墟中求生存'
  }
];

// 谜题分布数据
const mysteryDistribution = [
  { name: "开篇谜题", value: 35 },
  { name: "中期线索", value: 28 },
  { name: "终局底牌", value: 22 },
  { name: "废弃设定", value: 15 }
];

const WorldbuildingPage: React.FC = () => {
  const navigate = useNavigate();
  const [selectedWorldType, setSelectedWorldType] = useState<string>('');
  const [worldSetting, setWorldSetting] = useState<WorldSetting>({
    environment: '',
    society: '',
    rules: '',
    history: '',
    uniqueFeatures: [],
    mysteryElements: initialMysteryElements // 初始化神秘元素
  });
  const [newFeature, setNewFeature] = useState<string>('');
  const [expandedTab, setExpandedTab] = useState<string>('environment');
  
  // 神秘元素状态
  const [selectedMystery, setSelectedMystery] = useState<string>("m1");
  const [searchQuery, setSearchQuery] = useState("");
  const [generatingMystery, setGeneratingMystery] = useState(false);
  const [mysteryClues, setMysteryClues] = useState<MysteryClue[]>(initialMysteryClues);
  const [showNetworkTip, setShowNetworkTip] = useState(true);
  
  // 过滤后的神秘元素
  const filteredMysteries = worldSetting.mysteryElements.filter(mystery => 
    mystery.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
    mystery.description.toLowerCase().includes(searchQuery.toLowerCase())
  );

  // 当前选中的神秘元素详情
  const selectedMysteryDetails = worldSetting.mysteryElements.find(m => m.id === selectedMystery);
  
  // 当前选中神秘元素的线索
  const mysteryCluesList = mysteryClues.filter(clue => clue.mysteryId === selectedMystery);

  // 添加特殊特性
  const addFeature = () => {
    if (newFeature.trim() && !worldSetting.uniqueFeatures.includes(newFeature.trim())) {
      setWorldSetting({
        ...worldSetting,
        uniqueFeatures: [...worldSetting.uniqueFeatures, newFeature.trim()]
      });
      setNewFeature('');
    }
  };

  // 删除特殊特性
  const removeFeature = (feature: string) => {
    setWorldSetting({
      ...worldSetting,
      uniqueFeatures: worldSetting.uniqueFeatures.filter(f => f !== feature)
    });
  };

  // 生成神秘元素
  const generateMystery = () => {
    setGeneratingMystery(true);
    // 模拟生成谜题的延迟
    setTimeout(() => {
      setGeneratingMystery(false);
    }, 2000);
  };
  
  // 添加神秘元素线索
  const addMysteryClue = (mysteryId: string, chapter: number, content: string) => {
    const newClue: MysteryClue = {
      mysteryId,
      chapter,
      content,
      revealed: false
    };
    setMysteryClues([...mysteryClues, newClue]);
    
    // 更新该神秘元素的线索数量
    const updatedElements = worldSetting.mysteryElements.map(element => {
      if (element.id === mysteryId) {
        return {
          ...element,
          cluesReleased: element.cluesReleased + 1,
          chapters: [...new Set([...element.chapters, chapter])]
        };
      }
      return element;
    });
    
    setWorldSetting({
      ...worldSetting,
      mysteryElements: updatedElements
    });
  };
  
  // 更新神秘元素线索显示状态
  const toggleClueRevealed = (index: number) => {
    const updatedClues = [...mysteryClues];
    updatedClues[index].revealed = !updatedClues[index].revealed;
    setMysteryClues(updatedClues);
  };

  // 跳转到下一步
  const handleSaveAndContinue = () => {
    console.log('保存世界观数据:', { selectedWorldType, worldSetting });
    // 这里将来会导航到创建作品的确认页或下一步
    navigate('/workspace/works/create/confirm');
  };

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-indigo-600 mb-6">构建世界观</h1>
      
      {/* 步骤导航 */}
      <WorkStepNavigation currentStep="worldbuilding" />
      
      <div className="bg-gray-800 rounded-lg p-4 mb-6">
        <p className="text-gray-300">
          世界观是故事的基础，它定义了角色活动的环境、社会规则和历史背景。详细的世界观可以让你的故事更加连贯和有深度。
        </p>
      </div>
      
      {/* 世界类型选择 */}
      <div className="mb-8">
        <h2 className="text-xl font-semibold text-white mb-4">选择基础世界类型</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {worldElementTypes.map(type => (
            <div
              key={type.id}
              className={`p-4 rounded-lg cursor-pointer transition-colors ${
                selectedWorldType === type.id 
                  ? 'bg-indigo-700 border-2 border-indigo-400' 
                  : 'bg-gray-700 hover:bg-gray-600'
              }`}
              onClick={() => setSelectedWorldType(type.id)}
            >
              <h3 className="font-medium text-white">{type.name}</h3>
              <p className="mt-2 text-sm text-gray-300">{type.description}</p>
            </div>
          ))}
        </div>
      </div>
      
      {/* 世界观设定详细区域 */}
      <div className="bg-gray-700 rounded-lg">
        <div className="border-b border-gray-600">
          <nav className="flex overflow-x-auto">
            {['environment', 'society', 'rules', 'history', 'mystery'].map((tab) => (
              <button
                key={tab}
                className={`px-4 py-3 text-sm font-medium transition-colors whitespace-nowrap ${
                  expandedTab === tab 
                    ? 'text-white bg-indigo-600' 
                    : 'text-gray-300 hover:text-white hover:bg-gray-600'
                }`}
                onClick={() => setExpandedTab(tab)}
              >
                {tab === 'environment' && '环境设定'}
                {tab === 'society' && '社会结构'}
                {tab === 'rules' && '规则体系'}
                {tab === 'history' && '历史背景'}
                {tab === 'mystery' && '神秘元素'}
              </button>
            ))}
          </nav>
        </div>
        
        <div className="p-4">
          {/* 环境设定 */}
          {expandedTab === 'environment' && (
            <div>
              <h3 className="text-lg font-medium text-white mb-3">环境设定</h3>
              <p className="text-gray-300 mb-3">描述你的世界的自然环境、地理特征、气候条件等。</p>
              <textarea
                rows={6}
                className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
                placeholder="例如：这是一个被巨大山脉环绕的大陆，常年被雾气笼罩。由于特殊的地理环境，这里形成了独特的魔法生态系统..."
                value={worldSetting.environment}
                onChange={(e) => setWorldSetting({...worldSetting, environment: e.target.value})}
              ></textarea>
            </div>
          )}
          
          {/* 社会结构 */}
          {expandedTab === 'society' && (
            <div>
              <h3 className="text-lg font-medium text-white mb-3">社会结构</h3>
              <p className="text-gray-300 mb-3">描述世界中的社会组织、政治制度、文化习俗、宗教信仰等。</p>
              <textarea
                rows={6}
                className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
                placeholder="例如：社会由七大魔法家族统治，每个家族控制不同的魔法元素..."
                value={worldSetting.society}
                onChange={(e) => setWorldSetting({...worldSetting, society: e.target.value})}
              ></textarea>
            </div>
          )}
          
          {/* 规则体系 */}
          {expandedTab === 'rules' && (
            <div>
              <h3 className="text-lg font-medium text-white mb-3">规则体系</h3>
              <p className="text-gray-300 mb-3">描述这个世界的基本规则，比如魔法系统、科技原理、特殊能力等。</p>
              <textarea
                rows={6}
                className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
                placeholder="例如：魔法来源于世界本身的能量，被称为'源力'。每个人从出生就有固定的源力属性..."
                value={worldSetting.rules}
                onChange={(e) => setWorldSetting({...worldSetting, rules: e.target.value})}
              ></textarea>
            </div>
          )}
          
          {/* 历史背景 */}
          {expandedTab === 'history' && (
            <div>
              <h3 className="text-lg font-medium text-white mb-3">历史背景</h3>
              <p className="text-gray-300 mb-3">描述这个世界的历史事件、起源故事、重要人物等。</p>
              <textarea
                rows={6}
                className="w-full px-3 py-2 bg-gray-800 border border-gray-600 rounded-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
                placeholder="例如：三百年前，一场被称为'大崩解'的灾难改变了整个世界..."
                value={worldSetting.history}
                onChange={(e) => setWorldSetting({...worldSetting, history: e.target.value})}
              ></textarea>
            </div>
          )}
          
          {/* 神秘元素管理 */}
          {expandedTab === 'mystery' && (
            <div>
              <h3 className="text-lg font-medium text-white mb-3">神秘元素管理</h3>
              <p className="text-gray-300 mb-3">管理世界观中的谜团和悬疑元素，控制它们的揭示节奏，保持读者的好奇心。</p>
              
              {showNetworkTip && (
                <div className="bg-indigo-900/40 border border-indigo-500/40 rounded-md p-3 mb-5 relative">
                  <button 
                    className="absolute top-2 right-2 text-gray-400 hover:text-white"
                    onClick={() => setShowNetworkTip(false)}
                  >
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor">
                      <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
                    </svg>
                  </button>
                  <h4 className="text-indigo-300 font-medium mb-1">网文创作提示 (2025)</h4>
                  <p className="text-gray-300 text-sm">
                    根据冰山模型，每章显性设定应遵循公式: 显性设定 = 总设定量 × (1 - 0.8^章节数)。
                    2025年读者耐心阈值已降至12章，建议在前12章揭露足够核心规则保持读者兴趣。
                  </p>
                </div>
              )}
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mt-4">
                {/* 左侧：谜题列表 */}
                <div className="bg-gray-800 rounded-lg p-4">
                  <div className="flex justify-between items-center mb-4">
                    <h4 className="text-white font-medium">神秘元素库</h4>
                    <button 
                      className="px-3 py-1 bg-indigo-500 text-white text-sm rounded-md hover:bg-indigo-600 transition-colors"
                    >
                      添加元素
                    </button>
                  </div>
                  
                  <input
                    type="text"
                    className="w-full px-3 py-2 bg-gray-700 border border-gray-600 rounded-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 mb-4"
                    placeholder="搜索神秘元素..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                  />
                  
                  <div className="space-y-3 overflow-y-auto max-h-60">
                    {filteredMysteries.map(mystery => (
                      <div 
                        key={mystery.id}
                        className={`p-3 rounded-md cursor-pointer transition-colors border ${
                          selectedMystery === mystery.id 
                            ? 'bg-indigo-700 border-indigo-400' 
                            : mystery.isDisabled 
                              ? 'bg-gray-700 border-gray-600 opacity-50' 
                              : 'bg-gray-700 border-gray-600 hover:bg-gray-600'
                        }`}
                        onClick={() => setSelectedMystery(mystery.id)}
                      >
                        <div className="flex justify-between items-start">
                          <div className="flex-1">
                            <h5 className="text-white font-medium">{mystery.title}</h5>
                            <div className="mt-1">
                              <span className={`text-xs px-2 py-0.5 rounded-full ${
                                mystery.category === "开篇谜题" ? "bg-blue-500" : 
                                mystery.category === "中期线索" ? "bg-yellow-500" : 
                                mystery.category === "终局底牌" ? "bg-green-500" : "bg-red-500"
                              }`}>
                                {mystery.category}
                              </span>
                            </div>
                          </div>
                          
                          {/* 新增锁定图标，表示秘密程度 */}
                          {mystery.revealedToReader < 10 && (
                            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 text-gray-300" viewBox="0 0 20 20" fill="currentColor">
                              <path fillRule="evenodd" d="M5 9V7a5 5 0 0110 0v2a2 2 0 012 2v5a2 2 0 01-2 2H5a2 2 0 01-2-2v-5a2 2 0 012-2zm8-2v2H7V7a3 3 0 016 0z" clipRule="evenodd" />
                            </svg>
                          )}
                        </div>
                        <p className="text-gray-300 text-sm mt-2 line-clamp-2">{mystery.description}</p>
                        
                        <div className="mt-2">
                          <div className="flex justify-between text-xs text-gray-400">
                            <span>揭示率: {mystery.revealedToReader}%</span>
                            <span>线索: {mystery.cluesReleased}/{mystery.totalClues}</span>
                          </div>
                          <div className="w-full bg-gray-600 rounded-full h-1.5 mt-1">
                            <div 
                              className="bg-indigo-500 h-1.5 rounded-full" 
                              style={{ width: `${mystery.revealedToReader}%` }}
                            ></div>
                          </div>
                        </div>
                      </div>
                    ))}
                    
                    {filteredMysteries.length === 0 && (
                      <div className="p-4 text-center text-gray-400">
                        未找到匹配的神秘元素
                      </div>
                    )}
                  </div>
                  
                  <div className="mt-4 pt-4 border-t border-gray-600">
                    <h4 className="text-white font-medium mb-3">谜题分布统计</h4>
                    <div className="space-y-1">
                      {mysteryDistribution.map((item, index) => (
                        <div key={index} className="flex justify-between text-sm">
                          <span className="text-gray-300">{item.name}</span>
                          <span className="text-white font-medium">{item.value}%</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
                
                {/* 右侧：选中谜题详情 */}
                {selectedMysteryDetails && (
                  <div className="bg-gray-800 rounded-lg p-4">
                    <div className="flex justify-between items-start">
                      <div>
                        <h4 className="text-white font-medium">{selectedMysteryDetails.title}</h4>
                        <span className={`text-xs px-2 py-0.5 rounded-full ${
                          selectedMysteryDetails.category === "开篇谜题" ? "bg-blue-500" : 
                          selectedMysteryDetails.category === "中期线索" ? "bg-yellow-500" : 
                          selectedMysteryDetails.category === "终局底牌" ? "bg-green-500" : "bg-red-500"
                        }`}>
                          {selectedMysteryDetails.category}
                        </span>
                      </div>
                      <div className="flex space-x-2">
                        <button className="text-gray-300 hover:text-white">
                          <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                            <path d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z" />
                          </svg>
                        </button>
                        <button className="text-red-400 hover:text-red-500">
                          <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                            <path fillRule="evenodd" d="M9 2a1 1 0 00-.894.553L7.382 4H4a1 1 0 000 2v10a2 2 0 002 2h8a2 2 0 002-2V6a1 1 0 100-2h-3.382l-.724-1.447A1 1 0 0011 2H9zM7 8a1 1 0 012 0v6a1 1 0 11-2 0V8zm5-1a1 1 0 00-1 1v6a1 1 0 102 0V8a1 1 0 00-1-1z" clipRule="evenodd" />
                          </svg>
                        </button>
                      </div>
                    </div>
                    
                    <p className="text-gray-300 my-3">{selectedMysteryDetails.description}</p>
                    
                    <div className="mt-4 bg-gray-700 rounded-lg p-3">
                      <h5 className="text-white font-medium mb-2">谜题揭示进度</h5>
                      
                      <div className="mb-3">
                        <div className="flex justify-between text-sm text-gray-300 mb-1">
                          <span>向读者揭示比例</span>
                          <span>{selectedMysteryDetails.revealedToReader}%</span>
                        </div>
                        <div className="w-full bg-gray-600 rounded-full h-2">
                          <div 
                            className="bg-indigo-500 h-2 rounded-full" 
                            style={{ width: `${selectedMysteryDetails.revealedToReader}%` }}
                          ></div>
                        </div>
                      </div>
                      
                      <div className="mb-3">
                        <div className="flex justify-between text-sm text-gray-300 mb-1">
                          <span>已释放线索</span>
                          <span>{selectedMysteryDetails.cluesReleased}/{selectedMysteryDetails.totalClues}</span>
                        </div>
                        <div className="w-full bg-gray-600 rounded-full h-2">
                          <div 
                            className="bg-purple-500 h-2 rounded-full" 
                            style={{ width: `${(selectedMysteryDetails.cluesReleased / selectedMysteryDetails.totalClues) * 100}%` }}
                          ></div>
                        </div>
                      </div>
                      
                      <div className="text-sm text-gray-300">
                        出现章节: {selectedMysteryDetails.chapters.length > 0 
                          ? selectedMysteryDetails.chapters.join(', ') 
                          : '尚未安排'}
                      </div>
                    </div>
                    
                    <div className="mt-4 bg-gray-700 rounded-lg p-3">
                      <h5 className="text-white font-medium mb-2">谜题连接关系</h5>
                      <div className="space-y-2">
                        {selectedMysteryDetails.connections.length > 0 ? (
                          selectedMysteryDetails.connections.map(connId => {
                            const connMystery = worldSetting.mysteryElements.find(m => m.id === connId);
                            return connMystery ? (
                              <div key={connId} className="flex items-center p-2 bg-gray-600 rounded-md">
                                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 text-gray-300 mr-2" viewBox="0 0 20 20" fill="currentColor">
                                  <path d="M11 17a1 1 0 001.447.894l4-2A1 1 0 0017 15V9.236a1 1 0 00-1.447-.894l-4 2a1 1 0 00-.553.894V17zM15.211 6.276a1 1 0 000-1.788l-4.764-2.382a1 1 0 00-.894 0L4.789 4.488a1 1 0 000 1.788l4.764 2.382a1 1 0 00.894 0l4.764-2.382zM4.447 8.342A1 1 0 003 9.236V15a1 1 0 00.553.894l4 2A1 1 0 009 17v-5.764a1 1 0 00-.553-.894l-4-2z" />
                                </svg>
                                <span className="text-white text-sm">{connMystery.title}</span>
                                <span className={`ml-2 text-xs px-1.5 py-0.5 rounded-full ${
                                  connMystery.category === "开篇谜题" ? "bg-blue-500" : 
                                  connMystery.category === "中期线索" ? "bg-yellow-500" : 
                                  connMystery.category === "终局底牌" ? "bg-green-500" : "bg-red-500"
                                }`}>
                                  {connMystery.category}
                                </span>
                              </div>
                            ) : null;
                          })
                        ) : (
                          <p className="text-center text-sm text-gray-400 py-2">此谜题暂无关联元素</p>
                        )}
                      </div>
                      
                      <button 
                        className="w-full mt-3 px-2 py-1.5 bg-gray-600 text-gray-300 hover:bg-gray-500 hover:text-white rounded-md text-sm flex items-center justify-center"
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-1" viewBox="0 0 20 20" fill="currentColor">
                          <path d="M2 11a1 1 0 011-1h2a1 1 0 011 1v5a1 1 0 01-1 1H3a1 1 0 01-1-1v-5zM8 7a1 1 0 011-1h2a1 1 0 011 1v9a1 1 0 01-1 1H9a1 1 0 01-1-1V7zM14 4a1 1 0 011-1h2a1 1 0 011 1v12a1 1 0 01-1 1h-2a1 1 0 01-1-1V4z" />
                        </svg>
                        添加关联谜题
                      </button>
                    </div>
                    
                    <div className="mt-4 bg-gray-700 rounded-lg p-3">
                      <div className="flex justify-between items-center mb-2">
                        <h5 className="text-white font-medium">线索管理</h5>
                        <button className="text-xs text-indigo-400 hover:text-indigo-300">添加线索</button>
                      </div>
                      
                      <div className="space-y-2 max-h-40 overflow-y-auto">
                        {mysteryCluesList.length > 0 ? (
                          mysteryCluesList.map((clue, index) => (
                            <div key={index} className="p-2 bg-gray-600 rounded-md">
                              <div className="flex justify-between items-center">
                                <span className="text-gray-300 text-sm">第{clue.chapter}章线索</span>
                                <div className="flex items-center">
                                  {clue.revealed ? (
                                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 text-green-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 11V7a4 4 0 118 0m-4 8v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2z" />
                                    </svg>
                                  ) : (
                                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                                    </svg>
                                  )}
                                  
                                  <button className="ml-2 text-gray-400 hover:text-white">
                                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor">
                                      <path d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z" />
                                    </svg>
                                  </button>
                                </div>
                              </div>
                              <p className="text-white text-sm mt-1">{clue.content}</p>
                            </div>
                          ))
                        ) : (
                          <p className="text-center text-sm text-gray-400 py-2">此谜题暂无线索点</p>
                        )}
                      </div>
                    </div>
                    
                    <div className="mt-4 bg-gray-700 rounded-lg p-3">
                      <h5 className="text-white font-medium mb-2">AI谜题生成器</h5>
                      
                      <input
                        type="text"
                        className="w-full px-3 py-2 bg-gray-600 border border-gray-500 rounded-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500 mb-3"
                        placeholder="输入谜题提示词，如'远古遗迹'..."
                      />
                      
                      <div className="flex justify-end">
                        <button
                          className="px-3 py-1.5 bg-purple-600 text-white rounded-md hover:bg-purple-700 transition-colors flex items-center"
                          disabled={generatingMystery}
                          onClick={generateMystery}
                        >
                          {generatingMystery ? (
                            <>
                              <svg className="animate-spin -ml-1 mr-2 h-4 w-4 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                              </svg>
                              生成中...
                            </>
                          ) : "生成谜题"}
                        </button>
                      </div>
                    </div>
                    
                    <div className="mt-4 flex justify-end space-x-3">
                      <button
                        className="px-3 py-1.5 bg-gray-600 text-white rounded-md hover:bg-gray-500 transition-colors flex items-center"
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-1" viewBox="0 0 20 20" fill="currentColor">
                          <path d="M2 11a1 1 0 011-1h2a1 1 0 011 1v5a1 1 0 01-1 1H3a1 1 0 01-1-1v-5zM8 7a1 1 0 011-1h2a1 1 0 011 1v9a1 1 0 01-1 1H9a1 1 0 01-1-1V7zM14 4a1 1 0 011-1h2a1 1 0 011 1v12a1 1 0 01-1 1h-2a1 1 0 01-1-1V4z" />
                        </svg>
                        分析分布
                      </button>
                      <button
                        className="px-3 py-1.5 bg-indigo-600 text-white rounded-md hover:bg-indigo-700 transition-colors flex items-center"
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-1" viewBox="0 0 20 20" fill="currentColor">
                          <path fillRule="evenodd" d="M12.395 2.553a1 1 0 00-1.45-.385c-.345.23-.614.558-.822.88-.214.33-.403.713-.57 1.116-.334.804-.614 1.768-.84 2.734a31.365 31.365 0 00-.613 3.58 2.64 2.64 0 01-.945-1.067c-.328-.68-.398-1.534-.398-2.654A1 1 0 005.05 6.05 6.981 6.981 0 003 11a7 7 0 1011.95-4.95c-.592-.591-.98-.985-1.348-1.467-.363-.476-.724-1.063-1.207-2.03zM12.12 15.12A3 3 0 017 13s.879.5 2.5.5c0-1 .5-4 1.25-4.5.5 1 .786 1.293 1.371 1.879A2.99 2.99 0 0113 13a2.99 2.99 0 01-.879 2.121z" clipRule="evenodd" />
                        </svg>
                        应用到作品
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
      
      {/* 特殊特性 */}
      <div className="mt-8">
        <h2 className="text-xl font-semibold text-white mb-4">世界的独特特性</h2>
        <p className="text-gray-300 mb-4">
          添加使你的世界与众不同的特殊元素或概念。
        </p>
        
        <div className="flex mb-4">
          <input
            type="text"
            className="flex-1 px-3 py-2 bg-gray-800 border border-gray-600 rounded-l-md text-white focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500"
            placeholder="例如：漂浮的岛屿、思维连接的生物、永远不停的风暴..."
            value={newFeature}
            onChange={(e) => setNewFeature(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && addFeature()}
          />
          <button
            type="button"
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 rounded-r-md text-white transition-colors"
            onClick={addFeature}
          >
            添加
          </button>
        </div>
        
        {/* 特性列表 */}
        <div className="space-y-2">
          {worldSetting.uniqueFeatures.map((feature, index) => (
            <div key={index} className="flex items-center bg-gray-700 rounded-md p-2">
              <span className="flex-1 text-white">{feature}</span>
              <button
                type="button"
                className="ml-2 text-gray-400 hover:text-red-400"
                onClick={() => removeFeature(feature)}
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                  <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
                </svg>
              </button>
            </div>
          ))}
        </div>
      </div>
      
      {/* AI辅助功能 */}
      <div className="mt-8 bg-gray-800 rounded-lg p-4">
        <h3 className="text-lg font-medium text-white mb-2">AI世界观生成器</h3>
        <p className="text-gray-300 mb-3">让AI帮助你生成世界观元素，或者基于你当前的设定提供建议。</p>
        <div className="flex space-x-3">
          <button
            type="button"
            className="px-4 py-2 bg-purple-600 hover:bg-purple-700 rounded-md text-white transition-colors"
          >
            生成完整世界观
          </button>
          <button
            type="button"
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 rounded-md text-white transition-colors"
          >
            提供创意建议
          </button>
        </div>
      </div>
      
      {/* 导航按钮 */}
      <div className="mt-8 flex justify-between">
        <button
          type="button"
          className="px-4 py-2 bg-gray-600 hover:bg-gray-700 rounded-md text-white transition-colors"
          onClick={() => navigate('/workspace/works/create/genre')}
        >
          返回
        </button>
        <button
          type="button"
          className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 rounded-md text-white transition-colors"
          onClick={handleSaveAndContinue}
        >
          保存并完成
        </button>
      </div>
    </div>
  );
};

export default WorldbuildingPage; 