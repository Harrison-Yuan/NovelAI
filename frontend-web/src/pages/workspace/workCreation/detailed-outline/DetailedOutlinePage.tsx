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
  PlusIcon,
  EyeIcon,
  PencilIcon
} from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import EditableMarkdownBox from '@/components/ui/EditableMarkdownBox';
import { message } from '@/components/ui';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Textarea } from '@/components/ui/textarea';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { UniversalActionBar } from '@/components/common';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import { WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';

// 场景数据结构
interface Scene {
  sceneNumber: number;
  title: string;
  setting: string; // 场景设定
  characters: string[]; // 出场人物
  plot: string; // 情节发展
  conflict: string; // 冲突点
  emotion: string; // 情感基调
  purpose: string; // 场景目的
  wordCount: number; // 预计字数
}

// 章节细纲数据结构
interface DetailedChapterOutline {
  chapterNumber: number;
  title: string;
  summary: string;
  scenes: Scene[];
  totalWordCount: number;
  status: 'pending' | 'generating' | 'completed' | 'error';
}

// 章节摘要数据结构（从上一阶段获取）
interface ChapterSummary {
  chapterNumber: number;
  title: string;
  summary: string;
  keyEvents: string[];
  characters: string[];
}

const DetailedOutlinePage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { getCurrentWorkId, currentWork } = useCurrentWork();
  const [saving, setSaving] = useState(false);
  const currentStep = 6;
  
  // 获取全局状态
  const globalWorkId = currentWork?.id;
  const isCreatePath = location.pathname.includes('/create/');
  
  // 判断模式：有全局作品ID则为编辑模式，否则为创建模式
  const workId = globalWorkId;
  
  // 状态管理
  const [chapterSummaries, setChapterSummaries] = useState<ChapterSummary[]>([]);
  const [detailedOutlines, setDetailedOutlines] = useState<DetailedChapterOutline[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [currentGeneratingChapter, setCurrentGeneratingChapter] = useState<number | null>(null);
  const [streamingContent, setStreamingContent] = useState('');
  const [selectedChapter, setSelectedChapter] = useState<number>(1);
  const [selectedScene, setSelectedScene] = useState<number | null>(null);
  const [showSceneDialog, setShowSceneDialog] = useState(false);
  const [editingScene, setEditingScene] = useState<Scene | null>(null);
  
  // 模拟章节摘要数据
  useEffect(() => {
    const mockSummaries: ChapterSummary[] = [
      {
        chapterNumber: 1,
        title: "第1章：初入青云宗",
        summary: "林舟怀着忐忑不安的心情来到青云宗，参加外门弟子的入门考核...",
        keyEvents: ["林舟抵达青云宗山门", "参加外门弟子入门考核", "遭遇师兄们的嘲笑和质疑", "在实战测试中展现潜力", "成功通过考核，成为外门弟子"],
        characters: ["林舟", "张师兄", "考核长老", "其他新入门弟子"]
      },
      {
        chapterNumber: 2,
        title: "第2章：外门生活",
        summary: "林舟开始了在青云宗外门的修炼生活，面临各种挑战和机遇...",
        keyEvents: ["分配住所和修炼资源", "学习基础功法", "结识同门师弟", "参加日常任务", "初次感受修仙世界的残酷"],
        characters: ["林舟", "室友李明", "任务管事", "外门长老"]
      }
    ];
    setChapterSummaries(mockSummaries);
    
    // 初始化章节细纲数组
    const initialOutlines: DetailedChapterOutline[] = mockSummaries.map(summary => ({
      chapterNumber: summary.chapterNumber,
      title: summary.title,
      summary: summary.summary,
      scenes: [],
      totalWordCount: 0,
      status: 'pending'
    }));
    setDetailedOutlines(initialOutlines);
  }, []);

  // 生成章节细纲
  const generateDetailedOutline = async (chapterNumber: number) => {
    setIsGenerating(true);
    setCurrentGeneratingChapter(chapterNumber);
    setStreamingContent('');
    
    try {
      // 模拟生成场景数据
      const mockScenes: Scene[] = [
        {
          sceneNumber: 1,
          title: "山门初见",
          setting: "青云宗山门前，晨雾缭绕，仙鹤飞舞",
          characters: ["林舟", "山门守卫", "其他新弟子"],
          plot: "林舟怀着忐忑的心情来到青云宗山门，被宗门的宏伟气势震撼，同时观察其他前来参加考核的年轻人",
          conflict: "内心的自卑与对未来的不确定",
          emotion: "紧张、期待、敬畏",
          purpose: "建立世界观，展现主角心境",
          wordCount: 800
        },
        {
          sceneNumber: 2,
          title: "入门考核",
          setting: "青云宗考核广场，众多弟子围观",
          characters: ["林舟", "考核长老", "张师兄", "其他考核者"],
          plot: "林舟参加入门考核，包括灵根测试、基础功法展示和实战对练",
          conflict: "实力不足遭到嘲笑，但坚持不放弃",
          emotion: "挫折、坚韧、不服输",
          purpose: "展现主角性格，推进剧情",
          wordCount: 1200
        },
        {
          sceneNumber: 3,
          title: "意外表现",
          setting: "考核擂台，夕阳西下",
          characters: ["林舟", "对手弟子", "考核长老", "围观弟子"],
          plot: "在最后的实战环节，林舟凭借扎实的基础和顽强的意志，展现出超出预期的战斗能力",
          conflict: "实力差距与意志力的较量",
          emotion: "专注、爆发、惊喜",
          purpose: "转折点，建立主角特色",
          wordCount: 1000
        }
      ];
      
      const totalWordCount = mockScenes.reduce((sum, scene) => sum + scene.wordCount, 0);
      
      // 模拟流式生成显示
      const fullContent = `**章节细纲生成完成**\n\n**章节：** ${chapterNumber}\n**场景数量：** ${mockScenes.length}\n**预计总字数：** ${totalWordCount}\n\n${mockScenes.map(scene => 
        `**场景${scene.sceneNumber}：${scene.title}**\n- 设定：${scene.setting}\n- 人物：${scene.characters.join('、')}\n- 情节：${scene.plot}\n- 冲突：${scene.conflict}\n- 情感：${scene.emotion}\n- 目的：${scene.purpose}\n- 字数：${scene.wordCount}字\n`
      ).join('\n')}`;
      
      // 模拟逐字显示
      for (let i = 0; i <= fullContent.length; i++) {
        await new Promise(resolve => setTimeout(resolve, 10));
        setStreamingContent(fullContent.slice(0, i));
      }
      
      // 更新章节细纲数据
      setDetailedOutlines(prev => prev.map(outline => 
        outline.chapterNumber === chapterNumber 
          ? {
              ...outline,
              scenes: mockScenes,
              totalWordCount,
              status: 'completed'
            }
          : outline
      ));
      
      message.success(`第${chapterNumber}章细纲生成完成`);
    } catch (error) {
      console.error('生成章节细纲失败:', error);
      message.error('生成章节细纲失败，请重试');
      
      setDetailedOutlines(prev => prev.map(outline => 
        outline.chapterNumber === chapterNumber 
          ? { ...outline, status: 'error' }
          : outline
      ));
    } finally {
      setIsGenerating(false);
      setCurrentGeneratingChapter(null);
    }
  };

  // 批量生成所有章节细纲
  const generateAllDetailedOutlines = async () => {
    for (const summary of chapterSummaries) {
      await generateDetailedOutline(summary.chapterNumber);
      await new Promise(resolve => setTimeout(resolve, 500));
    }
  };

  // 编辑场景
  const handleEditScene = (scene: Scene) => {
    setEditingScene({ ...scene });
    setShowSceneDialog(true);
  };

  // 保存场景编辑
  const handleSaveScene = () => {
    if (!editingScene) return;
    
    setDetailedOutlines(prev => prev.map(outline => 
      outline.chapterNumber === selectedChapter
        ? {
            ...outline,
            scenes: outline.scenes.map(scene => 
              scene.sceneNumber === editingScene.sceneNumber ? editingScene : scene
            ),
            totalWordCount: outline.scenes.reduce((sum, scene) => 
              sum + (scene.sceneNumber === editingScene.sceneNumber ? editingScene.wordCount : scene.wordCount), 0
            )
          }
        : outline
    ));
    
    setShowSceneDialog(false);
    setEditingScene(null);
    message.success('场景已更新');
  };

  // 添加新场景
  const handleAddScene = () => {
    const selectedOutline = detailedOutlines.find(outline => outline.chapterNumber === selectedChapter);
    if (!selectedOutline) return;
    
    const newScene: Scene = {
      sceneNumber: selectedOutline.scenes.length + 1,
      title: '',
      setting: '',
      characters: [],
      plot: '',
      conflict: '',
      emotion: '',
      purpose: '',
      wordCount: 500
    };
    
    setEditingScene(newScene);
    setShowSceneDialog(true);
  };

  // 删除场景
  const handleDeleteScene = (sceneNumber: number) => {
    setDetailedOutlines(prev => prev.map(outline => 
      outline.chapterNumber === selectedChapter
        ? {
            ...outline,
            scenes: outline.scenes.filter(scene => scene.sceneNumber !== sceneNumber)
              .map((scene, index) => ({ ...scene, sceneNumber: index + 1 })),
            totalWordCount: outline.scenes
              .filter(scene => scene.sceneNumber !== sceneNumber)
              .reduce((sum, scene) => sum + scene.wordCount, 0)
          }
        : outline
    ));
    message.success('场景已删除');
  };

  // 导出细纲
  const exportDetailedOutlines = () => {
    const completedOutlines = detailedOutlines.filter(outline => outline.status === 'completed');
    const exportContent = completedOutlines.map(outline => 
      `# ${outline.title}\n\n${outline.summary}\n\n## 场景细纲\n\n${outline.scenes.map(scene => 
        `### 场景${scene.sceneNumber}：${scene.title}\n\n- **设定：** ${scene.setting}\n- **人物：** ${scene.characters.join('、')}\n- **情节：** ${scene.plot}\n- **冲突：** ${scene.conflict}\n- **情感：** ${scene.emotion}\n- **目的：** ${scene.purpose}\n- **字数：** ${scene.wordCount}字\n`
      ).join('\n')}\n\n**总字数：** ${outline.totalWordCount}字\n\n---\n`
    ).join('\n');
    
    navigator.clipboard.writeText(exportContent).then(() => {
      message.success('章节细纲已复制到剪贴板');
    }).catch(() => {
      message.error('复制失败');
    });
  };

  const handleBack = () => {
    navigate('/workspace/works/create/summary');
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      // 保存逻辑
  
      await new Promise(resolve => setTimeout(resolve, 1000));
      message.success('章节细纲已保存');
    } finally {
      setSaving(false);
    }
  };

  // 保存并继续到下一阶段
  const handleSaveAndContinue = async () => {
    const completedCount = detailedOutlines.filter(outline => outline.status === 'completed').length;
    if (completedCount === 0) {
      message.warning('请至少生成一个章节的细纲');
      return;
    }
    
    setSaving(true);
    try {
  
      await new Promise(resolve => setTimeout(resolve, 1000));
      message.success('章节细纲已保存');
      navigate('/workspace/works/create/content');
    } finally {
      setSaving(false);
    }
  };

  const selectedOutline = detailedOutlines.find(outline => outline.chapterNumber === selectedChapter);
  const completedCount = detailedOutlines.filter(outline => outline.status === 'completed').length;
  const totalCount = detailedOutlines.length;
  const isFormValid = completedCount > 0;

  return (
    <ConfigPageLayout
      title="章节细纲生成"
      description="基于章节摘要生成详细的场景细纲"
      icon={DocumentTextIcon}
      contentWidth="wide"
      spacing="comfortable"
      background="secondary"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="leading"
    >
      

      <div className="max-w-7xl mx-auto">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* 左侧：章节摘要和章节列表 */}
          <div className="lg:col-span-1 space-y-6">
            {/* 章节列表 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <div className="w-10 h-10 bg-purple-100 rounded-lg flex items-center justify-center">
                      <SparklesIcon className="w-5 h-5 text-purple-600" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-gray-900">章节列表</h2>
                      <p className="text-sm text-gray-500">选择章节生成细纲</p>
                    </div>
                  </div>
                  <Button
                    size="sm"
                    onClick={generateAllDetailedOutlines}
                    disabled={isGenerating}
                    className="bg-purple-600 hover:bg-purple-700 text-white"
                  >
                    {isGenerating ? '生成中...' : '生成全部'}
                  </Button>
                </div>
              </div>
              
              <div className="p-6">
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {detailedOutlines.map((outline) => {
                    const isCurrentGenerating = currentGeneratingChapter === outline.chapterNumber;
                    
                    return (
                      <div
                        key={outline.chapterNumber}
                        className={`flex items-center justify-between p-3 rounded-lg border cursor-pointer transition-colors ${
                          selectedChapter === outline.chapterNumber
                            ? 'border-purple-200 bg-purple-50'
                            : 'border-gray-200 hover:border-gray-300'
                        }`}
                        onClick={() => setSelectedChapter(outline.chapterNumber)}
                      >
                        <div className="flex items-center space-x-3">
                          <span className="text-sm font-medium text-gray-900">
                            第 {outline.chapterNumber} 章
                          </span>
                          {outline.status === 'completed' && (
                            <CheckCircleIconSolid className="w-4 h-4 text-green-500" />
                          )}
                          {isCurrentGenerating && (
                            <div className="w-4 h-4 border-2 border-purple-500 border-t-transparent rounded-full animate-spin" />
                          )}
                          <div className="text-xs text-gray-500">
                            {outline.scenes.length} 场景
                          </div>
                        </div>
                        <Button
                          size="sm"
                          onClick={(e) => {
                            e.stopPropagation();
                            generateDetailedOutline(outline.chapterNumber);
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

            {/* 章节摘要信息 */}
            {selectedChapter && (
              <div className="bg-white rounded-lg shadow-sm border border-gray-200">
                <div className="p-6 border-b border-gray-100">
                  <div className="flex items-center space-x-3">
                    <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center">
                      <DocumentTextIcon className="w-5 h-5 text-blue-600" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-gray-900">章节摘要</h2>
                      <p className="text-sm text-gray-500">第 {selectedChapter} 章的基础信息</p>
                    </div>
                  </div>
                </div>
                
                <div className="p-6 space-y-4">
                  {(() => {
                    const summary = chapterSummaries.find(s => s.chapterNumber === selectedChapter);
                    if (!summary) return null;
                    
                    return (
                      <>
                        <div>
                          <h3 className="text-sm font-medium text-gray-700 mb-2">章节标题</h3>
                          <p className="text-sm text-gray-600">{summary.title}</p>
                        </div>
                        
                        <div>
                          <h3 className="text-sm font-medium text-gray-700 mb-2">章节摘要</h3>
                          <p className="text-sm text-gray-600 leading-relaxed">{summary.summary}</p>
                        </div>
                        
                        <div>
                          <h3 className="text-sm font-medium text-gray-700 mb-2">关键事件</h3>
                          <ul className="text-sm text-gray-600 space-y-1">
                            {summary.keyEvents.map((event, index) => (
                              <li key={index}>• {event}</li>
                            ))}
                          </ul>
                        </div>
                        
                        <div>
                          <h3 className="text-sm font-medium text-gray-700 mb-2">主要人物</h3>
                          <div className="flex flex-wrap gap-2">
                            {summary.characters.map((character, index) => (
                              <span key={index} className="px-2 py-1 bg-blue-100 text-blue-800 text-xs rounded-full">
                                {character}
                              </span>
                            ))}
                          </div>
                        </div>
                      </>
                    );
                  })()}
                </div>
              </div>
            )}
          </div>

          {/* 右侧：章节细纲显示和编辑 */}
          <div className="lg:col-span-2">
            <div className="bg-white rounded-lg shadow-sm border border-gray-200">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-3">
                    <div className="w-10 h-10 bg-green-100 rounded-lg flex items-center justify-center">
                      <DocumentTextIcon className="w-5 h-5 text-green-600" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-gray-900">
                        第 {selectedChapter} 章细纲
                      </h2>
                      <p className="text-sm text-gray-500">场景详细规划和编辑</p>
                    </div>
                  </div>
                  <div className="flex items-center space-x-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={exportDetailedOutlines}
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
                    <div className="flex items-center space-x-2 text-purple-600">
                      <div className="w-4 h-4 border-2 border-purple-500 border-t-transparent rounded-full animate-spin" />
                      <span className="text-sm font-medium">正在生成第 {selectedChapter} 章细纲...</span>
                    </div>
                    <div className="bg-gray-50 rounded-lg p-4 min-h-[400px]">
                      <div className="whitespace-pre-wrap text-gray-800 leading-relaxed">
                        {streamingContent}
                        <span className="inline-block w-2 h-5 bg-purple-500 animate-pulse ml-1" />
                      </div>
                    </div>
                  </div>
                ) : selectedOutline && selectedOutline.status === 'completed' ? (
                  <div className="space-y-6">
                    {/* 章节统计信息 */}
                    <div className="bg-gray-50 rounded-lg p-4">
                      <div className="grid grid-cols-3 gap-4 text-center">
                        <div>
                          <div className="text-2xl font-bold text-gray-900">{selectedOutline.scenes.length}</div>
                          <div className="text-sm text-gray-500">场景数量</div>
                        </div>
                        <div>
                          <div className="text-2xl font-bold text-gray-900">{selectedOutline.totalWordCount}</div>
                          <div className="text-sm text-gray-500">预计字数</div>
                        </div>
                        <div>
                          <div className="text-2xl font-bold text-gray-900">
                            {Math.round(selectedOutline.totalWordCount / selectedOutline.scenes.length)}
                          </div>
                          <div className="text-sm text-gray-500">平均字数/场景</div>
                        </div>
                      </div>
                    </div>
                    
                    {/* 场景列表 */}
                    <div className="space-y-4">
                      <div className="flex items-center justify-between">
                        <h3 className="text-lg font-medium text-gray-900">场景列表</h3>
                        <Button
                          size="sm"
                          onClick={handleAddScene}
                          className="bg-green-600 hover:bg-green-700 text-white"
                        >
                          <PlusIcon className="w-4 h-4 mr-2" />
                          添加场景
                        </Button>
                      </div>
                      
                      {selectedOutline.scenes.map((scene) => (
                        <div key={scene.sceneNumber} className="border border-gray-200 rounded-lg p-4">
                          <div className="flex items-center justify-between mb-3">
                            <h4 className="text-md font-medium text-gray-900">
                              场景 {scene.sceneNumber}：{scene.title || '未命名场景'}
                            </h4>
                            <div className="flex items-center space-x-2">
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => handleEditScene(scene)}
                              >
                                <PencilIcon className="w-4 h-4" />
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => handleDeleteScene(scene.sceneNumber)}
                                className="text-red-600 hover:text-red-700"
                              >
                                <TrashIcon className="w-4 h-4" />
                              </Button>
                            </div>
                          </div>
                          
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                            <div>
                              <span className="font-medium text-gray-700">设定：</span>
                              <span className="text-gray-600">{scene.setting || '未设定'}</span>
                            </div>
                            <div>
                              <span className="font-medium text-gray-700">人物：</span>
                              <span className="text-gray-600">{scene.characters.join('、') || '未设定'}</span>
                            </div>
                            <div>
                              <span className="font-medium text-gray-700">冲突：</span>
                              <span className="text-gray-600">{scene.conflict || '未设定'}</span>
                            </div>
                            <div>
                              <span className="font-medium text-gray-700">字数：</span>
                              <span className="text-gray-600">{scene.wordCount} 字</span>
                            </div>
                          </div>
                          
                          {scene.plot && (
                            <div className="mt-3 pt-3 border-t border-gray-100">
                              <span className="font-medium text-gray-700">情节：</span>
                              <p className="text-gray-600 mt-1">{scene.plot}</p>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="text-center py-12">
                    <DocumentTextIcon className="w-12 h-12 text-gray-400 mx-auto mb-4" />
                    <h3 className="text-lg font-medium text-gray-900 mb-2">暂无章节细纲</h3>
                    <p className="text-gray-500 mb-4">请点击生成按钮开始创建第 {selectedChapter} 章的细纲</p>
                    <Button
                      onClick={() => generateDetailedOutline(selectedChapter)}
                      disabled={isGenerating}
                      className="bg-purple-600 hover:bg-purple-700 text-white"
                    >
                      <SparklesIcon className="w-4 h-4 mr-2" />
                      生成细纲
                    </Button>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* 场景编辑对话框 */}
      <Dialog open={showSceneDialog} onOpenChange={setShowSceneDialog}>
        <DialogContent className="max-w-2xl max-h-[80vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {editingScene?.sceneNumber ? `编辑场景 ${editingScene.sceneNumber}` : '添加新场景'}
            </DialogTitle>
          </DialogHeader>
          
          {editingScene && (
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">场景标题</label>
                <Input
                  value={editingScene.title}
                  onChange={(e) => setEditingScene({ ...editingScene, title: e.target.value })}
                  placeholder="请输入场景标题"
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">场景设定</label>
                <Textarea
                  value={editingScene.setting}
                  onChange={(e) => setEditingScene({ ...editingScene, setting: e.target.value })}
                  placeholder="描述场景的时间、地点、环境等"
                  rows={2}
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">出场人物</label>
                <Input
                  value={editingScene.characters.join('、')}
                  onChange={(e) => setEditingScene({ 
                    ...editingScene, 
                    characters: e.target.value.split('、').filter(c => c.trim()) 
                  })}
                  placeholder="请输入出场人物，用顿号分隔"
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">情节发展</label>
                <Textarea
                  value={editingScene.plot}
                  onChange={(e) => setEditingScene({ ...editingScene, plot: e.target.value })}
                  placeholder="描述这个场景中发生的主要情节"
                  rows={3}
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">冲突点</label>
                <Input
                  value={editingScene.conflict}
                  onChange={(e) => setEditingScene({ ...editingScene, conflict: e.target.value })}
                  placeholder="这个场景的主要冲突或张力点"
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">情感基调</label>
                <Input
                  value={editingScene.emotion}
                  onChange={(e) => setEditingScene({ ...editingScene, emotion: e.target.value })}
                  placeholder="这个场景的情感氛围"
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">场景目的</label>
                <Input
                  value={editingScene.purpose}
                  onChange={(e) => setEditingScene({ ...editingScene, purpose: e.target.value })}
                  placeholder="这个场景在整体故事中的作用"
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">预计字数</label>
                <Input
                  type="number"
                  value={editingScene.wordCount.toString()}
                  onChange={(e) => setEditingScene({ ...editingScene, wordCount: parseInt(e.target.value) || 0 })}
                  placeholder="预计这个场景的字数"
                  min="0"
                />
              </div>
              
              <div className="flex justify-end space-x-3 pt-4">
                <Button
                  variant="outline"
                  onClick={() => setShowSceneDialog(false)}
                >
                  取消
                </Button>
                <Button
                  onClick={handleSaveScene}
                  className="bg-green-600 hover:bg-green-700 text-white"
                >
                  保存
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
      
      <UniversalActionBar
        onBack={() => navigate('/workspace/works/create/summary')}
        onSave={handleSave}
        onNext={() => {
          // 直接导航到内容生成页面，不保存数据
          navigate('/workspace/works/create/content');
        }}
        nextButtonText="下一步"
        isFormValid={isFormValid}
        saving={saving}
        showProgress={true}
        currentProgress={completedCount}
        totalProgress={totalCount}
        showSaveButton={true}
        className="mt-8"
      />
    </ConfigPageLayout>
  );
};

export default DetailedOutlinePage;