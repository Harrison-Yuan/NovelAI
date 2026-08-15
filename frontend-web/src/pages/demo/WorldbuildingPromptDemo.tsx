import React, { useState } from 'react';
import { SparklesIcon, TagIcon, PencilIcon } from '@heroicons/react/24/outline';
import { Select, SelectOption } from '@/components/ui/select';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';

const WorldbuildingPromptDemo: React.FC = () => {
  const [selectedGenre, setSelectedGenre] = useState<string>('cyberpunk');
  const [selectedStyle, setSelectedStyle] = useState<string>('tech_rational');
  const [settingType, setSettingType] = useState<string>('location');
  const [keywords, setKeywords] = useState<string[]>(['赛博城市', '人工智能区']);

  // 小说类型选项
  const genreOptions: SelectOption[] = [
    { label: '赛博朋克', value: 'cyberpunk' },
    { label: '东方玄幻', value: 'eastern_fantasy' },
    { label: '西幻', value: 'western_fantasy' },
    { label: '星际文明', value: 'stellar_civilization' },
    { label: '修真文明', value: 'cultivation' },
    { label: '末世危机', value: 'apocalypse' },
    { label: '无CP', value: 'no_cp' },
    { label: '现言', value: 'modern_romance' },
    { label: '古言', value: 'ancient_romance' },
    { label: '系统流', value: 'system_flow' },
    { label: '无限流', value: 'infinite_flow' },
    { label: '区块链叙事', value: 'blockchain_narrative' },
  ];

  // 写作风格选项
  const styleOptions: SelectOption[] = [
    { label: '区块链叙事', value: 'blockchain_narrative' },
    { label: '科技理性', value: 'tech_rational' },
    { label: '赛博霓虹', value: 'cyber_neon' },
    { label: '凝练锋锐', value: 'concise_sharp' },
    { label: '繁复绮丽', value: 'complex_gorgeous' },
    { label: '古雅蕴藉', value: 'classical_elegant' },
    { label: '诗化隐喻', value: 'poetic_metaphor' },
    { label: '黑色幽默', value: 'black_humor' },
    { label: '白话直给', value: 'vernacular_direct' },
    { label: '抒情柔美', value: 'lyrical_soft' },
    { label: '哥特阴郁', value: 'gothic_dark' },
    { label: '极简禅意', value: 'minimalist_zen' },
  ];

  const settingTypes = {
    location: { name: '地点/场景' },
    organization: { name: '组织/势力' },
    culture: { name: '文化/社会' },
    technology: { name: '科技/魔法' },
    history: { name: '历史/背景' },
    character: { name: '人物/种族' },
    economics: { name: '经济/资源' },
    politics: { name: '政治/制度' },
    religion: { name: '宗教/信仰' },
    environment: { name: '环境/生态' }
  };

  // 设定类型选项
  const settingTypeOptions: SelectOption[] = Object.entries(settingTypes).map(([key, type]) => ({
    label: type.name,
    value: key
  }));

  // 关键词选项
  const keywordOptions: SelectOption[] = keywords.filter(k => k.trim()).map(keyword => ({
    label: keyword,
    value: keyword
  }));

  const generatePrompt = () => {
    const workInfo = `
作品信息：
- 作品名称：《数字纪元》
- 小说类型：${genreOptions.find(g => g.value === selectedGenre)?.label}
- 写作风格：${styleOptions.find(s => s.value === selectedStyle)?.label}

世界观设定生成要求：
- 设定类型：${settingTypes[settingType as keyof typeof settingTypes]?.name}
- 目标关键词：${keywords.filter(k => k.trim()).join('、')}

请为以上关键词批量生成详细的世界观设定内容，每个关键词生成800-1000字的详细描述，要求：
1. 与作品的整体类型和风格保持一致
2. 确保设定的逻辑性和可信度
3. 富有想象力和创造性
4. 适合作为小说创作的参考资料
5. 包含具体的细节描述和背景信息

请按以下格式输出：

## 关键词1：[关键词名称]
[详细描述内容]

## 关键词2：[关键词名称]
[详细描述内容]

以此类推...
    `.trim();
    
    return workInfo;
  };

  const generateSingleKeywordPrompt = (keyword: string) => {
    return `
作品信息：
- 作品名称：《数字纪元》
- 小说类型：${genreOptions.find(g => g.value === selectedGenre)?.label}
- 写作风格：${styleOptions.find(s => s.value === selectedStyle)?.label}

世界观设定生成要求：
- 设定类型：${settingTypes[settingType as keyof typeof settingTypes]?.name}
- 关键词：${keyword}

请为关键词"${keyword}"生成详细的世界观设定内容，要求800-1000字，需要包含：
1. 基本定义和概念
2. 在作品世界中的作用和地位
3. 具体的特征和细节描述
4. 与其他设定元素的关联
5. 对故事情节可能产生的影响

请确保内容与作品的整体类型、风格保持一致，具有丰富的想象力和逻辑性。
    `.trim();
  };

  const addKeyword = () => {
    setKeywords([...keywords, '']);
  };

  const updateKeyword = (index: number, value: string) => {
    const newKeywords = [...keywords];
    newKeywords[index] = value;
    setKeywords(newKeywords);
  };

  const removeKeyword = (index: number) => {
    if (keywords.length > 1) {
      setKeywords(keywords.filter((_, i) => i !== index));
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 py-8">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-gray-900 mb-2">世界观设定提示词生成器</h1>
          <p className="text-gray-600">智能生成符合作品设定的世界观内容，提升创作效率和质量</p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* 左侧：配置区域 */}
          <div className="space-y-6">
            <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200">
              <h3 className="text-lg font-semibold text-gray-900 mb-4 flex items-center">
                <SparklesIcon className="w-5 h-5 mr-2" />
                作品基础信息
              </h3>
              
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    作品名称
                  </label>
                  <Input
                    type="text"
                    value="数字纪元"
                    className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                    placeholder="请输入作品名称"
                    readOnly
                  />
                </div>
                
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    小说类型
                  </label>
                  <Select
                    value={selectedGenre}
                    onChange={(value) => setSelectedGenre(value as string)}
                    options={genreOptions}
                    placeholder="选择小说类型"
                    className="w-full"
                  />
                </div>
                
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    写作风格
                  </label>
                  <Select
                    value={selectedStyle}
                    onChange={(value) => setSelectedStyle(value as string)}
                    options={styleOptions}
                    placeholder="选择写作风格"
                    className="w-full"
                  />
                </div>
              </div>
            </div>

            <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200">
              <h3 className="text-lg font-semibold text-gray-900 mb-4 flex items-center">
                <TagIcon className="w-5 h-5 mr-2" />
                世界观设定
              </h3>
              
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    设定类型
                  </label>
                  <Select
                    value={settingType}
                    onChange={(value) => setSettingType(value as string)}
                    options={settingTypeOptions}
                    placeholder="选择设定类型"
                    className="w-full"
                  />
                </div>
                
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    关键词列表
                  </label>
                  <div className="space-y-2">
                    {keywords.map((keyword, index) => (
                      <div key={index} className="flex gap-2">
                        <Input
                          type="text"
                          value={keyword}
                          onChange={(e) => updateKeyword(index, e.target.value)}
                          className="flex-1 px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                          placeholder={`关键词 ${index + 1}`}
                        />
                        {keywords.length > 1 && (
                          <button
                            onClick={() => removeKeyword(index)}
                            className="px-3 py-2 text-red-600 hover:text-red-700 border border-red-300 rounded-lg hover:bg-red-50"
                          >
                            删除
                          </button>
                        )}
                      </div>
                    ))}
                    <button
                      onClick={addKeyword}
                      className="w-full px-3 py-2 text-blue-600 border-2 border-dashed border-blue-300 rounded-lg hover:bg-blue-50 transition-colors"
                    >
                      + 添加关键词
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* 右侧：提示词预览 */}
          <div className="space-y-6">
            <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200">
              <h3 className="text-lg font-semibold text-gray-900 mb-4 flex items-center">
                <SparklesIcon className="w-5 h-5 mr-2" />
                批量生成提示词
              </h3>
              
              <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 max-h-96 overflow-y-auto">
                <pre className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed">
                  {generatePrompt()}
                </pre>
              </div>
            </div>

            <div className="bg-white rounded-lg p-6 shadow-sm border border-gray-200">
              <h3 className="text-lg font-semibold text-gray-900 mb-4 flex items-center">
                <PencilIcon className="w-5 h-5 mr-2" />
                单个关键词提示词
              </h3>
              
              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  选择关键词预览
                </label>
                <Select
                  onChange={(selectedKeyword) => {
                    if (selectedKeyword) {
                      const promptElement = document.getElementById('single-prompt');
                      if (promptElement) {
                        promptElement.textContent = generateSingleKeywordPrompt(selectedKeyword as string);
                      }
                    }
                  }}
                  options={keywordOptions}
                  placeholder="选择一个关键词"
                  className="w-full"
                />
              </div>
              
              <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 max-h-96 overflow-y-auto">
                <pre id="single-prompt" className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed">
                  请选择一个关键词查看单个生成提示词
                </pre>
              </div>
            </div>
          </div>
        </div>

        {/* 特性说明 */}
        <div className="mt-8 bg-blue-50 border border-blue-200 rounded-lg p-6">
          <h3 className="text-lg font-semibold text-blue-900 mb-3">
            ✨ 提示词增强特性
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm text-blue-800">
            <div>
              <h4 className="font-medium mb-2">作品信息融合</h4>
              <ul className="space-y-1">
                <li>• 自动包含作品名称、类型、风格</li>
                <li>• 确保生成内容与作品设定一致</li>
                <li>• 提供更准确的生成指导</li>
                <li>• 增强世界观的整体连贯性</li>
              </ul>
            </div>
            <div>
              <h4 className="font-medium mb-2">智能提示词生成</h4>
              <ul className="space-y-1">
                <li>• 根据设定类型调整生成要求</li>
                <li>• 支持批量和单个关键词生成</li>
                <li>• 提供详细的创作指导</li>
                <li>• 确保内容质量和一致性</li>
              </ul>
            </div>
          </div>
        </div>

        <div className="mt-6 text-center">
          <a
            href="/workspace/works/create/worldbuilding"
            className="inline-flex items-center text-blue-600 hover:text-blue-700 text-sm font-medium"
          >
            → 前往世界观构建页面体验完整功能
          </a>
        </div>
      </div>
    </div>
  );
};

export default WorldbuildingPromptDemo;