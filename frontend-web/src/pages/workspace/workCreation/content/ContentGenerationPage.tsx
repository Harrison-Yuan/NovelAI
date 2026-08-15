import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import { useCurrentWork } from '@/hooks/useCurrentWork';
import {
  DocumentTextIcon,
  SparklesIcon,
  PlayIcon,
  PauseIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  CheckCircleIcon,
  ClipboardIcon,
  TrashIcon
} from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import { UniversalActionBar } from '@/components/common';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import EditableMarkdownBox from '@/components/ui/EditableMarkdownBox';
import { message } from '@/components/ui';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';

// 场景数据结构
interface Scene {
  sceneNumber: number;
  location: string;
  characters: string[];
  goal: string;
  keyAction: string;
}

// 章节细纲数据结构
interface DetailedChapterOutline {
  chapterNumber: number;
  scenes: Scene[];
}

// 生成的内容数据结构
interface GeneratedContent {
  sceneNumber: number;
  content: string;
  status: 'pending' | 'generating' | 'completed' | 'error';
}

const ContentGenerationPage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const { getCurrentWorkId, currentWork } = useCurrentWork();
  const [saving, setSaving] = useState(false);
  // 当前步骤为第7步（正文内容）
  const currentStep = 7;
  
  // 获取全局状态
  const globalWorkId = currentWork?.id;
  const isCreatePath = window.location.pathname.includes('/create/');
  
  // 判断模式：有全局作品ID则为编辑模式，否则为创建模式
  const workId = globalWorkId;
  
  // 状态管理
  const [selectedChapter, setSelectedChapter] = useState<number>(1);
  const [chapterOutlines, setChapterOutlines] = useState<DetailedChapterOutline[]>([]);
  const [generatedContents, setGeneratedContents] = useState<GeneratedContent[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [currentGeneratingScene, setCurrentGeneratingScene] = useState<number | null>(null);
  const [streamingContent, setStreamingContent] = useState('');
  const [finalGeneratedContent, setFinalGeneratedContent] = useState('');
  
  // 模拟章节细纲数据
  useEffect(() => {
    const mockOutlines: DetailedChapterOutline[] = [
      {
        chapterNumber: 1,
        scenes: [
          {
            sceneNumber: 1,
            location: "青云宗外门广场",
            characters: ["林舟", "张师兄", "众弟子"],
            goal: "林舟参加外门弟子考核，展现实力",
            keyAction: "林舟在众人嘲笑中展现出惊人的剑法天赋"
          },
          {
            sceneNumber: 2,
            location: "青云宗藏书阁",
            characters: ["林舟", "藏书阁长老"],
            goal: "林舟获得进入藏书阁的资格，寻找修炼功法",
            keyAction: "意外发现一本古老的剑谱，触发神秘力量"
          },
          {
            sceneNumber: 3,
            location: "林舟的住所",
            characters: ["林舟"],
            goal: "林舟独自修炼新获得的剑法",
            keyAction: "在修炼中觉醒了特殊的灵力，实力大增"
          }
        ]
      },
      {
        chapterNumber: 2,
        scenes: [
          {
            sceneNumber: 1,
            location: "青云宗内门试炼场",
            characters: ["林舟", "内门弟子们", "试炼长老"],
            goal: "林舟挑战内门弟子试炼",
            keyAction: "凭借新掌握的剑法击败多名内门弟子"
          },
          {
            sceneNumber: 2,
            location: "宗主大殿",
            characters: ["林舟", "宗主", "各峰长老"],
            goal: "林舟被宗主召见，获得特殊任务",
            keyAction: "接受前往秘境探索的危险任务"
          }
        ]
      }
    ];
    setChapterOutlines(mockOutlines);
  }, []);

  // 获取当前章节的细纲
  const currentChapterOutline = chapterOutlines.find(outline => outline.chapterNumber === selectedChapter);

  // 生成场景内容
  const generateSceneContent = async (scene: Scene) => {
    setIsGenerating(true);
    setCurrentGeneratingScene(scene.sceneNumber);
    setStreamingContent('');
    
    try {
      // 模拟流式生成
      const mockContent = `　　${scene.location}，${scene.characters.join('、')}等人聚集于此。\n\n　　${scene.goal}的关键时刻到了。林舟深吸一口气，眼中闪过坚定的光芒。\n\n　　"${scene.keyAction}，"他心中暗想，手握剑柄的力度不禁加重了几分。\n\n　　周围的气氛变得紧张起来，所有人的目光都聚焦在林舟身上。这一刻，将决定他未来的命运走向。\n\n　　随着一声清脆的剑鸣，林舟的身影如闪电般掠出，展现出了令所有人震惊的实力。这一战，注定会成为青云宗历史上的传奇。`;
      
      // 模拟逐字显示
      for (let i = 0; i <= mockContent.length; i++) {
        await new Promise(resolve => setTimeout(resolve, 20));
        setStreamingContent(mockContent.slice(0, i));
      }
      
      // 生成完成
      setFinalGeneratedContent(mockContent);
      
      // 更新生成状态
      setGeneratedContents(prev => {
        const existing = prev.find(content => content.sceneNumber === scene.sceneNumber);
        if (existing) {
          return prev.map(content => 
            content.sceneNumber === scene.sceneNumber 
              ? { ...content, content: mockContent, status: 'completed' }
              : content
          );
        } else {
          return [...prev, {
            sceneNumber: scene.sceneNumber,
            content: mockContent,
            status: 'completed'
          }];
        }
      });
      
      message.success(`场景 ${scene.sceneNumber} 内容生成完成`);
    } catch (error) {
      console.error('生成内容失败:', error);
      message.error('生成内容失败，请重试');
    } finally {
      setIsGenerating(false);
      setCurrentGeneratingScene(null);
    }
  };

  // 批量生成章节内容
  const generateChapterContent = async () => {
    if (!currentChapterOutline) return;
    
    for (const scene of currentChapterOutline.scenes) {
      await generateSceneContent(scene);
    }
  };

  // 清空生成内容
  const clearGeneratedContent = () => {
    setGeneratedContents([]);
    setFinalGeneratedContent('');
    setStreamingContent('');
    message.success('已清空生成内容');
  };

  // 复制内容到剪贴板
  const copyToClipboard = () => {
    const allContent = generatedContents
      .sort((a, b) => a.sceneNumber - b.sceneNumber)
      .map(content => content.content)
      .join('\n\n');
    
    navigator.clipboard.writeText(allContent).then(() => {
      message.success('内容已复制到剪贴板');
    }).catch(() => {
      message.error('复制失败');
    });
  };

  // 计算表单验证状态
  const isFormValid = generatedContents.length > 0;

  const handleBack = () => {
    navigate('/workspace/works/create/detailed-outline');
  };

  const handleSave = async () => {
    setSaving(true);
    try {

      await new Promise(resolve => setTimeout(resolve, 1000));
      message.success('正文内容已保存');
    } finally {
      setSaving(false);
    }
  };

  // 保存并继续
  const handleSaveAndContinue = async () => {
    setSaving(true);
    try {
      
      await new Promise(resolve => setTimeout(resolve, 1000));
      message.success('正文内容已保存');
      navigate('/workspace/works');
    } finally {
      setSaving(false);
    }
  };

  // 获取当前步骤ID的函数
  const getCurrentStepId = (step: number) => {
    const stepMap: { [key: number]: string } = {
      0: 'genre',
      1: 'worldbuilding', 
      2: 'characters',
      3: 'conflicts',
      4: 'outline',
      5: 'summary',
      6: 'detailed-outline',
      7: 'content',
      8: 'logic-check',
      9: 'optional-config'
    };
    return stepMap[step] || 'content';
  };

  return (
    <ConfigPageLayout
      title="正文内容生成"
      description="基于章节细纲生成高质量的小说正文内容"
      icon={DocumentTextIcon}
      contentWidth="wide"
      spacing="comfortable"
      background="secondary"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="leading"
    >
      {/* 进度信息 */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-100 p-6 mb-6">
        <div className="flex items-center justify-between">
          <div className="text-sm text-gray-500">
            已生成：{generatedContents.length} 个场景
          </div>
          <Button
            onClick={copyToClipboard}
            variant="outline"
            size="sm"
            disabled={generatedContents.length === 0}
          >
            <ClipboardIcon className="w-4 h-4 mr-2" />
            复制全部
          </Button>
        </div>
      </div>

      <div className="max-w-7xl mx-auto">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* 左侧：章节选择和场景列表 */}
          <div className="lg:col-span-1 space-y-6">
            {/* 章节选择 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center space-x-3">
                  <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center">
                    <DocumentTextIcon className="w-5 h-5 text-blue-600" />
                  </div>
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">章节选择</h2>
                    <p className="text-sm text-gray-500">选择要生成内容的章节</p>
                  </div>
                </div>
              </div>
              
              <div className="p-6">
                <div className="space-y-3">
                  {chapterOutlines.map((outline) => (
                    <button
                      key={outline.chapterNumber}
                      onClick={() => setSelectedChapter(outline.chapterNumber)}
                      className={`w-full text-left p-4 rounded-lg border transition-colors ${
                        selectedChapter === outline.chapterNumber
                          ? 'border-indigo-200 bg-indigo-50 text-indigo-900'
                          : 'border-gray-200 hover:border-gray-300 text-gray-700'
                      }`}
                    >
                      <div className="font-medium">第 {outline.chapterNumber} 章</div>
                      <div className="text-sm text-gray-500 mt-1">
                        {outline.scenes.length} 个场景
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* 场景列表 */}
            {currentChapterOutline && (
              <div className="bg-white rounded-lg shadow-sm border border-gray-200">
                <div className="p-6 border-b border-gray-100">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center space-x-3">
                      <div className="w-10 h-10 bg-green-100 rounded-lg flex items-center justify-center">
                        <SparklesIcon className="w-5 h-5 text-green-600" />
                      </div>
                      <div>
                        <h2 className="text-lg font-semibold text-gray-900">场景列表</h2>
                        <p className="text-sm text-gray-500">第 {selectedChapter} 章的场景细纲</p>
                      </div>
                    </div>
                    <Button
                      onClick={generateChapterContent}
                      disabled={isGenerating}
                      className="bg-indigo-600 hover:bg-indigo-700 text-white"
                    >
                      {isGenerating ? '生成中...' : '生成全章'}
                    </Button>
                  </div>
                </div>
                
                <div className="p-6">
                  <div className="space-y-4">
                    {currentChapterOutline.scenes.map((scene) => {
                      const generatedContent = generatedContents.find(content => content.sceneNumber === scene.sceneNumber);
                      const isCurrentGenerating = currentGeneratingScene === scene.sceneNumber;
                      
                      return (
                        <div
                          key={scene.sceneNumber}
                          className="border border-gray-200 rounded-lg p-4"
                        >
                          <div className="flex items-start justify-between mb-3">
                            <div className="flex-1">
                              <div className="flex items-center space-x-2 mb-2">
                                <span className="text-sm font-medium text-gray-900">
                                  场景 {scene.sceneNumber}
                                </span>
                                {generatedContent?.status === 'completed' && (
                                  <CheckCircleIconSolid className="w-4 h-4 text-green-500" />
                                )}
                                {isCurrentGenerating && (
                                  <div className="w-4 h-4 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
                                )}
                              </div>
                              <div className="text-sm text-gray-600 space-y-1">
                                <p><span className="font-medium">地点：</span>{scene.location}</p>
                                <p><span className="font-medium">人物：</span>{scene.characters.join('、')}</p>
                                <p><span className="font-medium">目标：</span>{scene.goal}</p>
                                <p><span className="font-medium">关键动作：</span>{scene.keyAction}</p>
                              </div>
                            </div>
                            <Button
                              size="sm"
                              onClick={() => generateSceneContent(scene)}
                              disabled={isGenerating}
                              className="ml-4"
                            >
                              {isCurrentGenerating ? (
                                <PauseIcon className="w-4 h-4" />
                              ) : (
                                <PlayIcon className="w-4 h-4" />
                              )}
                            </Button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* 右侧：生成内容显示 */}
          <div className="lg:col-span-2">
            <div className="bg-white rounded-lg shadow-sm border border-gray-200">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <div className="w-10 h-10 bg-purple-100 rounded-lg flex items-center justify-center">
                      <DocumentTextIcon className="w-5 h-5 text-purple-600" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-gray-900">生成的正文内容</h2>
                      <p className="text-sm text-gray-500">您可以编辑和完善生成的内容</p>
                    </div>
                  </div>
                  <div className="flex items-center space-x-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={copyToClipboard}
                      disabled={generatedContents.length === 0}
                    >
                      <ClipboardIcon className="w-4 h-4 mr-2" />
                      复制
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={clearGeneratedContent}
                      disabled={generatedContents.length === 0}
                    >
                      <TrashIcon className="w-4 h-4 mr-2" />
                      清空
                    </Button>
                  </div>
                </div>
              </div>
              
              <div className="p-6">
                {isGenerating && currentGeneratingScene ? (
                  <div className="space-y-4">
                    <div className="flex items-center space-x-2 text-indigo-600">
                      <div className="w-4 h-4 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
                      <span className="text-sm font-medium">正在生成场景 {currentGeneratingScene} 的内容...</span>
                    </div>
                    <div className="bg-gray-50 rounded-lg p-4 min-h-[400px]">
                      <div className="whitespace-pre-wrap text-gray-800 leading-relaxed">
                        {streamingContent}
                        <span className="inline-block w-2 h-5 bg-indigo-500 animate-pulse ml-1" />
                      </div>
                    </div>
                  </div>
                ) : finalGeneratedContent || generatedContents.length > 0 ? (
                  <EditableMarkdownBox
                    content={finalGeneratedContent || generatedContents.map(content => content.content).join('\n\n')}
                    onChange={(content) => setFinalGeneratedContent(content)}
                    title="正文内容"
                    maxHeight="600px"
                    placeholder="生成的正文内容将在这里显示..."
                  />
                ) : (
                  <div className="text-center py-12">
                    <DocumentTextIcon className="w-12 h-12 text-gray-400 mx-auto mb-4" />
                    <h3 className="text-lg font-medium text-gray-900 mb-2">暂无生成内容</h3>
                    <p className="text-gray-500">请选择场景并点击生成按钮开始创作</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
        
        <UniversalActionBar
          onBack={handleBack}
          onSave={handleSave}
          onNext={() => {
            // 直接导航到作品列表，不保存数据
            navigate('/workspace/works');
          }}
          saving={saving}
          isFormValid={!!isFormValid}
          nextButtonText="完成创作"
          showProgress={true}
          currentProgress={currentStep}
          totalProgress={10}
          showSaveButton={true}
        />
        </div>
    </ConfigPageLayout>
  );
};

export { ContentGenerationPage };
export default ContentGenerationPage;