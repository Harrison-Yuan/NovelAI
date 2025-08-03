import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import { useCurrentWork } from '@/hooks/useCurrentWork';
import { useAtom } from 'jotai';
import { 
  RectangleStackIcon,
  InformationCircleIcon,
  CheckCircleIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  DocumentTextIcon,
  SparklesIcon,
  ClipboardIcon,
  TrashIcon
} from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import { FileText, BookOpen, Globe, Users, Zap } from 'lucide-react';
import MarkdownStreamingBox from '@/components/ui/MarkdownStreamingBox';
import EditableMarkdownBox from '@/components/ui/EditableMarkdownBox';
import { UniversalActionBar } from '@/components/common';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import { WORK_CREATION_STEPS } from '@/components/common/WorkCreationMenu';
import { outlineConfigAtom } from '@/store/workConfigStore';
import { message } from '@/components/ui';
import { Input } from '@/components/ui/input';
import { generateOutlineStream, generateOutlineStreamText, type OutlineGenerationRequest, type ChapterOutline } from '@/api/outline';
import { getSimplifiedConflictData } from '@/api/conflictSystem';
import WorkInfoDisplay from '@/components/common/WorkInfoDisplay';
import { StreamingInput } from '@/components/common';

import NarrativeStructureSelector from './components/NarrativeStructureSelector';
import { getStructureById, type NarrativeStructure } from './narrativeStructures';
import VolumeOutlineEditor from '@/components/outline/VolumeOutlineEditor';

// 页面数据结构
interface OutlineData {
  selectedStructure: string;
  outlineGenerated: boolean;
}

const OutlineConfigPage: React.FC = () => {
  // 添加自定义样式
  React.useEffect(() => {
    const style = document.createElement('style');
    style.textContent = `
      .outline-content {
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', 'Helvetica Neue', Helvetica, Arial, sans-serif;
      }
      .outline-content .font-bold {
        color: #1f2937;
        border-color: #e5e7eb;
      }
      .outline-content .text-blue-800 {
        color: #1e40af;
      }
      .outline-content .text-blue-500 {
        color: #3b82f6;
      }
      .outline-content .font-medium {
        color: #374151;
      }
      .outline-content .text-gray-700 {
        color: #4b5563;
      }
      .outline-content .text-gray-800 {
        color: #1f2937;
        line-height: 1.7;
      }
    `;
    document.head.appendChild(style);
    
    return () => {
      document.head.removeChild(style);
    };
  }, []);
  const navigate = useNavigate();
  const location = useLocation();
  const { getCurrentWorkId, currentWork } = useCurrentWork();
  
  // 获取全局状态
  const globalWorkId = currentWork?.id;
  const isCreatePath = location.pathname.includes('/create/');
  
  // 判断模式：有全局作品ID则为编辑模式，否则为创建模式
  const isEditMode = !!globalWorkId;
  const isCreateMode = !globalWorkId;
  const workId = globalWorkId;

  const [currentStep] = useState(4);
  const [outlineData, setOutlineData] = useState<OutlineData>({
    selectedStructure: 'three-act',
    outlineGenerated: false
  });
  const [outlineConfig, setOutlineConfig] = useAtom(outlineConfigAtom);
  const initializedRef = useRef(false);
  
  // 生成状态
  const [finalGeneratedContent, setFinalGeneratedContent] = useState<string>(''); // 生成完成后的最终内容
  
  // 移除原有的作品详情数据状态，改用WorkInfoDisplay组件
  const [generatedOutline, setGeneratedOutline] = useState<any>(null);
  const [customPrompt, setCustomPrompt] = useState<string>('');
  const [showPromptEditor, setShowPromptEditor] = useState(false);

  // 存储作品信息用于生成提示词
  const [workInfoData, setWorkInfoData] = useState<any>(null);
  // 存储冲突数据用于生成提示词
  const [conflictData, setConflictData] = useState<any>(null);

  // 初始化：从全局状态同步到本地状态
  useEffect(() => {
    if (!initializedRef.current) {
      setOutlineData({
        selectedStructure: outlineConfig.selectedStructure || 'three-act',
        outlineGenerated: outlineConfig.outlineGenerated
      });
      initializedRef.current = true;
    }
  }, [outlineConfig]);
  
  // 处理作品信息加载完成的回调
  const handleWorkInfoLoaded = useCallback((data: any) => {
    // 作品信息加载完成，无需额外处理
  }, []);
  
  const handleWorkInfoLoadedWithStorage = useCallback((data: any) => {
    setWorkInfoData(data);
    handleWorkInfoLoaded(data);
  }, [handleWorkInfoLoaded]);

  // 加载冲突数据
  const loadConflictData = useCallback(async () => {
    if (!workId) return;
    
    try {
      const conflictResponse = await getSimplifiedConflictData(workId);
      if (conflictResponse) {
        setConflictData(conflictResponse);
      }
    } catch (error) {
      console.error('加载冲突数据失败:', error);
    }
  }, [workId]);

  // 在组件初始化时加载冲突数据
  useEffect(() => {
    if (workId) {
      loadConflictData();
    }
  }, [workId, loadConflictData]);



  // 移除自动生成示例大纲数据的逻辑

  // 手动更新全局状态的函数
  const updateGlobalState = (newData: OutlineData) => {
    setOutlineConfig({
      selectedStructure: newData.selectedStructure,
      outlineGenerated: newData.outlineGenerated
    });
  };

  // 获取当前选中结构的信息
  const selectedStructureInfo = getStructureById(outlineData.selectedStructure);

  // 格式化大纲内容显示 - 对话式风格
  const formatOutlineContent = (content: string) => {
    if (!content) return content;
    
    // 将内容按段落分割，保持自然的对话流
    const paragraphs = content.split(/\n\s*\n/).filter(p => p.trim());
    
    const formattedParagraphs = paragraphs.map((paragraph, index) => {
      const lines = paragraph.split('\n').map(line => line.trim()).filter(line => line);
      
      if (lines.length === 0) return '';
      
      // 检查是否是标题段落
      const firstLine = lines[0];
      
      // 处理大标题（第X卷、第X部分等）
      if (firstLine.match(/^(第[一二三四五六七八九十\d]+[卷部幕]|\*\*第[一二三四五六七八九十\d]+[卷部幕].*\*\*|#{1,3}\s*第[一二三四五六七八九十\d]+[卷部幕])/) ||
          firstLine.match(/^\*\*[^*]{1,30}\*\*$/) && firstLine.length < 50) {
        const cleanTitle = firstLine.replace(/^#+\s*/, '').replace(/\*\*/g, '').trim();
        const restContent = lines.slice(1).join(' ');
        return `
          <div class="mb-6 p-4 bg-gradient-to-r from-blue-50 to-indigo-50 rounded-lg border-l-4 border-blue-400">
            <h3 class="text-lg font-bold text-blue-900 mb-2">${cleanTitle}</h3>
            ${restContent ? `<p class="text-gray-700 leading-relaxed">${restContent}</p>` : ''}
          </div>
        `;
      }
      
      // 处理章节标题
      if (firstLine.match(/第[一二三四五六七八九十\d]+章/) || 
          firstLine.match(/^\d+[、.]\s*[^：:]+$/) ||
          firstLine.match(/^[一二三四五六七八九十]+[、.]\s*[^：:]+$/)) {
        const cleanTitle = firstLine.replace(/\*\*/g, '').trim();
        const restContent = lines.slice(1).join(' ');
        return `
          <div class="mb-4 p-3 bg-blue-50 rounded-md border-l-3 border-blue-300">
            <h4 class="font-semibold text-blue-800 mb-1">${cleanTitle}</h4>
            ${restContent ? `<p class="text-gray-600 text-sm leading-relaxed">${restContent}</p>` : ''}
          </div>
        `;
      }
      
      // 处理列表内容
      if (lines.some(line => line.match(/^[-*•]\s/) || line.match(/^\d+[、.]\s/))) {
        const listItems = lines.map(line => {
          if (line.match(/^[-*•]\s/)) {
            const content = line.substring(2).trim();
            return `<li class="mb-2 text-gray-700 leading-relaxed flex items-start"><span class="text-blue-500 mr-2 mt-1 text-sm">•</span><span>${content}</span></li>`;
          } else if (line.match(/^\d+[、.]\s/)) {
            const content = line.replace(/^\d+[、.]\s*/, '').trim();
            const number = line.match(/^\d+/)?.[0] || '';
            return `<li class="mb-2 text-gray-700 leading-relaxed flex items-start"><span class="text-blue-600 mr-2 font-medium text-sm">${number}.</span><span>${content}</span></li>`;
          } else {
            return `<li class="mb-2 text-gray-700 leading-relaxed">${line}</li>`;
          }
        }).join('');
        
        return `<ul class="mb-4 space-y-1">${listItems}</ul>`;
      }
      
      // 处理普通段落 - 对话式风格
      const paragraphContent = lines.join(' ');
      
      // 检查是否包含关键词，添加相应的样式
      if (paragraphContent.includes('：') || paragraphContent.includes(':')) {
        const parts = paragraphContent.split(/[：:]/);
        if (parts.length >= 2) {
          const label = parts[0].trim();
          const content = parts.slice(1).join(':').trim();
          return `
            <div class="mb-4 p-3 bg-gray-50 rounded-md">
              <span class="font-medium text-gray-900 text-sm">${label}：</span>
              <span class="text-gray-700 leading-relaxed">${content}</span>
            </div>
          `;
        }
      }
      
      // 普通段落
      return `<p class="mb-4 text-gray-800 leading-relaxed text-base">${paragraphContent}</p>`;
    }).filter(p => p.trim());
    
    return formattedParagraphs.join('');
  };

  // 构建AI生成大纲的提示词
const buildPrompt = (themeData?: any, worldData?: any, conflictData?: any) => {
  const theme = themeData;
  const world = worldData;
  const conflict = conflictData;
  const selectedStructureInfo = getStructureById(outlineData.selectedStructure);
  
  let prompt = `你是一位经验丰富的起点白金小说家和故事架构师。请根据以下信息，创作一份详细的故事大纲。

**第一部分：故事定位**

1. **作品名称:** ${theme?.work_name || '未命名作品'}
2. **故事类型:** ${theme?.novel_genre || theme?.genre || '东方玄幻'}
3. **写作风格:** ${theme?.writing_style || '热血爽快'}
4. **目标读者:** 网络小说读者，偏好${theme?.writing_style || '热血爽快'}风格

**第二部分：核心故事设计**

1. **核心主题:** ${theme?.theme || '个人成长与命运抗争'}

2. **主线故事:**
   - 核心矛盾: ${conflict?.coreConflict || '主角如何突破自身/外部限制实现成长'}
   - 冲突主题: ${conflict?.coreConflictTheme || '个人vs命运'}
   - 关键转折: 
     * 引子：故事开始的契机
     * 第一转折：离开安逸踏上征程
     * 中点危机：遭遇重大挫折
     * 第二转折：获得关键突破
     * 高潮：最终决战
     * 结局：新的平衡

3. **人物弧光:**
   - 主角成长路线: 从[起点状态]到[终点状态]的蜕变
   - 重要关系: 
     * 师徒情
     * 爱情线
     * 朋友/对手

**第三部分：世界观框架**`;

  if (conflict) {
    prompt += `

**冲突体系设计:**`;
    
    if (conflict.coreConflict) {
      prompt += `\n- **核心冲突:** ${conflict.coreConflict}`;
    }
    
    if (conflict.characterConflict) {
      prompt += `\n- **角色冲突:** ${conflict.characterConflict}`;
    }
    
    if (conflict.environmentConflict) {
      prompt += `\n- **环境冲突:** ${conflict.environmentConflict}`;
    }
    
    if (conflict.obstacleConflict) {
      prompt += `\n- **障碍冲突:** ${conflict.obstacleConflict}`;
    }
    
    if (conflict.episodicConflicts && conflict.episodicConflicts.length > 0) {
      prompt += `\n- **情景冲突:** ${conflict.episodicConflicts.join('、')}`;
    }
    
    if (conflict.internalConflicts && conflict.internalConflicts.length > 0) {
      prompt += `\n- **内在冲突:** ${conflict.internalConflicts.join('、')}`;
    }
  }

  prompt += `

**第四部分：世界观设定**`;

  if (world) {
    prompt += `

**世界设定:**`;
    if (world.env && world.env.length > 0) {
      prompt += `\n- **环境背景:** ${world.env.join('、')}`;
    }
    if (world.soc && world.soc.length > 0) {
      prompt += `\n- **社会体系:** ${world.soc.join('、')}`;
    }
    if (world.rules && world.rules.length > 0) {
      prompt += `\n- **力量规则:** ${world.rules.join('、')}`;
    }
    if (world.history && world.history.length > 0) {
      prompt += `\n- **历史传说:** ${world.history.join('、')}`;
    }
  }

  prompt += `

**第四部分：结构规划**

1. **叙事结构:** ${selectedStructureInfo?.name || '三幕式结构'}
   ${selectedStructureInfo?.description ? `- ${selectedStructureInfo.description}` : ''}
   ${selectedStructureInfo?.composition ? `- 结构组成：${selectedStructureInfo.composition}` : ''}

2. **分卷规划:**
   - 总体篇幅：约100-200章，50-100万字
   - 分卷节奏：每卷一个完整小高潮，为大结局做铺垫
   - 副线安排：重要副线贯穿多卷，次要副线单卷内完结

**第五部分：输出格式**

请按以下结构输出大纲：

1. 故事梗概（500字以内）：点明核心冲突和主线走向

2. 分卷结构：
   - 每卷标题
   - 本卷核心冲突
   - 重要情节点（5-8个）：
     * 事件描述
     * 情节目的（推动主线/展示成长/铺垫伏笔）
     * 人物情感变化
   - 本卷小高潮
   - 为下卷的铺垫

3. 重要人物：
   - 性格特点
   - 成长轨迹
   - 与主角的关系发展

请开始创作大纲：`;
  
  return prompt;
};


  
  // 移除大纲可视化数据生成函数
    
  // 移除大纲可视化数据生成逻辑

  // 移除示例大纲生成函数

  const handleSaveAndContinue = () => {
    if (!outlineData.selectedStructure) {
      message.warning('请选择叙事结构');
      return;
    }
    
    // 保存数据到全局状态
    updateGlobalState(outlineData);

    
    // 导航到下一步（逻辑检查）
    navigate('/workspace/works/create');
  };

  // 将章节数据转换为卷-事件结构
  const convertChaptersToVolumeOutline = (chapters: any[]) => {
    // 按照每4-6章为一卷的规则分组
    const chaptersPerVolume = 5;
    const volumes = [];
    
    for (let i = 0; i < chapters.length; i += chaptersPerVolume) {
      const volumeChapters = chapters.slice(i, i + chaptersPerVolume);
      const volumeIndex = Math.floor(i / chaptersPerVolume) + 1;
      
      const volume = {
        id: `volume_${volumeIndex}`,
        title: `第${volumeIndex}卷`,
        description: `包含第${i + 1}章到第${Math.min(i + chaptersPerVolume, chapters.length)}章的内容`,
        events: volumeChapters.map((chapter, index) => ({
          id: `event_${i + index + 1}`,
          title: chapter.title || `第${i + index + 1}章`,
          description: chapter.summary || chapter.content || '章节描述'
        }))
      };
      
      volumes.push(volume);
    }
    
    return {
      mainStory: "基于AI生成的小说大纲",
      volumes
    };
  };

  // 生成模拟的卷-事件大纲数据
  const generateMockVolumeOutline = () => {
    const mockOutline = {
      mainStory: "主角从废柴到仙帝的逆袭之路",
      volumes: [
        {
          id: '1',
          title: '第一卷：觉醒之路',
          description: '家族测试受辱，觉醒系统，击杀仇敌，离开新手村',
          events: [
            { id: '1-1', title: '家族测试受辱', description: '主角在家族测试中表现不佳，受到嘲笑和羞辱，激发内心斗志' },
            { id: '1-2', title: '觉醒神秘系统', description: '意外觉醒神秘修炼系统，获得逆天改命的机会' },
            { id: '1-3', title: '初试锋芒', description: '利用系统力量快速提升，在小比试中展露头角' },
            { id: '1-4', title: '击杀仇敌', description: '面对曾经的欺辱者，主角展现实力，报仇雪恨' },
            { id: '1-5', title: '踏出故乡', description: '告别过去，踏上修仙之路，前往更广阔的世界' }
          ]
        },
        {
          id: '2',
          title: '第二卷：宗门风云',
          description: '加入宗门，秘境夺宝，结识女主，揭露宗门阴谋',
          events: [
            { id: '2-1', title: '宗门入门考核', description: '通过层层考核，成功加入修仙宗门，开始正式修炼' },
            { id: '2-2', title: '秘境探索', description: '参与宗门秘境探索，在危险中寻找机缘和宝物' },
            { id: '2-3', title: '邂逅红颜', description: '在秘境中遇到女主角，两人并肩作战，产生情愫' },
            { id: '2-4', title: '宗门内斗', description: '发现宗门内部派系斗争，被迫卷入复杂的政治漩涡' },
            { id: '2-5', title: '揭露阴谋', description: '深入调查发现宗门高层的黑暗秘密，面临生死抉择' }
          ]
        },
        {
          id: '3',
          title: '第三卷：历练成长',
          description: '离开宗门历练，遭遇强敌，突破境界，获得传承',
          events: [
            { id: '3-1', title: '独自历练', description: '离开宗门保护，独自在修仙界中历练成长' },
            { id: '3-2', title: '遭遇强敌', description: '遇到实力强大的敌人，面临前所未有的挑战' },
            { id: '3-3', title: '生死突破', description: '在生死边缘领悟修炼真谛，成功突破境界' },
            { id: '3-4', title: '古老传承', description: '意外获得上古大能的传承，实力大幅提升' },
            { id: '3-5', title: '名震一方', description: '凭借强大实力在修仙界中崭露头角，声名远播' }
          ]
        }
      ]
    };
    
    setGeneratedOutline(mockOutline);
  };

  // 保存大纲处理函数
  const handleSaveOutline = (outline: any) => {
    setGeneratedOutline(outline);

    // 这里可以添加保存到后端的逻辑
  };

  // 处理叙事结构变化
  const handleStructureChange = (structureId: string) => {
    const newData = { ...outlineData, selectedStructure: structureId };
    setOutlineData(newData);
    updateGlobalState(newData);
  };

  // 移除时间线可视化数据转换函数

  const isFormValid = outlineData.selectedStructure;
  const completionProgress = [
    outlineData.selectedStructure,
    generatedOutline !== null
  ].filter(Boolean).length;

  return (
    <ConfigPageLayout
      title="大纲架构"
      description="设计故事结构框架，构建完整的叙事体系"
      icon={RectangleStackIcon}
      contentWidth="wide"
      spacing="comfortable"
      background="secondary"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="leading"
    >
          <div className="grid grid-cols-12 gap-8">
          
          {/* 主要内容 */}
          <div className="col-span-12 space-y-6">
            
            {/* 作品详情展示 */}
            {workId && (
              <WorkInfoDisplay
                workId={workId}
                showSections={{
                  theme: true,
                  world: true,
                  characters: false,
                  conflicts: false,
                  outline: false
                }}
                title="作品详情"
                description="当前作品的主题与世界观设定"
                onDataLoaded={handleWorkInfoLoadedWithStorage}
              />
            )}
            
            {/* 叙事结构选择 */}
            <NarrativeStructureSelector
              selectedStructure={outlineData.selectedStructure}
              onStructureChange={handleStructureChange}
            />
            
            {/* AI 智能大纲生成 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 text-gray-900">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center space-x-3">
                  <div className="w-10 h-10 bg-green-100 rounded-lg flex items-center justify-center">
                    <SparklesIcon className="w-5 h-5 text-green-600" />
                  </div>
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">AI 智能大纲生成</h2>
                    <p className="text-sm text-gray-500">基于作品信息、世界观和冲突体系生成详细的章节大纲</p>
                  </div>
                </div>
              </div>
              
              <div className="p-6">
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex-1">
                      <p className="text-sm text-gray-600 mb-3">
                        将基于 <span className="font-medium text-indigo-600">{selectedStructureInfo?.name || '三幕式'}</span> 叙事结构、
                        作品主题、世界观设定和冲突体系，为您生成详细的章节大纲。
                      </p>
                      
                      {conflictData && (
                        <div className="flex items-center space-x-2 text-blue-600 mb-3">
                          <Zap className="w-4 h-4" />
                          <span className="text-sm font-medium">已检测到冲突体系数据</span>
                        </div>
                      )}
                      
                      {generatedOutline && (
                        <div className="flex items-center space-x-2 text-green-600">
                          <CheckCircleIconSolid className="w-4 h-4" />
                          <span className="text-sm font-medium">已有大纲数据，可重新生成</span>
                        </div>
                      )}
                    </div>
                    

                  </div>
                    
                  {/* StreamingInput 组件 */}
                  <StreamingInput
                    label="AI智能大纲生成"
                    placeholder="请描述您希望生成的大纲要求，或点击生成按钮使用默认设置..."
                    value={finalGeneratedContent || ''}
                    onChange={(value) => {
                      setFinalGeneratedContent(value);
                      setGeneratedOutline({ content: value });
                    }}
                    inputType="textarea"
                    rows={12}
                    promptTemplateCallType="outline_generation"
                    promptTemplateTitle="大纲生成提示词模版"
                    generateFunction={async (callbacks) => {
                      if (!outlineData.selectedStructure) {
                        callbacks.onError?.('请先选择叙事结构');
                        return;
                      }
                      
                      if (!workId) {
                        callbacks.onError?.('缺少作品ID，无法生成大纲');
                        return;
                      }
                      
                      try {
                        const selectedStructureInfo = getStructureById(outlineData.selectedStructure);
                        
                        // 构建提示词
                        let prompt = '';
                        if (workInfoData?.theme && workInfoData?.world) {
                          prompt = buildPrompt(workInfoData.theme, workInfoData.world, conflictData);
                        } else {
                          prompt = `请基于${selectedStructureInfo?.name || '三幕式'}结构生成详细的章节大纲。`;
                        }
                        
                        const request: OutlineGenerationRequest = {
                          work_id: workId,
                          title: `${selectedStructureInfo?.name || ''}结构大纲`,
                          narrative_structure: outlineData.selectedStructure,
                          additional_requirements: prompt
                        };
                        
                        // 使用流式生成
                        let finalContent = '';
                        await generateOutlineStreamText(
                          request,
                          (content: string) => {
                            finalContent = content;
                            callbacks.onChunk?.(content);
                          },
                          () => {
                            callbacks.onComplete?.(finalContent);
                          },
                          (error: string) => {
                            callbacks.onError?.(error);
                          }
                        );
                      } catch (error: any) {
                        console.error('大纲生成失败:', error);
                        callbacks.onError?.(error.message || '大纲生成失败，请重试');
                      }
                    }}
                    canGenerate={!!outlineData.selectedStructure && !!workId}
                    generateDisabledMessage="请先选择叙事结构并保存作品"
                    description="基于作品信息、世界观和冲突体系生成详细的章节大纲"
                    className="w-full"
                  />
                  

                    

                  </div>
                </div>
              </div>
            
            {/* 生成完成后的可编辑Markdown内容 */}
            {finalGeneratedContent && (
              <div className="bg-white rounded-lg shadow-sm border border-gray-200 text-gray-900">
                <div className="p-6 border-b border-gray-100">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center space-x-3">
                      <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center">
                        <DocumentTextIcon className="w-5 h-5 text-blue-600" />
                      </div>
                      <div>
                        <h2 className="text-lg font-semibold text-gray-900">生成的大纲内容</h2>
                        <p className="text-sm text-gray-500">您可以编辑和完善生成的大纲内容</p>
                      </div>
                    </div>
                    <div className="flex items-center space-x-2">
                      <button
                        onClick={() => {
                          navigator.clipboard.writeText(finalGeneratedContent);
                          message.success('内容已复制到剪贴板');
                        }}
                        className="inline-flex items-center px-3 py-2 border border-gray-300 shadow-sm text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500"
                      >
                        <ClipboardIcon className="w-4 h-4 mr-2" />
                        复制内容
                      </button>
                      <button
                        onClick={() => {
                          setFinalGeneratedContent('');
                          // 清空生成内容
                        }}
                        className="inline-flex items-center px-3 py-2 border border-gray-300 shadow-sm text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-red-500"
                      >
                        <TrashIcon className="w-4 h-4 mr-2" />
                        清空内容
                      </button>
                    </div>
                  </div>
                </div>
                
                <div className="p-6">
                   <EditableMarkdownBox
                     content={finalGeneratedContent}
                     onChange={(newContent) => {
                       setFinalGeneratedContent(newContent);
                     }}
                     title="大纲内容编辑器"
                     maxHeight="max-h-[600px]"
                     placeholder="生成的大纲内容将在这里显示，您可以直接编辑..."
                   />
                  
                  {/* 编辑功能区域 */}
                  <div className="mt-4 pt-4 border-t border-gray-100">
                    <div className="flex items-center justify-between">
                      <div className="text-sm text-gray-600">
                        <span>内容长度：{finalGeneratedContent.length} 字符</span>
                      </div>
                      <div className="flex items-center space-x-3">
                        <button
                          onClick={() => {
                            // 这里可以添加保存到后端的逻辑

                            message.success('大纲内容已保存');
                          }}
                          className="inline-flex items-center px-4 py-2 border border-transparent text-sm font-medium rounded-md text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
                        >
                          保存大纲
                        </button>
                        <button
                          onClick={() => {
                            // 重新生成大纲
                            // 使用StreamingInput组件生成
                          }}
                          className="inline-flex items-center px-4 py-2 border border-gray-300 text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500"
                        >
                          重新生成
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}
            
            {/* 大纲编辑器 */}
            {generatedOutline && (
              <VolumeOutlineEditor 
                outline={generatedOutline}
                onSave={handleSaveOutline}
              />
            )}
          </div>
        </div>
      
        <UniversalActionBar
        onBack={() => navigate('/workspace/works/create/characters')}
        onSave={() => {
          // 只保存大纲数据，不导航
          if (!outlineData.selectedStructure) {
            message.warning('请选择叙事结构');
            return;
          }
          updateGlobalState(outlineData);
          message.success('大纲配置已保存');
        }}
        onNext={() => {
          // 直接导航到下一步，不保存数据
          navigate('/workspace/works/create');
        }}
        showSaveButton={true}
        saveButtonText="保存"
        nextButtonText="下一步"
        isFormValid={!!isFormValid}
        saving={false}
        showProgress={true}
        currentProgress={completionProgress}
        totalProgress={2}
        className="mt-8"
      />
    </ConfigPageLayout>
  );
};

export default OutlineConfigPage;