import { useAtom } from 'jotai';
import { useEffect } from 'react';
import { currentWorkAtom, setCurrentWorkAtom, restoreCurrentWorkIdAtom } from '@/store/currentWorkStore';
import { fetchWorks } from '@/api/works';

/**
 * 当前作品管理Hook
 * 提供当前作品状态和相关操作方法
 */
export const useCurrentWork = () => {
  const [currentWork, setCurrentWork] = useAtom(currentWorkAtom);
  const [, setCurrentWorkAction] = useAtom(setCurrentWorkAtom);
  const [, restoreCurrentWorkId] = useAtom(restoreCurrentWorkIdAtom);

  // 初始化当前作品
  const initializeCurrentWork = async () => {
    const savedWorkId = restoreCurrentWorkId();
    if (savedWorkId && !currentWork) {
      try {
        const response = await fetchWorks();
        if (response.success && response.data) {
          const worksData = response.data.items || response.data;
          const savedWork = worksData.find((work: any) => work.id === savedWorkId);
          if (savedWork) {
            setCurrentWorkAction(savedWork);
            return savedWork;
          }
        }
      } catch (error) {
        console.error('恢复当前作品失败:', error);
      }
    }
    return currentWork;
  };

  // 切换当前作品
  const switchWork = (work: any) => {
    setCurrentWorkAction(work);
  };

  // 清除当前作品
  const clearCurrentWork = () => {
    setCurrentWorkAction(null);
  };

  // 获取当前作品ID
  const getCurrentWorkId = () => {
    return currentWork?.id || null;
  };

  // 检查是否有当前作品
  const hasCurrentWork = () => {
    return !!currentWork;
  };

  return {
    currentWork,
    initializeCurrentWork,
    switchWork,
    clearCurrentWork,
    getCurrentWorkId,
    hasCurrentWork
  };
};

export default useCurrentWork;