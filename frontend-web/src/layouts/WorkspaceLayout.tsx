import { Fragment, useState, useEffect } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import { useAtom } from 'jotai';
import { useAuthState } from "@/store";
import { WorkCreationMenu } from "@/components/common/WorkCreationMenu";
import { currentWorkAtom, setCurrentWorkAtom, restoreCurrentWorkIdAtom } from "@/store/currentWorkStore";
import { fetchWorks } from "@/api/works";

export default function WorkspaceLayout() {
  const navigate = useNavigate();
  const { user } = useAuthState();
  // 菜单始终保持收起状态
  const isMenuCollapsed = true;
  const [currentWork, setCurrentWork] = useAtom(currentWorkAtom);
  const [, setCurrentWorkAction] = useAtom(setCurrentWorkAtom);
  const [, restoreCurrentWorkId] = useAtom(restoreCurrentWorkIdAtom);
  
  // 初始化时恢复当前作品并自动选择最近编辑的作品
  useEffect(() => {
    const initializeCurrentWork = async () => {
      try {
        const response = await fetchWorks();
        if (response.success && response.data) {
          const worksData = response.data.items || response.data;
          
          if (worksData.length > 0) {
            // 优先恢复保存的作品ID
            const savedWorkId = restoreCurrentWorkId();
            let targetWork = null;
            
            if (savedWorkId) {
              targetWork = worksData.find((work: any) => work.id === savedWorkId);
            }
            
            // 如果没有保存的作品ID或找不到对应作品，则选择最近编辑的作品
            if (!targetWork) {
              // 按更新时间排序，选择最近编辑的作品
              const sortedWorks = [...worksData].sort((a: any, b: any) => 
                new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
              );
              targetWork = sortedWorks[0];
            }
            
            if (targetWork && (!currentWork || currentWork.id !== targetWork.id)) {
              console.log('设置当前作品:', targetWork.work_name, '(ID:', targetWork.id, ')');
              setCurrentWorkAction(targetWork);
            }
          }
        }
      } catch (error) {
        console.error('初始化当前作品失败:', error);
      }
    };
    
    initializeCurrentWork();
  }, []); // 只在组件挂载时执行一次

  // 移除展开/收起功能
  const handleToggleCollapse = () => {
    // 菜单始终保持收起状态，不执行任何操作
  };

  const handleWorkChange = (work: any) => {
    console.log('选择作品:', work);
    setCurrentWorkAction(work);
    // 可以在这里添加其他切换作品的逻辑，比如刷新页面数据等
  };

  const handleCreateWork = () => {
    console.log('创建新作品');
    // 清除当前作品状态，进入创建模式
    setCurrentWorkAction(null);
    navigate('/workspace/works/create/genre');
  };

  const handleSettingsClick = () => {
    console.log('打开设置');
    // 这里可以添加打开设置页面的逻辑
    navigate('/workspace/settings');
  };

  const handleStepClick = (stepId: string, path: string) => {
    console.log('点击步骤:', stepId, path);
    navigate(path);
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {/* 左侧菜单 - 固定定位 */}
      <div className="fixed top-0 left-0 h-full z-50">
        <WorkCreationMenu
          isCollapsed={true}
          onToggleCollapse={handleToggleCollapse}
          onWorkChange={handleWorkChange}
          onCreateWork={handleCreateWork}
          onSettingsClick={handleSettingsClick}
          onStepClick={handleStepClick}
          currentWork={currentWork || undefined}
          className="h-full"
        />
      </div>
      
      {/* 主内容区域 - 添加左边距以避免被固定菜单遮挡 */}
      <div className="ml-16 min-h-screen">
        <main className="h-full">
          <Outlet />
        </main>
      </div>
    </div>
  );
}