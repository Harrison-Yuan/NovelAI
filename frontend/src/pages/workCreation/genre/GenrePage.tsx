import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAtom } from 'jotai';
import { 
  BookOpenIcon,
  PencilSquareIcon,
  InformationCircleIcon,
  CheckCircleIcon,
  ArrowLeftIcon,
  ArrowRightIcon
} from '@heroicons/react/24/outline';
import { Breadcrumb, createBreadcrumb } from '@/components/common';
import { WorkConfigSummary } from '@/components/works';
import { workBasicInfoAtom, workConfigAtom, convertToApiFormat } from '@/store/workConfigStore';
import { createWork, WorkCreateData } from '@/api/works';

// 导入数据和组件
import GenreSelector from './components/GenreSelector';
import WritingStyleSelector from './components/WritingStyleSelector';
import { getStyleById, type WritingStyle } from './writingStyles';
import { genres, getGenreById, type Genre } from './novelGenres';

// 页面数据结构
interface GenreData {
  workTitle: string;
  selectedGenre: string;
  selectedStyle: string;
}



const GenrePage: React.FC = () => {
  const navigate = useNavigate();
  const [genreData, setGenreData] = useState<GenreData>({
    workTitle: '',
    selectedGenre: '',
    selectedStyle: ''
  });
  const [basicInfo, setBasicInfo] = useAtom(workBasicInfoAtom);
  const [workConfig] = useAtom(workConfigAtom);
  const [saving, setSaving] = useState(false);
  const initializedRef = useRef(false);

  // 初始化：从全局状态同步到本地状态
  useEffect(() => {
    if (!initializedRef.current) {
      setGenreData({
        workTitle: basicInfo.workTitle,
        selectedGenre: basicInfo.selectedGenre,
        selectedStyle: basicInfo.selectedStyle
      });
      initializedRef.current = true;
    }
  }, [basicInfo]);

  // 手动更新全局状态的函数
  const updateGlobalState = (newData: GenreData) => {
    setBasicInfo({
      workTitle: newData.workTitle,
      selectedGenre: newData.selectedGenre,
      selectedStyle: newData.selectedStyle
    });
  };

  // 获取当前选中类型的描述
  const selectedGenreInfo = getGenreById(genreData.selectedGenre);
  const selectedStyleInfo = getStyleById(genreData.selectedStyle);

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
      
      // 构建API数据，仅包含基本信息（因为世界观可能还没填写）
      const apiData: WorkCreateData = {
        work_name: genreData.workTitle,
        novel_genre: genreData.selectedGenre,
        writing_style: genreData.selectedStyle,
        basic_info_extra: {
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString()
        }
      };
      
      console.log('正在保存作品基本信息:', apiData);
      
      // 调用API保存作品
      const response = await createWork(apiData);
      
      if (response.success) {
        console.log('作品保存成功:', response.data);
        
        // 保存作品ID到localStorage供后续页面使用
        if (response.data?.id) {
          localStorage.setItem('currentWorkId', response.data.id);
        }
        
        alert('作品基本信息保存成功！');
        
        // 导航到下一步
        navigate('/workspace/works/create/worldbuilding');
      } else {
        console.error('作品保存失败:', response.message);
        alert(`保存失败: ${response.message}`);
      }
    } catch (error: any) {
      console.error('保存作品时发生错误:', error);
      let errorMessage = '保存失败，请重试';
      
      if (error.response?.data?.detail) {
        errorMessage = error.response.data.detail;
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      alert(`保存失败: ${errorMessage}`);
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
        <div className="grid grid-cols-12 gap-8">
          
          {/* 左侧主要内容 */}
          <div className="col-span-8 space-y-6">
            
            {/* 作品基本信息 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 text-gray-900">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center space-x-3">
                  <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center">
                    <BookOpenIcon className="w-5 h-5 text-blue-600" />
                  </div>
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">作品基本信息</h2>
                    <p className="text-sm text-gray-500">设置作品名称和基本属性</p>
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

          {/* 右侧配置总结 */}
          <div className="col-span-4">
            <div className="sticky top-24 space-y-6">
              
              {/* 作品配置总览 */}
              <WorkConfigSummary />

              {/* 配置提示 */}
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                <div className="flex items-start space-x-3">
                  <InformationCircleIcon className="w-5 h-5 text-blue-500 mt-0.5 flex-shrink-0" />
                  <div>
                    <h3 className="text-sm font-medium text-blue-800">选择建议</h3>
                    <div className="mt-2 text-sm text-blue-700 space-y-1">
                      <p>• 46种小说类型涵盖传统到创新的全光谱</p>
                      <p>• 54种写作风格提供精细化的表达方式</p>
                      <p>• 类型与风格可以自由组合产生独特效果</p>
                      <p>• 通过分类筛选快速定位理想的创作方向</p>
                      <p>• 参考代表作品和适用题材选择合适风格</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* 底部操作栏 */}
        <div className="mt-8 bg-white rounded-lg shadow-sm border border-gray-200 p-6 text-gray-900">
          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => navigate('/workspace-new/works/create')}
              className="inline-flex items-center px-4 py-2 border border-gray-300 text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 transition-colors [&]:text-gray-700"
            >
              <ArrowLeftIcon className="w-4 h-4 mr-2" />
              返回上一步
            </button>
            
            <div className="flex items-center space-x-4">
              <div className="text-sm text-gray-500">
                {isFormValid ? '配置已完成，可以继续' : `还需要完成 ${3 - completionProgress} 项配置`}
              </div>
              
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
  );
};

export default GenrePage; 