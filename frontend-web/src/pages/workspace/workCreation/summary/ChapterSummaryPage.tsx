import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import { useCurrentWork } from '@/hooks/useCurrentWork';
import {
  DocumentTextIcon,
  SparklesIcon,
  PlayIcon,
  PauseIcon,
  ArrowLeftIcon,
  CheckCircleIcon,
  ClipboardIcon,
  TrashIcon,
  PlusIcon
} from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import EditableMarkdownBox from '@/components/ui/EditableMarkdownBox';
import { message } from '@/components/ui';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { UniversalActionBar } from '@/components/common';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import { WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';

// 章节摘要数据结构
interface ChapterSummary {
  chapterNumber: number;
  title: string;
  summary: string;
  keyEvents: string[];
  characters: string[];
  status: 'pending' | 'generating' | 'completed' | 'error';
}

// 元大纲数据结构（从上一阶段获取）
interface MetaOutline {
  totalChapters: number;
  mainPlotline: string;
  characterArcs: string[];
  themes: string[];
}

const ChapterSummaryPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const { getCurrentWorkId, currentWork } = useCurrentWork();
  
  // 状态管理
  const [metaOutline, setMetaOutline] = useState<MetaOutline | null>(null);
  const [chapterSummaries, setChapterSummaries] = useState<ChapterSummary[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [currentGeneratingChapter, setCurrentGeneratingChapter] = useState<number | null>(null);
  const [streamingContent, setStreamingContent] = useState('');
  const [selectedChapter, setSelectedChapter] = useState<number>(1);
  const [customPrompt, setCustomPrompt] = useState('');
  const [showPromptEditor, setShowPromptEditor] = useState(false);
  const [saving, setSaving] = useState(false);
  
  // 当前步骤为第5步（章节摘要）
  const [currentStep] = useState(5);
  
  // 获取全局状态
  const globalWorkId = currentWork?.id;
  const isCreatePath = location.pathname.includes('/create/');
  
  // 判断模式：有全局作品ID则为编辑模式，否则为创建模式
  const workId = globalWorkId;


  
  // 模拟元大纲数据
  useEffect(() => {
    const mockMetaOutline: MetaOutline = {
      totalChapters: 20,
      mainPlotline: "少年林舟从平凡弟子成长为修仙界传奇的励志故事",
      characterArcs: [
        "林舟：从自卑少年到自信强者的成长",
        "师父：从严厉导师到慈父般的关怀",
        "师姐：从冷漠到温暖的情感转变"
      ],
      themes: ["成长与蜕变", "师徒情深", "正义与邪恶的较量", "友情与爱情"]
    };
    setMetaOutline(mockMetaOutline);
    
    // 初始化章节摘要数组
    const initialSummaries: ChapterSummary[] = Array.from({ length: mockMetaOutline.totalChapters }, (_, index) => ({
      chapterNumber: index + 1,
      title: '',
      summary: '',
      keyEvents: [],
      characters: [],
      status: 'pending'
    }));
    setChapterSummaries(initialSummaries);
  }, []);

  // 生成单个章节摘要
  const generateChapterSummary = async (chapterNumber: number) => {
    setIsGenerating(true);
    setCurrentGeneratingChapter(chapterNumber);
    setStreamingContent('');
    
    try {
      // 模拟流式生成
      const mockSummary = {
        title: `第${chapterNumber}章：初入青云宗`,
        summary: `林舟怀着忐忑不安的心情来到青云宗，参加外门弟子的入门考核。在众多天才弟子中，他显得格外平凡，甚至遭到了一些师兄的嘲笑和轻视。然而，在关键的实战测试中，林舟凭借着坚韧的意志和不服输的精神，展现出了令人刮目相看的潜力。虽然修为不高，但他的剑法基础扎实，战斗意识敏锐，最终成功通过了考核，正式成为青云宗的外门弟子。这一章为后续的修炼之路奠定了基础，也展现了主角不屈不挠的性格特点。`,
        keyEvents: [
          "林舟抵达青云宗山门",
          "参加外门弟子入门考核",
          "遭遇师兄们的嘲笑和质疑",
          "在实战测试中展现潜力",
          "成功通过考核，成为外门弟子"
        ],
        characters: ["林舟", "张师兄", "考核长老", "其他新入门弟子"]
      };
      
      const fullContent = `**章节标题：** ${mockSummary.title}\n\n**章节摘要：**\n${mockSummary.summary}\n\n**关键事件：**\n${mockSummary.keyEvents.map(event => `- ${event}`).join('\n')}\n\n**主要人物：**\n${mockSummary.characters.join('、')}`;
      
      // 模拟逐字显示
      for (let i = 0; i <= fullContent.length; i++) {
        await new Promise(resolve => setTimeout(resolve, 15));
        setStreamingContent(fullContent.slice(0, i));
      }
      
      // 更新章节摘要数据
      setChapterSummaries(prev => prev.map(chapter => 
        chapter.chapterNumber === chapterNumber 
          ? {
              ...chapter,
              title: mockSummary.title,
              summary: mockSummary.summary,
              keyEvents: mockSummary.keyEvents,
              characters: mockSummary.characters,
              status: 'completed'
            }
          : chapter
      ));
      
      message.success(`第${chapterNumber}章摘要生成完成`);
    } catch (error) {
      console.error('生成章节摘要失败:', error);
      message.error('生成章节摘要失败，请重试');
      
      setChapterSummaries(prev => prev.map(chapter => 
        chapter.chapterNumber === chapterNumber 
          ? { ...chapter, status: 'error' }
          : chapter
      ));
    } finally {
      setIsGenerating(false);
      setCurrentGeneratingChapter(null);
    }
  };

  // 批量生成所有章节摘要
  const generateAllChapterSummaries = async () => {
    if (!metaOutline) return;
    
    for (let i = 1; i <= metaOutline.totalChapters; i++) {
      await generateChapterSummary(i);
      // 添加短暂延迟，避免请求过于频繁
      await new Promise(resolve => setTimeout(resolve, 500));
    }
  };

  // 清空所有生成内容
  const clearAllSummaries = () => {
    setChapterSummaries(prev => prev.map(chapter => ({
      ...chapter,
      title: '',
      summary: '',
      keyEvents: [],
      characters: [],
      status: 'pending'
    })));
    setStreamingContent('');
    message.success('已清空所有章节摘要');
  };

  // 导出章节摘要
  const exportSummaries = () => {
    const completedSummaries = chapterSummaries.filter(chapter => chapter.status === 'completed');
    const exportContent = completedSummaries.map(chapter => 
      `# ${chapter.title}\n\n${chapter.summary}\n\n**关键事件：**\n${chapter.keyEvents.map(event => `- ${event}`).join('\n')}\n\n**主要人物：** ${chapter.characters.join('、')}\n\n---\n`
    ).join('\n');
    
    navigator.clipboard.writeText(exportContent).then(() => {
      message.success('章节摘要已复制到剪贴板');
    }).catch(() => {
      message.error('复制失败');
    });
  };

  // 保存数据
  const handleSave = async () => {
    setSaving(true);
    try {
      console.log('保存章节摘要数据:', chapterSummaries);
      await new Promise(resolve => setTimeout(resolve, 1000)); // 模拟保存
      message.success('章节摘要已保存');
    } catch (error) {
      message.error('保存失败，请重试');
    } finally {
      setSaving(false);
    }
  };

  // 保存并继续到下一阶段
  const handleSaveAndContinue = async () => {
    const completedCount = chapterSummaries.filter(chapter => chapter.status === 'completed').length;
    if (completedCount === 0) {
      message.warning('请至少生成一个章节摘要');
      return;
    }
    
    setSaving(true);
    try {
      console.log('保存章节摘要数据:', chapterSummaries);
      await new Promise(resolve => setTimeout(resolve, 1000)); // 模拟保存
      message.success('章节摘要已保存');
      navigate('/workspace/works/create/detailed-outline');
    } catch (error) {
      message.error('保存失败，请重试');
    } finally {
      setSaving(false);
    }
  };

  // 返回上一步
  const handleBack = () => {
    navigate('/workspace/works/create/outline');
  };

  // 表单验证
  const isFormValid = chapterSummaries.some(chapter => chapter.status === 'completed');

  const selectedChapterData = chapterSummaries.find(chapter => chapter.chapterNumber === selectedChapter);
  const completedCount = chapterSummaries.filter(chapter => chapter.status === 'completed').length;
  const totalCount = chapterSummaries.length;

  return (
    <ConfigPageLayout
      title="章节摘要生成"
      description="基于元大纲生成各章节的详细摘要"
      icon={DocumentTextIcon}
      contentWidth="wide"
      spacing="comfortable"
      background="secondary"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="leading"
    >
      
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 py-6">
          {/* 左侧：元大纲信息和章节列表 */}
          <div className="lg:col-span-1 space-y-6">
            {/* 元大纲信息 */}
            {metaOutline && (
              <div className="bg-white rounded-lg shadow-sm border border-gray-200">
                <div className="p-6 border-b border-gray-100">
                  <div className="flex items-center space-x-3">
                    <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center">
                      <DocumentTextIcon className="w-5 h-5 text-blue-600" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-gray-900">元大纲信息</h2>
                      <p className="text-sm text-gray-500">作品的整体框架</p>
                    </div>
                  </div>
                </div>
                
                <div className="p-6 space-y-4">
                  <div>
                    <h3 className="text-sm font-medium text-gray-700 mb-2">主要情节线</h3>
                    <p className="text-sm text-gray-600">{metaOutline.mainPlotline}</p>
                  </div>
                  
                  <div>
                    <h3 className="text-sm font-medium text-gray-700 mb-2">角色弧线</h3>
                    <ul className="text-sm text-gray-600 space-y-1">
                      {metaOutline.characterArcs.map((arc, index) => (
                        <li key={index}>• {arc}</li>
                      ))}
                    </ul>
                  </div>
                  
                  <div>
                    <h3 className="text-sm font-medium text-gray-700 mb-2">主题</h3>
                    <div className="flex flex-wrap gap-2">
                      {metaOutline.themes.map((theme, index) => (
                        <span key={index} className="px-2 py-1 bg-blue-100 text-blue-800 text-xs rounded-full">
                          {theme}
                        </span>
                      ))}
                    </div>
                  </div>
                  
                  <div className="pt-3 border-t border-gray-100">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium text-gray-700">总章节数</span>
                      <span className="text-sm text-gray-900">{metaOutline.totalChapters} 章</span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* 章节列表 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <div className="w-10 h-10 bg-green-100 rounded-lg flex items-center justify-center">
                      <SparklesIcon className="w-5 h-5 text-green-600" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-gray-900">章节列表</h2>
                      <p className="text-sm text-gray-500">选择章节生成摘要</p>
                    </div>
                  </div>
                  <div className="flex items-center space-x-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={clearAllSummaries}
                      disabled={isGenerating || completedCount === 0}
                    >
                      <TrashIcon className="w-4 h-4 mr-1" />
                      清空
                    </Button>
                    <Button
                      size="sm"
                      onClick={generateAllChapterSummaries}
                      disabled={isGenerating}
                      className="bg-green-600 hover:bg-green-700 text-white"
                    >
                      {isGenerating ? '生成中...' : '生成全部'}
                    </Button>
                  </div>
                </div>
              </div>
              
              <div className="p-6">
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {chapterSummaries.map((chapter) => {
                    const isCurrentGenerating = currentGeneratingChapter === chapter.chapterNumber;
                    
                    return (
                      <div
                        key={chapter.chapterNumber}
                        className={`flex items-center justify-between p-3 rounded-lg border cursor-pointer transition-colors ${
                          selectedChapter === chapter.chapterNumber
                            ? 'border-indigo-200 bg-indigo-50'
                            : 'border-gray-200 hover:border-gray-300'
                        }`}
                        onClick={() => setSelectedChapter(chapter.chapterNumber)}
                      >
                        <div className="flex items-center space-x-3">
                          <span className="text-sm font-medium text-gray-900">
                            第 {chapter.chapterNumber} 章
                          </span>
                          {chapter.status === 'completed' && (
                            <CheckCircleIconSolid className="w-4 h-4 text-green-500" />
                          )}
                          {isCurrentGenerating && (
                            <div className="w-4 h-4 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
                          )}
                          {chapter.title && (
                            <span className="text-xs text-gray-500 truncate max-w-32">
                              {chapter.title}
                            </span>
                          )}
                        </div>
                        <Button
                          size="sm"
                          onClick={(e) => {
                            e.stopPropagation();
                            generateChapterSummary(chapter.chapterNumber);
                          }}
                          disabled={isGenerating}
                          className="ml-2"
                        >
                          {isCurrentGenerating ? (
                            <PauseIcon className="w-4 h-4" />
                          ) : (
                            <PlayIcon className="w-4 h-4" />
                          )}
                        </Button>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>

          {/* 右侧：章节摘要显示和编辑 */}
          <div className="lg:col-span-2">
            <div className="bg-white rounded-lg shadow-sm border border-gray-200">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <div className="w-10 h-10 bg-purple-100 rounded-lg flex items-center justify-center">
                      <DocumentTextIcon className="w-5 h-5 text-purple-600" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-gray-900">
                        第 {selectedChapter} 章摘要
                      </h2>
                      <p className="text-sm text-gray-500">查看和编辑章节摘要内容</p>
                    </div>
                  </div>
                  <div className="flex items-center space-x-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={exportSummaries}
                      disabled={completedCount === 0}
                    >
                      <ClipboardIcon className="w-4 h-4 mr-2" />
                      导出全部
                    </Button>
                  </div>
                </div>
              </div>
              
              <div className="p-6">
                {isGenerating && currentGeneratingChapter === selectedChapter ? (
                  <div className="space-y-4">
                    <div className="flex items-center space-x-2 text-indigo-600">
                      <div className="w-4 h-4 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
                      <span className="text-sm font-medium">正在生成第 {selectedChapter} 章摘要...</span>
                    </div>
                    <div className="bg-gray-50 rounded-lg p-4 min-h-[400px]">
                      <div className="whitespace-pre-wrap text-gray-800 leading-relaxed">
                        {streamingContent}
                        <span className="inline-block w-2 h-5 bg-indigo-500 animate-pulse ml-1" />
                      </div>
                    </div>
                  </div>
                ) : selectedChapterData && selectedChapterData.status === 'completed' ? (
                  <div className="space-y-6">
                    {/* 章节标题编辑 */}
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-2">
                        章节标题
                      </label>
                      <Input
                        value={selectedChapterData.title}
                        onChange={(e) => {
                          const newTitle = e.target.value;
                          setChapterSummaries(prev => prev.map(chapter => 
                            chapter.chapterNumber === selectedChapter 
                              ? { ...chapter, title: newTitle }
                              : chapter
                          ));
                        }}
                        placeholder="请输入章节标题"
                        className="w-full"
                      />
                    </div>
                    
                    {/* 章节摘要编辑 */}
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-2">
                        章节摘要
                      </label>
                      <Textarea
                        value={selectedChapterData.summary}
                        onChange={(e) => {
                          const newSummary = e.target.value;
                          setChapterSummaries(prev => prev.map(chapter => 
                            chapter.chapterNumber === selectedChapter 
                              ? { ...chapter, summary: newSummary }
                              : chapter
                          ));
                        }}
                        placeholder="请输入章节摘要"
                        rows={6}
                        className="w-full"
                      />
                    </div>
                    
                    {/* 关键事件编辑 */}
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-2">
                        关键事件
                      </label>
                      <div className="space-y-2">
                        {selectedChapterData.keyEvents.map((event, index) => (
                          <div key={index} className="flex items-center space-x-2">
                            <Input
                              value={event}
                              onChange={(e) => {
                                const newEvents = [...selectedChapterData.keyEvents];
                                newEvents[index] = e.target.value;
                                setChapterSummaries(prev => prev.map(chapter => 
                                  chapter.chapterNumber === selectedChapter 
                                    ? { ...chapter, keyEvents: newEvents }
                                    : chapter
                                ));
                              }}
                              placeholder="请输入关键事件"
                              className="flex-1"
                            />
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                const newEvents = selectedChapterData.keyEvents.filter((_, i) => i !== index);
                                setChapterSummaries(prev => prev.map(chapter => 
                                  chapter.chapterNumber === selectedChapter 
                                    ? { ...chapter, keyEvents: newEvents }
                                    : chapter
                                ));
                              }}
                            >
                              <TrashIcon className="w-4 h-4" />
                            </Button>
                          </div>
                        ))}
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            const newEvents = [...selectedChapterData.keyEvents, ''];
                            setChapterSummaries(prev => prev.map(chapter => 
                              chapter.chapterNumber === selectedChapter 
                                ? { ...chapter, keyEvents: newEvents }
                                : chapter
                            ));
                          }}
                          className="w-full"
                        >
                          <PlusIcon className="w-4 h-4 mr-2" />
                          添加事件
                        </Button>
                      </div>
                    </div>
                    
                    {/* 主要人物编辑 */}
                    <div>
                      <label className="block text-sm font-medium text-gray-700 mb-2">
                        主要人物
                      </label>
                      <div className="space-y-2">
                        {selectedChapterData.characters.map((character, index) => (
                          <div key={index} className="flex items-center space-x-2">
                            <Input
                              value={character}
                              onChange={(e) => {
                                const newCharacters = [...selectedChapterData.characters];
                                newCharacters[index] = e.target.value;
                                setChapterSummaries(prev => prev.map(chapter => 
                                  chapter.chapterNumber === selectedChapter 
                                    ? { ...chapter, characters: newCharacters }
                                    : chapter
                                ));
                              }}
                              placeholder="请输入人物名称"
                              className="flex-1"
                            />
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                const newCharacters = selectedChapterData.characters.filter((_, i) => i !== index);
                                setChapterSummaries(prev => prev.map(chapter => 
                                  chapter.chapterNumber === selectedChapter 
                                    ? { ...chapter, characters: newCharacters }
                                    : chapter
                                ));
                              }}
                            >
                              <TrashIcon className="w-4 h-4" />
                            </Button>
                          </div>
                        ))}
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => {
                            const newCharacters = [...selectedChapterData.characters, ''];
                            setChapterSummaries(prev => prev.map(chapter => 
                              chapter.chapterNumber === selectedChapter 
                                ? { ...chapter, characters: newCharacters }
                                : chapter
                            ));
                          }}
                          className="w-full"
                        >
                          <PlusIcon className="w-4 h-4 mr-2" />
                          添加人物
                        </Button>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="text-center py-12">
                    <DocumentTextIcon className="w-12 h-12 text-gray-400 mx-auto mb-4" />
                    <h3 className="text-lg font-medium text-gray-900 mb-2">暂无章节摘要</h3>
                    <p className="text-gray-500 mb-4">请点击生成按钮开始创建第 {selectedChapter} 章的摘要</p>
                    <Button
                      onClick={() => generateChapterSummary(selectedChapter)}
                      disabled={isGenerating}
                      className="bg-indigo-600 hover:bg-indigo-700 text-white"
                    >
                      <SparklesIcon className="w-4 h-4 mr-2" />
                      生成摘要
                    </Button>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      
      
      <UniversalActionBar
           currentProgress={5}
           totalProgress={10}
           onSave={handleSave}
           onNext={() => navigate('/workspace/works/create/detailed-outline')}
           saving={saving}
         />
    </ConfigPageLayout>
  );
};

export default ChapterSummaryPage;