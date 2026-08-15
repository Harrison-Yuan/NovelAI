import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { fetchWorks } from '@/api/works';
import Logo from '@/components/common/Logo';
import CollapsedMenu from './CollapsedMenu';
import { 
  BookOpenIcon,
  GlobeAltIcon,
  DocumentTextIcon,
  UserGroupIcon,
  ExclamationTriangleIcon,
  ClipboardDocumentListIcon,
  DocumentDuplicateIcon,
  PencilSquareIcon,
  CheckCircleIcon,
  CogIcon,
  ChevronRightIcon,
  ChevronDownIcon,
  PlusIcon,
  Cog6ToothIcon,
  SparklesIcon
} from '@heroicons/react/24/outline';
import { CheckIcon } from '@heroicons/react/24/solid';

export interface WorkCreationStep {
  id: string;
  title: string;
  description: string;
  icon: React.ComponentType<any>;
  path: string;
  status?: 'pending' | 'active' | 'completed';
}

const WORK_CREATION_STEPS: WorkCreationStep[] = [
  {
    id: 'basic',
    title: '基本配置',
    description: '设置作品类型、风格和目标读者',
    icon: Cog6ToothIcon,
    path: '/workspace/works/create/basic'
  },
  {
    id: 'theme',
    title: '主题设定',
    description: '配置作品名称、主角原型和核心主题',
    icon: SparklesIcon,
    path: '/workspace/works/create/theme'
  },
  {
    id: 'worldbuilding',
    title: '世界观构建',
    description: '构建故事世界观设定',
    icon: GlobeAltIcon,
    path: '/workspace/works/create/worldbuilding'
  },
  {
    id: 'conflicts',
    title: '矛盾体系',
    description: '构建故事冲突框架',
    icon: ExclamationTriangleIcon,
    path: '/workspace/works/create/conflicts'
  },
  {
    id: 'characters',
    title: '人物塑造',
    description: '创建主要角色设定',
    icon: UserGroupIcon,
    path: '/workspace/works/create/characters'
  },
  {
    id: 'outline',
    title: '大纲架构',
    description: '设计故事结构框架',
    icon: DocumentTextIcon,
    path: '/workspace/works/create/outline'
  },
  {
    id: 'summary',
    title: '章节摘要',
    description: '基于元大纲生成各章节摘要',
    icon: ClipboardDocumentListIcon,
    path: '/workspace/works/create/summary'
  },
  {
    id: 'detailed-outline',
    title: '章节细纲',
    description: '基于章节摘要生成详细场景细纲',
    icon: DocumentDuplicateIcon,
    path: '/workspace/works/create/detailed-outline'
  },
  {
    id: 'content',
    title: '正文内容',
    description: '基于章节细纲生成最终正文内容',
    icon: PencilSquareIcon,
    path: '/workspace/works/create/content'
  },
  {
    id: 'logic-check',
    title: '逻辑检查',
    description: '检查故事逻辑完整性',
    icon: CheckCircleIcon,
    path: '/workspace/works/create/logic-check'
  },
  {
    id: 'optional-config',
    title: '可选配置',
    description: '完善作品细节外设置',
    icon: CogIcon,
    path: '/workspace/works/create/optional-config'
  }
  
];

interface Work {
  id: string;
  work_name: string;
  novel_genre: string;
  writing_style?: string;
  created_at: string;
  updated_at: string;
}

interface WorkCreationMenuProps {
  steps?: WorkCreationStep[];
  currentStep?: string;
  onStepClick?: (stepId: string, path: string) => void;
  className?: string;
  showProgress?: boolean;
  currentWork?: Work;
  works?: Work[];
  onWorkChange?: (work: Work) => void;
  onCreateWork?: () => void;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
  onSettingsClick?: () => void;
}

export const WorkCreationMenu: React.FC<WorkCreationMenuProps> = ({
  steps = WORK_CREATION_STEPS,
  currentStep,
  onStepClick,
  className = '',
  showProgress = true,
  currentWork,
  works = [],
  onWorkChange,
  onCreateWork,
  isCollapsed = false,
  onToggleCollapse,
  onSettingsClick
}) => {
  const navigate = useNavigate();
  const location = useLocation();
  const [actualWorks, setActualWorks] = useState<Work[]>(works);
  const [loading, setLoading] = useState(false);
  const [isWorkDropdownOpen, setIsWorkDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // 默认当前作品
  const defaultCurrentWork = currentWork || {
    id: 'default',
    work_name: '我的新作品',
    novel_genre: '奇幻小说',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString()
  };

  // 获取作品列表
  useEffect(() => {
    const loadWorks = async () => {
      if (works.length === 0) {
        setLoading(true);
        try {
          const response = await fetchWorks();
          // 确保正确处理API响应数据结构
          let worksData = [];
          if (response.data) {
            if (Array.isArray(response.data)) {
              worksData = response.data;
            } else if (response.data.items && Array.isArray(response.data.items)) {
              worksData = response.data.items;
            } else if (response.data.data && Array.isArray(response.data.data)) {
              worksData = response.data.data;
            }
          }
          setActualWorks(worksData);
        } catch (error) {
          console.error('Failed to fetch works:', error);
          setActualWorks([]);
        } finally {
          setLoading(false);
        }
      } else {
        setActualWorks(works);
      }
    };

    loadWorks();
  }, [works.length]); // 只依赖数组长度，避免引用变化导致的无限循环

  // 点击外部关闭下拉菜单
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsWorkDropdownOpen(false);
      }
    };

    document.addEventListener('mousedown', handleClickOutside);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, []);

  // 获取当前步骤索引
  const currentStepIndex = steps.findIndex(step => step.id === currentStep);
  
  // 获取已完成的步骤
  const completedSteps = steps.slice(0, currentStepIndex).map(step => step.id);
  
  // 获取激活步骤
  const activeStep = currentStep;

  // 处理步骤点击
  const handleStepClick = (step: WorkCreationStep, index: number) => {
    if (onStepClick) {
      onStepClick(step.id, step.path);
    } else {
      navigate(step.path);
    }
  };

  // 处理作品选择
  const handleWorkSelect = (work: Work) => {
    if (onWorkChange) {
      onWorkChange(work);
    }
    setIsWorkDropdownOpen(false);
  };

  // 处理创建新作品
  const handleCreateWork = () => {
    if (onCreateWork) {
      onCreateWork();
    } else {
      navigate('/workspace/works/create/basic');
    }
    setIsWorkDropdownOpen(false);
  };

  // 获取步骤状态
  const getStepStatus = (index: number): 'completed' | 'active' | 'pending' => {
    if (index < currentStepIndex) return 'completed';
    if (index === currentStepIndex) return 'active';
    return 'pending';
  };

  // 获取作品状态样式
  const getWorkStatusStyle = (work: Work) => {
    return 'bg-blue-100 text-blue-800';
  };

  // 获取作品状态文本
  const getWorkStatusText = (work: Work) => {
    return '进行中';
  };

  // 如果是收起状态，使用专门的CollapsedMenu组件
  if (isCollapsed) {
    return (
      <CollapsedMenu
        steps={steps}
        currentStep={currentStep}
        onStepClick={onStepClick}
        onToggleCollapse={onToggleCollapse}
        onSettingsClick={onSettingsClick}
        currentWork={currentWork}
        works={actualWorks}
        onWorkChange={onWorkChange}
        onCreateWork={onCreateWork}
      />
    );
  }

  return (
    <div className={`h-full w-80 bg-gradient-to-b from-white via-gray-50/30 to-white border-r border-gray-100/80 flex flex-col transition-all duration-700 ease-[cubic-bezier(0.4,0,0.2,1)] backdrop-blur-xl ${className} shadow-2xl shadow-gray-900/5 overflow-hidden`}>
      {/* 顶部Logo区域 */}
      <div className="relative px-6 py-6 border-b border-white/20 backdrop-blur-sm">
        <div className="absolute inset-0 bg-gradient-to-r from-indigo-50/50 via-white/30 to-purple-50/50 rounded-t-3xl"></div>
        <div className="relative flex items-center justify-between">
          <button
            onClick={() => navigate('/')}
            className="flex items-center hover:scale-105 transition-all duration-300 ease-out group"
            title="回到首页"
          >
            <div className="flex items-center space-x-4">
              <div className="relative group">
                <div className="absolute inset-0 bg-gradient-to-br from-indigo-400 to-purple-600 rounded-2xl blur-sm opacity-75 group-hover:opacity-100 transition-opacity duration-300"></div>
                <div className="relative w-12 h-12 bg-gradient-to-br from-indigo-500 via-indigo-600 to-purple-600 rounded-2xl flex items-center justify-center shadow-xl transform group-hover:scale-105 transition-transform duration-300">
                  {/* <Logo mode="color" size="md" className="drop-shadow-sm" /> */}
                </div>
              </div>
              <div className="space-y-0.5">
                <h1 className="text-xl font-bold bg-gradient-to-r from-gray-800 to-gray-600 bg-clip-text text-transparent leading-tight tracking-tight">创作工作台</h1>
                <p className="text-sm text-gray-500 font-medium leading-tight">AI智能创作助手</p>
              </div>
            </div>
          </button>
          
          {/* 展开/收起按钮 */}
          <button
            onClick={onToggleCollapse}
            className="btn btn-ghost btn-sm relative p-3 hover:bg-white/70 rounded-2xl transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] hover:scale-105 group backdrop-blur-sm border border-white/30 shadow-lg hover:shadow-2xl active:scale-95"
            title="收起菜单"
          >
            <div className="absolute inset-0 bg-gradient-to-r from-indigo-500/15 to-purple-500/15 rounded-2xl opacity-0 group-hover:opacity-100 transition-all duration-400 ease-out"></div>
            <div className="absolute inset-0 bg-white/20 rounded-2xl opacity-0 group-active:opacity-100 transition-opacity duration-150"></div>
            <svg className="relative w-5 h-5 text-gray-600 group-hover:text-indigo-600 transition-all duration-600 ease-[cubic-bezier(0.34,1.56,0.64,1)] drop-shadow-sm transform-gpu rotate-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M11 19l-7-7 7-7" />
            </svg>
          </button>
        </div>
      </div>
      
      {/* 作品选择器 */}
      <div className="relative px-6 py-5" ref={dropdownRef}>
        <button
          onClick={() => setIsWorkDropdownOpen(!isWorkDropdownOpen)}
          className="card card-interactive w-full relative overflow-hidden group"
        >
          {/* 背景层 */}
          <div className="absolute inset-0 bg-gradient-to-br from-white/80 via-indigo-50/40 to-purple-50/60 rounded-3xl backdrop-blur-sm border border-white/30 shadow-xl group-hover:shadow-2xl transition-all duration-400 ease-out"></div>
          <div className="absolute inset-0 bg-gradient-to-br from-indigo-500/5 via-transparent to-purple-500/5 rounded-3xl opacity-0 group-hover:opacity-100 transition-opacity duration-400"></div>
          
          {/* 内容层 */}
          <div className="relative flex items-center justify-between p-5">
            <div className="flex items-center space-x-4">
              <div className="relative">
                <div className="absolute inset-0 bg-gradient-to-br from-indigo-400 to-purple-600 rounded-2xl blur-sm opacity-60 group-hover:opacity-80 transition-opacity duration-300"></div>
                <div className="relative w-12 h-12 bg-gradient-to-br from-indigo-500 via-indigo-600 to-purple-600 rounded-2xl flex items-center justify-center shadow-xl transform group-hover:scale-105 transition-transform duration-300">
                  <BookOpenIcon className="w-6 h-6 text-white drop-shadow-sm" />
                </div>
              </div>
              <div className="text-left space-y-1 transition-all duration-600 ease-[cubic-bezier(0.4,0,0.2,1)] transform-gpu">
                <div className="text-base font-bold bg-gradient-to-r from-gray-800 to-gray-600 bg-clip-text text-transparent leading-tight truncate">
                  {defaultCurrentWork.work_name}
                </div>
                <div className="text-sm text-gray-500 font-medium leading-tight flex items-center space-x-2">
                  <span className="inline-block w-2 h-2 bg-gradient-to-r from-indigo-400 to-purple-500 rounded-full animate-pulse"></span>
                  <span>{defaultCurrentWork.novel_genre}</span>
                  <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium whitespace-nowrap shadow-sm transition-all duration-300 ${getWorkStatusStyle(defaultCurrentWork)}`}>
                    {getWorkStatusText(defaultCurrentWork)}
                  </span>
                </div>
              </div>
            </div>
            <div className="relative transition-all duration-600 ease-[cubic-bezier(0.4,0,0.2,1)] transform-gpu">
              <div className="absolute inset-0 bg-white/40 rounded-xl blur-sm transition-all duration-300 group-hover:bg-white/60"></div>
              <ChevronDownIcon className={`relative w-5 h-5 text-gray-600 group-hover:text-indigo-600 transition-all duration-500 ease-[cubic-bezier(0.34,1.56,0.64,1)] drop-shadow-sm transform-gpu ${
                isWorkDropdownOpen ? 'rotate-180' : 'rotate-0'
              }`} />
            </div>
          </div>
        </button>
        
        {/* 作品下拉列表 */}
        {isWorkDropdownOpen && !isCollapsed && (
          <div className="absolute top-full left-6 right-6 mt-3 z-50 max-h-96 overflow-hidden">
            {/* 背景层 */}
            <div className="absolute inset-0 bg-white/90 backdrop-blur-2xl rounded-3xl border border-white/40 shadow-2xl"></div>
            <div className="absolute inset-0 bg-gradient-to-br from-indigo-50/30 via-white/20 to-purple-50/30 rounded-3xl"></div>
            
            {/* 内容层 */}
            <div className="relative overflow-y-auto max-h-96 p-4">
              {/* 创建新作品按钮 */}
              <div className="mb-4">
                <button
                  onClick={handleCreateWork}
                  className="w-full relative overflow-hidden group"
                >
                  <div className="absolute inset-0 bg-gradient-to-r from-indigo-500/10 via-blue-500/5 to-purple-500/10 rounded-2xl opacity-0 group-hover:opacity-100 transition-opacity duration-300"></div>
                  <div className="relative flex items-center space-x-4 p-4 rounded-2xl border border-white/30 backdrop-blur-sm hover:border-indigo-200/50 transition-all duration-300 ease-out hover:scale-[1.02]">
                    <div className="relative">
                      <div className="absolute inset-0 bg-gradient-to-br from-indigo-400 to-blue-600 rounded-xl blur-sm opacity-60 group-hover:opacity-80 transition-opacity duration-300"></div>
                      <div className="relative w-10 h-10 bg-gradient-to-br from-indigo-500 to-blue-600 rounded-xl flex items-center justify-center shadow-lg transform group-hover:scale-105 transition-transform duration-300">
                        <PlusIcon className="w-5 h-5 text-white drop-shadow-sm" />
                      </div>
                    </div>
                    <div className="text-left">
                      <span className="text-sm font-bold bg-gradient-to-r from-gray-800 to-gray-600 bg-clip-text text-transparent">创建新作品</span>
                      <p className="text-xs text-gray-500 mt-0.5">开始您的创作之旅</p>
                    </div>
                  </div>
                </button>
              </div>
              
              {/* 分割线 */}
              <div className="relative mb-4">
                <div className="absolute inset-0 flex items-center">
                  <div className="w-full border-t border-gray-200/50"></div>
                </div>
                <div className="relative flex justify-center text-xs text-gray-400 bg-white/50 px-3 rounded-full">
                  <span>或选择现有作品</span>
                </div>
              </div>
              
              {/* 作品列表 */}
              <div className="space-y-2">
                {loading ? (
                  <div className="px-4 py-8 text-center">
                    <div className="w-6 h-6 border-2 border-indigo-200 border-t-indigo-500 rounded-full animate-spin mx-auto mb-2"></div>
                    <div className="text-sm text-gray-500">加载中...</div>
                  </div>
                ) : actualWorks.length > 0 ? (
                  actualWorks.map((work) => (
                    <div
                      key={work.id}
                      className={`mx-1 mb-2 px-4 py-3 hover:bg-gradient-to-r hover:from-gray-50 hover:to-blue-50 cursor-pointer transition-all duration-200 ease-out rounded-xl hover:scale-[1.02] group ${
                        work.id === defaultCurrentWork.id ? 'bg-gradient-to-r from-indigo-50 to-blue-50 border border-indigo-200 shadow-sm' : 'hover:shadow-sm'
                      }`}
                      onClick={() => handleWorkSelect(work)}
                    >
                      <div className="flex items-center justify-between">
                        <div className="flex-1 min-w-0">
                          <div className="text-sm font-medium text-gray-800 truncate group-hover:text-indigo-700 transition-colors duration-200">
                            {work.work_name || '未命名作品'}
                          </div>
                          <div className="text-xs text-gray-500 mt-1 flex items-center space-x-2">
                            <span className="inline-block w-2 h-2 rounded-full bg-green-400"></span>
                            <span>{getWorkStatusText(work)}</span>
                            {work.novel_genre && (
                              <>
                                <span>•</span>
                                <span>{work.novel_genre}</span>
                              </>
                            )}
                            <span className="text-xs text-gray-400">更新于 {new Date(work.updated_at).toLocaleDateString()}</span>
                          </div>
                        </div>
                        {work.id === defaultCurrentWork.id && (
                          <div className="w-6 h-6 bg-indigo-500 rounded-full flex items-center justify-center ml-3 flex-shrink-0">
                            <CheckIcon className="w-3 h-3 text-white" />
                          </div>
                        )}
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="px-4 py-8 text-center">
                    <div className="w-12 h-12 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-3">
                      <DocumentTextIcon className="w-6 h-6 text-gray-400" />
                    </div>
                    <div className="text-sm text-gray-500">暂无作品</div>
                    <div className="text-xs text-gray-400 mt-1">点击上方按钮创建第一个作品</div>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
      
      {/* 步骤列表 */}
      <div className="flex-1 overflow-y-auto px-6 py-4">
        <div className="space-y-3">
          {steps.map((step, index) => {
            const status = getStepStatus(index);
            const StepIcon = step.icon;
            const isClickable = index <= currentStepIndex;

            return (
              <div
                key={step.id}
                className={`card card-interactive relative overflow-hidden group cursor-pointer transition-all duration-500 ease-out hover:scale-[1.02] ${
                  isCollapsed ? 'mx-1' : ''
                } ${
                  status === 'active' 
                    ? 'bg-gradient-to-br from-indigo-50/80 via-blue-50/60 to-purple-50/40' 
                    : status === 'completed' 
                    ? 'bg-gradient-to-br from-green-50/80 via-emerald-50/60 to-teal-50/40' 
                    : 'bg-white/60 hover:bg-gradient-to-br hover:from-gray-50/80 hover:to-indigo-50/40'
                } rounded-3xl backdrop-blur-sm border ${
                  status === 'active'
                    ? 'border-indigo-200/60 shadow-xl shadow-indigo-500/10'
                    : status === 'completed'
                    ? 'border-green-200/60 shadow-lg shadow-green-500/10'
                    : 'border-white/40 shadow-lg hover:shadow-xl hover:border-indigo-200/40'
                }`}
                onClick={() => handleStepClick(step, index)}
                title={isCollapsed ? `${step.title}: ${step.description}` : ''}
              >
                {/* 背景装饰 */}
                <div className={`absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-500 rounded-3xl ${
                  status === 'active'
                    ? 'bg-gradient-to-br from-indigo-500/5 via-blue-500/3 to-purple-500/5'
                    : status === 'completed'
                    ? 'bg-gradient-to-br from-green-500/5 via-emerald-500/3 to-teal-500/5'
                    : 'bg-gradient-to-br from-indigo-500/3 via-blue-500/2 to-purple-500/3'
                }`}></div>
                
                <div className="relative p-5">
                  {isCollapsed ? (
                    // 折叠状态：只显示图标和编号
                    <div className="flex flex-col items-center space-y-3 transition-all duration-500 ease-[cubic-bezier(0.4,0,0.2,1)]">
                      <div className="relative transform-gpu">
                        <div className={`w-12 h-12 rounded-2xl flex items-center justify-center transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] shadow-lg hover:shadow-xl group-hover:scale-110 ${
                          status === 'active' 
                            ? 'bg-gradient-to-br from-indigo-500 via-blue-600 to-purple-600 shadow-indigo-500/30' 
                            : status === 'completed' 
                            ? 'bg-gradient-to-br from-green-500 via-emerald-600 to-teal-600 shadow-green-500/30' 
                            : 'bg-gradient-to-br from-gray-400 to-gray-600 group-hover:from-indigo-400 group-hover:to-blue-500 shadow-gray-500/20'
                        }`}>
                          <StepIcon className={`w-6 h-6 drop-shadow-sm transition-all duration-300 group-hover:scale-110 ${
                            status === 'active' || status === 'completed' ? 'text-white' : 'text-white'
                          }`} />
                        </div>
                        {/* 编号角标 */}
                        <div className={`badge absolute -top-1 -right-1 w-6 h-6 rounded-full text-xs font-bold flex items-center justify-center shadow-lg transition-all duration-300 group-hover:scale-105 ${
                          status === 'active' 
                            ? 'badge-primary bg-gradient-to-br from-indigo-600 to-blue-700 text-white' 
                            : status === 'completed' 
                            ? 'badge-success bg-gradient-to-br from-green-600 to-emerald-700 text-white' 
                            : 'badge-secondary bg-gradient-to-br from-gray-500 to-gray-600 text-white group-hover:from-indigo-500 group-hover:to-blue-600'
                        }`}>
                          {index + 1}
                        </div>
                      </div>
                    </div>
                  ) : (
                    // 展开状态：显示完整信息
                    <div className="flex items-start space-x-5 transition-all duration-600 ease-[cubic-bezier(0.4,0,0.2,1)] transform-gpu">
                      <div className="relative flex-shrink-0 transform-gpu">
                        <div className={`w-14 h-14 rounded-2xl flex items-center justify-center transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] shadow-xl hover:shadow-2xl group-hover:scale-110 ${
                          status === 'active' 
                            ? 'bg-gradient-to-br from-indigo-500 via-blue-600 to-purple-600 shadow-indigo-500/30' 
                            : status === 'completed' 
                            ? 'bg-gradient-to-br from-green-500 via-emerald-600 to-teal-600 shadow-green-500/30' 
                            : 'bg-gradient-to-br from-gray-400 to-gray-600 group-hover:from-indigo-400 group-hover:to-blue-500 shadow-gray-500/20'
                        }`}>
                          <StepIcon className={`w-7 h-7 drop-shadow-sm transition-all duration-300 group-hover:scale-110 ${
                            status === 'active' || status === 'completed' ? 'text-white' : 'text-white'
                          }`} />
                        </div>
                        {/* 编号角标 */}
                        <div className={`badge absolute -top-1 -right-1 w-7 h-7 rounded-full text-sm font-bold flex items-center justify-center shadow-lg transition-all duration-300 group-hover:scale-105 ${
                          status === 'active' 
                            ? 'badge-primary bg-gradient-to-br from-indigo-600 to-blue-700 text-white' 
                            : status === 'completed' 
                            ? 'badge-success bg-gradient-to-br from-green-600 to-emerald-700 text-white' 
                            : 'badge-secondary bg-gradient-to-br from-gray-500 to-gray-600 text-white group-hover:from-indigo-500 group-hover:to-blue-600'
                        }`}>
                          {index + 1}
                        </div>
                      </div>
                      <div className="flex-1 min-w-0 pt-2 transition-all duration-500 ease-[cubic-bezier(0.4,0,0.2,1)]">
                        <div className="flex items-center justify-between mb-2">
                          <h4 className={`text-base font-bold leading-6 transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] truncate ${
                            status === 'active' 
                              ? 'bg-gradient-to-r from-indigo-700 to-blue-600 bg-clip-text text-transparent' 
                              : status === 'completed' 
                              ? 'bg-gradient-to-r from-green-700 to-emerald-600 bg-clip-text text-transparent' 
                              : 'text-gray-700 group-hover:bg-gradient-to-r group-hover:from-indigo-600 group-hover:to-blue-600 group-hover:bg-clip-text group-hover:text-transparent'
                          }`}>
                            {step.title}
                          </h4>
                          
                          {/* 箭头指示器 */}
                          {isClickable && (
                            <ChevronRightIcon className={`w-5 h-5 transition-all duration-400 ease-[cubic-bezier(0.34,1.56,0.64,1)] group-hover:translate-x-1 group-hover:scale-110 drop-shadow-sm transform-gpu ${
                              status === 'completed' ? 'text-green-600' : 
                                status === 'active' ? 'text-indigo-600' : 
                                'text-gray-400 group-hover:text-indigo-500'
                            }`} />
                          )}
                        </div>
                        
                        <p className={`text-sm leading-5 transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] ${
                          status === 'active' 
                            ? 'text-indigo-600' 
                            : status === 'completed' 
                            ? 'text-green-600' 
                            : 'text-gray-500 group-hover:text-indigo-600'
                        }`}>
                          {step.description}
                        </p>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      
      {/* 底部区域 */}
      <div className="border-t border-white/20 bg-gradient-to-r from-gray-50/80 via-white/40 to-indigo-50/60 backdrop-blur-sm transition-all duration-700 ease-[cubic-bezier(0.4,0,0.2,1)] p-6">
        <div className="space-y-5 transition-all duration-600 ease-[cubic-bezier(0.4,0,0.2,1)] transform-gpu">
          {/* <button className="btn btn-secondary w-full flex items-center space-x-4 p-4 text-left text-gray-600 hover:text-indigo-700 hover:bg-white/70 rounded-2xl transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] hover:shadow-xl hover:scale-[1.02] active:scale-[0.98] group backdrop-blur-sm border border-white/30">
            <div className="w-10 h-10 bg-gradient-to-br from-gray-400 to-gray-600 rounded-xl flex items-center justify-center group-hover:from-indigo-500 group-hover:to-blue-600 transition-all duration-400 ease-[cubic-bezier(0.25,0.46,0.45,0.94)] shadow-lg group-hover:shadow-xl group-hover:scale-110 transform-gpu">
              <CogIcon className="w-5 h-5 text-white group-hover:rotate-90 transition-all duration-600 ease-[cubic-bezier(0.34,1.56,0.64,1)] drop-shadow-sm transform-gpu" />
            </div>
            <span className="text-sm font-semibold transition-all duration-300 group-hover:translate-x-1">设置</span>
          </button> */}
          <div className="text-center space-y-2 transition-all duration-500 ease-[cubic-bezier(0.4,0,0.2,1)]">
            <div className="text-sm font-bold bg-gradient-to-r from-gray-700 to-gray-500 bg-clip-text text-transparent transition-all duration-300">NovelAI 创作助手</div>
            <div className="text-xs text-gray-500 font-medium transition-all duration-300">让创作更简单</div>
            <div className="card text-xs text-gray-400 mt-3 p-3 bg-white/40 rounded-xl backdrop-blur-sm border border-white/30 transition-all duration-400 hover:bg-white/50 hover:border-white/40">
              {currentStepIndex < steps.length - 1 ? 
                '完成当前步骤后可进入下一步' : 
                '恭喜！您已完成所有创作步骤'
              }
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export { WORK_CREATION_STEPS };