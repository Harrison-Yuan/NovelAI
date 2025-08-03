import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams, useLocation } from 'react-router-dom';
import { UniversalActionBar } from '@/components/common';
import { ConfigPageLayout } from '@/components/common/ConfigPageLayout';
import WorkInfoDisplay from '@/components/common/WorkInfoDisplay';
import { useCurrentWork } from '@/hooks/useCurrentWork';
import { StreamingInput } from '@/components/common';
import { generateCoreConflict, generateMainPlotConflict, generateEpisodicConflict, generateInternalConflict } from '@/api/works';
import { saveSimplifiedConflictData, getSimplifiedConflictData } from '@/api/conflictSystem';
import { 
  Zap, 
  Users, 
  Target, 
  AlertTriangle, 
  Globe, 
  FileText, 
  BookOpen,
  X,
  Layers,
  Heart,
  Sword,
  Mountain,
  Sparkles
} from 'lucide-react';

interface ConflictSystemPageProps {
  workId?: string;
  workBasicInfo?: {
    workTitle?: string;
    selectedGenre?: string;
    selectedStyle?: string;
  };
}

interface ConflictData {
  // 核心冲突
  coreConflict: string;
  // 角色冲突
  characterConflict: string;
  // 环境冲突
  environmentConflict: string;
  // 障碍冲突
  obstacleConflict: string;
}

const ConflictSystemPage: React.FC<ConflictSystemPageProps> = ({
  workId,
  workBasicInfo
}) => {
  const navigate = useNavigate();
  const location = useLocation();
  const { getCurrentWorkId, currentWork } = useCurrentWork();
  
  // 获取全局状态
  const globalWorkId = currentWork?.id;
  const isCreatePath = location.pathname.includes('/create/');
  
  // 判断模式：有全局作品ID则为编辑模式，否则为创建模式
  const currentWorkId = workId || globalWorkId;
  
  const [conflictData, setConflictData] = useState<ConflictData>({
    coreConflict: '',
    characterConflict: '',
    environmentConflict: '',
    obstacleConflict: ''
  });
  
  // 添加生成内容的状态

  
  const [isSaving, setIsSaving] = useState(false);

  const [isLoading, setIsLoading] = useState(true);

  // 加载已保存的矛盾体系数据
  useEffect(() => {
    const loadConflictData = async () => {
      if (!currentWorkId) {
        setIsLoading(false);
        return;
      }

      try {
        const savedData = await getSimplifiedConflictData(currentWorkId);
        if (savedData) {
          setConflictData({
            coreConflict: savedData.coreConflict || '',
            characterConflict: savedData.characterConflict || '',
            environmentConflict: savedData.environmentConflict || '',
            obstacleConflict: savedData.obstacleConflict || ''
          });
        }
      } catch (error) {
        console.error('加载矛盾体系数据失败:', error);
      } finally {
        setIsLoading(false);
      }
    };

    loadConflictData();
  }, [currentWorkId]);


  

  

  
  const isFormValid = conflictData.coreConflict.trim().length > 0 || conflictData.characterConflict.trim().length > 0 || conflictData.environmentConflict.trim().length > 0 || conflictData.obstacleConflict.trim().length > 0;
  

  

  

  

  

  

  

  

  
  // 处理保存（不跳转）
  const handleSave = async () => {
    if (!currentWorkId) {
      console.error('未找到作品ID');
      return;
    }

    setIsSaving(true);
    try {
      // 转换数据格式为后端期望的格式，只保存四个冲突字段
      const simplifiedData = {
        coreConflict: conflictData.coreConflict,
        characterConflict: conflictData.characterConflict,
        environmentConflict: conflictData.environmentConflict,
        obstacleConflict: conflictData.obstacleConflict
      };

      console.log('保存冲突体系数据:', simplifiedData);
      await saveSimplifiedConflictData(currentWorkId, simplifiedData);
      console.log('保存成功');
    } catch (error) {
      console.error('保存失败:', error);
    } finally {
      setIsSaving(false);
    }
  };

  // 处理保存并继续
  const handleSaveAndContinue = async () => {
    if (!currentWorkId) {
      console.error('未找到作品ID');
      return;
    }

    setIsSaving(true);
    try {
      // 转换数据格式为后端期望的格式，只保存四个冲突字段
      const simplifiedData = {
        coreConflict: conflictData.coreConflict,
        characterConflict: conflictData.characterConflict,
        environmentConflict: conflictData.environmentConflict,
        obstacleConflict: conflictData.obstacleConflict
      };

      console.log('保存冲突体系数据:', simplifiedData);
      await saveSimplifiedConflictData(currentWorkId, simplifiedData);
      console.log('保存成功');
      navigate('/workspace/works/create/outline');
    } catch (error) {
      console.error('保存失败:', error);
    } finally {
      setIsSaving(false);
    }
  };


  
  // 渲染卡片（默认展开）
  const CollapsibleCard: React.FC<{
    title: string;
    description: string;
    icon: React.ComponentType<{ className?: string }>;
    children: React.ReactNode;
    level: 'primary' | 'secondary';
  }> = ({ title, description, icon: Icon, children, level }) => {
    const levelStyles = {
      primary: 'border-2 border-blue-200 bg-blue-50',
      secondary: 'border border-gray-200 bg-white'
    };
    
    return (
      <div className={`rounded-xl ${levelStyles[level]} transition-all duration-200`}>
        <div className="p-6 flex items-center space-x-4">
          <div className={`w-10 h-10 rounded-full flex items-center justify-center ${
            level === 'primary' ? 'bg-blue-100' : 'bg-gray-100'
          }`}>
            <Icon className={`w-5 h-5 ${
              level === 'primary' ? 'text-blue-600' : 'text-gray-600'
            }`} />
          </div>
          <div>
            <h3 className="text-lg font-semibold text-gray-900">{title}</h3>
            <p className="text-sm text-gray-600 mt-1">{description}</p>
          </div>
        </div>
        <div className="px-6 pb-6">
          {children}
        </div>
      </div>
    );
  };
  
  if (isLoading) {
    return (
      <ConfigPageLayout
        title="冲突体系设计"
        description="基于冲突金字塔理论，构建立体的故事冲突体系"
        icon={Layers}
        contentWidth="wide"
        spacing="comfortable"
        background="secondary"
        useHIGStyles={true}
        enableVisualHierarchy={true}
        alignment="leading"
      >
        <div className="flex items-center justify-center py-12">
          <div className="text-center">
            <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
            <p className="text-gray-600">加载矛盾体系数据中...</p>
          </div>
        </div>
      </ConfigPageLayout>
    );
  }

  return (
    <ConfigPageLayout
      title="冲突体系设计"
      description="基于冲突金字塔理论，构建立体的故事冲突体系"
      icon={Layers}
      contentWidth="wide"
      spacing="comfortable"
      background="secondary"
      useHIGStyles={true}
      enableVisualHierarchy={true}
      alignment="leading"
    >
      <div className="hig-visual-hierarchy">
        <div className="grid grid-cols-1 xl:grid-cols-4 gap-6">
          {/* 主要内容区域 */}
          <div className="xl:col-span-3 space-y-6">
            
            {/* 作品信息展示 */}
            {currentWorkId && (
              <WorkInfoDisplay
                workId={currentWorkId}
                showSections={{
                  theme: true,
                  world: true,
                  characters: true,
                  conflicts: false,
                  outline: false
                }}
                title="作品信息"
                description="当前作品的基础设定信息"
              />
            )}
            
            {/* 冲突金字塔理论说明 */}
            <div className="hig-card bg-gradient-to-r from-purple-50 to-blue-50 border-purple-200">
              <div className="flex items-start space-x-4">
                <div className="w-12 h-12 rounded-full bg-purple-100 flex items-center justify-center flex-shrink-0">
                  <Layers className="w-6 h-6 text-purple-600" />
                </div>
                <div>
                  <h3 className="text-lg font-semibold text-purple-900 mb-2">冲突金字塔理论</h3>
                  <p className="text-sm text-purple-800 leading-relaxed mb-3">
                    优秀的网文需要一个立体的冲突体系，从上至下分为四层：
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs text-purple-700">
                    <div className="flex items-center space-x-2">
                      <div className="w-2 h-2 bg-purple-400 rounded-full"></div>
                      <span><strong>核心冲突</strong>：贯穿全文的终极矛盾</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <div className="w-2 h-2 bg-purple-400 rounded-full"></div>
                      <span><strong>主线冲突</strong>：阶段性的大障碍</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <div className="w-2 h-2 bg-purple-400 rounded-full"></div>
                      <span><strong>情景冲突</strong>：章节内的小矛盾</span>
                    </div>
                    <div className="flex items-center space-x-2">
                      <div className="w-2 h-2 bg-purple-400 rounded-full"></div>
                      <span><strong>内在冲突</strong>：角色内心的挣扎</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            
            {/* 1. 核心冲突 (顶层) */}
            <CollapsibleCard
              title="核心冲突 (顶层)"
              description="贯穿全文的终极矛盾，决定故事的格局和主题"
              icon={Zap}
              level="primary"
            >
              <div className="space-y-6">
                {/* 核心冲突描述 */}
                <div>
                  {/* <label className="block text-sm font-medium text-gray-700 mb-3">
                    核心冲突描述
                  </label> */}
                  <StreamingInput
                    label=""
                    placeholder="描述贯穿整个故事的核心矛盾，例如：在血脉至上的世界里，主角要证明努力比出身更重要..."
                    value={conflictData.coreConflict}
                    onChange={(value) => setConflictData(prev => ({ ...prev, coreConflict: value }))}
                    inputType="textarea"
                    rows={4}
                    showMarkdownToggle={true}
                    generateFunction={async (callbacks) => {
                      if (!currentWorkId) {
                        callbacks.onError?.('未找到作品ID');
                        return;
                      }
                      await generateCoreConflict(currentWorkId, callbacks);
                    }}
                    canGenerate={!!currentWorkId}
                    generateDisabledMessage="请先选择作品"
                    promptTemplateCallType="core_conflict"
                    promptTemplateTitle="核心冲突生成"
                    description=""
                  />
                </div>
                

              </div>
            </CollapsibleCard>
            
            {/* 2. 主线冲突 (中层) */}
            <CollapsibleCard
              title="主线冲突 (中层)"
              description="为解决核心冲突而必须克服的阶段性障碍"
              icon={Sword}
              level="primary"
            >
              <div className="space-y-6">
                {/* 主线冲突描述 */}
                <div>
                  {/* <label className="block text-sm font-medium text-gray-700 mb-3">
                    主线冲突描述
                  </label> */}
                  <StreamingInput
                    label=""
                    placeholder="描述主角必须依次对抗的主要反派或敌对势力，例如：第一阶段对抗学院内的天才学长，第二阶段挑战家族长老..."
                    value={conflictData.characterConflict}
                    onChange={(value) => setConflictData(prev => ({ ...prev, characterConflict: value }))}
                    inputType="textarea"
                    rows={4}
                     showMarkdownToggle={true}
                    generateFunction={async (callbacks) => {
                      if (!currentWorkId) {
                        callbacks.onError?.('未找到作品ID');
                        return;
                      }
                      await generateMainPlotConflict(currentWorkId, callbacks);
                    }}
                    canGenerate={!!currentWorkId}
                    generateDisabledMessage="请先选择作品"
                    promptTemplateCallType="main_plot_conflict"
                    promptTemplateTitle="主线冲突生成"
                    description=""
                  />
                </div>
                

              </div>
            </CollapsibleCard>
            
            {/* 3. 情景冲突 (基层) */}
            <CollapsibleCard
              title="情景冲突 (基层)"
              description="在章节内发生并解决的小型矛盾，提供即时爽点"
              icon={AlertTriangle}
              level="secondary"
            >
              <div className="space-y-6">
                {/* 情景冲突描述 */}
                <div>
                  {/* <label className="block text-sm font-medium text-gray-700 mb-3">
                    情景冲突描述
                  </label> */}
                  <StreamingInput
                    label=""
                    placeholder="描述具体场景中的冲突事件，例如：在学院食堂与同学发生争执，在图书馆遭遇神秘事件..."
                    value={conflictData.environmentConflict}
                    onChange={(value) => setConflictData(prev => ({ ...prev, environmentConflict: value }))}
                    inputType="textarea"
                    rows={4}
                     showMarkdownToggle={true}
                    generateFunction={async (callbacks) => {
                      if (!currentWorkId) {
                        callbacks.onError?.('未找到作品ID');
                        return;
                      }
                      await generateEpisodicConflict(currentWorkId, callbacks);
                    }}
                    canGenerate={!!currentWorkId}
                    generateDisabledMessage="请先选择作品"
                    promptTemplateCallType="episodic_conflict"
                    promptTemplateTitle="情景冲突生成"
                    description=""
                  />
                </div>
                

              </div>
            </CollapsibleCard>
            
            {/* 4. 内在冲突 (地基) */}
            <CollapsibleCard
              title="内在冲突 (地基)"
              description="主角内心的挣扎，塑造人物弧光和故事深度"
              icon={Heart}
              level="primary"
            >
              <div className="space-y-6">
                {/* 内在冲突描述 */}
                <div>
                  {/* <label className="block text-sm font-medium text-gray-700 mb-3">
                    内在冲突描述
                  </label> */}
                  <StreamingInput
                    label=""
                    placeholder="描述主角内心的矛盾与挣扎，例如：在力量与道德之间的选择，对过去错误的愧疚与自我救赎..."
                    value={conflictData.obstacleConflict}
                    onChange={(value) => setConflictData(prev => ({ ...prev, obstacleConflict: value }))}
                    inputType="textarea"
                    rows={4}
                    showMarkdownToggle={true}
                    generateFunction={async (callbacks) => {
                      if (!currentWorkId) {
                        callbacks.onError?.('未找到作品ID');
                        return;
                      }
                      await generateInternalConflict(currentWorkId, callbacks);
                    }}
                    canGenerate={!!currentWorkId}
                    generateDisabledMessage="请先选择作品"
                    promptTemplateCallType="internal_conflict"
                    promptTemplateTitle="内在冲突生成"
                    description=""
                  />
                </div>
                

              </div>
            </CollapsibleCard>
            

          </div>
          
          {/* 右侧信息面板 */}
          <div className="xl:col-span-1">
            <div className="sticky top-6 space-y-6">
              
              {/* 设计指南 */}
              <div className="hig-card bg-purple-50 border-purple-200">
                <div className="flex items-start space-x-3 mb-3">
                  <div className="w-6 h-6 rounded-full bg-purple-100 flex items-center justify-center flex-shrink-0 mt-0.5">
                    <BookOpen className="w-3 h-3 text-purple-600" />
                  </div>
                  <h4 className="font-semibold text-purple-900">设计指南</h4>
                </div>
                <ul className="text-sm text-purple-800 space-y-2 leading-relaxed">
                  <li className="flex items-start space-x-2">
                    <span className="text-purple-400 mt-1">•</span>
                    <span>从顶层开始设计，确保故事有宏大目标</span>
                  </li>
                  <li className="flex items-start space-x-2">
                    <span className="text-purple-400 mt-1">•</span>
                    <span>用主线冲突构建骨架，划分主要章节</span>
                  </li>
                  <li className="flex items-start space-x-2">
                    <span className="text-purple-400 mt-1">•</span>
                    <span>用情景冲突填充血肉，提供即时爽点</span>
                  </li>
                  <li className="flex items-start space-x-2">
                    <span className="text-purple-400 mt-1">•</span>
                    <span>用内在冲突赋予灵魂，塑造人物弧光</span>
                  </li>
                  <li className="flex items-start space-x-2">
                    <span className="text-purple-400 mt-1">•</span>
                    <span>在三幕结构中有策略地设置冲突</span>
                  </li>
                </ul>
              </div>
              

              

            </div>
          </div>
        </div>
      </div>
        
      {/* 底部操作栏 */}
      <UniversalActionBar
        isFormValid={isFormValid}
        saving={isSaving}
        showProgress={false}
        validText="冲突体系设计进行中，可以继续下一步"
        invalidText="请开始设计冲突体系"
        showSaveButton={true}
        saveButtonText="保存"
        nextButtonText="下一步"
        onBack={() => navigate('/workspace/works/create/characters')}
        onSave={handleSave}
        onNext={() => {
          // 直接导航到下一步，不保存数据
          navigate('/workspace/works/create/logic-check');
        }}
      />
    </ConfigPageLayout>
  );
};

export default ConflictSystemPage;