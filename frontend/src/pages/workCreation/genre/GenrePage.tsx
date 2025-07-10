import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useAtom } from 'jotai';
import { 
  BookOpenIcon,
  PencilSquareIcon,
  CheckCircleIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  RectangleStackIcon
} from '@heroicons/react/24/outline';
import { Breadcrumb, createBreadcrumb } from '@/components/common';
import { workBasicInfoAtom } from '@/store/workConfigStore';
import { createWork, updateWork, getWorkBasicConfig, WorkCreateData, updateWorkBasic } from '@/api/works';

// 导入数据和组件
import GenreSelector from './components/GenreSelector';
import WritingStyleSelector from './components/WritingStyleSelector';
import { getStyleById } from './writingStyles';
import { getGenreById } from './novelGenres';

// 页面数据结构
interface GenreData {
  workTitle: string;
  selectedGenre: string;
  selectedStyle: string;
}

const GenrePage: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [genreData, setGenreData] = useState<GenreData>({
    workTitle: '',
    selectedGenre: '',
    selectedStyle: ''
  });
  const [basicInfo, setBasicInfo] = useAtom(workBasicInfoAtom);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const initializedRef = useRef(false);
  
  // 检测是否为编辑模式
  const workId = searchParams.get('workId');
  const isEditMode = !!workId;

  // 加载作品数据（编辑模式下）
  useEffect(() => {
    if (isEditMode && workId && !initializedRef.current) {
      const loadWorkData = async () => {
        setLoading(true);
        setError(null);
        
        try {
          console.log('正在获取作品数据，workId:', workId);
          const response = await getWorkBasicConfig(workId);
          
          if (response.success && response.data) {
            const stepTheme = response.data.stepTheme;
            const newGenreData = {
              workTitle: stepTheme.work_name || '',
              selectedGenre: stepTheme.novel_genre || '',
              selectedStyle: stepTheme.writing_style || ''
            };
            
            setGenreData(newGenreData);
            updateGlobalState(newGenreData);
            
            console.log('作品数据加载成功:', newGenreData);
          } else {
            setError(response.message || '获取作品数据失败');
          }
        } catch (err: any) {
          console.error('获取作品数据失败:', err);
          setError(err.message || '获取作品数据失败');
        } finally {
          setLoading(false);
          initializedRef.current = true;
        }
      };
      
      loadWorkData();
    } else if (!isEditMode && !initializedRef.current) {
      // 创建模式：从全局状态同步到本地状态
      setGenreData({
        workTitle: basicInfo.workTitle,
        selectedGenre: basicInfo.selectedGenre,
        selectedStyle: basicInfo.selectedStyle
      });
      initializedRef.current = true;
    }
  }, [workId, isEditMode, basicInfo]);

  // 手动更新全局状态的函数
  const updateGlobalState = (newData: GenreData) => {
    setBasicInfo({
      workTitle: newData.workTitle,
      selectedGenre: newData.selectedGenre,
      selectedStyle: newData.selectedStyle
    });
  };



  const handleSaveAndContinue = async () => {
    if (!genreData.workTitle.trim()) {
      alert('请填写作品名称');
      return;
    }
    if (!genreData.selectedGenre) {
      alert('请选择小说类型');
      return;
    }
    if (!genreData.selectedStyle) {
      alert('请选择写作风格');
      return;
    }
    
    setSaving(true);
    
    try {
      // 保存数据到全局状态
      updateGlobalState(genreData);
      
      // 构建基础配置数据（不包含basic_info_extra）
      const basicData = {
        work_name: genreData.workTitle,
        novel_genre: genreData.selectedGenre,
        writing_style: genreData.selectedStyle
      };
      
      console.log(`正在${isEditMode ? '更新' : '保存'}作品基本信息:`, basicData);
      
      let response;
      if (isEditMode && workId) {
        // 编辑模式：使用快速更新基础信息接口
        response = await updateWorkBasic(workId, basicData);
      } else {
        // 创建模式：仍使用完整的创建接口
        const apiData: WorkCreateData = {
          work_name: genreData.workTitle,
          novel_genre: genreData.selectedGenre,
          writing_style: genreData.selectedStyle
        };
        response = await createWork(apiData);
      }
      
      if (response.success) {
        console.log(`作品${isEditMode ? '更新' : '保存'}成功:`, response.data);
        
        // 保存作品ID到localStorage供后续页面使用（创建模式下）
        if (!isEditMode && response.data?.id) {
          localStorage.setItem('currentWorkId', response.data.id);
        }
        
        alert(`作品基本信息${isEditMode ? '更新' : '保存'}成功！`);
        
        // 导航到下一步，传递workId参数
        const targetWorkId = workId || response.data?.id;
        const nextUrl = targetWorkId 
          ? `/workspace/works/create/worldbuilding?workId=${targetWorkId}`
          : '/workspace/works/create/worldbuilding';
        navigate(nextUrl);
      } else {
        console.error(`作品${isEditMode ? '更新' : '保存'}失败:`, response.message);
        alert(`${isEditMode ? '更新' : '保存'}失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error(`${isEditMode ? '更新' : '保存'}作品时发生错误:`, error);
      let errorMessage = `${isEditMode ? '更新' : '保存'}失败，请重试`;
      
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      alert(`${isEditMode ? '更新' : '保存'}失败: ${errorMessage}`);
    } finally {
      setSaving(false);
    }
  };

  // 处理作品名称变化
  const handleWorkTitleChange = (value: string) => {
    const newData = { ...genreData, workTitle: value };
    setGenreData(newData);
    updateGlobalState(newData);
  };

  // 处理类型选择变化
  const handleGenreChange = (genreId: string) => {
    const newData = { ...genreData, selectedGenre: genreId };
    setGenreData(newData);
    updateGlobalState(newData);
  };

  // 处理风格选择变化
  const handleStyleChange = (styleId: string) => {
    const newData = { ...genreData, selectedStyle: styleId };
    setGenreData(newData);
    updateGlobalState(newData);
  };

  const isFormValid = genreData.workTitle.trim() && genreData.selectedGenre && genreData.selectedStyle;
  const completionProgress = [
    genreData.workTitle.trim(),
    genreData.selectedGenre,
    genreData.selectedStyle
  ].filter(Boolean).length;

  // 如果在编辑模式下且正在加载，显示加载状态
  if (isEditMode && loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-t-2 border-b-2 border-indigo-500 mx-auto mb-4"></div>
          <p className="text-gray-600">正在加载作品数据...</p>
        </div>
      </div>
    );
  }

  // 如果加载失败，显示错误信息
  if (isEditMode && error) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-center">
          <p className="text-red-600 mb-4">加载作品数据失败: {error}</p>
          <button 
            onClick={() => window.history.back()}
            className="px-4 py-2 bg-gray-500 text-white rounded hover:bg-gray-600"
          >
            返回
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900">
      {/* 飞书风格的顶部导航栏 */}
      <div className="bg-white border-b border-gray-200 text-gray-900">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            {/* 面包屑导航 */}
            <Breadcrumb items={createBreadcrumb('genre')} />
            
            {/* 步骤指示器和进度 */}
            <div className="flex items-center space-x-4">
              {isEditMode && genreData.workTitle && (
                <div className="text-sm text-gray-600">
                  <span className="font-medium">编辑作品:</span> {genreData.workTitle}
                </div>
              )}
              <div className="flex items-center space-x-2">
                <span className="text-sm text-gray-500">完成度</span>
                <div className="w-16 bg-gray-200 rounded-full h-2">
                  <div 
                    className="bg-blue-500 h-2 rounded-full transition-all duration-300"
                    style={{ width: `${(completionProgress / 3) * 100}%` }}
                  />
                </div>
                <span className="text-sm font-medium text-gray-700">{completionProgress}/3</span>
              </div>
              
              <div className="flex items-center space-x-2">
                <span className="text-sm text-gray-500">步骤</span>
                <span className="text-sm font-semibold text-blue-600">1</span>
                <span className="text-sm text-gray-400">/</span>
                <span className="text-sm text-gray-500">2</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* 主要内容区域 - 全宽布局 */}
        <div className="space-y-6">
            
            {/* 作品基本信息 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 text-gray-900">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center space-x-3">
                  <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center">
                    <BookOpenIcon className="w-5 h-5 text-blue-600" />
                  </div>
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">
                      {isEditMode ? '编辑作品信息' : '作品基本信息'}
                    </h2>
                    <p className="text-sm text-gray-500">
                      {isEditMode ? '修改作品名称和基本属性' : '设置作品名称和基本属性'}
                    </p>
                  </div>
                </div>
              </div>
              
              <div className="p-6">
                <div className="space-y-4">
                  <div>
                    <label htmlFor="workTitle" className="block text-sm font-medium text-gray-700 mb-2">
                      作品名称 <span className="text-red-500">*</span>
                    </label>
                    <input
                      type="text"
                      id="workTitle"
                      className="block w-full px-3 py-2 border border-gray-300 rounded-md text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors"
                      placeholder="为您的作品起一个吸引人的名字"
                      value={genreData.workTitle}
                      onChange={(e) => handleWorkTitleChange(e.target.value)}
                    />
                    <p className="mt-1 text-xs text-gray-500">作品名称将用于后续的创作流程和文件管理</p>
                  </div>
                </div>
              </div>
            </div>
            
            {/* 小说类型选择 - 使用新组件 */}
            <GenreSelector
              selectedGenre={genreData.selectedGenre}
              onGenreChange={handleGenreChange}
            />
            
          {/* 写作风格选择 - 使用新组件 */}
          <WritingStyleSelector
            selectedStyle={genreData.selectedStyle}
            onStyleChange={handleStyleChange}
          />
        </div>

        {/* 底部操作栏 */}
        <div className="mt-8 bg-white rounded-lg shadow-sm border border-gray-200 overflow-hidden">
          {/* 已完成内容展示区域 */}
          {completionProgress > 0 && (
            <div className="bg-gradient-to-r from-green-50 to-emerald-50 border-b border-green-100 p-6">
              <div className="flex items-start space-x-4">
                <div className="flex-shrink-0">
                  <div className="w-10 h-10 bg-green-100 rounded-lg flex items-center justify-center">
                    <CheckCircleIcon className="w-6 h-6 text-green-600" />
                  </div>
                </div>
                <div className="flex-1 min-w-0">
                  <h3 className="text-lg font-semibold text-green-900 mb-3">
                    已完成配置 ({completionProgress}/3)
                  </h3>
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {/* 作品名称 */}
                    {genreData.workTitle && (
                      <div className="bg-white rounded-lg p-4 border border-green-200">
                        <div className="flex items-center space-x-2 mb-2">
                          <BookOpenIcon className="w-4 h-4 text-green-600" />
                          <span className="text-sm font-medium text-green-800">作品名称</span>
                        </div>
                        <p className="text-sm text-gray-900 font-medium truncate" title={genreData.workTitle}>
                          {genreData.workTitle}
                        </p>
                      </div>
                    )}
                    
                    {/* 小说类型 */}
                    {genreData.selectedGenre && (
                      <div className="bg-white rounded-lg p-4 border border-green-200">
                        <div className="flex items-center space-x-2 mb-2">
                          <RectangleStackIcon className="w-4 h-4 text-green-600" />
                          <span className="text-sm font-medium text-green-800">小说类型</span>
                        </div>
                        <p className="text-sm text-gray-900 font-medium">
                          {getGenreById(genreData.selectedGenre)?.name || genreData.selectedGenre}
                        </p>
                      </div>
                    )}
                    
                    {/* 写作风格 */}
                    {genreData.selectedStyle && (
                      <div className="bg-white rounded-lg p-4 border border-green-200">
                        <div className="flex items-center space-x-2 mb-2">
                          <PencilSquareIcon className="w-4 h-4 text-green-600" />
                          <span className="text-sm font-medium text-green-800">写作风格</span>
                        </div>
                        <p className="text-sm text-gray-900 font-medium">
                          {getStyleById(genreData.selectedStyle)?.name || genreData.selectedStyle}
                        </p>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}
          
          {/* 操作按钮区域 */}
          <div className="p-6">
            <div className="flex items-center justify-between">
              <button
                type="button"
                onClick={() => navigate('/workspace-new/works/create')}
                className="inline-flex items-center px-4 py-2 border border-gray-300 text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 transition-colors"
              >
                <ArrowLeftIcon className="w-4 h-4 mr-2" />
                返回上一步
              </button>
              
              <div className="flex items-center space-x-4">
                {/* 进度指示器 */}
                <div className="hidden md:flex items-center space-x-3">
                  <span className="text-sm text-gray-500">配置进度</span>
                  <div className="flex items-center space-x-2">
                    <div className="w-24 bg-gray-200 rounded-full h-2">
                      <div 
                        className="bg-gradient-to-r from-blue-500 to-indigo-600 h-2 rounded-full transition-all duration-500"
                        style={{ width: `${(completionProgress / 3) * 100}%` }}
                      />
                    </div>
                    <span className="text-sm font-medium text-gray-700">{completionProgress}/3</span>
                  </div>
                </div>
                
                {/* 状态提示 */}
                <div className="text-sm text-gray-500">
                  {isFormValid ? '✓ 配置已完成，可以继续' : `还需要完成 ${3 - completionProgress} 项配置`}
                </div>
                
                {/* 保存按钮 */}
                <button
                  type="button"
                  onClick={handleSaveAndContinue}
                  disabled={!isFormValid || saving}
                  className={`inline-flex items-center px-6 py-2 text-sm font-medium rounded-md transition-colors ${
                    isFormValid && !saving
                      ? 'bg-blue-600 text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500'
                      : 'bg-gray-300 text-gray-500 cursor-not-allowed'
                  }`}
                >
                  {saving ? (
                    <>
                      <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white mr-2"></div>
                      保存中...
                    </>
                  ) : (
                    <>
                      保存并继续
                      <ArrowRightIcon className="w-4 h-4 ml-2" />
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default GenrePage; 