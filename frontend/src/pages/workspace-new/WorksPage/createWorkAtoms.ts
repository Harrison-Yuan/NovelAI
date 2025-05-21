import { atom } from 'jotai';

// 步骤完成状态
export const stepStatusAtom = atom([false, false, false, false]);
// 当前步骤
export const currentStepAtom = atom(0);

// 步骤一各项配置状态：核心创作
export const step1ConfigAtom = atom({
  inspiration: false,  // 灵感获取与核心确立
  genre: false,        // 确定类型与主题
  worldbuilding: false // 世界观构建
});

// 步骤二各项配置状态：角色与情节设计
export const step2ConfigAtom = atom({
  characters: false,   // 人物塑造
  conflicts: false,    // 矛盾体系搭建
  outline: false       // 大纲架构
});

// 步骤三各项配置状态：执行阶段
export const step3ConfigAtom = atom({
  chapters: false,     // 章节拆解
  draft: false         // 初稿撰写
});

// 步骤四优化配置：优化阶段
export const step4ConfigAtom = atom({
  logic: false,        // 逻辑校验
  style: false         // 文学性打磨
}); 