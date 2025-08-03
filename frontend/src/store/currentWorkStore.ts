import { atom } from 'jotai';

// 当前作品信息类型
export interface CurrentWork {
  id: string;
  work_name: string;
  novel_genre: string;
  writing_style?: string;
  created_at: string;
  updated_at: string;
}

// 当前选中的作品atom
export const currentWorkAtom = atom<CurrentWork | null>(null);

// 当前作品ID atom（派生状态）
export const currentWorkIdAtom = atom(
  (get) => get(currentWorkAtom)?.id || null
);

// 当前作品名称atom（派生状态，支持长度截断）
export const currentWorkNameAtom = atom(
  (get) => {
    const currentWork = get(currentWorkAtom);
    if (!currentWork) return '我的新作品';
    
    const name = currentWork.work_name || '未命名作品';
    // 如果名称超过12个字符，则截断并添加省略号
    return name.length > 12 ? name.substring(0, 12) + '...' : name;
  }
);

// 设置当前作品的action atom
export const setCurrentWorkAtom = atom(
  null,
  (get, set, work: CurrentWork | null) => {
    set(currentWorkAtom, work);
    
    // 可以在这里添加其他副作用，比如保存到localStorage
    if (work) {
      localStorage.setItem('currentWorkId', work.id);
    } else {
      localStorage.removeItem('currentWorkId');
    }
  }
);

// 从localStorage恢复当前作品ID的atom
export const restoreCurrentWorkIdAtom = atom(
  null,
  (get, set) => {
    const savedWorkId = localStorage.getItem('currentWorkId');
    return savedWorkId;
  }
);