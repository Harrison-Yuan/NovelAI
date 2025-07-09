import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../../store/auth';
import { useAtom } from 'jotai';
import { WorldSetting } from './types';
import { initialMysteryElements } from './constants';
import {
  WorldSettingsTabs,
  PageHeaderNav,
  BottomActionBar
} from './components';
import { WorkConfigSummary } from '@/components/works';
import { worldSettingAtom, workBasicInfoAtom } from '@/store/workConfigStore';
import { createWork, updateWork, WorkCreateData } from '@/api/works';

const WorldbuildingPage: React.FC = () => {
  const navigate = useNavigate();
  const { token } = useAuth();
  
  const [worldSetting, setWorldSetting] = useAtom(worldSettingAtom);
  const [basicInfo] = useAtom(workBasicInfoAtom);
  const [activeTab, setActiveTab] = useState<string>('environment');
  const [saving, setSaving] = useState(false);
  const [workId, setWorkId] = useState<string | null>(null);
  
  // 初始化时从localStorage获取workId
  useEffect(() => {
    const savedWorkId = localStorage.getItem('currentWorkId');
    if (savedWorkId) {
      setWorkId(savedWorkId);
    }
  }, []);
  
  // 初始化世界观设定的默认值
  useEffect(() => {
    if (!worldSetting.mysteryElements || worldSetting.mysteryElements.length === 0) {
      setWorldSetting({
        ...worldSetting,
        mysteryElements: initialMysteryElements
      });
    }
  }, []);

  const handleSaveAndContinue = async () => {
    if (!basicInfo.workTitle || !basicInfo.selectedGenre || !basicInfo.selectedStyle) {
      alert('请先完成作品基本信息配置');
      navigate('/workspace/works/create/genre');
      return;
    }
    
    setSaving(true);
    
    try {
      // 构建完整的API数据
      const apiData: WorkCreateData = {
        work_name: basicInfo.workTitle,
        novel_genre: basicInfo.selectedGenre,
        writing_style: basicInfo.selectedStyle,
        basic_info_extra: {
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString()
        },
        worldbuilding: {
          environment_setting: worldSetting.environment,
          social_structure: worldSetting.society,
          rule_system: worldSetting.rules,
          historical_background: worldSetting.history,
          worldbuilding_extra: {
            uniqueFeatures: worldSetting.uniqueFeatures,
            mysteryElements: worldSetting.mysteryElements
          }
        }
      };
      
      console.log('正在保存完整作品信息:', apiData);
      
      let response;
      if (workId) {
        // 如果已有作品ID，则更新作品
        response = await updateWork(workId, apiData);
      } else {
        // 否则创建新作品
        response = await createWork(apiData);
      }
      
      if (response.success) {
        console.log('作品保存成功:', response.data);
        alert('作品信息保存成功！');
        
        // 记录作品ID供后续更新使用
        if (response.data?.id) {
          setWorkId(response.data.id);
          localStorage.setItem('currentWorkId', response.data.id);
        }
        
        // 导航到下一步
        navigate('/workspace-new/works/create');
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

  const handleBack = () => {
    navigate('/workspace/works/create/genre');
  };

  const isFormValid = (
    worldSetting.environment || 
    worldSetting.society || 
    worldSetting.rules || 
    worldSetting.history
  );

  const completionProgress = [
    worldSetting.environment,
    worldSetting.society,
    worldSetting.rules,
    worldSetting.history
  ].filter(Boolean).length;

  return (
    <div className="min-h-screen bg-gray-50">
      {/* 飞书风格的顶部导航栏 */}
      <PageHeaderNav 
        completionProgress={completionProgress}
        totalSteps={4}
      />

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-12 gap-8">
          
          {/* 左侧主要内容 */}
          <div className="col-span-8 space-y-6">
            
            {/* 世界观详细设定 */}
            <WorldSettingsTabs
              worldSetting={worldSetting}
              onWorldSettingChange={setWorldSetting}
              activeTab={activeTab}
              onActiveTabChange={setActiveTab}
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
                  <div className="w-5 h-5 text-blue-500 mt-0.5 flex-shrink-0">
                    <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" d="m11.25 11.25.041-.02a.75.75 0 0 1 1.063.852l-.708 2.836a.75.75 0 0 0 1.063.853l.041-.021M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-3.75h.008v.008H12V8.25Z" />
                    </svg>
                  </div>
                  <div>
                    <h3 className="text-sm font-medium text-blue-800">世界观构建建议</h3>
                    <div className="mt-2 text-sm text-blue-700 space-y-1">
                      <p>• 逐步完善环境、社会、规则、历史等要素</p>
                      <p>• 保持世界观内部逻辑的一致性</p>
                      <p>• 考虑世界观对角色和情节的影响</p>
                      <p>• 使用AI助手快速生成创意灵感</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

                    {/* 底部操作栏 */}
            <BottomActionBar
              isFormValid={isFormValid}
              saving={saving}
              onBack={handleBack}
              onSaveAndContinue={handleSaveAndContinue}
            />
      </div>
    </div>
  );
};

export default WorldbuildingPage; 