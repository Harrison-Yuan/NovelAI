// 导出创作作品相关页面和路由
export { default as InspirationPage } from './inspiration/InspirationPage';
export { default as GenrePage } from './genre/GenrePage';
export { default as WorldbuildingPage } from './worldbuilding/WorldbuildingPage';

// 导出配置选项页面路由
export const workCreationRoutes = [
  {
    path: '/workspace/works/create/inspiration',
    component: 'InspirationPage',
    title: '配置作品灵感'
  },
  {
    path: '/workspace/works/create/genre',
    component: 'GenrePage',
    title: '选择小说类型与风格'
  },
  {
    path: '/workspace/works/create/worldbuilding',
    component: 'WorldbuildingPage',
    title: '构建世界观'
  }
];

// 步骤配置
export const workCreationSteps = [
  {
    id: 'inspiration',
    title: '灵感配置',
    description: '设定你的创作灵感、关键词和参考资料',
    path: '/workspace/works/create/inspiration'
  },
  {
    id: 'genre',
    title: '类型与风格',
    description: '选择小说类型和写作风格',
    path: '/workspace/works/create/genre'
  },
  {
    id: 'worldbuilding',
    title: '世界观构建',
    description: '创建故事发生的世界和规则',
    path: '/workspace/works/create/worldbuilding'
  }
]; 