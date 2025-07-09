import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAtom } from 'jotai';
import { 
  RectangleStackIcon,
  InformationCircleIcon,
  CheckCircleIcon,
  ArrowLeftIcon,
  ArrowRightIcon,
  DocumentTextIcon,
  SparklesIcon
} from '@heroicons/react/24/outline';
import { CheckCircleIcon as CheckCircleIconSolid } from '@heroicons/react/24/solid';
import { Breadcrumb, createBreadcrumb } from '@/components/common';
import { WorkConfigSummary } from '@/components/works';
import { outlineConfigAtom } from '@/store/workConfigStore';

import NarrativeStructureSelector from './components/NarrativeStructureSelector';
import { getStructureById, type NarrativeStructure } from './narrativeStructures';

// 页面数据结构
interface OutlineData {
  selectedStructure: string;
  chapterCount: number;
  targetWordCount: number;
  outlineGenerated: boolean;
}

const OutlineConfigPage: React.FC = () => {
  const navigate = useNavigate();
  const [outlineData, setOutlineData] = useState<OutlineData>({
    selectedStructure: '',
    chapterCount: 100,
    targetWordCount: 200000,
    outlineGenerated: false
  });
  const [outlineConfig, setOutlineConfig] = useAtom(outlineConfigAtom);
  const initializedRef = useRef(false);

  // 初始化：从全局状态同步到本地状态
  useEffect(() => {
    if (!initializedRef.current) {
      setOutlineData({
        selectedStructure: outlineConfig.selectedStructure,
        chapterCount: outlineConfig.chapterCount,
        targetWordCount: outlineConfig.targetWordCount,
        outlineGenerated: outlineConfig.outlineGenerated
      });
      initializedRef.current = true;
    }
  }, [outlineConfig]);

  // 手动更新全局状态的函数
  const updateGlobalState = (newData: OutlineData) => {
    setOutlineConfig({
      selectedStructure: newData.selectedStructure,
      chapterCount: newData.chapterCount,
      targetWordCount: newData.targetWordCount,
      outlineGenerated: newData.outlineGenerated
    });
  };

  // 获取当前选中结构的信息
  const selectedStructureInfo = getStructureById(outlineData.selectedStructure);

  const handleGenerateOutline = () => {
    if (!outlineData.selectedStructure) {
      alert('请先选择叙事结构');
      return;
    }
    
    // 模拟大纲生成
    const newData = { ...outlineData, outlineGenerated: true };
    setOutlineData(newData);
    updateGlobalState(newData);
    console.log('生成大纲:', outlineData);
    
    // 这里可以调用AI接口生成大纲
    alert('大纲生成功能开发中...');
  };

  const handleSaveAndContinue = () => {
    if (!outlineData.selectedStructure) {
      alert('请选择叙事结构');
      return;
    }
    
    // 保存数据到全局状态
    updateGlobalState(outlineData);
    console.log('保存大纲配置数据:', outlineData);
    
    // 导航到下一步（如果有的话）
    navigate('/workspace-new/works/create');
  };

  // 处理章节数变化
  const handleChapterCountChange = (value: string) => {
    const newData = { ...outlineData, chapterCount: parseInt(value) || 0 };
    setOutlineData(newData);
    updateGlobalState(newData);
  };

  // 处理目标字数变化
  const handleTargetWordCountChange = (value: string) => {
    const newData = { ...outlineData, targetWordCount: parseInt(value) || 0 };
    setOutlineData(newData);
    updateGlobalState(newData);
  };

  // 处理叙事结构变化
  const handleStructureChange = (structureId: string) => {
    const newData = { ...outlineData, selectedStructure: structureId };
    setOutlineData(newData);
    updateGlobalState(newData);
  };

  const isFormValid = outlineData.selectedStructure;
  const completionProgress = [
    outlineData.selectedStructure,
    outlineData.outlineGenerated
  ].filter(Boolean).length;

  return (
    <div className="min-h-screen bg-gray-50 text-gray-900">
      {/* 顶部导航栏 */}
      <div className="bg-white border-b border-gray-200 text-gray-900">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            {/* 面包屑导航 */}
            <Breadcrumb items={createBreadcrumb('outline')} />
            
            {/* 步骤指示器和进度 */}
            <div className="flex items-center space-x-4">
              <div className="flex items-center space-x-2">
                <span className="text-sm text-gray-500">完成度</span>
                <div className="w-16 bg-gray-200 rounded-full h-2">
                  <div 
                    className="bg-indigo-500 h-2 rounded-full transition-all duration-300"
                    style={{ width: `${(completionProgress / 2) * 100}%` }}
                  />
                </div>
                <span className="text-sm font-medium text-gray-700">{completionProgress}/2</span>
              </div>
              
              <div className="flex items-center space-x-2">
                <span className="text-sm text-gray-500">大纲配置</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-12 gap-8">
          
          {/* 左侧主要内容 */}
          <div className="col-span-8 space-y-6">
            
            {/* 基本设置 */}
            <div className="bg-white rounded-lg shadow-sm border border-gray-200 text-gray-900">
              <div className="p-6 border-b border-gray-100">
                <div className="flex items-center space-x-3">
                  <div className="w-10 h-10 bg-indigo-100 rounded-lg flex items-center justify-center">
                    <DocumentTextIcon className="w-5 h-5 text-indigo-600" />
                  </div>
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">大纲基本设置</h2>
                    <p className="text-sm text-gray-500">设置目标字数和章节数量</p>
                  </div>
                </div>
              </div>
              
              <div className="p-6">
                <div className="grid grid-cols-2 gap-6">
                  <div>
                    <label htmlFor="chapterCount" className="block text-sm font-medium text-gray-700 mb-2">
                      预计章节数
                    </label>
                    <input
                      type="number"
                      id="chapterCount"
                      min="10"
                      max="1000"
                      className="block w-full px-3 py-2 border border-gray-300 rounded-md text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-colors"
                      placeholder="100"
                      value={outlineData.chapterCount}
                      onChange={(e) => handleChapterCountChange(e.target.value)}
                    />
                    <p className="mt-1 text-xs text-gray-500">建议50-200章，平均每章2000字</p>
                  </div>
                  
                  <div>
                    <label htmlFor="targetWordCount" className="block text-sm font-medium text-gray-700 mb-2">
                      目标字数
                    </label>
                    <input
                      type="number"
                      id="targetWordCount"
                      min="10000"
                      max="5000000"
                      step="1000"
                      className="block w-full px-3 py-2 border border-gray-300 rounded-md text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-colors"
                      placeholder="200000"
                      value={outlineData.targetWordCount}
                      onChange={(e) => handleTargetWordCountChange(e.target.value)}
                    />
                    <p className="mt-1 text-xs text-gray-500">网文通常10万-500万字</p>
                  </div>
                </div>
              </div>
            </div>
            
            {/* 叙事结构选择 */}
            <NarrativeStructureSelector
              selectedStructure={outlineData.selectedStructure}
              onStructureChange={handleStructureChange}
            />

            {/* 大纲生成 */}
            {outlineData.selectedStructure && (
              <div className="bg-white rounded-lg shadow-sm border border-gray-200 text-gray-900">
                <div className="p-6 border-b border-gray-100">
                  <div className="flex items-center space-x-3">
                    <div className="w-10 h-10 bg-green-100 rounded-lg flex items-center justify-center">
                      <SparklesIcon className="w-5 h-5 text-green-600" />
                    </div>
                    <div>
                      <h2 className="text-lg font-semibold text-gray-900">AI 智能大纲生成</h2>
                      <p className="text-sm text-gray-500">基于选定的叙事结构生成详细的章节大纲</p>
                    </div>
                  </div>
                </div>
                
                <div className="p-6">
                  <div className="flex items-center justify-between">
                    <div className="flex-1">
                      <p className="text-sm text-gray-600 mb-3">
                        将基于 <span className="font-medium text-indigo-600">{selectedStructureInfo?.name}</span> 叙事结构，
                        为您生成 <span className="font-medium">{outlineData.chapterCount}</span> 章，
                        总计约 <span className="font-medium">{outlineData.targetWordCount.toLocaleString()}</span> 字的详细大纲。
                      </p>
                      
                      {outlineData.outlineGenerated && (
                        <div className="flex items-center space-x-2 text-green-600">
                          <CheckCircleIconSolid className="w-4 h-4" />
                          <span className="text-sm font-medium">大纲已生成</span>
                        </div>
                      )}
                    </div>
                    
                    <button
                      onClick={handleGenerateOutline}
                      disabled={outlineData.outlineGenerated}
                      className={`px-6 py-2 rounded-md font-medium transition-colors ${
                        outlineData.outlineGenerated
                          ? 'bg-green-100 text-green-700 cursor-not-allowed'
                          : 'bg-green-600 text-white hover:bg-green-700 focus:outline-none focus:ring-2 focus:ring-green-500'
                      }`}
                    >
                      {outlineData.outlineGenerated ? '已生成' : '生成大纲'}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* 右侧配置总结 */}
          <div className="col-span-4">
            <div className="sticky top-24 space-y-6">
              
              {/* 作品配置总览 */}
              <WorkConfigSummary />

              {/* 配置提示 */}
              <div className="bg-indigo-50 border border-indigo-200 rounded-lg p-4">
                <div className="flex items-start space-x-3">
                  <InformationCircleIcon className="w-5 h-5 text-indigo-500 mt-0.5 flex-shrink-0" />
                  <div>
                    <h3 className="text-sm font-medium text-indigo-800">配置建议</h3>
                    <div className="mt-2 text-sm text-indigo-700 space-y-1">
                      <p>• 选择适合故事类型的叙事结构</p>
                      <p>• 根据体量合理设置章节数和字数</p>
                      <p>• 叙事结构将影响AI生成的大纲风格</p>
                      <p>• 生成后可根据需要调整章节安排</p>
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
              onClick={() => navigate('/workspace/works/create/worldbuilding')}
              className="inline-flex items-center px-4 py-2 border border-gray-300 text-sm font-medium rounded-md text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 transition-colors"
            >
              <ArrowLeftIcon className="w-4 h-4 mr-2" />
              返回上一步
            </button>
            
            <div className="flex items-center space-x-4">
              <div className="text-sm text-gray-500">
                {isFormValid ? '配置已完成，可以继续' : '请完成叙事结构选择'}
              </div>
              
              <button
                type="button"
                onClick={handleSaveAndContinue}
                disabled={!isFormValid}
                className={`inline-flex items-center px-6 py-2 text-sm font-medium rounded-md transition-colors ${
                  isFormValid
                    ? 'bg-indigo-600 text-white hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500'
                    : 'bg-gray-300 text-gray-500 cursor-not-allowed'
                }`}
              >
                保存并继续
                <ArrowRightIcon className="w-4 h-4 ml-2" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default OutlineConfigPage; 